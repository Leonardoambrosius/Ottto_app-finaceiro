import { describe, expect, it } from "vitest";
import { isValidISODate, previousMonthStart, todayISO } from "../dates";
import { buildSnapshot, moodFor } from "../summary";
import type { Profile, Transaction } from "../types";

const profile: Profile = {
  id: "u",
  name: "Ana",
  income_range: "2k_5k",
  monthly_limit_cents: 300000,
  goal_name: "Reserva de emergência",
  goal_target_cents: 1500000,
  goal_saved_cents: 930000,
  onboarded: true,
  memories: [],
};

let n = 0;
const tx = (occurred_on: string, amount_cents: number, category = "Mercado e comida", kind: Transaction["kind"] = "gasto"): Transaction => ({
  id: String(n++), kind, amount_cents, category, description: "", method: "pix", occurred_on, source: "texto",
});

describe("buildSnapshot", () => {
  const txs = [
    tx("2026-11-25", 98000),
    tx("2026-11-10", 72000, "Contas da casa"),
    tx("2026-11-05", 64000, "Transporte"),
    tx("2026-11-05", 720000, "Salário", "entrada"),
    tx("2026-11-28", 99999), // depois de "hoje": fica de fora
    tx("2026-10-20", 150000),
    tx("2026-10-29", 100000, "Lazer"),
    tx("2026-09-30", 999999), // antes do mês passado
  ];
  const s = buildSnapshot(profile, txs, "2026-11-27");

  it("soma o mês atual até hoje", () => {
    expect(s.spentCents).toBe(234000);
    expect(s.incomeCents).toBe(720000);
    expect(s.daysLeft).toBe(3);
    expect(s.month).toBe("novembro");
  });

  it("calcula o limite", () => {
    expect(s.limitPct).toBe(78);
    expect(s.remainingCents).toBe(66000);
  });

  it("compara com o mês passado inteiro e até o mesmo dia", () => {
    expect(s.lastMonthSpentCents).toBe(250000);
    expect(s.lastMonthSameDaySpentCents).toBe(150000);
  });

  it("ordena categorias do maior para o menor", () => {
    expect(s.byCategory.map((c) => c.category)).toEqual(["Mercado e comida", "Contas da casa", "Transporte"]);
  });

  it("escolhe a cara do Otto", () => {
    expect(moodFor(s)).toBe("feliz");
    expect(moodFor(buildSnapshot({ ...profile, monthly_limit_cents: 240000 }, txs, "2026-11-27"))).toBe("pensando");
    expect(moodFor(buildSnapshot({ ...profile, monthly_limit_cents: 200000 }, txs, "2026-11-27"))).toBe("preocupado");
    expect(moodFor(buildSnapshot({ ...profile, monthly_limit_cents: null }, txs, "2026-11-27"))).toBe("normal");
    expect(moodFor(buildSnapshot(profile, [], "2026-11-27"))).toBe("acenando");
  });

  it("trata 31 de março contra fevereiro", () => {
    const m = buildSnapshot(profile, [tx("2026-02-28", 1000), tx("2026-03-01", 500)], "2026-03-31");
    expect(m.lastMonthSameDaySpentCents).toBe(1000);
  });
});

describe("datas", () => {
  it("mês anterior vira o ano", () => {
    expect(previousMonthStart("2026-01-15")).toBe("2025-12-01");
  });
  it("hoje usa o fuso de Brasília", () => {
    // 01:30 UTC de 1º de dezembro ainda é 30 de novembro em Brasília
    expect(todayISO(new Date("2026-12-01T01:30:00Z"))).toBe("2026-11-30");
  });
  it("valida datas", () => {
    expect(isValidISODate("2026-02-29")).toBe(false);
    expect(isValidISODate("2028-02-29")).toBe(true);
    expect(isValidISODate("ontem")).toBe(false);
  });
});
