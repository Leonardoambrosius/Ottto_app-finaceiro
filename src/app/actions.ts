"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { ALL_CATEGORIES, ENTRADA_CATEGORIES, GASTO_CATEGORIES, INCOME_RANGES, METHOD_KEYS, type Category } from "@/lib/categories";
import { getMonthSnapshot, getSession } from "@/lib/data";
import { isValidISODate, todayISO } from "@/lib/dates";
import { formatBRL, parseBRL, reaisToCents } from "@/lib/money";
import { answerQuestion, OttoError, understandEntry, type Answer } from "@/lib/otto";
import { createClient } from "@/lib/supabase/server";

type Result<T> = { ok: true; data: T } | { ok: false; error: string };
const fail = (error: string) => ({ ok: false as const, error });

/** Perguntas e anotações por pessoa por dia: protege o custo da IA. */
const AI_DAILY_LIMIT = Number(process.env.OTTO_AI_DAILY_LIMIT ?? 80);

async function takeAiQuota(): Promise<string | null> {
  const { supabase } = await getSession();
  const { data, error } = await supabase.rpc("use_ai_quota", { daily_max: AI_DAILY_LIMIT });
  if (error) return "Deu um probleminha do meu lado. Tenta de novo?";
  return data ? null : "Já conversamos bastante hoje! Amanhã eu volto com tudo.";
}

// ---------- Login por código no e-mail ----------

const Email = z.string().trim().toLowerCase().email();

export async function sendLoginCode(email: string): Promise<Result<null>> {
  const parsed = Email.safeParse(email);
  if (!parsed.success) return fail("Esse e-mail não parece certo. Confere?");
  const supabase = await createClient();
  const { error } = await supabase.auth.signInWithOtp({ email: parsed.data, options: { shouldCreateUser: true } });
  if (error) {
    return fail(error.status === 429 ? "Muitas tentativas. Espera um minutinho e tenta de novo." : "Não consegui mandar o código agora. Tenta de novo?");
  }
  return { ok: true, data: null };
}

export async function verifyLoginCode(email: string, code: string): Promise<Result<null>> {
  const e = Email.safeParse(email);
  const c = z.string().trim().regex(/^\d{6,10}$/).safeParse(code);
  if (!e.success || !c.success) return fail("O código tem só números. Confere o e-mail?");
  const supabase = await createClient();
  const { error } = await supabase.auth.verifyOtp({ email: e.data, token: c.data, type: "email" });
  if (error) return fail("Esse código não funcionou. Ele vale por pouco tempo; peça outro se precisar.");
  return { ok: true, data: null };
}

export async function signOut() {
  const supabase = await createClient();
  await supabase.auth.signOut();
  redirect("/entrar");
}

// ---------- Boas-vindas ----------

const Onboarding = z.object({
  name: z.string().trim().max(60),
  income_range: z.enum(Object.keys(INCOME_RANGES) as [keyof typeof INCOME_RANGES]),
  monthly_limit_cents: z.number().int().min(0).max(100_000_000),
});

export async function finishOnboarding(input: z.input<typeof Onboarding>): Promise<Result<null>> {
  const parsed = Onboarding.safeParse(input);
  if (!parsed.success) return fail("Confere as respostas, por favor.");
  const { supabase, userId } = await getSession();
  const { error } = await supabase
    .from("profiles")
    .update({ ...parsed.data, name: parsed.data.name || null, onboarded: true })
    .eq("id", userId);
  if (error) return fail("Não consegui salvar. Tenta de novo?");
  revalidatePath("/", "layout");
  return { ok: true, data: null };
}

// ---------- Perguntar ao Otto ----------

export async function askOtto(question: string): Promise<Result<Answer>> {
  const q = question.trim().slice(0, 300);
  if (q.length < 3) return fail("Me conta um pouquinho mais da sua pergunta?");
  const quota = await takeAiQuota();
  if (quota) return fail(quota);
  try {
    const { snapshot, txs } = await getMonthSnapshot();
    return { ok: true, data: await answerQuestion(q, snapshot, txs.slice(0, 150)) };
  } catch (e) {
    return fail(e instanceof OttoError ? e.message : "Deu um probleminha do meu lado. Tenta de novo?");
  }
}

// ---------- Anotar ----------

export type Draft = {
  kind: "gasto" | "entrada";
  amount: string;
  category: Category;
  description: string;
  method: (typeof METHOD_KEYS)[number];
  date: string;
  reply: string;
};

