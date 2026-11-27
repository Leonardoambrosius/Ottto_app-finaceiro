import "server-only";
import { cache } from "react";
import { redirect } from "next/navigation";
import { previousMonthStart, todayISO } from "./dates";
import { buildSnapshot } from "./summary";
import { createClient } from "./supabase/server";
import type { Profile, Transaction } from "./types";

const TX_COLUMNS = "id, kind, amount_cents, category, description, method, occurred_on, source";

/** Sessão + perfil da pessoa logada. Redireciona se não estiver logada. */
export const getSession = cache(async () => {
  const supabase = await createClient();
  const { data } = await supabase.auth.getClaims();
  const userId = data?.claims?.sub;
  if (!userId) redirect("/entrar");
  const { data: profile, error } = await supabase
    .from("profiles")
    .select("id, name, income_range, monthly_limit_cents, goal_name, goal_target_cents, goal_saved_cents, onboarded")
    .eq("id", userId)
    .single<Profile>();
  if (error || !profile) redirect("/entrar");
  return { supabase, userId, email: (data.claims.email as string | undefined) ?? "", profile };
});

/** Para as telas do app: exige o cadastro inicial concluído. */
export async function getOnboardedSession() {
  const s = await getSession();
  if (!s.profile.onboarded) redirect("/boas-vindas");
  return s;
}

export async function getTransactionsSince(since: string, limit = 500): Promise<Transaction[]> {
  const { supabase } = await getSession();
  const { data, error } = await supabase
    .from("transactions")
    .select(TX_COLUMNS)
    .gte("occurred_on", since)
    .order("occurred_on", { ascending: false })
    .order("created_at", { ascending: false })
    .limit(limit)
    .returns<Transaction[]>();
  if (error) throw error;
  return data;
}

export async function getTransactionsBetween(from: string, to: string): Promise<Transaction[]> {
  const { supabase } = await getSession();
  const { data, error } = await supabase
    .from("transactions")
    .select(TX_COLUMNS)
    .gte("occurred_on", from)
    .lt("occurred_on", to)
    .order("occurred_on", { ascending: false })
    .order("created_at", { ascending: false })
    .returns<Transaction[]>();
  if (error) throw error;
  return data;
}

/** Resumo do mês atual + anterior, mais os lançamentos usados para montá-lo. */
export async function getMonthSnapshot() {
  const { profile } = await getSession();
  const today = todayISO();
  const txs = await getTransactionsSince(previousMonthStart(today));
  return { snapshot: buildSnapshot(profile, txs, today), txs };
}
