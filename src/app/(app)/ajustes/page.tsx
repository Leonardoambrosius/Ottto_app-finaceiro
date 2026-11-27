import type { Metadata } from "next";
import Link from "next/link";
import { signOut } from "@/app/actions";
import { Page, Title, btnSecondary } from "@/components/ui";
import { getSession } from "@/lib/data";
import { DeleteAccount, SettingsForm } from "./forms";

export const metadata: Metadata = { title: "Ajustes" };

const money = (cents: number | null) => (cents ? (cents / 100).toFixed(2).replace(".", ",") : "");

export default async function AjustesPage() {
  const { profile, email } = await getSession();
  return (
    <Page>
      <Title>Ajustes</Title>
      <SettingsForm
        initial={{
          name: profile.name ?? "",
          monthly_limit: money(profile.monthly_limit_cents),
          goal_name: profile.goal_name,
          goal_target: money(profile.goal_target_cents),
          goal_saved: money(profile.goal_saved_cents),
        }}
      />

      <section className="card flex flex-col gap-3 p-5">
        <h2 className="text-lg font-extrabold">Sua conta</h2>
        <p className="text-[15px] text-muted">Entrou como <strong className="text-ink">{email}</strong></p>
        <a href="/api/exportar" className={btnSecondary} download>Baixar meus dados (planilha)</a>
        <form action={signOut}>
          <button className={btnSecondary}>Sair</button>
        </form>
        <Link href="/privacidade" className="min-h-11 self-center pt-2 text-[15px] font-bold text-link underline">Política de privacidade</Link>
      </section>

      <DeleteAccount />
    </Page>
  );
}
