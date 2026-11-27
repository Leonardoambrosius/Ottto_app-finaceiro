import { describe, expect, it } from "vitest";
import type { BetaMessage, MessageCreateParamsNonStreaming } from "@anthropic-ai/sdk/resources/beta/messages/messages";
import { MemoryStore } from "../../store/memory";
import { SAMPLE_PROFILE } from "../../store/sample";
import { messagesToEvents, type AgentEvent } from "../events";
import { runAgent, type CreateMessage } from "../loop";

const today = "2026-11-27";

function msg(content: BetaMessage["content"], stop_reason: BetaMessage["stop_reason"]): BetaMessage {
  return {
    id: "msg_" + Math.random().toString(36).slice(2),
    type: "message",
    role: "assistant",
    model: "claude-opus-5-5",
    content,
    stop_reason,
    stop_sequence: null,
    usage: { input_tokens: 100, output_tokens: 20, cache_read_input_tokens: 50, cache_creation_input_tokens: 0 },
  } as unknown as BetaMessage;
}

/** Modelo falso: devolve respostas prontas, em ordem, e guarda cada requisição. */
function scripted(responses: BetaMessage[]) {
  const requests: MessageCreateParamsNonStreaming[] = [];
  const create: CreateMessage = async (p) => {
    requests.push(structuredClone(p));
    const r = responses.shift();
    if (!r) throw new Error("sem mais respostas no roteiro");
    return r;
  };
  return { create, requests };
}

async function setup() {
  const store = new MemoryStore();
  await store.updateProfile(SAMPLE_PROFILE);
  return store;
}

const registrar = {
  type: "tool_use",
  id: "toolu_1",
  name: "registrar_lancamento",
  input: { lancamentos: [{ tipo: "gasto", valor_reais: 32, categoria: "Transporte", descricao: "Uber", forma_pagamento: "pix", data: "2026-11-26" }] },
};

