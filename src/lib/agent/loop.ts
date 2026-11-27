import "server-only";
import Anthropic from "@anthropic-ai/sdk";
import type {
  BetaMessage,
  BetaMessageParam,
  BetaToolResultBlockParam,
  BetaToolUseBlock,
  MessageCreateParamsNonStreaming,
} from "@anthropic-ai/sdk/resources/beta/messages/messages";
import type { Store } from "../store/types";
import type { AgentEvent, TurnStats } from "./events";
import { SYSTEM_PROMPT, wrapUserMessage } from "./prompt";
import { API_TOOLS, runTool } from "./tools";

export const MODEL = "claude-opus-5-5";
const MAX_STEPS = 8;
/** Conversas muito longas recomeçam (a memória de longo prazo continua). */
const MAX_HISTORY_MESSAGES = 120;

export type CreateMessage = (params: MessageCreateParamsNonStreaming) => Promise<BetaMessage>;

let client: Anthropic | null = null;
export const createWithAnthropic: CreateMessage = (params) => {
  client ??= new Anthropic();
  return client.beta.messages.create(params);
};

function friendlyError(e: unknown): string {
  if (e instanceof Anthropic.RateLimitError) return "Muita gente falando comigo agora. Tenta de novo em um minutinho?";
  if (e instanceof Anthropic.AuthenticationError) return "Estou sem acesso à minha inteligência (chave da API inválida ou ausente).";
  if (e instanceof Anthropic.APIConnectionError) return "Não consegui me conectar à IA. Confere a internet e tenta de novo?";
  if (e instanceof Anthropic.APIError) return `A IA respondeu com erro ${e.status}. Tenta de novo daqui a pouco?`;
  console.error(e);
  return "Deu um probleminha do meu lado. Tenta de novo?";
}

/**
 * O ciclo do agente (raciocinar → agir → observar):
 * 1. manda a conversa + ferramentas para o modelo;
 * 2. se o modelo pediu ferramentas, executa todas e devolve os resultados;
 * 3. repete até o modelo responder sem pedir ferramentas (ou atingir MAX_STEPS).
 * Cada passo é transmitido para a tela por `emit`. A conversa só cresce (append-only).
 */
export async function runAgent(opts: {
  store: Store;
  text: string;
  today: string;
  emit: (e: AgentEvent) => void;
  create?: CreateMessage;
}): Promise<void> {
  const { store, text, today, emit, create = createWithAnthropic } = opts;
  const started = Date.now();
  const stats: TurnStats = { steps: 0, toolCalls: 0, inputTokens: 0, outputTokens: 0, cacheReadTokens: 0, cacheWriteTokens: 0, ms: 0 };

  let conversation = await store.getConversation();
  if (conversation.messages.length > MAX_HISTORY_MESSAGES) {
    conversation = await store.newConversation();
    emit({ type: "notice", text: "A conversa ficou longa, então comecei uma nova. Suas memórias continuam comigo." });
  }
  const profile = await store.getProfile();
  const messages: BetaMessageParam[] = [
    ...conversation.messages,
    { role: "user", content: [{ type: "text", text: wrapUserMessage(profile, today, text) }] },
  ];
  emit({ type: "user", text });

  try {
    for (let step = 1; step <= MAX_STEPS + 1; step++) {
      const lastChance = step > MAX_STEPS;
      const t0 = Date.now();
      const res = await create({
        model: MODEL,
        max_tokens: 16000,
        system: SYSTEM_PROMPT,
        tools: API_TOOLS,
        // Na última volta, proíbe ferramentas para forçar uma resposta final.
        tool_choice: lastChance ? { type: "none" } : { type: "auto" },
        messages,
        thinking: { type: "adaptive", display: "summarized", block_binding: { prefix_mismatch_behavior: "drop_block" } },
        output_config: { effort: "medium" },
        cache_control: { type: "ephemeral" },
        betas: ["server-side-fallback-2026-07-01", "thinking-binding-controls-2026-08-01"],
        fallbacks: "default",
      });

      const u = res.usage;
      stats.steps = step;
      stats.inputTokens += u.input_tokens;
      stats.outputTokens += u.output_tokens;
      stats.cacheReadTokens += u.cache_read_input_tokens ?? 0;
      stats.cacheWriteTokens += u.cache_creation_input_tokens ?? 0;
      emit({
        type: "step",
        step: { n: step, inputTokens: u.input_tokens + (u.cache_read_input_tokens ?? 0) + (u.cache_creation_input_tokens ?? 0), outputTokens: u.output_tokens, cacheReadTokens: u.cache_read_input_tokens ?? 0, ms: Date.now() - t0, model: res.model, stop: res.stop_reason ?? "?" },
      });

      if (res.stop_reason === "refusal") {
        emit({ type: "error", message: "Essa eu não posso responder. Que tal perguntar de outro jeito?" });
        return;
      }

      messages.push({ role: "assistant", content: res.content });
      const toolUses: BetaToolUseBlock[] = [];
      for (const b of res.content) {
        if (b.type === "thinking" && b.thinking) emit({ type: "thinking", text: b.thinking });
        else if (b.type === "text" && b.text.trim()) emit({ type: "text", text: b.text });
        else if (b.type === "tool_use") {
          toolUses.push(b);
          emit({ type: "tool_call", id: b.id, name: b.name, input: b.input });
        }
      }

      if (res.stop_reason !== "tool_use" || toolUses.length === 0) {
        if (res.stop_reason === "max_tokens") emit({ type: "notice", text: "A resposta ficou longa demais e foi cortada." });
        break;
      }

      // Executa as ferramentas pedidas (em paralelo) e devolve todos os resultados numa única mensagem.
      stats.toolCalls += toolUses.length;
      const results: BetaToolResultBlockParam[] = await Promise.all(
        toolUses.map(async (tu) => {
          const r = await runTool(tu.name, tu.input, { store, today });
          emit({ type: "tool_result", id: tu.id, name: tu.name, output: r.output, isError: r.isError });
          return {
            type: "tool_result" as const,
            tool_use_id: tu.id,
            content: typeof r.output === "string" ? r.output : JSON.stringify(r.output),
            is_error: r.isError,
          };
        }),
      );
      messages.push({ role: "user", content: results });
    }

    await store.saveConversation(conversation.id, messages);
    stats.ms = Date.now() - started;
    emit({ type: "done", stats });
  } catch (e) {
    emit({ type: "error", message: friendlyError(e) });
  }
}
