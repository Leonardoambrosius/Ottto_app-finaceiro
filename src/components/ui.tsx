export function Bar({ pct, tone = "sun" }: { pct: number; tone?: "sun" | "leaf" | "clay" }) {
  const color = { sun: "bg-sun", leaf: "bg-leaf", clay: "bg-clay" }[tone];
  const width = Math.max(0, Math.min(100, pct));
  return (
    <div className="h-3.5 overflow-hidden rounded-full bg-sand" role="presentation">
      <div className={`h-full rounded-full ${color}`} style={{ width: `${width}%` }} />
    </div>
  );
}

export function toneForPct(pct: number | null): "sun" | "leaf" | "clay" {
  if (pct === null || pct < 80) return "leaf";
  if (pct <= 100) return "sun";
  return "clay";
}

export function Page({ children }: { children: React.ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-[600px] flex-col gap-5 px-5 pt-5 pb-28">{children}</main>
  );
}

export function Title({ children }: { children: React.ReactNode }) {
  return <h1 className="text-[22px] font-extrabold tracking-tight">{children}</h1>;
}

export function Disclaimer() {
  return (
    <p className="text-center text-xs text-muted">
      O Otto dá estimativas para te ajudar a entender. Não substitui um contador.
    </p>
  );
}

export const btnPrimary =
  "flex h-[58px] w-full items-center justify-center rounded-[20px] bg-ink text-lg font-extrabold text-white disabled:opacity-60";
export const btnSecondary =
  "flex h-[52px] w-full items-center justify-center rounded-[20px] border border-line bg-card text-[17px] font-bold text-ink disabled:opacity-60";
export const input =
  "h-12 w-full rounded-2xl border border-line bg-card px-4 text-[17px] text-ink outline-none placeholder:text-faint focus:border-ink";
