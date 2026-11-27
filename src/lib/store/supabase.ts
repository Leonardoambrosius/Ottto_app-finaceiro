import "server-only";
import type { SupabaseClient } from "@supabase/supabase-js";
import type { BetaMessageParam } from "@anthropic-ai/sdk/resources/beta/messages/messages";
import type { Profile, Transaction } from "../types";
import type { Conversation, NewTransaction, ProfilePatch, Store, TxFilter } from "./types";

const TX = "id, kind, amount_cents, category, description, method, occurred_on, source";
const PROFILE =
  "id, name, income_range, monthly_limit_cents, goal_name, goal_target_cents, goal_saved_cents, onboarded, memories";

function must<T>(r: { data: T | null; error: { message: string } | null }): T {
  if (r.error) throw new Error(r.error.message);
  return r.data as T;
}

/** Acesso ao banco como a pessoa logada: as regras de RLS garantem que ela só vê os próprios dados. */
export class SupabaseStore implements Store {
  readonly demo = false;
  constructor(private db: SupabaseClient, private userId: string) {}

  async getProfile() {
    return must(await this.db.from("profiles").select(PROFILE).eq("id", this.userId).single<Profile>());
  }

  async updateProfile(patch: ProfilePatch) {
    return must(await this.db.from("profiles").update(patch).eq("id", this.userId).select(PROFILE).single<Profile>());
  }

  async listTransactions(f: TxFilter = {}) {
    let q = this.db.from("transactions").select(TX);
    if (f.from) q = q.gte("occurred_on", f.from);
    if (f.to) q = q.lte("occurred_on", f.to);
    if (f.kind) q = q.eq("kind", f.kind);
    if (f.category) q = q.eq("category", f.category);
    if (f.search?.trim()) q = q.ilike("description", `%${f.search.trim().replace(/[%_\\]/g, (c) => "\\" + c)}%`);
    return must(
      await q
        .order("occurred_on", { ascending: false })
        .order("created_at", { ascending: false })
        .limit(f.limit ?? 1000)
        .returns<Transaction[]>(),
    );
  }

  async addTransactions(items: NewTransaction[]) {
    if (!items.length) return [];
    return must(await this.db.from("transactions").insert(items).select(TX).returns<Transaction[]>());
  }

  async deleteTransaction(id: string) {
    const rows = must(await this.db.from("transactions").delete().eq("id", id).select(TX).returns<Transaction[]>());
    return rows[0] ?? null;
  }

  async deleteAllTransactions() {
    must(await this.db.from("transactions").delete().eq("user_id", this.userId));
  }

  async getConversation(): Promise<Conversation> {
    const rows = must(
      await this.db
        .from("agent_conversations")
        .select("id, messages")
        .order("created_at", { ascending: false })
        .limit(1)
        .returns<Conversation[]>(),
    );
    return rows[0] ?? this.newConversation();
  }

  async saveConversation(id: string, messages: BetaMessageParam[]) {
    must(await this.db.from("agent_conversations").update({ messages, updated_at: new Date().toISOString() }).eq("id", id));
  }

  async newConversation() {
    return must(
      await this.db.from("agent_conversations").insert({ messages: [] }).select("id, messages").single<Conversation>(),
    );
  }

  async useAiQuota(dailyMax: number) {
    return Boolean(must(await this.db.rpc("use_ai_quota", { daily_max: dailyMax })));
  }
}
