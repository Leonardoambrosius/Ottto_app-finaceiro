const brl = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const brlWhole = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});

/** 123456 -> "R$ 1.234,56"; valores redondos sem centavos: 234000 -> "R$ 2.340". */
export function formatBRL(cents: number): string {
  const f = cents % 100 === 0 ? brlWhole : brl;
  return f.format(cents / 100).replace(/ /g, " ");
}

/**
 * Lê um valor digitado do jeito brasileiro e devolve centavos.
 * "45" -> 4500, "45,9" -> 4590, "1.234,56" -> 123456, "R$ 1.234" -> 123400, "45.90" -> 4590.
 */
export function parseBRL(input: string): number | null {
  let s = input.replace(/r\$/i, "").replace(/\s/g, "");
  if (!s || !/^[\d.,]+$/.test(s)) return null;
  if (s.includes(",")) {
    s = s.replace(/\./g, "").replace(",", ".");
  } else if (/^\d{1,3}(\.\d{3})+$/.test(s)) {
    s = s.replace(/\./g, "");
  }
  if (!/^\d+(\.\d{1,2})?$/.test(s)) return null;
  const cents = Math.round(Number(s) * 100);
  return Number.isFinite(cents) && cents > 0 ? cents : null;
}

/** Converte reais (número, ex.: vindo da IA) em centavos, ou null se inválido. */
export function reaisToCents(reais: number): number | null {
  if (!Number.isFinite(reais)) return null;
  const cents = Math.round(reais * 100);
  return cents > 0 && cents <= 100_000_000 ? cents : null;
}
