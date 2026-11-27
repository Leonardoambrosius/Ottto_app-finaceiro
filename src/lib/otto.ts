import "server-only";
import Anthropic from "@anthropic-ai/sdk";
import { betaZodOutputFormat } from "@anthropic-ai/sdk/helpers/beta/zod";
import { z } from "zod";
import { ALL_CATEGORIES, ENTRADA_CATEGORIES, GASTO_CATEGORIES, METHOD_KEYS } from "./categories";
import { dayLabel } from "./dates";
import { formatBRL } from "./money";
import type { Snapshot } from "./summary";
import type { Transaction } from "./types";

const MODEL = "claude-opus-5-5";
// Se o modelo principal recusar, a API tenta outro modelo na mesma chamada.
const FALLBACK = { betas: ["server-side-fallback-2026-07-01"], fallbacks: "default" as const };

let client: Anthropic | null = null;
function getClient(): Anthropic {
  client ??= new Anthropic();
  return client;
}

export class OttoError extends Error {}

function friendly(error: unknown): OttoError {
  if (error instanceof OttoError) return error;
  if (error instanceof Anthropic.RateLimitError) return new OttoError("Muita gente falando comigo agora. Tenta de novo em um minutinho?");
  if (error instanceof Anthropic.AuthenticationError) return new OttoError("Estou sem acesso à minha inteligência agora. Avise o suporte, por favor.");
  if (error instanceof Anthropic.APIConnectionError) return new OttoError("Não consegui me conectar. Confere a internet e tenta de novo?");
  if (error instanceof Anthropic.APIError) return new OttoError("Deu um probleminha do meu lado. Tenta de novo daqui a pouco?");
  console.error(error);
  return new OttoError("Deu um probleminha do meu lado. Tenta de novo daqui a pouco?");
}

// ---------- Entender um lançamento ----------

const EntrySchema = z.object({
  understood: z.boolean().describe("false se a frase não descreve um gasto ou entrada de dinheiro, ou se falta o valor"),
  kind: z.enum(["gasto", "entrada"]),
  amount_reais: z.number().describe("Valor em reais, ex.: 45.9. Use 0 se não foi dito."),
  category: z.enum(ALL_CATEGORIES),
  description: z.string().describe("Descrição curta, 1 a 4 palavras, ex.: 'Mercado', 'Uber para o trabalho'"),
  method: z.enum(METHOD_KEYS),
  date: z.string().describe("Data no formato AAAA-MM-DD"),
  reply: z.string().describe("Frase curta e simpática do Otto. Se não entendeu, peça o que faltou."),
});
export type EntryDraft = z.infer<typeof EntrySchema>;

const ENTRY_SYSTEM = `Você é o Otto, um assistente de finanças pessoais para brasileiros. Sua tarefa aqui é transformar o que a pessoa falou ou escreveu em um lançamento.

Regras:
- "gasto" para dinheiro que saiu; "entrada" para dinheiro que entrou (salário, freela, Pix recebido, presente).
- Categorias de gasto: ${GASTO_CATEGORIES.join(", ")}.
- Categorias de entrada: ${ENTRADA_CATEGORIES.join(", ")}.
- Valores falados por extenso ("quarenta e cinco e noventa", "dois mil") viram número. "Conto", "pila" e "real" significam reais.
- Datas relativas ("hoje", "ontem", "sexta passada", "dia 3") são resolvidas a partir da data de hoje informada. Sem data, use hoje. Nunca use data futura.
- Forma de pagamento: pix, cartao_credito ("no crédito", "parcelei"), cartao_debito ("no débito"), dinheiro, boleto, outro; se não foi dita, nao_informado.
- Se houver vários gastos na mesma frase, registre só o primeiro e diga na resposta que dá para anotar o outro em seguida.
- Linguagem simples e calorosa, sem termos técnicos.`;

export async function understandEntry(text: string, today: string): Promise<EntryDraft> {
  try {
    const res = await getClient().beta.messages.parse({
      model: MODEL,
      max_tokens: 16000,
      ...FALLBACK,
      output_config: { effort: "low", format: betaZodOutputFormat(EntrySchema) },
      system: ENTRY_SYSTEM,
      messages: [{ role: "user", content: `Hoje é ${today}.\n\n<fala>${text}</fala>` }],
    });
    if (res.stop_reason === "refusal" || !res.parsed_output) {
      throw new OttoError("Não consegui entender esse. Pode falar de outro jeito?");
    }
    return res.parsed_output;
  } catch (e) {
    throw friendly(e);
  }
}

// ---------- Responder uma pergunta ----------

const AnswerSchema = z.object({
  mood: z.enum(["feliz", "preocupado", "pensando", "comemorando", "normal"]),
  intro: z.string().describe("Fala curtinha do Otto no balão, até 8 palavras, ex.: 'Prontinho! Olha só:'"),
  label: z.string().describe("Rótulo do número principal, ex.: 'Você gastou em novembro'"),
  value: z.string().describe("O número principal já formatado, ex.: 'R$ 2.340' ou '62%' ou 'março'"),
  bar: z
    .object({
      percent: z.number().describe("0 a 100"),
      tone: z.enum(["ok", "atencao", "alerta"]),
    })
    .nullable()
    .describe("Barra de progresso quando fizer sentido (limite, meta); senão null"),
  note: z.string().describe("Uma frase explicando o número"),
  rows: z
    .array(z.object({ name: z.string(), value: z.string() }))
    .describe("Até 4 linhas de detalhe, ex.: categorias e valores"),
  tip: z.string().describe("Uma dica prática e gentil, em uma ou duas frases"),
});
export type Answer = z.infer<typeof AnswerSchema>;

