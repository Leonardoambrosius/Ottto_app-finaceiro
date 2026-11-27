import type { BetaMessageParam } from "@anthropic-ai/sdk/resources/beta/messages/messages";
import type { Profile, Transaction } from "../types";

export type TxFilter = {
  from?: string;
  to?: string;
  kind?: "gasto" | "entrada";
  category?: string;
  search?: string;
  limit?: number;
};

export type NewTransaction = Omit<Transaction, "id">;

export type ProfilePatch = Partial<
  Pick<
    Profile,
    "name" | "income_range" | "monthly_limit_cents" | "goal_name" | "goal_target_cents" | "goal_saved_cents" | "onboarded" | "memories"
  >
>;

export type Conversation = { id: string; messages: BetaMessageParam[] };

/** Tudo o que o app e o agente leem ou gravam passa por aqui. */
export interface Store {
  readonly demo: boolean;
  getProfile(): Promise<Profile>;
  updateProfile(patch: ProfilePatch): Promise<Profile>;
  /** Mais recentes primeiro. `to` é inclusivo. */
  listTransactions(filter?: TxFilter): Promise<Transaction[]>;
  addTransactions(items: NewTransaction[]): Promise<Transaction[]>;
  deleteTransaction(id: string): Promise<Transaction | null>;
  deleteAllTransactions(): Promise<void>;
  /** Conversa ativa (cria uma se não houver). */
  getConversation(): Promise<Conversation>;
  saveConversation(id: string, messages: BetaMessageParam[]): Promise<void>;
  newConversation(): Promise<Conversation>;
  /** Conta uma chamada à IA; false se passou do limite do dia. */
  useAiQuota(dailyMax: number): Promise<boolean>;
}
