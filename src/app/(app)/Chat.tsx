"use client";

import { useEffect, useRef, useState, useTransition } from "react";
import { deleteEntry, newConversation } from "@/app/actions";
import { Otto, OttoSays } from "@/components/Otto";
import { IconMic, IconSend } from "@/components/icons";
import { Bar, Disclaimer } from "@/components/ui";
import { useSpeech } from "@/components/useSpeech";
import type { AgentEvent, StepInfo, TurnStats } from "@/lib/agent/events";
import type { Mood } from "@/lib/types";

const SUGGESTIONS = [
  "Gastei 32 de Uber ontem e 58 no iFood hoje",
  "Onde estou gastando mais este mês?",
  "Gastei mais que no mês passado?",
  "Posso gastar R$ 300 no fim de semana?",
  "Guardando R$ 600 por mês, quando chego na minha meta?",
  "Tenho assinaturas que posso cortar?",
];

// ---------- helpers de exibição ----------

type Turn = { events: AgentEvent[] };

function splitTurns(events: AgentEvent[]): Turn[] {
  const turns: Turn[] = [];
  for (const e of events) {
    if (e.type === "user" || turns.length === 0) turns.push({ events: [] });
    turns[turns.length - 1].events.push(e);
  }
  return turns;
}

const obj = (v: unknown) => (v && typeof v === "object" ? (v as Record<string, unknown>) : {});

function toolLabel(name: string, input: unknown, output?: unknown): string {
  const i = obj(input);
  const o = obj(output);
  switch (name) {
    case "registrar_lancamento": {
      const n = Array.isArray(i.lancamentos) ? i.lancamentos.length : 1;
      return `Registrou ${n} ${n === 1 ? "lançamento" : "lançamentos"}`;
    }
    case "buscar_lancamentos": {
      const parts = [i.categoria, i.texto && `"${i.texto}"`].filter(Boolean).join(", ");
      return `Buscou lançamentos ${i.data_inicio} a ${i.data_fim}${parts ? ` (${parts})` : ""}${o.encontrados !== undefined ? ` → ${o.encontrados} achados, soma ${o.soma_gastos}` : ""}`;
    }
    case "resumo_financeiro":
      return `Resumiu ${i.data_inicio} a ${i.data_fim}${o.saiu ? ` → saiu ${o.saiu}, entrou ${o.entrou}` : ""}`;
    case "projetar_mes":
      return `Projetou o fim do mês${i.gasto_extra_reais ? ` com gasto extra de R$ ${i.gasto_extra_reais}` : ""}${o.projecao_fim_do_mes ? ` → ${o.projecao_fim_do_mes}` : ""}`;
    case "calcular":
      return `Calculou ${i.expressao}${o.resultado !== undefined ? ` = ${o.resultado}` : ""}`;
    case "atualizar_perfil":
      return "Atualizou limite/meta";
    case "apagar_lancamento":
      return "Tentou apagar um lançamento";
    case "memoria":
      return `${i.acao === "esquecer" ? "Esqueceu" : "Guardou na memória"}: "${i.fato}"`;
    case "mostrar_cartao":
      return "Montou um cartão para a tela";
    default:
      return name;
  }
}

const TONE = { bom: "leaf", atencao: "sun", ruim: "clay" } as const;

function moodAfter(turn: Turn): Mood | null {
  const last = [...turn.events].reverse();
  if (last.some((e) => e.type === "error")) return "preocupado";
  const card = last.find((e) => e.type === "tool_call" && e.name === "mostrar_cartao");
  if (card && card.type === "tool_call") {
    const tom = obj(card.input).tom;
    return tom === "ruim" ? "preocupado" : tom === "atencao" ? "pensando" : "feliz";
  }
  if (last.some((e) => e.type === "tool_call" && e.name === "registrar_lancamento")) return "comemorando";
  if (last.some((e) => e.type === "done")) return "feliz";
  return null;
}

function speak(text: string) {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = "pt-BR";
  const voice = window.speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith("pt"));
  if (voice) u.voice = voice;
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(u);
}

