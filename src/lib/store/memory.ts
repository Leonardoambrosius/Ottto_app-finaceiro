import { randomUUID } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname } from "node:path";
import type { BetaMessageParam } from "@anthropic-ai/sdk/resources/beta/messages/messages";
import { todayISO } from "../dates";
import type { Profile, Transaction } from "../types";
import type { Conversation, NewTransaction, ProfilePatch, Store, TxFilter } from "./types";

type Row = Transaction & { created_at: number };
type State = {
  profile: Profile;
  transactions: Row[];
  conversation: Conversation;
  usage: { day: string; count: number };
};

export const DEMO_PROFILE: Profile = {
  id: "demo",
  name: null,
  income_range: null,
  monthly_limit_cents: null,
  goal_name: "Reserva de emergência",
  goal_target_cents: null,
  goal_saved_cents: 0,
  onboarded: false,
  memories: [],
};

const strip = (r: Row): Transaction => ({
  id: r.id,
  kind: r.kind,
  amount_cents: r.amount_cents,
  category: r.category,
  description: r.description,
  method: r.method,
  occurred_on: r.occurred_on,
  source: r.source,
});

function emptyState(): State {
  return {
    profile: { ...DEMO_PROFILE },
    transactions: [],
    conversation: { id: randomUUID(), messages: [] },
    usage: { day: "", count: 0 },
  };
}

export function filterTransactions<T extends Transaction>(rows: T[], f: TxFilter = {}): T[] {
  const q = f.search?.trim().toLowerCase();
  return rows.filter(
    (t) =>
      (!f.from || t.occurred_on >= f.from) &&
      (!f.to || t.occurred_on <= f.to) &&
      (!f.kind || t.kind === f.kind) &&
      (!f.category || t.category === f.category) &&
      (!q || t.description.toLowerCase().includes(q) || t.category.toLowerCase().includes(q)),
  );
}

/** Guarda tudo na memória do processo; opcionalmente num arquivo JSON (modo demonstração). */
export class MemoryStore implements Store {
  readonly demo = true;
  private _state: State = emptyState();
  private seq = 0;
  private loadedAt = -1;

  constructor(private file: string | null = null) {}

  /**
   * Com arquivo, relê do disco quando ele mudou: a página e a rota da API podem ter
   * cópias diferentes deste objeto, e o arquivo é a fonte da verdade.
   */
  private get state(): State {
    if (this.file && existsSync(/*turbopackIgnore: true*/ this.file)) {
      const mtime = statSync(/*turbopackIgnore: true*/ this.file).mtimeMs;
      if (mtime !== this.loadedAt) {
        this._state = JSON.parse(readFileSync(/*turbopackIgnore: true*/ this.file, "utf8")) as State;
        this.loadedAt = mtime;
        this.seq = Math.max(this.seq, ...this._state.transactions.map((t) => t.created_at));
      }
    }
    return this._state;
  }

  private set state(v: State) {
    this._state = v;
  }

  private persist() {
    if (!this.file) return;
    mkdirSync(/*turbopackIgnore: true*/ dirname(this.file), { recursive: true });
    writeFileSync(/*turbopackIgnore: true*/ this.file, JSON.stringify(this._state));
    this.loadedAt = statSync(/*turbopackIgnore: true*/ this.file).mtimeMs;
  }

  async getProfile() {
    return structuredClone(this.state.profile);
  }

  async updateProfile(patch: ProfilePatch) {
    this.state.profile = { ...this.state.profile, ...patch };
    this.persist();
    return this.getProfile();
  }

  async listTransactions(filter: TxFilter = {}) {
    const rows = filterTransactions(this.state.transactions, filter).sort(
      (a, b) => b.occurred_on.localeCompare(a.occurred_on) || b.created_at - a.created_at,
    );
    return rows.slice(0, filter.limit ?? 1000).map(strip);
  }

  async addTransactions(items: NewTransaction[]) {
    const rows = items.map((t) => ({ ...t, id: randomUUID(), created_at: ++this.seq }));
    this.state.transactions.push(...rows);
    this.persist();
    return rows.map(strip);
  }

  async deleteTransaction(id: string) {
    const i = this.state.transactions.findIndex((t) => t.id === id);
    if (i < 0) return null;
    const [row] = this.state.transactions.splice(i, 1);
    this.persist();
    return strip(row);
  }

  async deleteAllTransactions() {
    this.state.transactions = [];
    this.persist();
  }

  async getConversation() {
    return structuredClone(this.state.conversation);
  }

  async saveConversation(id: string, messages: BetaMessageParam[]) {
    if (id !== this.state.conversation.id) return;
    this.state.conversation.messages = structuredClone(messages);
    this.persist();
  }

  async newConversation() {
    this.state.conversation = { id: randomUUID(), messages: [] };
    this.persist();
    return this.getConversation();
  }

  async useAiQuota(dailyMax: number) {
    const day = todayISO();
    if (this.state.usage.day !== day) this.state.usage = { day, count: 0 };
    this.state.usage.count++;
    this.persist();
    return this.state.usage.count <= dailyMax;
  }

  /** Volta ao estado inicial (usado no modo demonstração em "Apagar tudo"). */
  reset() {
    this.state = emptyState();
    this.persist();
  }
}
