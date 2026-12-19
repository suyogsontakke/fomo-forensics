export const UNIT_SCALE = 100; // 1 TXU = 100 minor units (backend fixtures/generator.py)

export function txu(minor: number): string {
  const whole = Math.trunc(minor / UNIT_SCALE);
  const frac = Math.abs(minor % UNIT_SCALE);
  return `${whole.toLocaleString("en-US")}${frac ? "." + String(frac).padStart(2, "0") : ""} TXU`;
}

/** "2026-03-14T13:05:00Z" -> "2026-03-14 13:05 UTC". Always UTC, never the viewer's local zone. */
export function utc(ts: string | null | undefined, withDate = true): string {
  if (!ts) return "—";
  const m = /^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(:\d{2})?/.exec(ts);
  if (!m) return ts;
  return withDate ? `${m[1]} ${m[2]} UTC` : `${m[2]} UTC`;
}

/** <input type="datetime-local"> value (treated as UTC) <-> API timestamp. */
export const toInput = (ts: string) => ts.slice(0, 16);
export const fromInput = (v: string) => (v.length === 16 ? `${v}:00Z` : v);

export const scenarioLabel: Record<string, string> = {
  shared_payment_hub: "Shared payment hub",
  missing_history: "Missing history",
  normal_payments: "Normal payments",
};

export const agentName: Record<string, string> = { l: "L", light: "Light", near: "Near", watari: "Watari" };

export function ratio(r: { num: number; den: number } | undefined): string {
  if (!r) return "—";
  if (r.den === 0) return `n/a (0 samples)`;
  return `${r.num}/${r.den} (${((100 * r.num) / r.den).toFixed(1)}%)`;
}