describe("runAgent", () => {
  it("raciocina, usa ferramenta, observa e responde", async () => {
    const store = await setup();
    const { create, requests } = scripted([
      msg([{ type: "thinking", thinking: "A pessoa gastou 32 de Uber ontem.", signature: "sig1" }, registrar] as never, "tool_use"),
      msg([{ type: "text", text: "Anotei R$ 32 de Uber de ontem." }] as never, "end_turn"),
    ]);
    const events: AgentEvent[] = [];
    await runAgent({ store, text: "gastei 32 de uber ontem", today, emit: (e) => events.push(e), create });

    expect(events.map((e) => e.type)).toEqual(["user", "step", "thinking", "tool_call", "tool_result", "step", "text", "done"]);
    expect(await store.listTransactions()).toHaveLength(1);

    // A segunda chamada recebe o resultado da ferramenta.
    const second = requests[1].messages;
    expect(second).toHaveLength(3);
    expect(JSON.stringify(second[2])).toContain('"tool_use_id":"toolu_1"');

    // Configuração da chamada
    expect(requests[0]).toMatchObject({ model: "claude-opus-5-5", tool_choice: { type: "auto" }, fallbacks: "default" });
    expect(requests[0].thinking).toMatchObject({ type: "adaptive", display: "summarized" });

    // Contexto do turno vai na mensagem do usuário, não no system prompt.
    expect(JSON.stringify(requests[0].messages[0])).toContain("2026-11-27");
    expect(requests[0].system).not.toContain("2026-11-27");

    const done = events.at(-1) as Extract<AgentEvent, { type: "done" }>;
    expect(done.stats).toMatchObject({ steps: 2, toolCalls: 1, inputTokens: 200, outputTokens: 40, cacheReadTokens: 100 });
  });

  it("o histórico só cresce e é reenviado idêntico no turno seguinte", async () => {
    const store = await setup();
    const first = scripted([msg([registrar] as never, "tool_use"), msg([{ type: "text", text: "Anotado." }] as never, "end_turn")]);
    await runAgent({ store, text: "32 de uber ontem", today, emit: () => {}, create: first.create });
    const saved = (await store.getConversation()).messages;
    expect(saved).toHaveLength(4);

    const second = scripted([msg([{ type: "text", text: "Você gastou R$ 32." }] as never, "end_turn")]);
    await runAgent({ store, text: "quanto gastei?", today, emit: () => {}, create: second.create });
    const sent = second.requests[0];
    expect(sent.messages.slice(0, 4)).toEqual(saved);
    expect(sent.system).toEqual(first.requests[0].system);
    expect(sent.tools).toEqual(first.requests[0].tools);
    expect((await store.getConversation()).messages).toHaveLength(6);
  });

  it("reabrir a conversa mostra os mesmos eventos", async () => {
    const store = await setup();
    const { create } = scripted([
      msg([{ type: "thinking", thinking: "pensando", signature: "s" }, registrar] as never, "tool_use"),
      msg([{ type: "text", text: "Anotado." }] as never, "end_turn"),
    ]);
    const live: AgentEvent[] = [];
    await runAgent({ store, text: "32 de uber ontem", today, emit: (e) => live.push(e), create });
    const reloaded = messagesToEvents((await store.getConversation()).messages);
    const visible = live.filter((e) => !["step", "done"].includes(e.type));
    expect(reloaded).toEqual(visible);
  });

  it("devolve erro da ferramenta ao modelo, que se corrige", async () => {
    const store = await setup();
    const bad = { ...registrar, input: { lancamentos: [{ ...registrar.input.lancamentos[0], data: "2026-12-30" }] } };
    const { create, requests } = scripted([
      msg([bad] as never, "tool_use"),
      msg([{ ...registrar, id: "toolu_2" }] as never, "tool_use"),
      msg([{ type: "text", text: "Pronto." }] as never, "end_turn"),
    ]);
    const events: AgentEvent[] = [];
    await runAgent({ store, text: "32 de uber", today, emit: (e) => events.push(e), create });
    const results = events.filter((e) => e.type === "tool_result") as Extract<AgentEvent, { type: "tool_result" }>[];
    expect(results.map((r) => r.isError)).toEqual([true, false]);
    expect(JSON.stringify(requests[1].messages.at(-1))).toContain('"is_error":true');
    expect(await store.listTransactions()).toHaveLength(1);
  });

  it("limita o número de passos e força uma resposta final", async () => {
    const store = await setup();
    const calc = (i: number) => msg([{ type: "tool_use", id: `t${i}`, name: "calcular", input: { expressao: "1+1" } }] as never, "tool_use");
    const { create, requests } = scripted([...Array.from({ length: 8 }, (_, i) => calc(i)), msg([{ type: "text", text: "Fim." }] as never, "end_turn")]);
    const events: AgentEvent[] = [];
    await runAgent({ store, text: "conta infinita", today, emit: (e) => events.push(e), create });
    expect(requests).toHaveLength(9);
    expect(requests[8].tool_choice).toEqual({ type: "none" });
    expect(events.at(-1)?.type).toBe("done");
  });

  it("recusa do modelo não grava o turno", async () => {
    const store = await setup();
    const { create } = scripted([msg([] as never, "refusal")]);
    const events: AgentEvent[] = [];
    await runAgent({ store, text: "algo proibido", today, emit: (e) => events.push(e), create });
    expect(events.at(-1)?.type).toBe("error");
    expect((await store.getConversation()).messages).toHaveLength(0);
  });

  it("erro de rede vira mensagem amigável", async () => {
    const store = await setup();
    const events: AgentEvent[] = [];
    await runAgent({ store, text: "oi", today, emit: (e) => events.push(e), create: async () => { throw new Error("boom"); } });
    expect(events.at(-1)).toEqual({ type: "error", message: "Deu um probleminha do meu lado. Tenta de novo?" });
  });
});
