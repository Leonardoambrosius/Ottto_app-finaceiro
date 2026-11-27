import type { BetaTool } from "@anthropic-ai/sdk/resources/beta/messages/messages";
import { z } from "zod";
import { ALL_CATEGORIES, ENTRADA_CATEGORIES, GASTO_CATEGORIES, METHOD_KEYS, METHODS } from "../categories";
import { daysInMonth, isValidISODate, monthStart, previousMonthStart } from "../dates";
import { formatBRL, reaisToCents } from "../money";
import type { Store } from "../store/types";
import { buildSnapshot } from "../summary";
import type { Transaction } from "../types";
import { calculate } from "./calc";

export type ToolContext = { store: Store; today: string };

/** Erro que o agente vê como resultado da ferramenta (is_error) e pode corrigir. */
export class ToolError extends Error {}

const brl = (cents: number) => formatBRL(cents);
const reais = (cents: number) => Math.round(cents) / 100;

function txView(t: Transaction) {
  return {
    id: t.id,
    data: t.occurred_on,
    tipo: t.kind,
    valor: brl(t.amount_cents),
    valor_reais: reais(t.amount_cents),
    categoria: t.category,
    descricao: t.description,
    pagamento: METHODS[t.method],
  };
}

function checkPeriod(from: string, to: string, today: string) {
  if (!isValidISODate(from) || !isValidISODate(to)) throw new ToolError("Datas devem estar no formato AAAA-MM-DD.");
  if (from > to) throw new ToolError("data_inicio é depois de data_fim.");
  return { from, to: to > today ? today : to };
}

function totalsBy<K extends string>(txs: Transaction[], key: (t: Transaction) => K) {
  const m = new Map<K, number>();
  for (const t of txs) m.set(key(t), (m.get(key(t)) ?? 0) + t.amount_cents);
  return [...m].sort((a, b) => b[1] - a[1]).map(([k, c]) => ({ nome: k, valor: brl(c), valor_reais: reais(c) }));
}

// ---------------------------------------------------------------------------
// Definição das ferramentas: nome, quando usar, esquema de entrada e execução.
// ---------------------------------------------------------------------------

const Registrar = z.strictObject({
  lancamentos: z
    .array(
      z.strictObject({
        tipo: z.enum(["gasto", "entrada"]),
        valor_reais: z.number().describe("Valor em reais, ex.: 45.9"),
        categoria: z.enum(ALL_CATEGORIES),
        descricao: z.string().describe("1 a 4 palavras, ex.: 'Mercado', 'Uber para o trabalho'"),
        forma_pagamento: z.enum(METHOD_KEYS),
        data: z.string().describe("AAAA-MM-DD. Resolva 'ontem', 'sexta' etc. a partir da data de hoje do contexto."),
      }),
    )
    .describe("Um item por gasto ou entrada mencionado (1 a 10)."),
});

const Buscar = z.strictObject({
  data_inicio: z.string().describe("AAAA-MM-DD"),
  data_fim: z.string().describe("AAAA-MM-DD (inclusive)"),
  tipo: z.enum(["gasto", "entrada", "todos"]),
  categoria: z.enum(ALL_CATEGORIES).nullable().describe("null para todas"),
  texto: z.string().nullable().describe("Procura na descrição, ex.: 'uber', 'netflix'. null para não filtrar."),
  max_itens: z.number().int().describe("Quantos lançamentos devolver, de 1 a 50"),
});

const Resumo = z.strictObject({
  data_inicio: z.string().describe("AAAA-MM-DD"),
  data_fim: z.string().describe("AAAA-MM-DD (inclusive)"),
});

const Projetar = z.strictObject({
  gasto_extra_reais: z
    .number()
    .nullable()
    .describe("Para simular 'e se eu gastar X?': valor a somar ao gasto de hoje. null se não for simulação."),
});

const Calcular = z.strictObject({
  expressao: z.string().describe("Expressão com números e + - * / ^ % ( ). Use ponto como decimal, ex.: (15000-9300)/600"),
});