export async function understandText(text: string): Promise<Result<Draft>> {
  const t = text.trim().slice(0, 300);
  if (t.length < 2) return fail("Não ouvi direito. Pode repetir?");
  const quota = await takeAiQuota();
  if (quota) return fail(quota);
  try {
    const today = todayISO();
    const d = await understandEntry(t, today);
    const cents = reaisToCents(d.amount_reais);
    if (!d.understood || cents === null) return fail(d.reply || "Não peguei o valor. Pode falar de novo, com o valor?");
    const fits = ((d.kind === "entrada" ? ENTRADA_CATEGORIES : GASTO_CATEGORIES) as readonly string[]).includes(d.category);
    const category: Category = fits ? d.category : d.kind === "entrada" ? "Outros ganhos" : "Outros";
    return {
      ok: true,
      data: {
        kind: d.kind,
        amount: (cents / 100).toFixed(2).replace(".", ","),
        category,
        description: d.description.slice(0, 140),
        method: d.method,
        date: isValidISODate(d.date) && d.date <= today ? d.date : today,
        reply: d.reply,
      },
    };
  } catch (e) {
    return fail(e instanceof OttoError ? e.message : "Deu um probleminha do meu lado. Tenta de novo?");
  }
}

const Entry = z.object({
  kind: z.enum(["gasto", "entrada"]),
  amount: z.string(),
  category: z.enum(ALL_CATEGORIES),
  description: z.string().trim().max(140),
  method: z.enum(METHOD_KEYS),
  date: z.string().refine(isValidISODate),
  source: z.enum(["voz", "texto"]),
});

export type SavedSummary = { headline: string; value: string; note: string; pct: number | null };

export async function saveEntry(input: z.input<typeof Entry>): Promise<Result<SavedSummary>> {
  const parsed = Entry.safeParse(input);
  if (!parsed.success) return fail("Confere os campos, por favor.");
  const cents = parseBRL(parsed.data.amount);
  if (cents === null) return fail("Esse valor não parece certo. Ex.: 45,90");
  if (parsed.data.date > todayISO()) return fail("A data não pode ser no futuro.");
  const { supabase } = await getSession();
  const { kind, category, description, method, date, source } = parsed.data;
  const { error } = await supabase
    .from("transactions")
    .insert({ kind, amount_cents: cents, category, description, method, occurred_on: date, source });
  if (error) return fail("Não consegui anotar. Tenta de novo?");
  revalidatePath("/", "layout");

  const { snapshot: s } = await getMonthSnapshot();
  if (kind === "entrada") {
    return { ok: true, data: { headline: `Entrou em ${s.month}`, value: formatBRL(s.incomeCents), note: "Boa! Anotei essa entrada.", pct: null } };
  }
  const note =
    s.limitCents === null
      ? "Defina um limite em Ajustes para eu te avisar quando estiver perto."
      : s.remainingCents! >= 0
        ? `Ainda cabem ${formatBRL(s.remainingCents!)} no limite de ${formatBRL(s.limitCents)}.`
        : `Passou ${formatBRL(-s.remainingCents!)} do limite de ${formatBRL(s.limitCents)}.`;
  return { ok: true, data: { headline: `Você gastou em ${s.month}`, value: formatBRL(s.spentCents), note, pct: s.limitPct } };
}

export async function deleteEntry(id: string): Promise<Result<null>> {
  if (!z.string().uuid().safeParse(id).success) return fail("Lançamento inválido.");
  const { supabase } = await getSession();
  const { error } = await supabase.from("transactions").delete().eq("id", id);
  if (error) return fail("Não consegui apagar. Tenta de novo?");
  revalidatePath("/", "layout");
  return { ok: true, data: null };
}

// ---------- Ajustes ----------

const optionalMoney = z
  .string()
  .trim()
  .transform((v, ctx) => {
    if (!v) return null;
    const c = parseBRL(v);
    if (c === null) {
      ctx.addIssue({ code: "custom", message: "valor" });
      return z.NEVER;
    }
    return c;
  });

const Settings = z.object({
  name: z.string().trim().max(60),
  monthly_limit: optionalMoney,
  goal_name: z.string().trim().min(1).max(60),
  goal_target: optionalMoney,
  goal_saved: optionalMoney,
});

export async function saveSettings(_: unknown, form: FormData): Promise<Result<null>> {
  const parsed = Settings.safeParse(Object.fromEntries(form));
  if (!parsed.success) return fail("Algum valor não parece certo. Use o formato 1.500,00.");
  const { supabase, userId } = await getSession();
  const p = parsed.data;
  const { error } = await supabase
    .from("profiles")
    .update({
      name: p.name || null,
      monthly_limit_cents: p.monthly_limit,
      goal_name: p.goal_name,
      goal_target_cents: p.goal_target,
      goal_saved_cents: p.goal_saved ?? 0,
    })
    .eq("id", userId);
  if (error) return fail("Não consegui salvar. Tenta de novo?");
  revalidatePath("/", "layout");
  return { ok: true, data: null };
}

export async function deleteAccount(_: unknown, form: FormData): Promise<Result<null>> {
  if (String(form.get("confirm") ?? "").trim().toUpperCase() !== "APAGAR") {
    return fail('Para confirmar, escreva APAGAR.');
  }
  const { supabase } = await getSession();
  const { error } = await supabase.rpc("delete_my_account");
  if (error) return fail("Não consegui apagar a conta. Fale com o suporte.");
  await supabase.auth.signOut();
  redirect("/entrar?apagada=1");
}
