import { daysInMonth, monthName, monthStart, previousMonthStart } from "./dates";
import type { Mood, Profile, Transaction } from "./types";

export type CategoryTotal = { category: string; cents: number };

export type Snapshot = {
  today: string;
  month: string;
  daysLeft: number;
  hasData: boolean;
  spentCents: number;
  incomeCents: number;
  lastMonthSpentCents: number;
  /** Gasto do mês passado até o mesmo dia, para comparar de forma justa. */
  lastMonthSameDaySpentCents: number;
  limitCents: number | null;
  remainingCents: number | null;
  limitPct: number | null;
  byCategory: CategoryTotal[];
  lastMonthByCategory: CategoryTotal[];
  goal: { name: string; targetCents: number | null; savedCents: number };
};

function totalsByCategory(txs: Transaction[]): CategoryTotal[] {
  const map = new Map<string, number>();
  for (const t of txs) map.set(t.category, (map.get(t.category) ?? 0) + t.amount_cents);
  return [...map].map(([category, cents]) => ({ category, cents })).sort((a, b) => b.cents - a.cents);
}

const sum = (txs: Transaction[]) => txs.reduce((s, t) => s + t.amount_cents, 0);

/**
 * Resume o mês atual e o anterior a partir dos lançamentos.
 * `txs` deve trazer pelo menos os lançamentos desde o início do mês anterior.
 */
export function buildSnapshot(profile: Profile, txs: Transaction[], today: string): Snapshot {
  const start = monthStart(today);
  const prevStart = previousMonthStart(today);
  const day = Number(today.slice(8, 10));
  const prevSameDay = `${prevStart.slice(0, 8)}${String(Math.min(day, daysInMonth(prevStart))).padStart(2, "0")}`;

  const thisMonth = txs.filter((t) => t.occurred_on >= start && t.occurred_on <= today);
  const lastMonth = txs.filter((t) => t.occurred_on >= prevStart && t.occurred_on < start);
  const gastos = thisMonth.filter((t) => t.kind === "gasto");
  const lastGastos = lastMonth.filter((t) => t.kind === "gasto");

  const spentCents = sum(gastos);
  const limitCents = profile.monthly_limit_cents && profile.monthly_limit_cents > 0 ? profile.monthly_limit_cents : null;

  return {
    today,
    month: monthName(today),
    daysLeft: daysInMonth(today) - day,
    hasData: txs.length > 0,
    spentCents,
    incomeCents: sum(thisMonth.filter((t) => t.kind === "entrada")),
    lastMonthSpentCents: sum(lastGastos),
    lastMonthSameDaySpentCents: sum(lastGastos.filter((t) => t.occurred_on <= prevSameDay)),
    limitCents,
    remainingCents: limitCents === null ? null : limitCents - spentCents,
    limitPct: limitCents === null ? null : Math.round((spentCents / limitCents) * 100),
    byCategory: totalsByCategory(gastos),
    lastMonthByCategory: totalsByCategory(lastGastos),
    goal: {
      name: profile.goal_name,
      targetCents: profile.goal_target_cents,
      savedCents: profile.goal_saved_cents,
    },
  };
}

/** Cara do Otto na tela inicial, conforme a situação do mês. */
export function moodFor(s: Snapshot): Mood {
  if (!s.hasData) return "acenando";
  if (s.limitPct === null) return "normal";
  if (s.limitPct >= 100) return "preocupado";
  if (s.limitPct >= 85) return "pensando";
  return "feliz";
}
