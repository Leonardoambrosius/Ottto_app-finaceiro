import "server-only";
import { join } from "node:path";
import { cache } from "react";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import { todayISO } from "../dates";
import { createClient } from "../supabase/server";
import { SUPABASE_URL } from "../supabase/env";
import { MemoryStore } from "./memory";
import { SAMPLE_PROFILE, sampleTransactions } from "./sample";
import { SupabaseStore } from "./supabase";
import type { Store } from "./types";

/** Sem Supabase configurado (ou OTTO_DEMO=1), o app roda em modo demonstração: uma pessoa só, dados num arquivo local. */
export const DEMO_MODE = !SUPABASE_URL || process.env.OTTO_DEMO === "1";

const DEMO_FILE = join(process.cwd(), ".data", "demo.json");
const g = globalThis as unknown as { __ottoDemo?: MemoryStore };

export async function seedSample(store: Store) {
  await store.deleteAllTransactions();
  await store.addTransactions(sampleTransactions(todayISO()));
  await store.updateProfile(SAMPLE_PROFILE);
}

async function demoStore(): Promise<MemoryStore> {
  if (!g.__ottoDemo) {
    const s = new MemoryStore(DEMO_FILE);
    const p = await s.getProfile();
    if (!p.onboarded && (await s.listTransactions({ limit: 1 })).length === 0) await seedSample(s);
    g.__ottoDemo = s;
  }
  return g.__ottoDemo;
}

/** Quem está usando o app e onde estão os dados dela. Redireciona para o login se precisar. */
export const getContext = cache(async () => {
  // Dados por pessoa e "hoje" mudam a cada pedido: nunca pré-renderizar no build.
  await connection();
  if (DEMO_MODE) {
    const store = await demoStore();
    return { store, profile: await store.getProfile(), email: "modo demonstração", demo: true as boolean };
  }
  const supabase = await createClient();
  const { data } = await supabase.auth.getClaims();
  const userId = data?.claims?.sub;
  if (!userId) redirect("/entrar");
  const store = new SupabaseStore(supabase, userId);
  const profile = await store.getProfile().catch(() => null);
  if (!profile) redirect("/entrar");
  return { store: store as Store, profile, email: (data.claims.email as string | undefined) ?? "", demo: false as boolean };
});

export async function getOnboardedContext() {
  const ctx = await getContext();
  if (!ctx.profile.onboarded) redirect("/boas-vindas");
  return ctx;
}

export function resetDemo() {
  g.__ottoDemo?.reset();
}
