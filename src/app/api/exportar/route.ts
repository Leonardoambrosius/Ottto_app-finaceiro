import { METHODS } from "@/lib/categories";
import { createClient } from "@/lib/supabase/server";
import type { Transaction } from "@/lib/types";

// LGPD: a pessoa pode baixar todos os próprios dados.
export async function GET() {
  const supabase = await createClient();
  const { data: claims } = await supabase.auth.getClaims();
  if (!claims?.claims?.sub) return new Response("Não autorizado", { status: 401 });

  const { data, error } = await supabase
    .from("transactions")
    .select("id, kind, amount_cents, category, description, method, occurred_on, source")
    .order("occurred_on", { ascending: false })
    .returns<Transaction[]>();
  if (error) return new Response("Erro ao exportar", { status: 500 });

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
