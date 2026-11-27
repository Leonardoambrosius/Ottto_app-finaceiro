"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { z } from "zod";
import { INCOME_RANGES } from "@/lib/categories";
import { parseBRL } from "@/lib/money";
import { DEMO_MODE, getContext, resetDemo, seedSample } from "@/lib/store";
import { createClient } from "@/lib/supabase/server";

type Result<T> = { ok: true; data: T } | { ok: false; error: string };
const fail = (error: string) => ({ ok: false as const, error });

// ---------- Login por código no e-mail (só com Supabase) ----------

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
  if (!DEMO_MODE) {
    const supabase = await createClient();
    await supabase.auth.signOut();
  }
  redirect("/entrar");
}

// ---------- Boas-vindas ----------

const Onboarding = z.object({
  name: z.string().trim().max(60),
  income_range: z.enum(Object.keys(INCOME_RANGES) as [keyof typeof INCOME_RANGES]),
  monthly_limit_cents: z.number().int().min(0).max(100_000_000),
  sample: z.boolean(),
});

export async function finishOnboarding(input: z.input<typeof Onboarding>): Promise<Result<null>> {
  const parsed = Onboarding.safeParse(input);
  if (!parsed.success) return fail("Confere as respostas, por favor.");
  const { store } = await getContext();
  const { sample, ...p } = parsed.data;
  try {
    if (sample) await seedSample(store);
    await store.updateProfile({
      name: p.name || null,
      income_range: p.income_range,
      monthly_limit_cents: p.monthly_limit_cents || null,
      onboarded: true,
    });
  } catch {
    return fail("Não consegui salvar. Tenta de novo?");
  }
  revalidatePath("/", "layout");
  return { ok: true, data: null };
}

// ---------- Lançamentos, conversa, dados de exemplo ----------

export async function deleteEntry(id: string): Promise<Result<null>> {
  if (!z.string().min(1).max(64).safeParse(id).success) return fail("Lançamento inválido.");
  const { store } = await getContext();
  const removed = await store.deleteTransaction(id).catch(() => null);
  if (!removed) return fail("Não consegui apagar (talvez já tenha sido apagado).");
  revalidatePath("/", "layout");
  return { ok: true, data: null };
}

export async function newConversation(): Promise<Result<null>> {
  const { store } = await getContext();
  await store.newConversation();
  revalidatePath("/");
  return { ok: true, data: null };
}

export async function loadSampleData(): Promise<Result<null>> {
  const { store } = await getContext();
  try {
    await seedSample(store);
    await store.newConversation();
  } catch {
    return fail("Não consegui carregar os dados de exemplo.");
  }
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
  const { store } = await getContext();
  const p = parsed.data;
  try {
    await store.updateProfile({
      name: p.name || null,
      monthly_limit_cents: p.monthly_limit,
      goal_name: p.goal_name,
      goal_target_cents: p.goal_target,
      goal_saved_cents: p.goal_saved ?? 0,
    });
  } catch {
    return fail("Não consegui salvar. Tenta de novo?");
  }
  revalidatePath("/", "layout");
  return { ok: true, data: null };
}

export async function forgetMemory(fact: string): Promise<Result<null>> {
  const { store, profile } = await getContext();
  await store.updateProfile({ memories: profile.memories.filter((m) => m !== fact) });
  revalidatePath("/ajustes");
  return { ok: true, data: null };
}

export async function deleteAccount(_: unknown, form: FormData): Promise<Result<null>> {
  if (String(form.get("confirm") ?? "").trim().toUpperCase() !== "APAGAR") {
    return fail("Para confirmar, escreva APAGAR.");
  }
  if (DEMO_MODE) {
    resetDemo();
    redirect("/boas-vindas");
  }
  const supabase = await createClient();
  const { error } = await supabase.rpc("delete_my_account");
  if (error) return fail("Não consegui apagar a conta. Fale com o suporte.");
  await supabase.auth.signOut();
  redirect("/entrar?apagada=1");
}
