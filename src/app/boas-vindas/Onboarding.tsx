"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { finishOnboarding } from "@/app/actions";
import { Otto } from "@/components/Otto";
import { IconBack } from "@/components/icons";
import { btnPrimary, input } from "@/components/ui";
import { INCOME_RANGES, SUGGESTED_LIMIT, type IncomeRange } from "@/lib/categories";
import { formatBRL, parseBRL } from "@/lib/money";
import type { Mood } from "@/lib/types";

const STEPS: { mood: Mood; title: string; text: string }[] = [
  { mood: "acenando", title: "Oi! Eu sou o Otto", text: "Vou te ajudar a entender para onde vai o seu dinheiro, sem complicação e sem palavras difíceis." },
  { mood: "normal", title: "Como posso te chamar?", text: "É só para eu falar com você direitinho." },
  { mood: "pensando", title: "Quanto entra por mês?", text: "Mais ou menos. Não precisa ser exato." },
  { mood: "feliz", title: "Quanto você quer gastar por mês, no máximo?", text: "Eu te aviso quando estiver chegando perto." },
  { mood: "comemorando", title: "Tudo pronto!", text: "Agora é só me contar seus gastos falando e perguntar o que quiser. Por exemplo: \"Onde estou gastando mais?\"" },
];

export function Onboarding() {
  const router = useRouter();
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [income, setIncome] = useState<IncomeRange | null>(null);
  const [limit, setLimit] = useState("");
  const [sample, setSample] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const s = STEPS[step];
  const last = step === STEPS.length - 1;

  const canContinue = step !== 2 || income !== null;

  function next() {
    setError(null);
    if (step === 3) {
      const cents = limit.trim() ? parseBRL(limit) : 0;
      if (cents === null) return setError("Esse valor não parece certo. Ex.: 2.500");
    }
    if (step < STEPS.length - 1) return setStep(step + 1);
    start(async () => {
      const r = await finishOnboarding({
        name,
        income_range: income ?? "2k_5k",
        monthly_limit_cents: limit.trim() ? parseBRL(limit) ?? 0 : 0,
        sample,
      });
      if (r.ok) {
        router.replace("/");
        router.refresh();
      } else setError(r.error);
    });
  }

  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-[560px] flex-col gap-6 px-5 pt-5 pb-7">
      <header className="flex min-h-11 items-center justify-between">
        {step > 0 ? (
          <button onClick={() => setStep(step - 1)} aria-label="Voltar" className="flex h-11 w-11 items-center justify-center rounded-[14px] bg-sand">
            <IconBack />
          </button>
        ) : (
          <span className="w-11" />
        )}
        <div className="flex gap-1.5" role="progressbar" aria-label="Progresso" aria-valuemin={1} aria-valuemax={STEPS.length} aria-valuenow={step + 1}>
          {STEPS.map((_, i) => (
            <span key={i} className={`h-2 rounded-full ${i <= step ? "bg-ink" : "bg-line"} ${i === step ? "w-6" : "w-2"}`} />
          ))}
        </div>
        <span className="w-11" />
      </header>

      <div className="flex flex-col items-center gap-4 pt-3">
        <div className="flex h-[180px] w-[180px] items-center justify-center rounded-full bg-sun-soft">
          <Otto mood={s.mood} size={150} />
        </div>
        <h1 className="text-center text-[30px] font-extrabold leading-tight tracking-tight">
          {step === 4 && name ? `Tudo pronto, ${name.split(" ")[0]}!` : s.title}
        </h1>
        <p className="max-w-[420px] text-center text-lg leading-normal text-muted">{s.text}</p>
      </div>

      {step === 1 && (
        <div className="flex flex-col gap-2">
          <label htmlFor="name" className="sr-only">Seu nome</label>
          <input id="name" autoComplete="given-name" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} placeholder="Seu nome" className={input} />
        </div>
      )}

      {step === 2 && (
        <div className="flex flex-col gap-2.5" role="radiogroup" aria-label="Quanto entra por mês">
          {(Object.keys(INCOME_RANGES) as IncomeRange[]).map((k) => (
            <button
              key={k}
              role="radio"
              aria-checked={income === k}
              onClick={() => {
                setIncome(k);
                if (!limit) setLimit(String(SUGGESTED_LIMIT[k] / 100));
              }}
              className={`min-h-[58px] rounded-[18px] text-lg font-bold ${income === k ? "border-[3px] border-ink bg-sun-soft" : "border border-edge bg-card"}`}
            >
              {INCOME_RANGES[k]}
            </button>
          ))}
        </div>
      )}

      {step === 3 && (
        <div className="flex flex-col gap-2">
          <label htmlFor="limit" className="text-[15px] font-bold">Limite de gastos por mês</label>
          <div className="flex items-center gap-2 rounded-2xl border border-line bg-card pl-4 focus-within:border-2 focus-within:border-ink">
            <span className="text-lg font-bold text-muted">R$</span>
            <input id="limit" inputMode="decimal" value={limit} onChange={(e) => setLimit(e.target.value)} placeholder="2.500" className="h-14 w-full bg-transparent pr-4 text-2xl font-extrabold outline-none focus-visible:outline-none" />
          </div>
          {income && (
            <p className="text-[14px] text-muted">
              Sugestão para a sua renda: {formatBRL(SUGGESTED_LIMIT[income])}. Você pode mudar depois em Ajustes.
            </p>
          )}
        </div>
      )}

      {last && (
        <label className="card flex min-h-14 cursor-pointer items-center gap-3 px-4 py-3 text-[16px]">
          <input type="checkbox" checked={sample} onChange={(e) => setSample(e.target.checked)} className="h-5 w-5 accent-[#2B2620]" />
          <span>
            <strong>Começar com 3 meses de dados de exemplo</strong>
            <span className="block text-[14px] text-muted">Bom para testar e demonstrar. Dá para apagar depois em Ajustes.</span>
          </span>
        </label>
      )}

      <div className="mt-auto flex flex-col gap-2.5">
        {error && <p role="alert" className="text-center text-[15px] font-semibold text-danger">{error}</p>}
        <button onClick={next} disabled={!canContinue || pending} className={last ? `${btnPrimary} bg-sun text-ink` : btnPrimary}>
          {pending ? "Um instante…" : step === 0 ? "Vamos começar" : last ? "Ir para a conversa" : "Continuar"}
        </button>
        {(step === 1 || step === 3) && (
          <button onClick={() => { if (step === 3) setLimit(""); setStep(step + 1); }} className="min-h-11 text-[15px] font-bold text-link">
            Pular
          </button>
        )}
        <span className="text-center text-[13px] text-muted">
          {step === 0 ? "Leva menos de 1 minuto." : step === 2 ? "Isso fica só com você." : last ? "O Otto dá estimativas para te ajudar. Não substitui um contador." : " "}
        </span>
      </div>
    </main>
  );
}