const AtualizarPerfil = z.strictObject({
  limite_mensal_reais: z.number().nullable().describe("Novo limite de gastos do mês; null para não mudar; 0 para remover o limite"),
  meta_nome: z.string().nullable().describe("null para não mudar"),
  meta_valor_reais: z.number().nullable().describe("Quanto quer juntar; null para não mudar"),
  meta_guardado_reais: z.number().nullable().describe("Quanto já guardou no total; null para não mudar"),
});

const Apagar = z.strictObject({
  id: z.string().describe("id do lançamento, obtido com buscar_lancamentos"),
  confirmado_pelo_usuario: z
    .boolean()
    .describe("true SOMENTE se a pessoa confirmou explicitamente, nesta conversa, que quer apagar ESTE lançamento"),
});

const Memoria = z.strictObject({
  acao: z.enum(["salvar", "esquecer"]),
  fato: z.string().describe("Frase curta e autocontida, ex.: 'Pão de queijo da padaria conta como Restaurantes e delivery'"),
});

const Cartao = z.strictObject({
  titulo: z.string().describe("ex.: 'Você gastou em novembro'"),
  valor: z.string().describe("Número principal já formatado, ex.: 'R$ 2.340' ou '62%'"),
  barra_percentual: z.number().nullable().describe("0 a 100 para mostrar uma barra de progresso; null sem barra"),
  tom: z.enum(["bom", "atencao", "ruim"]).describe("bom = verde, atencao = amarelo, ruim = laranja"),
  linhas: z.array(z.strictObject({ nome: z.string(), valor: z.string() })).describe("Até 5 linhas de detalhe"),
  dica: z.string().nullable(),
});

type Def<S extends z.ZodType> = {
  name: string;
  description: string;
  schema: S;
  run: (input: z.infer<S>, ctx: ToolContext) => Promise<unknown>;
};
const def = <S extends z.ZodType>(d: Def<S>) => d as unknown as Def<z.ZodType>;

