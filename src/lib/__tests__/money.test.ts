import { describe, expect, it } from "vitest";
import { formatBRL, parseBRL, reaisToCents } from "../money";

describe("parseBRL", () => {
  it.each([
    ["45", 4500],
    ["45,9", 4590],
    ["45,90", 4590],
    ["1.234,56", 123456],
    ["R$ 1.234", 123400],
    ["2.500", 250000],
    ["45.90", 4590],
    ["45.9", 4590],
    [" 10 ", 1000],
  ])("%s -> %i centavos", (input, cents) => {
    expect(parseBRL(input)).toBe(cents);
  });

  it.each(["", "abc", "0", "1,2,3", "-5", "12,345", "1.23.4"])("rejeita %j", (input) => {
    expect(parseBRL(input)).toBeNull();
  });
});

describe("formatBRL", () => {
  it("formata com e sem centavos", () => {
    expect(formatBRL(123456)).toBe("R$ 1.234,56");
    expect(formatBRL(234000)).toBe("R$ 2.340");
    expect(formatBRL(4590)).toBe("R$ 45,90");
  });
});

describe("reaisToCents", () => {
  it("converte e arredonda", () => {
    expect(reaisToCents(45.9)).toBe(4590);
    expect(reaisToCents(0.1 + 0.2)).toBe(30);
  });
  it("rejeita zero, negativo e absurdo", () => {
    expect(reaisToCents(0)).toBeNull();
    expect(reaisToCents(-3)).toBeNull();
    expect(reaisToCents(5_000_000)).toBeNull();
    expect(reaisToCents(Number.NaN)).toBeNull();
  });
});
