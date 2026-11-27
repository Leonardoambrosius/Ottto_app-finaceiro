import { getMonthSnapshot, getSession } from "@/lib/data";
import { formatBRL } from "@/lib/money";
import { moodFor, type Snapshot } from "@/lib/summary";
import { Conversa } from "./Conversa";

function greeting(s: Snapshot, name: string | null): string {
  const oi = name ? `Oi, ${name.split(" ")[0]}!` : "Oi!";
  if (!s.hasData) return `${oi} Me conta seu primeiro gasto em "Anotar", ou me pergunte o que quiser.`;
  if (s.limitPct === null) return `${oi} Você gastou ${formatBRL(s.spentCents)} em ${s.month} até agora.`;
  if (s.limitPct >= 100) return `Ops, passou ${formatBRL(-s.remainingCents!)} do limite de ${s.month}. Vamos ver onde dá para segurar?`;
  if (s.limitPct >= 85) return `Atenção: você já usou ${s.limitPct}% do limite. Ainda cabem ${formatBRL(s.remainingCents!)} até o fim do mês.`;
  return `${oi} Você usou ${s.limitPct}% do limite de ${s.month}. Tudo sob controle.`;
}

function suggestions(s: Snapshot): string[] {
  const list = ["Quanto eu gastei este mês?", "Onde estou gastando mais?", "Posso gastar R$ 200 no fim de semana?"];
  list.push(s.goal.targetCents ? "Quanto falta para minha meta?" : "Gastei mais que no mês passado?");
  return list;
}

export default async function ConversaPage() {
  const { profile } = await getSession();
  const { snapshot } = await getMonthSnapshot();
  return <Conversa greeting={greeting(snapshot, profile.name)} mood={moodFor(snapshot)} suggestions={suggestions(snapshot)} />;
}
