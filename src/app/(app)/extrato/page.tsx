import type { Metadata } from "next";
import Link from "next/link";
import { IconBack } from "@/components/icons";
import { Page, Title } from "@/components/ui";
import { METHODS } from "@/lib/categories";
import { getContext } from "@/lib/store";
import { dayLabel, monthName, todayISO } from "@/lib/dates";
import { formatBRL } from "@/lib/money";
import type { Transaction } from "@/lib/types";
import { DeleteButton } from "./DeleteButton";

export const metadata: Metadata = { title: "Extrato" };

function shiftMonth(ym: string, delta: number): string {
  const [y, m] = ym.split("-").map(Number);
  const d = new Date(Date.UTC(y, m - 1 + delta, 1));
  return d.toISOString().slice(0, 7);
}

export default async function ExtratoPage({ searchParams }: { searchParams: Promise<{ mes?: string }> }) {
  const current = todayISO().slice(0, 7);
  const { mes } = await searchParams;
  const ym = mes && /^\d{4}-(0[1-9]|1[0-2])$/.test(mes) && mes <= current ? mes : current;
  const { store } = await getContext();
  const txs = await store.listTransactions({ from: `${ym}-01`, to: `${ym}-31` });

  const gastos = txs.filter((t) => t.kind === "gasto").reduce((s, t) => s + t.amount_cents, 0);
  const entradas = txs.filter((t) => t.kind === "entrada").reduce((s, t) => s + t.amount_cents, 0);
  const byDay = new Map<string, Transaction[]>();
  for (const t of txs) byDay.set(t.occurred_on, [...(byDay.get(t.occurred_on) ?? []), t]);
  const m = monthName(`${ym}-01`);
  const label = `${m[0].toUpperCase()}${m.slice(1)} de ${ym.slice(0, 4)}`;

  return (
    <Page>
      <Title>Extrato</Title>

      <div className="flex items-center justify-between">
        <Link href={`/extrato?mes=${shiftMonth(ym, -1)}`} aria-label="Mês anterior" className="flex h-11 w-11 items-center justify-center rounded-[14px] bg-sand">
          <IconBack />
        </Link>
        <span className="text-lg font-extrabold">{label}</span>
        {ym < current ? (
          <Link href={`/extrato?mes=${shiftMonth(ym, 1)}`} aria-label="Próximo mês" className="flex h-11 w-11 rotate-180 items-center justify-center rounded-[14px] bg-sand">
            <IconBack />
          </Link>
        ) : (
          <span className="w-11" />
        )}
      </div>

      <section className="card grid grid-cols-3 gap-2 p-4 text-center" aria-label="Resumo do mês">
        <div className="flex flex-col gap-1"><span className="text-[13px] text-muted">Entrou</span><span className="text-[17px] font-extrabold">{formatBRL(entradas)}</span></div>
        <div className="flex flex-col gap-1"><span className="text-[13px] text-muted">Saiu</span><span className="text-[17px] font-extrabold">{formatBRL(gastos)}</span></div>
        <div className="flex flex-col gap-1"><span className="text-[13px] text-muted">{entradas >= gastos ? "Sobrou" : "Faltou"}</span><span className="text-[17px] font-extrabold">{formatBRL(Math.abs(entradas - gastos))}</span></div>
      </section>

      {txs.length === 0 ? (
        <div className="card flex flex-col items-center gap-3 p-6 text-center">
          <p className="text-[17px]">Nada anotado neste mês ainda.</p>
          <Link href="/" className="font-bold text-link underline">Contar um gasto para o Otto</Link>
        </div>
      ) : (
        [...byDay].map(([day, items]) => (
          <section key={day} className="flex flex-col gap-2" aria-label={dayLabel(day)}>
            <h2 className="text-sm font-bold text-muted">{dayLabel(day)}</h2>
            <ul className="card flex flex-col px-4">
              {items.map((t, i) => (
                <li key={t.id} className={`flex items-center gap-3 py-3 ${i < items.length - 1 ? "border-b border-sand" : ""}`}>
                  <div className="flex min-w-0 flex-1 flex-col">
                    <span className="truncate font-bold">{t.description || t.category}</span>
                    <span className="truncate text-[13px] text-muted">
                      {t.category}{t.method !== "nao_informado" ? ` · ${METHODS[t.method]}` : ""}
                    </span>
                  </div>
                  <span className={`font-extrabold ${t.kind === "entrada" ? "text-[#2E7D52]" : ""}`}>
                    {t.kind === "entrada" ? "+" : "−"} {formatBRL(t.amount_cents)}
                  </span>
                  <DeleteButton id={t.id} label={t.description || t.category} />
                </li>
              ))}
            </ul>
          </section>
        ))
      )}
    </Page>
  );
}
