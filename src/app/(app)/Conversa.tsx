"use client";

import { useState, useTransition } from "react";
import { askOtto } from "@/app/actions";
import { OttoSays } from "@/components/Otto";
import { IconMic, IconPlus, IconSend } from "@/components/icons";
import { Bar, Disclaimer, Page } from "@/components/ui";
import { useSpeech } from "@/components/useSpeech";
import type { Answer } from "@/lib/otto";
import type { Mood } from "@/lib/types";

const TONE = { ok: "leaf", atencao: "sun", alerta: "clay" } as const;

export function Conversa({ greeting, mood, suggestions }: { greeting: string; mood: Mood; suggestions: string[] }) {
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState<string | null>(null);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const speech = useSpeech((text) => ask(text));

  function ask(q: string) {
    const text = q.trim();
    if (!text || pending) return;
    setAsked(text);
    setQuestion("");
    setAnswer(null);
    setError(null);
    start(async () => {
      const r = await askOtto(text);
      if (r.ok) setAnswer(r.data);
      else setError(r.error);
    });
  }

  const reset = () => {
    setAsked(null);
    setAnswer(null);
    setError(null);
  };

  const ottoMood: Mood = speech.listening ? "ouvindo" : pending ? "pensando" : error ? "preocupado" : answer ? answer.mood : mood;
  const ottoText = speech.listening
    ? speech.transcript || "Tô ouvindo…"
    : pending
      ? "Deixa eu ver aqui…"
      : error ?? (answer ? answer.intro : greeting);

  return (
    <Page>
      <header className="flex items-center justify-between">
        <span className="text-xl font-extrabold tracking-tight">Otto</span>
      </header>

      <OttoSays mood={ottoMood}>{ottoText}</OttoSays>

      {asked && (
        <div className="flex flex-col gap-3">
          <div className="max-w-[80%] self-end rounded-[20px_20px_6px_20px] bg-ink px-4 py-3 text-base text-white">{asked}</div>
          {answer && (
            <section className="card flex flex-col gap-3.5 p-5" aria-label="Resposta do Otto">
              <span className="text-[15px] text-muted">{answer.label}</span>
              <span className="text-[40px] font-extrabold leading-none tracking-tight">{answer.value}</span>
              {answer.bar && <Bar pct={answer.bar.percent} tone={TONE[answer.bar.tone]} />}
              <span className="text-sm text-muted">{answer.note}</span>
              {answer.rows.length > 0 && (
                <ul className="flex flex-col gap-2 border-t border-sand pt-3">
                  {answer.rows.map((r) => (
                    <li key={r.name} className="flex items-center justify-between gap-3 text-base">
                      <span>{r.name}</span>
                      <span className="font-bold">{r.value}</span>
                    </li>
                  ))}
                </ul>
              )}
              {answer.tip && <p className="rounded-[14px] bg-tip px-3.5 py-3 text-[15px] leading-snug">{answer.tip}</p>}
            </section>
          )}
          {!pending && (
            <button onClick={reset} className="min-h-11 self-center px-3 text-[15px] font-bold text-link">
              Fazer outra pergunta
            </button>
          )}
        </div>
      )}

      {!asked && (
        <div className="flex flex-col gap-2.5">
          <span className="text-center text-sm text-muted">Toque numa pergunta ou escreva a sua</span>
          {suggestions.map((s) => (
            <button
              key={s}
              onClick={() => ask(s)}
              className="flex min-h-14 items-center gap-3 rounded-[18px] border border-edge bg-card px-4 py-3.5 text-left text-[17px] font-semibold"
            >
              <span className="flex h-[34px] w-[34px] flex-none items-center justify-center rounded-xl bg-sun-soft">
                <IconPlus size={18} />
              </span>
              {s}
            </button>
          ))}
        </div>
      )}

      <div className="mt-auto flex flex-col gap-2">
        {speech.error && <p role="alert" className="text-center text-sm font-semibold text-danger">{speech.error}</p>}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(question);
          }}
          className="flex items-center gap-2 rounded-[22px] border-2 border-ink bg-card py-1.5 pr-1.5 pl-4"
        >
          <label htmlFor="pergunta" className="sr-only">Sua pergunta para o Otto</label>
          <input
            id="pergunta"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            maxLength={300}
            placeholder="Pergunte ao Otto…"
            className="h-11 min-w-0 flex-1 bg-transparent text-[17px] outline-none placeholder:text-faint"
          />
          {speech.supported && (
            <button
              type="button"
              onClick={speech.listening ? speech.stop : speech.start}
              aria-label={speech.listening ? "Parar de ouvir" : "Perguntar falando"}
              aria-pressed={speech.listening}
              className={`flex h-12 w-12 items-center justify-center rounded-2xl ${speech.listening ? "mic-on bg-clay text-white" : "bg-sand"}`}
            >
              <IconMic />
            </button>
          )}
          <button type="submit" aria-label="Enviar pergunta" disabled={pending} className="flex h-12 w-12 items-center justify-center rounded-2xl bg-sun disabled:opacity-60">
            <IconSend />
          </button>
        </form>
        <Disclaimer />
      </div>
    </Page>
  );
}
