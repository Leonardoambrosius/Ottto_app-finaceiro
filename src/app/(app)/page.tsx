import { messagesToEvents } from "@/lib/agent/events";
import { previousMonthStart, todayISO } from "@/lib/dates";
import { formatBRL } from "@/lib/money";
import { getOnboardedContext } from "@/lib/store";
import { buildSnapshot, moodFor, type Snapshot } from "@/lib/summary";
import { Chat } from "./Chat";

function greeting(s: Snapshot, name: string | null): string {
  const oi = name ? `Oi, ${name.split(" ")[0]}!` : "Oi!";
  if (!s.hasData) return `${oi} Me conta um gasto ("gastei 30 de Uber ontem") ou me pergunte qualquer coisa sobre o seu dinheiro.`;
  if (s.limitPct === null) return `${oi} Você gastou ${formatBRL(s.spentCents)} em ${s.month} até agora. Em que posso ajudar?`;
  if (s.limitPct >= 100) return `${oi} Você passou ${formatBRL(-s.remainingCents!)} do limite de ${s.month}. Quer ver onde dá para segurar?`;
  if (s.limitPct >= 85) return `${oi} Você já usou ${s.limitPct}% do limite de ${s.month}. Quer que eu projete como o mês vai fechar?`;
  return `${oi} Você usou ${s.limitPct}% do limite de ${s.month}. Em que posso ajudar?`;
}

export default async function ConversaPage() {
  const { store, profile } = await getOnboardedContext();
  const today = todayISO();
  const [txs, conversation] = await Promise.all([
    store.listTransactions({ from: previousMonthStart(today) }),
    store.getConversation(),
  ]);
  const snapshot = buildSnapshot(profile, txs, today);
  return (
    <Chat
      key={conversation.id}
      initialEvents={messagesToEvents(conversation.messages)}
      greeting={greeting(snapshot, profile.name)}
      mood={moodFor(snapshot)}
    />
  );
}
