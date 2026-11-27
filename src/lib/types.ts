import type { Method } from "./categories";

export type Profile = {
  id: string;
  name: string | null;
  income_range: string | null;
  monthly_limit_cents: number | null;
  goal_name: string;
  goal_target_cents: number | null;
  goal_saved_cents: number;
  onboarded: boolean;
  memories: string[];
};

export type Transaction = {
  id: string;
  kind: "gasto" | "entrada";
  amount_cents: number;
  category: string;
  description: string;
  method: Method;
  occurred_on: string;
  source: "voz" | "texto";
};

export type Mood = "normal" | "feliz" | "pensando" | "preocupado" | "comemorando" | "ouvindo" | "acenando" | "dormindo";
