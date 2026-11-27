import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { DEMO_MODE } from "@/lib/store";
import { LoginForm } from "./LoginForm";

export const metadata: Metadata = { title: "Entrar" };

export default async function EntrarPage({ searchParams }: { searchParams: Promise<{ apagada?: string }> }) {
  if (DEMO_MODE) redirect("/");
  const { apagada } = await searchParams;
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-[560px] flex-col gap-6 px-5 py-8">
      {apagada && (
        <p role="status" className="rounded-2xl bg-tip px-4 py-3 text-[15px]">
          Sua conta e todos os seus dados foram apagados. Até mais!
        </p>
      )}
      <LoginForm />
      <p className="mt-auto text-center text-[13px] text-muted">
        Ao entrar, você concorda com a nossa <Link href="/privacidade" className="font-bold text-link underline">política de privacidade</Link>.
      </p>
    </main>
  );
}
