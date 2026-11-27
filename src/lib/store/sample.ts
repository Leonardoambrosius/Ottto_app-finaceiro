import { daysInMonth, previousMonthStart } from "../dates";
import type { Method } from "../categories";
import type { NewTransaction, ProfilePatch } from "./types";

/** Gerador pseudoaleatório com semente: os mesmos dados toda vez. */
function rng(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const SAMPLE_PROFILE: ProfilePatch = {
  name: "Ana",
  income_range: "5k_10k",
  monthly_limit_cents: 500000,
  goal_name: "Reserva de emergência",
  goal_target_cents: 1500000,
  goal_saved_cents: 930000,
  onboarded: true,
};

/**
 * Três meses de vida financeira de uma pessoa fictícia, terminando em `today`:
 * salário, aluguel, contas, mercado, delivery, transporte, assinaturas (com uma repetida
 * de propósito), saúde e lazer. O mês anterior tem gastos maiores, para dar o que comparar.
 */
export function sampleTransactions(today: string): NewTransaction[] {
  const r = rng(42);
  const pick = <T,>(xs: T[]) => xs[Math.floor(r() * xs.length)];
  const between = (a: number, b: number) => Math.round((a + r() * (b - a)) * 100);
  const out: NewTransaction[] = [];
  const add = (
    occurred_on: string,
    kind: NewTransaction["kind"],
    amount_cents: number,
    category: string,
    description: string,
    method: Method,
  ) => out.push({ occurred_on, kind, amount_cents, category, description, method, source: "texto" });

  const m0 = previousMonthStart(previousMonthStart(today));
  const months = [m0, previousMonthStart(today), today.slice(0, 8) + "01"];
  // garante ordem crescente mesmo se o cálculo acima mudar
  months.sort();

  months.forEach((start, mi) => {
    const ym = start.slice(0, 8);
    const last = mi === 2 ? Number(today.slice(8, 10)) : daysInMonth(start);
    const day = (d: number) => `${ym}${String(Math.min(d, last)).padStart(2, "0")}`;
    const has = (d: number) => d <= last;
    const heavy = mi === 1; // mês passado: gastou mais

    if (has(5)) add(day(5), "entrada", 520000, "Salário", "Salário", "pix");
    if (has(18) && mi !== 0) add(day(18), "entrada", between(600, 1400), "Trabalho extra", "Freela de design", "pix");
    if (has(1)) add(day(1), "gasto", 160000, "Moradia", "Aluguel", "boleto");
    if (has(10)) add(day(10), "gasto", between(140, 210), "Contas da casa", "Conta de luz", "boleto");
    if (has(12)) add(day(12), "gasto", 11000, "Contas da casa", "Internet", "cartao_credito");
    if (has(15)) add(day(15), "gasto", between(60, 90), "Contas da casa", "Conta de água", "boleto");
    if (has(8)) add(day(8), "gasto", 4490, "Assinaturas", "Netflix", "cartao_credito");
    if (has(9)) add(day(9), "gasto", 2190, "Assinaturas", "Spotify", "cartao_credito");
    if (has(14)) add(day(14), "gasto", 1990, "Assinaturas", "Prime Video", "cartao_credito");
    if (has(20)) add(day(20), "gasto", 3990, "Assinaturas", "Max", "cartao_credito");
    if (has(3)) add(day(3), "gasto", 52000, "Educação", "Curso de inglês", "boleto");

    for (const d of [2, 9, 16, 23, 30]) if (has(d)) add(day(d), "gasto", between(160, heavy ? 340 : 280), "Mercado e comida", pick(["Mercado", "Supermercado", "Feira"]), pick(["pix", "cartao_debito", "cartao_credito"]));
    for (let d = 1; d <= last; d += heavy ? 2 : 3) add(day(d), "gasto", between(32, 78), "Restaurantes e delivery", pick(["iFood", "Almoço", "Pizza", "Lanche"]), pick(["cartao_credito", "pix"]));
    for (let d = 2; d <= last; d += 2) add(day(d), "gasto", between(14, 38), "Transporte", pick(["Uber", "99", "Ônibus"]), pick(["cartao_credito", "pix"]));
    if (has(6)) add(day(6), "gasto", between(80, 160), "Saúde", "Farmácia", "cartao_debito");
    if (has(21)) add(day(21), "gasto", between(70, heavy ? 260 : 140), "Lazer", pick(["Cinema", "Bar com amigos", "Show"]), "cartao_credito");
    if (heavy && has(25)) add(day(25), "gasto", 38990, "Compras", "Tênis novo", "cartao_credito");
    if (has(27)) add(day(27), "gasto", between(40, 120), "Compras", pick(["Presente", "Roupa", "Casa"]), "pix");
  });

  return out.filter((t) => t.occurred_on <= today);
}
