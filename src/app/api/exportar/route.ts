import { METHODS } from "@/lib/categories";
import { getContext } from "@/lib/store";

// LGPD: a pessoa pode baixar todos os próprios dados.
export async function GET() {
  const { store } = await getContext();
  const data = await store.listTransactions({ limit: 100000 });
  const cell = (v: string) => {
    const safe = /^[=+\-@\t\r]/.test(v) ? `'${v}` : v; // evita fórmulas ao abrir no Excel
    return `"${safe.replace(/"/g, '""')}"`;
  };
  const rows = [
    ["data", "tipo", "valor", "categoria", "descricao", "pagamento", "origem"].join(";"),
    ...data.map((t) =>
      [t.occurred_on, t.kind, (t.amount_cents / 100).toFixed(2).replace(".", ","), cell(t.category), cell(t.description), METHODS[t.method], t.source].join(";"),
    ),
  ];
  return new Response("﻿" + rows.join("\r\n"), {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": 'attachment; filename="otto-meus-dados.csv"',
      "Cache-Control": "private, no-store",
    },
  });
}
