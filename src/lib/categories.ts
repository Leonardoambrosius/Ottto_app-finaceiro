export const GASTO_CATEGORIES = [
  "Mercado e comida",
  "Restaurantes e delivery",
  "Contas da casa",
  "Moradia",
  "Transporte",
  "Saúde",
  "Educação",
  "Lazer",
  "Compras",
  "Assinaturas",
  "Outros",
] as const;

export const ENTRADA_CATEGORIES = ["Salário", "Trabalho extra", "Presente", "Outros ganhos"] as const;

export const ALL_CATEGORIES = [...GASTO_CATEGORIES, ...ENTRADA_CATEGORIES] as const;
export type Category = (typeof ALL_CATEGORIES)[number];

export const METHODS = {
  pix: "Pix",
  cartao_credito: "Cartão de crédito",
  cartao_debito: "Cartão de débito",
  dinheiro: "Dinheiro",
  boleto: "Boleto",
  outro: "Outro",
  nao_informado: "Não informado",
} as const;
export type Method = keyof typeof METHODS;
export const METHOD_KEYS = Object.keys(METHODS) as [Method, ...Method[]];

export const INCOME_RANGES = {
  ate_2k: "Até R$ 2 mil",
  "2k_5k": "De R$ 2 mil a R$ 5 mil",
  "5k_10k": "De R$ 5 mil a R$ 10 mil",
  mais_10k: "Mais de R$ 10 mil",
} as const;
export type IncomeRange = keyof typeof INCOME_RANGES;

/** Sugestão de limite mensal (centavos) a partir da faixa de renda: ~80% do meio da faixa. */
export const SUGGESTED_LIMIT: Record<IncomeRange, number> = {
  ate_2k: 150000,
  "2k_5k": 300000,
  "5k_10k": 600000,
  mais_10k: 1000000,
};

export function isCategory(v: string): v is Category {
  return (ALL_CATEGORIES as readonly string[]).includes(v);
}
