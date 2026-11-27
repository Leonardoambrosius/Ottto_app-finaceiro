"use client";

import { useActionState } from "react";
import { deleteAccount, saveSettings } from "@/app/actions";
import { btnPrimary, input } from "@/components/ui";

type Initial = { name: string; monthly_limit: string; goal_name: string; goal_target: string; goal_saved: string };

function Money({ id, label, defaultValue, hint }: { id: string; label: string; defaultValue: string; hint?: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-[15px] font-bold">{label}</label>
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-card pl-4 focus-within:border-2 focus-within:border-ink">
        <span className="font-bold text-muted">R$</span>
        <input id={id} name={id} inputMode="decimal" defaultValue={defaultValue} placeholder="0,00" className="h-12 w-full bg-transparent pr-4 text-[17px] outline-none placeholder:text-faint focus-visible:outline-none" />
      </div>
      {hint && <span className="text-[13px] text-muted">{hint}</span>}
    </div>
  );
}

export function SettingsForm({ initial }: { initial: Initial }) {
  const [state, action, pending] = useActionState(saveSettings, null);
  return (
    <form action={action} className="card flex flex-col gap-4 p-5">
      <h2 className="text-lg font-extrabold">Você e seus limites</h2>
      <div className="flex flex-col gap-1.5">
        <label htmlFor="name" className="text-[15px] font-bold">Seu nome</label>
        <input id="name" name="name" maxLength={60} defaultValue={initial.name} className={input} />
      </div>
      <Money id="monthly_limit" label="Limite de gastos por mês" defaultValue={initial.monthly_limit} hint="Deixe vazio se não quiser limite." />
      <div className="flex flex-col gap-1.5">
        <label htmlFor="goal_name" className="text-[15px] font-bold">Nome da sua meta</label>
        <input id="goal_name" name="goal_name" required maxLength={60} defaultValue={initial.goal_name} className={input} />
      </div>
      <Money id="goal_target" label="Quanto quer juntar" defaultValue={initial.goal_target} />
      <Money id="goal_saved" label="Quanto já guardou" defaultValue={initial.goal_saved} />
      <div aria-live="polite" className="min-h-5 text-[15px] font-semibold">
        {state?.ok === true && <span className="text-[#2E7D52]">Salvo!</span>}
        {state?.ok === false && <span className="text-danger">{state.error}</span>}
      </div>
      <button disabled={pending} className={btnPrimary}>{pending ? "Salvando…" : "Salvar"}</button>
    </form>
  );
}

export function DeleteAccount() {
  const [state, action, pending] = useActionState(deleteAccount, null);
  return (
    <details className="card p-5">
      <summary className="min-h-11 cursor-pointer content-center text-[15px] font-bold text-danger">Apagar minha conta</summary>
      <form action={action} className="mt-3 flex flex-col gap-3">
        <p className="text-[15px] text-muted">
          Isso apaga sua conta e todos os seus lançamentos para sempre. Não dá para desfazer. Para confirmar, escreva <strong className="text-ink">APAGAR</strong>.
        </p>
        <label htmlFor="confirm" className="sr-only">Escreva APAGAR para confirmar</label>
        <input id="confirm" name="confirm" autoComplete="off" className={input} />
        {state?.ok === false && <p role="alert" className="text-[15px] font-semibold text-danger">{state.error}</p>}
        <button disabled={pending} className="flex h-[52px] items-center justify-center rounded-[20px] bg-danger text-[17px] font-bold text-white disabled:opacity-60">
          {pending ? "Apagando…" : "Apagar tudo"}
        </button>
      </form>
    </details>
  );
}
