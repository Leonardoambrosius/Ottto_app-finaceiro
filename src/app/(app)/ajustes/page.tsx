import type { Metadata } from "next";
import Link from "next/link";
import { signOut } from "@/app/actions";
import { Page, Title, btnSecondary } from "@/components/ui";
import { getContext } from "@/lib/store";
import { DeleteAccount, ForgetButton, SampleDataButton, SettingsForm } from "./forms";

export const metadata: Metadata = { title: "Ajustes" };

const money = (cents: number | null) => (cents ? (cents / 100).toFixed(2).replace(".", ",") : "");

export default async function AjustesPage() {
  const { profile, email, demo } = await getContext();
  return (
    <Page>
      <Title>Ajustes</Title>
      {demo && (
        <p className="rounded-2xl bg-tip px-4 py-3 text-[15px]">
          <strong>Modo demonstração:</strong> sem login, os dados ficam num arquivo neste computador (<code>.data/demo.json</code>).
        </p>
      )}
      <SettingsForm
        initial={{
          name: profile.name ?? "",
          monthly_limit: money(profile.monthly_limit_cents),
          goal_name: profile.goal_name,
          goal_target: money(profile.goal_target_cents),
          goal_saved: money(profile.goal_saved_cents),
        }}
      />

      <section className="card flex flex-col gap-3 p-5" aria-labelledby="mem">
        <h2 id="mem" className="text-lg font-extrabold">O que o Otto lembra de você</h2>
        <p className="text-[14px] text-muted">
          Memória de longo prazo: o Otto guarda aqui o que você pede para ele lembrar, e usa em todas as conversas.
        </p>
        {profile.memories.length === 0 ? (
          <p className="text-[15px]">Nada ainda. Experimente dizer: &quot;Lembra que padaria pra mim é sempre Mercado&quot;.</p>
        ) : (
          <ul className="flex flex-col">
            {profile.memories.map((m) => (
              <li key={m} className="flex items-center justify-between gap-3 border-b border-sand py-2 last:border-0">
                <span className="text-[15px]">{m}</span>
                <ForgetButton fact={m} />
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card flex flex-col gap-3 p-5">
        <h2 className="text-lg font-extrabold">Dados</h2>
        <SampleDataButton />
        <a href="/api/exportar" className={btnSecondary} download>Baixar meus dados (planilha)</a>
      </section>

      <section className="card flex flex-col gap-3 p-5">
        <h2 className="text-lg font-extrabold">Sua conta</h2>
        <p className="text-[15px] text-muted">Entrou como <strong className="text-ink">{email}</strong></p>
        {!demo && (
          <form action={signOut}>
            <button className={btnSecondary}>Sair</button>
          </form>
        )}
        <Link href="/privacidade" className="min-h-11 self-center pt-2 text-[15px] font-bold text-link underline">Política de privacidade</Link>
      </section>

      <DeleteAccount demo={demo} />
    </Page>
  );
}
