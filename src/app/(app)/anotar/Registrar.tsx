"use client";

import Link from "next/link";
import { useState, useTransition } from "react";
import { saveEntry, understandText, type Draft, type SavedSummary } from "@/app/actions";
import { OttoSays } from "@/components/Otto";
import { IconMic, IconSend } from "@/components/icons";
import { Bar, Page, Title, btnPrimary, btnSecondary, toneForPct } from "@/components/ui";
import { useSpeech } from "@/components/useSpeech";
import { ENTRADA_CATEGORIES, GASTO_CATEGORIES, METHODS, type Category, type Method } from "@/lib/categories";
import type { Mood } from "@/lib/types";

type Stage = "idle" | "thinking" | "confirm" | "done";

const WAVE = [0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9];

export function Registrar() {
  const [stage, setStage] = useState<Stage>("idle");
  const [text, setText] = useState("");
  const [heard, setHeard] = useState("");
  const [source, setSource] = useState<"voz" | "texto">("texto");
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saved, setSaved] = useState<SavedSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const speech = useSpeech((t) => understand(t, "voz"));

  function understand(t: string, from: "voz" | "texto") {
    const value = t.trim();
    if (!value) return;
    setHeard(value);
    setSource(from);
    setError(null);
    setStage("thinking");
    start(async () => {
      const r = await understandText(value);
      if (r.ok) {
        setDraft(r.data);
        setStage("confirm");
      } else {
        setError(r.error);
        setStage("idle");
      }
    });
  }

  function save() {
    if (!draft) return;
    setError(null);
    start(async () => {
      const r = await saveEntry({ ...draft, source });
      if (r.ok) {
        setSaved(r.data);
        setStage("done");
        setText("");
      } else setError(r.error);
    });
  }

  function reset() {
    setStage("idle");
    setDraft(null);
    setSaved(null);
    setError(null);
    setHeard("");
  }

  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => (d ? { ...d, [k]: v } : d));

  const mood: Mood = speech.listening ? "ouvindo" : stage === "thinking" ? "pensando" : error ? "preocupado" : stage === "done" ? "feliz" : stage === "confirm" ? "pensando" : "normal";
  const says = speech.listening
    ? "Tô ouvindo…"
    : error ??
      {
        idle: "Me conta o que você gastou ou recebeu. Pode falar do seu jeito!",
        thinking: "Deixa eu entender…",
        confirm: draft?.reply || "Entendi assim. Está certo?",
        done: "Anotado! Mandou bem em registrar.",
      }[stage];

  return (
    <Page>
      <Title>Anotar</Title>
      <OttoSays mood={mood} size={130}>{says}</OttoSays>

      {stage === "idle" && !speech.listening && (
        <div className="mt-auto flex flex-col items-center gap-3.5">
          {speech.supported ? (
            <>
              <button onClick={speech.start} aria-label="Começar a falar" className="flex h-28 w-28 items-center justify-center rounded-full bg-ink text-white">
                <IconMic size={44} />
              </button>
              <span className="text-base font-bold">Toque e fale</span>
              <span className="text-center text-[15px] text-muted">Exemplo: &quot;Gastei 45 reais no mercado hoje, no Pix&quot;</span>
            </>
          ) : (
            <span className="text-center text-[15px] text-muted">
              Escreva do seu jeito. Exemplo: &quot;Gastei 45 reais no mercado hoje, no Pix&quot;
            </span>
          )}
          {speech.error && <p role="alert" className="text-center text-sm font-semibold text-danger">{speech.error}</p>}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              understand(text, "texto");
            }}
            className="mt-2 flex w-full items-center gap-2 rounded-[18px] border border-line bg-card py-1.5 pr-1.5 pl-4"
          >
            <label htmlFor="gasto" className="sr-only">Ou escreva o gasto</label>
            <input id="gasto" value={text} onChange={(e) => setText(e.target.value)} maxLength={300} placeholder={speech.supported ? "Ou escreva aqui…" : "Ex.: 32 de Uber ontem"} className="h-11 min-w-0 flex-1 bg-transparent text-[17px] outline-none placeholder:text-faint" />
            <button type="submit" aria-label="Enviar" className="flex h-[46px] w-[46px] items-center justify-center rounded-[14px] bg-sun">
              <IconSend />
            </button>
          </form>
        </div>
      )}

      {speech.listening && (
        <div className="mt-auto flex flex-col items-center gap-4">
          <p className="text-center text-[22px] font-bold leading-snug">{speech.transcript ? `"${speech.transcript}"` : "…"}</p>
          <div className="flex h-12 items-center gap-1.5" aria-hidden="true">
            {WAVE.map((d, i) => (
              <span key={i} className={`wave-bar h-10 w-[7px] rounded-full ${i % 2 ? "bg-sun" : "bg-clay"}`} style={{ animationDelay: `${d}s` }} />
            ))}
          </div>
          <button onClick={speech.stop} aria-label="Terminar de falar" className="mic-on flex h-28 w-28 items-center justify-center rounded-full bg-clay">
            <span className="h-[34px] w-[34px] rounded-lg bg-white" />
          </button>
          <span className="text-base font-bold">Toque para terminar</span>
        </div>
      )}

      {stage === "thinking" && heard && <p className="text-center text-lg font-semibold text-muted">&quot;{heard}&quot;</p>}

      {stage === "confirm" && draft && (
        <div className="flex flex-col gap-3.5">
          <div className="card flex flex-col px-5 py-2">
            <div className="flex items-center justify-between gap-3 border-b border-sand py-3">
              <span className="text-base text-muted">Tipo</span>
              <div className="flex rounded-full bg-sand p-1" role="radiogroup" aria-label="Tipo">
                {(["gasto", "entrada"] as const).map((k) => (
                  <button
                    key={k}
                    role="radio"
                    aria-checked={draft.kind === k}
                    onClick={() => setDraft({ ...draft, kind: k, category: k === "gasto" ? "Outros" : "Outros ganhos" })}
                    className={`h-9 rounded-full px-4 text-sm font-bold ${draft.kind === k ? "bg-ink text-white" : "text-muted"}`}
                  >
                    {k === "gasto" ? "Gasto" : "Entrada"}
                  </button>
                ))}
              </div>
            </div>
            <Field label="Valor" id="valor">
              <div className="flex items-center justify-end gap-1">
                <span className="text-lg font-bold text-muted">R$</span>
                <input id="valor" inputMode="decimal" value={draft.amount} onChange={(e) => set("amount", e.target.value)} className="w-32 bg-transparent text-right text-2xl font-extrabold outline-none" />
              </div>
            </Field>
            <Field label="Com o quê" id="desc">
              <input id="desc" value={draft.description} maxLength={140} onChange={(e) => set("description", e.target.value)} className="w-full bg-transparent text-right text-[17px] font-bold outline-none" />
            </Field>
            <Field label="Categoria" id="cat">
              <select id="cat" value={draft.category} onChange={(e) => set("category", e.target.value as Category)} className="max-w-[60%] bg-transparent text-right text-[17px] font-bold outline-none">
                {(draft.kind === "gasto" ? GASTO_CATEGORIES : ENTRADA_CATEGORIES).map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </Field>
            <Field label="Quando" id="data">
              <input id="data" type="date" value={draft.date} onChange={(e) => set("date", e.target.value)} className="bg-transparent text-right text-[17px] font-bold outline-none" />
            </Field>
            <Field label="Como pagou" id="metodo" last>
              <select id="metodo" value={draft.method} onChange={(e) => set("method", e.target.value as Method)} className="bg-transparent text-right text-[17px] font-bold outline-none">
                {Object.entries(METHODS).map(([k, v]) => (
                  <option key={k} value={k}>{v}</option>
                ))}
              </select>
            </Field>
          </div>
          <button onClick={save} disabled={pending} className={btnPrimary}>
            {pending ? "Anotando…" : "Está certo, pode anotar"}
          </button>
          <button onClick={reset} disabled={pending} className={btnSecondary}>Cancelar</button>
        </div>
      )}

      {stage === "done" && saved && (
        <div className="flex flex-col gap-3.5">
          <div className="card flex flex-col gap-2.5 p-5">
            <span className="text-[15px] text-muted">{saved.headline}</span>
            <span className="text-[38px] font-extrabold leading-none tracking-tight">{saved.value}</span>
            {saved.pct !== null && <Bar pct={saved.pct} tone={toneForPct(saved.pct)} />}
            <span className="text-[15px] text-muted">{saved.note}</span>
          </div>
          <button onClick={reset} className={btnPrimary}>Anotar outro</button>
          <Link href="/" className="flex min-h-11 items-center self-center text-base font-bold text-link">Voltar para a conversa</Link>
        </div>
      )}
    </Page>
  );
}

function Field({ label, id, last, children }: { label: string; id: string; last?: boolean; children: React.ReactNode }) {
  return (
    <div className={`flex min-h-[52px] items-center justify-between gap-3 py-2.5 ${last ? "" : "border-b border-sand"}`}>
      <label htmlFor={id} className="flex-none text-base text-muted">{label}</label>
      {children}
    </div>
  );
}