export const TOOLS: Def<z.ZodType>[] = [
  def({
    name: "registrar_lancamento",
    description:
      "Grava gastos ou entradas de dinheiro. Use SEMPRE que a pessoa contar que gastou, pagou, comprou, recebeu ou ganhou algo, mesmo de forma casual ('32 de uber ontem'). Registre todos os itens da mesma mensagem numa única chamada. Se faltar o valor, pergunte antes; se faltar só a forma de pagamento, use nao_informado.",
    schema: Registrar,
    async run({ lancamentos }, { store, today }) {
      if (!lancamentos.length || lancamentos.length > 10) throw new ToolError("Envie de 1 a 10 lançamentos.");
      const items = lancamentos.map((l, i) => {
        const cents = reaisToCents(l.valor_reais);
        if (cents === null) throw new ToolError(`Item ${i + 1}: valor inválido (${l.valor_reais}).`);
        if (!isValidISODate(l.data)) throw new ToolError(`Item ${i + 1}: data inválida (${l.data}).`);
        if (l.data > today) throw new ToolError(`Item ${i + 1}: data no futuro (${l.data}). Hoje é ${today}.`);
        const ok = ((l.tipo === "gasto" ? GASTO_CATEGORIES : ENTRADA_CATEGORIES) as readonly string[]).includes(l.categoria);
        if (!ok) throw new ToolError(`Item ${i + 1}: categoria "${l.categoria}" não combina com ${l.tipo}.`);
        return {
          kind: l.tipo,
          amount_cents: cents,
          category: l.categoria,
          description: l.descricao.trim().slice(0, 140),
          method: l.forma_pagamento,
          occurred_on: l.data,
          source: "texto" as const,
        };
      });
      const saved = await store.addTransactions(items);
      const s = buildSnapshot(await store.getProfile(), await store.listTransactions({ from: previousMonthStart(today) }), today);
      return {
        registrados: saved.map(txView),
        mes_atual: {
          gasto_total: brl(s.spentCents),
          limite: s.limitCents === null ? "sem limite definido" : brl(s.limitCents),
          usado_do_limite: s.limitPct === null ? null : `${s.limitPct}%`,
          restante: s.remainingCents === null ? null : brl(s.remainingCents),
        },
      };
    },
  }),
  def({
    name: "buscar_lancamentos",
    description:
      "Lista lançamentos individuais com filtros (período, tipo, categoria, texto na descrição) e devolve a soma. Use para perguntas sobre gastos específicos ('quanto gastei com Uber?', 'quais foram minhas compras ontem?') e para achar o id antes de apagar.",
    schema: Buscar,
    async run(i, { store, today }) {
      const { from, to } = checkPeriod(i.data_inicio, i.data_fim, today);
      const all = await store.listTransactions({
        from,
        to,
        kind: i.tipo === "todos" ? undefined : i.tipo,
        category: i.categoria ?? undefined,
        search: i.texto ?? undefined,
      });
      const max = Math.max(1, Math.min(50, i.max_itens));
      const gastos = all.filter((t) => t.kind === "gasto").reduce((s, t) => s + t.amount_cents, 0);
      const entradas = all.filter((t) => t.kind === "entrada").reduce((s, t) => s + t.amount_cents, 0);
      return {
        periodo: { de: from, ate: to },
        encontrados: all.length,
        soma_gastos: brl(gastos),
        soma_entradas: brl(entradas),
        mostrando: Math.min(max, all.length),
        itens: all.slice(0, max).map(txView),
      };
    },
  }),
  def({
    name: "resumo_financeiro",
    description:
      "Totais de um período: quanto entrou, quanto saiu, saldo, gastos por categoria e por forma de pagamento, maior gasto e média por dia. Use para visão geral, comparações entre meses ('gastei mais que mês passado?') e 'onde estou gastando mais'. Para comparar dois períodos, chame uma vez para cada.",
    schema: Resumo,
    async run(i, { store, today }) {
      const { from, to } = checkPeriod(i.data_inicio, i.data_fim, today);
      const txs = await store.listTransactions({ from, to });
      const gastos = txs.filter((t) => t.kind === "gasto");
      const out = gastos.reduce((s, t) => s + t.amount_cents, 0);
      const inn = txs.filter((t) => t.kind === "entrada").reduce((s, t) => s + t.amount_cents, 0);
      const days = Math.round((Date.parse(to) - Date.parse(from)) / 86400000) + 1;
      const biggest = gastos.reduce<Transaction | null>((m, t) => (!m || t.amount_cents > m.amount_cents ? t : m), null);
      return {
        periodo: { de: from, ate: to, dias: days },
        entrou: brl(inn),
        saiu: brl(out),
        saldo: brl(inn - out),
        quantidade_lancamentos: txs.length,
        media_gasto_por_dia: brl(Math.round(out / days)),
        maior_gasto: biggest ? txView(biggest) : null,
        gastos_por_categoria: totalsBy(gastos, (t) => t.category),
        gastos_por_pagamento: totalsBy(gastos, (t) => METHODS[t.method]),
      };
    },
  }),
  def({
    name: "projetar_mes",
    description:
      "Projeta como o mês atual vai terminar no ritmo de gastos atual, comparando com o limite e com o mesmo ponto do mês passado. Use para 'vou estourar o limite?', 'posso gastar R$ 200 no fim de semana?' (passe gasto_extra_reais) e 'como estou este mês?'.",
    schema: Projetar,
    async run({ gasto_extra_reais }, { store, today }) {
      const profile = await store.getProfile();
      const txs = await store.listTransactions({ from: previousMonthStart(today) });
      const s = buildSnapshot(profile, txs, today);
      const extra = gasto_extra_reais ? (reaisToCents(gasto_extra_reais) ?? 0) : 0;
      const day = Number(today.slice(8, 10));
      const dim = daysInMonth(today);
      // Gastos fixos grandes (aluguel, cursos) não se repetem: projeta só os variáveis pelo ritmo diário.
      const monthTx = txs.filter((t) => t.kind === "gasto" && t.occurred_on >= monthStart(today));
      const fixedCats = new Set(["Moradia", "Educação", "Assinaturas", "Contas da casa"]);
      const fixed = monthTx.filter((t) => fixedCats.has(t.category)).reduce((a, t) => a + t.amount_cents, 0);
      const variable = s.spentCents - fixed;
      const projected = s.spentCents + extra + Math.round((variable / day) * (dim - day));
      return {
        hoje: today,
        dias_restantes: dim - day,
        gasto_ate_hoje: brl(s.spentCents),
        simulacao_gasto_extra: extra ? brl(extra) : null,
        gastos_fixos_no_mes: brl(fixed),
        ritmo_variavel_por_dia: brl(Math.round(variable / day)),
        projecao_fim_do_mes: brl(projected),
        limite: s.limitCents === null ? "sem limite definido" : brl(s.limitCents),
        projecao_vs_limite:
          s.limitCents === null
            ? null
            : projected <= s.limitCents
              ? `deve sobrar ${brl(s.limitCents - projected)}`
              : `deve passar ${brl(projected - s.limitCents)} do limite`,
        restante_hoje_considerando_extra: s.remainingCents === null ? null : brl(s.remainingCents - extra),
        mes_passado_ate_o_mesmo_dia: brl(s.lastMonthSameDaySpentCents),
        mes_passado_inteiro: brl(s.lastMonthSpentCents),
      };
    },
  }),
  def({
    name: "calcular",
    description:
      "Calculadora. Use para QUALQUER conta que não venha pronta de outra ferramenta (diferenças, porcentagens, quantos meses até a meta, divisões). Não faça contas de cabeça.",
    schema: Calcular,
    async run({ expressao }) {
      try {
        return { expressao, resultado: calculate(expressao) };
      } catch (e) {
        throw new ToolError(`Não consegui calcular: ${(e as Error).message}`);
      }
    },
  }),
  def({
    name: "atualizar_perfil",
    description:
      "Muda o limite de gastos do mês ou a meta de economia (nome, valor-alvo, quanto já guardou). Use quando a pessoa pedir para mudar ou definir essas coisas, ou contar que guardou dinheiro na meta.",
    schema: AtualizarPerfil,
    async run(i, { store }) {
      const patch: Parameters<Store["updateProfile"]>[0] = {};
      const cents = (v: number, field: string) => {
        if (v === 0) return 0;
        const c = reaisToCents(v);
        if (c === null) throw new ToolError(`${field}: valor inválido (${v}).`);
        return c;
      };
      if (i.limite_mensal_reais !== null) patch.monthly_limit_cents = cents(i.limite_mensal_reais, "limite_mensal_reais") || null;
      if (i.meta_nome !== null) patch.goal_name = i.meta_nome.trim().slice(0, 60) || "Reserva de emergência";
      if (i.meta_valor_reais !== null) patch.goal_target_cents = cents(i.meta_valor_reais, "meta_valor_reais") || null;
      if (i.meta_guardado_reais !== null) patch.goal_saved_cents = cents(i.meta_guardado_reais, "meta_guardado_reais");
      if (!Object.keys(patch).length) throw new ToolError("Nenhum campo para mudar.");
      const p = await store.updateProfile(patch);
      return {
        limite_mensal: p.monthly_limit_cents ? brl(p.monthly_limit_cents) : "sem limite",
        meta: p.goal_name,
        meta_valor: p.goal_target_cents ? brl(p.goal_target_cents) : "não definido",
        meta_guardado: brl(p.goal_saved_cents),
      };
    },
  }),
  def({
    name: "apagar_lancamento",
    description:
      "Apaga um lançamento. Antes, mostre qual é (data, descrição, valor) e pergunte se pode apagar. Só chame com confirmado_pelo_usuario=true depois que a pessoa disser que sim.",
    schema: Apagar,
    async run({ id, confirmado_pelo_usuario }, { store }) {
      if (!confirmado_pelo_usuario) {
        throw new ToolError("Ação bloqueada: pergunte à pessoa e espere ela confirmar antes de apagar.");
      }
      const t = await store.deleteTransaction(id);
      if (!t) throw new ToolError("Não achei esse lançamento. Busque de novo para pegar o id certo.");
      return { apagado: txView(t) };
    },
  }),
  def({
    name: "memoria",
    description:
      "Memória de longo prazo, que vale para conversas futuras. Salve preferências e regras pessoais quando a pessoa pedir para lembrar algo ou ensinar um jeito de classificar ('sempre que eu falar padaria, é Mercado'). Esqueça quando ela pedir. Não salve valores de gastos aqui (isso é com registrar_lancamento).",
    schema: Memoria,
    async run({ acao, fato }, { store }) {
      const p = await store.getProfile();
      const text = fato.trim().slice(0, 200);
      let memories = p.memories;
      if (acao === "salvar") {
        if (memories.length >= 30) throw new ToolError("Memória cheia (30 itens). Peça para esquecer algo antes.");
        if (!memories.includes(text)) memories = [...memories, text];
      } else {
        const key = text.toLowerCase();
        const kept = memories.filter((m) => !m.toLowerCase().includes(key) && !key.includes(m.toLowerCase()));
        if (kept.length === memories.length) throw new ToolError("Não achei essa memória. Memórias atuais: " + JSON.stringify(memories));
        memories = kept;
      }
      await store.updateProfile({ memories });
      return { memorias: memories };
    },
  }),
  def({
    name: "mostrar_cartao",
    description:
      "Mostra na tela um cartão visual com o número principal da resposta, uma barra opcional e detalhes. Use quando a resposta tiver um número de destaque (total gasto, quanto falta para a meta, projeção). Use no máximo um por resposta, depois de ter os números certos.",
    schema: Cartao,
    async run(i) {
      return { exibido: true, linhas: i.linhas.length };
    },
  }),
];