const ANSWER_SYSTEM = `Você é o Otto, um robozinho simpático que ajuda brasileiros a entender o próprio dinheiro. Responda perguntas usando SOMENTE os dados da pessoa enviados na mensagem.

Como responder:
- Português do Brasil, frases curtas, sem jargão ("sobrou", "entrou", "saiu", em vez de "saldo líquido" ou "fluxo de caixa").
- Valores no formato brasileiro: R$ 1.234,56 (sem centavos se forem zero: R$ 2.340).
- Faça as contas com cuidado a partir dos dados. Nunca invente valores, contas a vencer, bancos ou investimentos que não estão nos dados.
- Se faltar dado para responder (ex.: sem limite definido, sem meta, sem lançamentos), diga isso com gentileza e explique como resolver no app: anotar gastos na aba "Anotar" ou definir limite e meta em "Ajustes".
- Se a pergunta não for sobre finanças pessoais, responda em uma frase que você só ajuda com dinheiro e sugira uma pergunta.
- Você dá estimativas educativas. Não recomende produtos financeiros específicos nem prometa rendimento. Para impostos, investimentos ou dívidas complexas, sugira procurar um profissional.
- mood: "feliz" quando está tudo bem, "comemorando" para meta batida ou economia grande, "preocupado" quando passou do limite ou está gastando rápido demais, "pensando" para estimativas incertas, "normal" no resto.
- bar.tone: "ok" (verde) até 80%, "atencao" (amarelo) de 80% a 100%, "alerta" (laranja) acima de 100% ou situação ruim.`;

function describeData(s: Snapshot, txs: Transaction[]): string {
  const f = formatBRL;
  const lines = [
    `Hoje: ${dayLabel(s.today)} (${s.today}). Faltam ${s.daysLeft} dias para acabar ${s.month}.`,
    `Gasto em ${s.month} até hoje: ${f(s.spentCents)}.`,
    `Entradas em ${s.month}: ${f(s.incomeCents)}.`,
    `Gasto no mês passado inteiro: ${f(s.lastMonthSpentCents)} (até o mesmo dia do mês: ${f(s.lastMonthSameDaySpentCents)}).`,
    s.limitCents === null
      ? "Limite de gastos do mês: não definido."
      : `Limite de gastos do mês: ${f(s.limitCents)}. Usado: ${s.limitPct}%. ${s.remainingCents! >= 0 ? `Ainda cabem ${f(s.remainingCents!)}.` : `Passou ${f(-s.remainingCents!)} do limite.`}`,
    s.goal.targetCents
      ? `Meta "${s.goal.name}": ${f(s.goal.savedCents)} guardados de ${f(s.goal.targetCents)}.`
      : `Meta "${s.goal.name}": valor-alvo não definido (guardado até agora: ${f(s.goal.savedCents)}).`,
    "",
    `Gastos por categoria em ${s.month}:`,
    ...(s.byCategory.length ? s.byCategory.map((c) => `- ${c.category}: ${f(c.cents)}`) : ["- nenhum"]),
    "",
    "Gastos por categoria no mês passado:",
    ...(s.lastMonthByCategory.length ? s.lastMonthByCategory.map((c) => `- ${c.category}: ${f(c.cents)}`) : ["- nenhum"]),
    "",
    "Lançamentos (mais recentes primeiro; data | tipo | valor | categoria | descrição | pagamento):",
    ...(txs.length
      ? txs.map((t) => `${t.occurred_on} | ${t.kind} | ${f(t.amount_cents)} | ${t.category} | ${t.description || "-"} | ${t.method}`)
      : ["(nenhum lançamento ainda)"]),
  ];
  return lines.join("\n");
}

export async function answerQuestion(question: string, snapshot: Snapshot, txs: Transaction[]): Promise<Answer> {
  try {
    const res = await getClient().beta.messages.parse({
      model: MODEL,
      max_tokens: 16000,
      ...FALLBACK,
      output_config: { effort: "medium", format: betaZodOutputFormat(AnswerSchema) },
      system: ANSWER_SYSTEM,
      messages: [
        {
          role: "user",
          content: `<dados>\n${describeData(snapshot, txs)}\n</dados>\n\n<pergunta>${question}</pergunta>`,
        },
      ],
    });
    if (res.stop_reason === "refusal" || !res.parsed_output) {
      throw new OttoError("Essa eu não consigo responder. Que tal perguntar de outro jeito?");
    }
    const a = res.parsed_output;
    return {
      ...a,
      bar: a.bar ? { ...a.bar, percent: Math.max(0, Math.min(100, Math.round(a.bar.percent))) } : null,
      rows: a.rows.slice(0, 4),
    };
  } catch (e) {
    throw friendly(e);
  }
}
