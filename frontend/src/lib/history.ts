// The 25 operations have no "list evaluations/benchmarks" endpoint, so the browser remembers the IDs it created
// (IDs only, per analyst; never tokens or results). Results are always re-fetched from the server.
const keyFor = (kind: string, user: number) => `fomo:${kind}:u${user}`;

export function rememberedIds(kind: "evaluations" | "benchmarks", user: number): string[] {
  try { return JSON.parse(localStorage.getItem(keyFor(kind, user)) ?? "[]") as string[]; } catch { return []; }
}

export function remember(kind: "evaluations" | "benchmarks", user: number, id: string): void {
  const list = [id, ...rememberedIds(kind, user).filter((x) => x !== id)].slice(0, 20);
  localStorage.setItem(keyFor(kind, user), JSON.stringify(list));
}