const BY_NAME = new Map(TOOLS.map((t) => [t.name, t]));

/** Converte o esquema do zod no formato que a API espera (strict, nulos como anyOf). */
function toApiSchema(schema: z.ZodType): BetaTool.InputSchema {
  const json = z.toJSONSchema(schema, { io: "input" }) as Record<string, unknown>;
  delete json.$schema;
  const fix = (node: unknown): unknown => {
    if (Array.isArray(node)) return node.map(fix);
    if (!node || typeof node !== "object") return node;
    const o = Object.fromEntries(Object.entries(node).map(([k, v]) => [k, fix(v)])) as Record<string, unknown>;
    if (Array.isArray(o.type) && o.type.includes("null")) {
      const { type, description, ...rest } = o;
      const others = (type as string[]).filter((t) => t !== "null");
      return { ...(description ? { description } : {}), anyOf: [{ ...rest, type: others[0] }, { type: "null" }] };
    }
    return o;
  };
  return fix(json) as BetaTool.InputSchema;
}

export const API_TOOLS: BetaTool[] = TOOLS.map((t) => ({
  name: t.name,
  description: t.description,
  input_schema: toApiSchema(t.schema),
  strict: true,
}));

export type ToolRun = { output: unknown; isError: boolean };

/** Valida a entrada que o modelo mandou e executa a ferramenta. Nunca lança: erros voltam para o agente. */
export async function runTool(name: string, input: unknown, ctx: ToolContext): Promise<ToolRun> {
  const tool = BY_NAME.get(name);
  if (!tool) return { output: `Ferramenta desconhecida: ${name}`, isError: true };
  const parsed = tool.schema.safeParse(input);
  if (!parsed.success) {
    return { output: `Entrada inválida: ${parsed.error.issues.map((i) => `${i.path.join(".")}: ${i.message}`).join("; ")}`, isError: true };
  }
  try {
    return { output: await tool.run(parsed.data, ctx), isError: false };
  } catch (e) {
    if (e instanceof ToolError) return { output: e.message, isError: true };
    console.error(`[ferramenta ${name}]`, e);
    return { output: "Falha interna ao executar a ferramenta. Tente de novo ou avise a pessoa.", isError: true };
  }
}
