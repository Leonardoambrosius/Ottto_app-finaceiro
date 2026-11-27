import { z } from "zod";
import type { AgentEvent } from "@/lib/agent/events";
import { runAgent } from "@/lib/agent/loop";
import { todayISO } from "@/lib/dates";
import { getContext } from "@/lib/store";

export const maxDuration = 120;

const Body = z.object({ text: z.string().trim().min(1).max(500) });
/** Mensagens por pessoa por dia: protege o custo da IA. */
const DAILY_LIMIT = Number(process.env.OTTO_AI_DAILY_LIMIT ?? 80);

/** Roda um turno do agente e transmite cada passo como uma linha JSON (NDJSON). */
export async function POST(req: Request) {
  const parsed = Body.safeParse(await req.json().catch(() => null));
  if (!parsed.success) return Response.json({ error: "Mensagem vazia ou longa demais." }, { status: 400 });

  const { store, profile } = await getContext();
  if (!profile.onboarded) return Response.json({ error: "Conclua as boas-vindas primeiro." }, { status: 400 });
  if (!(await store.useAiQuota(DAILY_LIMIT))) {
    return Response.json({ error: "Já conversamos bastante hoje! Amanhã eu volto com tudo." }, { status: 429 });
  }

  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      const emit = (e: AgentEvent) => controller.enqueue(encoder.encode(JSON.stringify(e) + "\n"));
      await runAgent({ store, text: parsed.data.text, today: todayISO(), emit });
      controller.close();
    },
  });
  return new Response(stream, {
    headers: { "Content-Type": "application/x-ndjson; charset=utf-8", "Cache-Control": "no-store", "X-Accel-Buffering": "no" },
  });
}