function readPref(key: string): boolean {
  try {
    return localStorage.getItem(key) === "1";
  } catch {
    return false;
  }
}
function writePref(key: string, v: boolean) {
  try {
    localStorage.setItem(key, v ? "1" : "0");
  } catch {}
}

// ---------- componente principal ----------

export function Chat({ initialEvents, greeting, mood }: { initialEvents: AgentEvent[]; greeting: string; mood: Mood }) {
  const [events, setEvents] = useState<AgentEvent[]>(initialEvents);
  const [running, setRunning] = useState(false);
  const [input, setInput] = useState("");
  const [technical, setTechnical] = useState(false);
  const [voiceOut, setVoiceOut] = useState(false);
  const [, startReset] = useTransition();
  const bottom = useRef<HTMLDivElement>(null);
  const speech = useSpeech((t) => send(t));

  useEffect(() => {
    // Preferências guardadas no navegador; só existem no cliente.
    /* eslint-disable react-hooks/set-state-in-effect */
    setTechnical(readPref("otto.tecnico"));
    setVoiceOut(readPref("otto.voz"));
    /* eslint-enable react-hooks/set-state-in-effect */
  }, []);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [events.length]);

  async function send(raw: string) {
    const text = raw.trim();
    if (!text || running) return;
    setInput("");
    setRunning(true);
    const turnStart = events.length;
    const push = (e: AgentEvent) => setEvents((prev) => [...prev, e]);
    try {
      const res = await fetch("/api/agente", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok || !res.body) {
        const body = await res.json().catch(() => ({}));
        push({ type: "user", text });
        push({ type: "error", message: body.error ?? "Não consegui falar com o Otto agora." });
        return;
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      const spoken: string[] = [];
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let nl;
        while ((nl = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, nl).trim();
          buf = buf.slice(nl + 1);
          if (!line) continue;
          const e = JSON.parse(line) as AgentEvent;
          if (e.type === "text") spoken.push(e.text);
          push(e);
        }
      }
      if (voiceOut && spoken.length) speak(spoken.join(" "));
    } catch {
      setEvents((prev) => {
        const next: AgentEvent[] = prev.length === turnStart ? [...prev, { type: "user", text }] : [...prev];
        next.push({ type: "error", message: "A conexão caiu no meio da resposta." });
        return next;
      });
    } finally {
      setRunning(false);
    }
  }

  const turns = splitTurns(events);
  const lastTurn = turns[turns.length - 1];
  const headerMood: Mood = speech.listening ? "ouvindo" : running ? "pensando" : (lastTurn && moodAfter(lastTurn)) || mood;

  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-[680px] flex-col px-4 pt-4 pb-[calc(13rem+env(safe-area-inset-bottom))]">
      <header className="sticky top-0 z-10 -mx-4 flex items-center gap-3 border-b border-edge bg-paper/95 px-4 py-2 backdrop-blur">
        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-sun-soft">
          <Otto mood={headerMood} size={42} />
        </div>
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="text-lg font-extrabold leading-tight">Otto</span>
          <span className="truncate text-[13px] text-muted" aria-live="polite">
            {speech.listening ? "ouvindo…" : running ? "pensando e usando ferramentas…" : "agente de finanças"}
          </span>
        </div>
        <ToggleChip on={voiceOut} label="Voz" title="Otto lê as respostas em voz alta" onClick={() => { setVoiceOut(!voiceOut); writePref("otto.voz", !voiceOut); if (voiceOut) window.speechSynthesis?.cancel(); }} />
        <ToggleChip on={technical} label="Técnico" title="Mostra entradas e saídas das ferramentas, tokens e tempo" onClick={() => { setTechnical(!technical); writePref("otto.tecnico", !technical); }} />
      </header>

      {turns.length === 0 ? (
        <div className="flex flex-col gap-5 pt-4">
          <OttoSays mood={speech.listening ? "ouvindo" : mood} size={120}>{greeting}</OttoSays>
          <div className="flex flex-col gap-2">
            <span className="text-center text-sm text-muted">Experimente pedir</span>
            {SUGGESTIONS.map((s) => (
              <button key={s} onClick={() => send(s)} disabled={running} className="min-h-12 rounded-[18px] border border-edge bg-card px-4 py-3 text-left text-[16px] font-semibold disabled:opacity-60">
                {s}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-6 pt-4">
          {turns.map((t, i) => (
            <TurnView key={i} turn={t} technical={technical} live={running && i === turns.length - 1} />
          ))}
          {!running && (
            <button
              onClick={() => startReset(async () => { await newConversation(); setEvents([]); })}
              className="min-h-11 self-center text-[14px] font-bold text-link"
            >
              Começar conversa nova
            </button>
          )}
        </div>
      )}
      <div ref={bottom} />

      <div className="fixed inset-x-0 bottom-[68px] z-10 px-4" style={{ paddingBottom: "env(safe-area-inset-bottom)" }}>
        <div className="mx-auto flex max-w-[680px] flex-col gap-1.5 bg-paper/95 pt-2 backdrop-blur">
          {speech.error && <p role="alert" className="text-center text-sm font-semibold text-danger">{speech.error}</p>}
          {speech.listening && speech.transcript && <p className="text-center text-[15px] font-semibold">&quot;{speech.transcript}&quot;</p>}
          <form onSubmit={(e) => { e.preventDefault(); send(input); }} className="flex items-center gap-2 rounded-[22px] border-2 border-ink bg-card py-1.5 pr-1.5 pl-4">
            <label htmlFor="msg" className="sr-only">Mensagem para o Otto</label>
            <input id="msg" value={input} onChange={(e) => setInput(e.target.value)} maxLength={500} disabled={running} placeholder={running ? "Otto está trabalhando…" : "Fale ou escreva para o Otto…"} className="h-11 min-w-0 flex-1 bg-transparent text-[17px] outline-none placeholder:text-faint" />
            {speech.supported && (
              <button type="button" onClick={speech.listening ? speech.stop : speech.start} disabled={running} aria-label={speech.listening ? "Parar de ouvir" : "Falar com o Otto"} aria-pressed={speech.listening} className={`flex h-12 w-12 items-center justify-center rounded-2xl disabled:opacity-50 ${speech.listening ? "mic-on bg-clay text-white" : "bg-sand"}`}>
                <IconMic />
              </button>
            )}
            <button type="submit" aria-label="Enviar" disabled={running || !input.trim()} className="flex h-12 w-12 items-center justify-center rounded-2xl bg-sun disabled:opacity-50">
              <IconSend />
            </button>
          </form>
          <Disclaimer />
        </div>
      </div>
    </main>
  );
}

function ToggleChip({ on, label, title, onClick }: { on: boolean; label: string; title: string; onClick: () => void }) {
  return (
    <button onClick={onClick} aria-pressed={on} title={title} className={`h-9 rounded-full px-3 text-[13px] font-bold ${on ? "bg-ink text-white" : "bg-sand text-muted"}`}>
      {label}
    </button>
  );
}

// ---------- um turno: pergunta, passos do agente, resposta ----------

function TurnView({ turn, technical, live }: { turn: Turn; technical: boolean; live: boolean }) {
  const [open, setOpen] = useState(false);
  const user = turn.events.find((e) => e.type === "user");
  const results = new Map(turn.events.filter((e) => e.type === "tool_result").map((e) => [e.id, e] as const));
  const calls = turn.events.filter((e) => e.type === "tool_call");
  const steps = turn.events.filter((e): e is Extract<AgentEvent, { type: "step" }> => e.type === "step").map((e) => e.step);
  const done = turn.events.find((e): e is Extract<AgentEvent, { type: "done" }> => e.type === "done");
  const showTrace = live || open || technical;
  const traceItems = turn.events.filter((e) => e.type === "thinking" || e.type === "tool_call" || (technical && e.type === "step"));

  return (
    <section className="flex flex-col gap-3" aria-label="Turno da conversa">
      {user && user.type === "user" && (
        <div className="max-w-[85%] self-end rounded-[20px_20px_6px_20px] bg-ink px-4 py-3 text-base text-white">{user.text}</div>
      )}

      {(traceItems.length > 0 || live) && (
        <div className="rounded-2xl border border-edge bg-[#FFFDF8]">
          <button onClick={() => setOpen(!open)} aria-expanded={showTrace} className="flex min-h-11 w-full items-center justify-between gap-2 px-3.5 text-left text-[13px] font-bold text-muted">
            <span>
              {live ? "Otto está trabalhando…" : `Como o Otto chegou nisso · ${steps.length || "?"} ${steps.length === 1 ? "passo" : "passos"} · ${calls.length} ${calls.length === 1 ? "ferramenta" : "ferramentas"}`}
            </span>
            {!live && !technical && <span aria-hidden="true">{open ? "−" : "+"}</span>}
          </button>
          {showTrace && (
            <ol className="flex flex-col gap-2 px-3.5 pb-3">
              {traceItems.map((e, i) => (
                <TraceItem key={i} e={e} result={e.type === "tool_call" ? results.get(e.id) : undefined} technical={technical} />
              ))}
              {live && <li className="text-[13px] text-muted">…</li>}
            </ol>
          )}
        </div>
      )}

      {turn.events.map((e, i) => {
        if (e.type === "text") {
          return (
            <div key={i} className="flex items-end gap-2">
              <div className="flex h-8 w-8 flex-none items-center justify-center rounded-full bg-sun-soft"><Otto mood="normal" size={26} decorative /></div>
              <p className="card max-w-[85%] rounded-[20px_20px_20px_6px] px-4 py-3 text-[16px] leading-snug whitespace-pre-wrap">{e.text}</p>
            </div>
          );
        }
        if (e.type === "tool_call" && e.name === "mostrar_cartao") return <CardView key={i} input={e.input} />;
        if (e.type === "tool_result" && e.name === "registrar_lancamento" && !e.isError) return <Receipt key={i} output={e.output} />;
        if (e.type === "notice") return <p key={i} className="text-center text-[13px] text-muted">{e.text}</p>;
        if (e.type === "error") return <p key={i} role="alert" className="rounded-2xl bg-[#FDECEA] px-4 py-3 text-[15px] font-semibold text-danger">{e.message}</p>;
        return null;
      })}

      {technical && done && <StatsLine stats={done.stats} />}
    </section>
  );
}

function TraceItem({ e, result, technical }: { e: AgentEvent; result?: Extract<AgentEvent, { type: "tool_result" }>; technical: boolean }) {
  if (e.type === "thinking") {
    return (
      <li className="border-l-2 border-line pl-3 text-[13px] italic leading-snug text-muted">
        <span className="font-bold not-italic">Raciocínio: </span>
        {technical ? e.text : e.text.length > 220 ? e.text.slice(0, 220) + "…" : e.text}
      </li>
    );
  }
  if (e.type === "step") return <StepLine step={e.step} />;
  if (e.type !== "tool_call") return null;
  const status = !result ? "rodando" : result.isError ? "erro" : "ok";
  return (
    <li className="flex flex-col gap-1">
      <div className="flex items-start gap-2 text-[14px]">
        <span className={`mt-1 h-2.5 w-2.5 flex-none rounded-full ${status === "ok" ? "bg-leaf" : status === "erro" ? "bg-clay" : "bg-sun"}`} aria-label={status} />
        <span className="leading-snug">
          <code className="rounded bg-sand px-1 text-[12px] font-bold">{e.name}</code> {toolLabel(e.name, e.input, result?.output)}
          {result?.isError && <span className="text-danger"> · {String(result.output)}</span>}
        </span>
      </div>
      {technical && (
        <details className="ml-4 text-[12px]">
          <summary className="cursor-pointer font-bold text-link">entrada e saída</summary>
          <pre className="mt-1 max-h-60 overflow-auto rounded-lg bg-ink p-2 text-[11px] leading-snug text-[#F1E8D6]">{JSON.stringify({ entrada: e.input, saida: result?.output }, null, 2)}</pre>
        </details>
      )}
    </li>
  );
}

const nf = new Intl.NumberFormat("pt-BR");

function StepLine({ step }: { step: StepInfo }) {
  return (
    <li className="text-[12px] text-faint">
      Passo {step.n}: {step.model} · {nf.format(step.inputTokens)} tokens entrada ({nf.format(step.cacheReadTokens)} do cache) · {nf.format(step.outputTokens)} saída · {(step.ms / 1000).toFixed(1)} s · parou por {step.stop}
    </li>
  );
}

function StatsLine({ stats }: { stats: TurnStats }) {
  return (
    <p className="text-center text-[12px] text-faint">
      {stats.steps} {stats.steps === 1 ? "passo" : "passos"} · {stats.toolCalls} ferramentas · {nf.format(stats.inputTokens + stats.cacheReadTokens + stats.cacheWriteTokens)} tokens entrada ({nf.format(stats.cacheReadTokens)} do cache) · {nf.format(stats.outputTokens)} saída · {(stats.ms / 1000).toFixed(1)} s
    </p>
  );
}

function CardView({ input }: { input: unknown }) {
  const c = obj(input);
  const rows = Array.isArray(c.linhas) ? (c.linhas as { nome: string; valor: string }[]).slice(0, 5) : [];
  const tone = TONE[(c.tom as keyof typeof TONE) ?? "bom"] ?? "leaf";
  return (
    <section className="card flex flex-col gap-3 p-5" aria-label="Cartão do Otto">
      <span className="text-[15px] text-muted">{String(c.titulo ?? "")}</span>
      <span className="text-[38px] font-extrabold leading-none tracking-tight">{String(c.valor ?? "")}</span>
      {typeof c.barra_percentual === "number" && <Bar pct={c.barra_percentual} tone={tone} />}
      {rows.length > 0 && (
        <ul className="flex flex-col gap-2 border-t border-sand pt-3">
          {rows.map((r, i) => (
            <li key={i} className="flex justify-between gap-3 text-[15px]"><span>{r.nome}</span><span className="font-bold">{r.valor}</span></li>
          ))}
        </ul>
      )}
      {typeof c.dica === "string" && c.dica && <p className="rounded-[14px] bg-tip px-3.5 py-3 text-[15px] leading-snug">{c.dica}</p>}
    </section>
  );
}

function Receipt({ output }: { output: unknown }) {
  const items = (obj(output).registrados as { id: string; data: string; tipo: string; valor: string; categoria: string; descricao: string; pagamento: string }[]) ?? [];
  const [undone, setUndone] = useState<Record<string, boolean>>({});
  const [pending, start] = useTransition();
  return (
    <ul className="flex flex-col gap-2" aria-label="Lançamentos registrados">
      {items.map((t) => (
        <li key={t.id} className={`card flex items-center gap-3 px-4 py-3 ${undone[t.id] ? "opacity-50" : ""}`}>
          <div className="flex min-w-0 flex-1 flex-col">
            <span className="truncate font-bold">{undone[t.id] ? "Desfeito: " : ""}{t.descricao || t.categoria}</span>
            <span className="truncate text-[13px] text-muted">{t.categoria} · {t.pagamento} · {t.data.split("-").reverse().join("/")}</span>
          </div>
          <span className="font-extrabold">{t.tipo === "entrada" ? "+" : "−"} {t.valor}</span>
          {!undone[t.id] && (
            <button
              disabled={pending}
              onClick={() => start(async () => { const r = await deleteEntry(t.id); if (r.ok) setUndone((u) => ({ ...u, [t.id]: true })); })}
              className="min-h-11 px-2 text-[14px] font-bold text-link"
            >
              Desfazer
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}
