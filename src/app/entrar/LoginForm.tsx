"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { sendLoginCode, verifyLoginCode } from "@/app/actions";
import { OttoSays } from "@/components/Otto";
import { btnPrimary, input } from "@/components/ui";

export function LoginForm() {
  const router = useRouter();
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const send = () =>
    start(async () => {
      setError(null);
      const r = await sendLoginCode(email);
      if (r.ok) setStep("code");
      else setError(r.error);
    });

  const verify = () =>
    start(async () => {
      setError(null);
      const r = await verifyLoginCode(email, code);
      if (r.ok) {
        router.replace("/");
        router.refresh();
      } else setError(r.error);
    });

  return (
    <>
      <OttoSays mood={step === "email" ? "acenando" : "pensando"}>
        {step === "email" ? (
          <>Oi! Eu sou o Otto. Qual é o seu e-mail?</>
        ) : (
          <>Mandei um código para <strong>{email}</strong>. Confere a caixa de entrada!</>
        )}
      </OttoSays>

      <form
        className="flex flex-col gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (step === "email") send();
          else verify();
        }}
      >
        {step === "email" ? (
          <>
            <label htmlFor="email" className="text-[15px] font-bold">Seu e-mail</label>
            <input
              id="email"
              type="email"
              inputMode="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="voce@exemplo.com"
              className={input}
            />
          </>
        ) : (
          <>
            <label htmlFor="code" className="text-[15px] font-bold">Código do e-mail</label>
            <input
              id="code"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]*"
              required
              maxLength={10}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
              placeholder="123456"
              className={`${input} text-center text-2xl tracking-[0.3em]`}
            />
          </>
        )}
        {error && <p role="alert" className="text-[15px] font-semibold text-danger">{error}</p>}
        <button type="submit" disabled={pending} className={`${btnPrimary} mt-2`}>
          {pending ? "Um instante…" : step === "email" ? "Receber código" : "Entrar"}
        </button>
        {step === "code" && (
          <button
            type="button"
            onClick={() => { setStep("email"); setCode(""); setError(null); }}
            className="min-h-11 text-[15px] font-bold text-link"
          >
            Usar outro e-mail
          </button>
        )}
      </form>
    </>
  );
}
