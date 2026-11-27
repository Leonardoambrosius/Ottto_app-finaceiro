import type { BetaMessageParam } from "@anthropic-ai/sdk/resources/beta/messages/messages";
import { unwrapUserMessage } from "./prompt";

export type StepInfo = { n: number; inputTokens: number; outputTokens: number; cacheReadTokens: number; ms: number; model: string; stop: string };

export type TurnStats = {
  steps: number;
  toolCalls: number;
  inputTokens: number;
  outputTokens: number;
  cacheReadTokens: number;
  cacheWriteTokens: number;
  ms: number;
};

/** O que o agente transmite para a tela enquanto trabalha (uma linha JSON por evento). */
export type AgentEvent =
  | { type: "user"; text: string }
  | { type: "notice"; text: string }
  | { type: "thinking"; text: string }
  | { type: "text"; text: string }
  | { type: "tool_call"; id: string; name: string; input: unknown }
  | { type: "tool_result"; id: string; name: string; output: unknown; isError: boolean }
  | { type: "step"; step: StepInfo }
  | { type: "done"; stats: TurnStats }
  | { type: "error"; message: string };

function parseMaybeJSON(s: string): unknown {
  try {
    return JSON.parse(s);
  } catch {
    return s;
  }
}

/** Reconstrói os eventos a partir do histórico guardado, para reabrir a conversa como ela foi. */
export function messagesToEvents(messages: BetaMessageParam[]): AgentEvent[] {
  const events: AgentEvent[] = [];
  const toolNames = new Map<string, string>();
  for (const m of messages) {
    const blocks = typeof m.content === "string" ? [{ type: "text" as const, text: m.content }] : (m.content ?? []);
    for (const b of blocks) {
      if (m.role === "user") {
        if (b.type === "text") events.push({ type: "user", text: unwrapUserMessage(b.text) });
        else if (b.type === "tool_result") {
          const raw = typeof b.content === "string" ? b.content : (b.content ?? []).map((c) => ("text" in c ? c.text : "")).join("");
          events.push({ type: "tool_result", id: b.tool_use_id, name: toolNames.get(b.tool_use_id) ?? "?", output: parseMaybeJSON(raw), isError: Boolean(b.is_error) });
        }
      } else {
        if (b.type === "thinking" && b.thinking) events.push({ type: "thinking", text: b.thinking });
        else if (b.type === "text" && b.text.trim()) events.push({ type: "text", text: b.text });
        else if (b.type === "tool_use") {
          toolNames.set(b.id, b.name);
          events.push({ type: "tool_call", id: b.id, name: b.name, input: b.input });
        }
      }
    }
  }
  return events;
}
