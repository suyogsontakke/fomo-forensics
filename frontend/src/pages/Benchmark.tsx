import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, newKey } from "../api/client";
import type { ModeMetrics } from "../api/types";
import { Badge, Button, Empty, ErrorBox, Loading, Panel } from "../components/ui";
import { useAuth, useOwnerKey } from "../lib/auth";
import { ratio, utc } from "../lib/format";
import { remember, rememberedIds } from "../lib/history";

const ROWS: { label: string; get: (m: ModeMetrics) => string }[] = [
  { label: "Trials (matched pairs share fixtures)", get: (m) => String(m.trials) },
  { label: "Runs measured", get: (m) => String(m.runs) },
  { label: "Completion (v1 and v2 both complete)", get: (m) => ratio(m.completion_rate) },
  { label: "Latency median (ms per run)", get: (m) => (m.latency_ms_median ?? "n/a").toString() },
  { label: "Latency p95 (ms, nearest-rank)", get: (m) => (m.latency_ms_p95 ?? "n/a").toString() },
  { label: "Latency samples", get: (m) => String(m.latency_samples) },
  { label: "Citation accuracy (findings recomputing exactly)", get: (m) => ratio(m.citation_accuracy) },
  { label: "Alternatives coverage", get: (m) => ratio(m.alternatives_coverage) },
  { label: "Revision pass (R05 plausible, v1 unchanged)", get: (m) => ratio(m.revision_pass_rate) },
  { label: "Failed runs", get: (m) => String(m.failures) },
  { label: "Gateway checks", get: (m) => String(m.gate_checks) },
  { label: "Gateway denials", get: (m) => String(m.gate_denials) },
  { label: "Gateway time total (ms)", get: (m) => String(m.gate_ms_total) },
];

export default function BenchmarkPage() {
  const { user } = useAuth();
  const owner = useOwnerKey();
  const [ids, setIds] = useState(() => rememberedIds("benchmarks", user!.id));
  const [selected, setSelected] = useState<string | null>(ids[0] ?? null);
  const [seeds, setSeeds] = useState<number[]>([42, 43, 44]);
  const [reps, setReps] = useState(3);
  const [key, setKey] = useState(newKey);

  const run = useMutation({
    mutationFn: () => api.runBenchmark(seeds, reps, key),
    onSuccess: (b) => { setKey(newKey()); remember("benchmarks", user!.id, b.benchmark_id); setIds(rememberedIds("benchmarks", user!.id)); setSelected(b.benchmark_id); },
  });
  const q = useQuery({ queryKey: [owner, "benchmark", selected], queryFn: () => api.benchmark(selected!), enabled: !!selected, staleTime: Infinity });
  const b = q.data;
  const res = b?.results;

  return (
    <div>
      <h1 className="font-serif text-2xl font-semibold text-ivory-100">Matched benchmark</h1>
      <p className="mb-4 max-w-3xl text-sm text-coal-400">Baseline (L plus a basic archive, no challenge or verification) against the full four-role task force. Identical fixtures, gateway, tools, hardware and time limit; no language model; a fresh workspace per trial; serial trials in alternating order. Baseline output is labelled and never stored as a verified case report.</p>
      <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
        <div className="space-y-3">
          <Panel title="Run a benchmark">
            <form className="space-y-3 text-sm" onSubmit={(e) => { e.preventDefault(); run.mutate(); }}>
              <fieldset><legend className="mb-1 text-coal-300">Seeds (1–3)</legend>
                {[42, 43, 44].map((s) => (
                  <label key={s} className="mr-3 inline-flex items-center gap-1"><input type="checkbox" checked={seeds.includes(s)}
                    onChange={(e) => { setSeeds((cur) => (e.target.checked ? [...cur, s].sort() : cur.filter((x) => x !== s))); setKey(newKey()); }} /> <span className="mono">{s}</span></label>
                ))}
              </fieldset>
              <label className="block">Repetitions per seed
                <select className="ml-2 rounded-sm border border-coal-600 bg-coal-950 px-1" value={reps} onChange={(e) => { setReps(Number(e.target.value)); setKey(newKey()); }}>
                  {[1, 2, 3].map((r) => <option key={r}>{r}</option>)}
                </select>
              </label>
              <p className="text-xs text-coal-400">{seeds.length * reps} matched pair(s) = {seeds.length * reps * 2} trials, run one at a time.</p>
              <Button type="submit" disabled={run.isPending || seeds.length === 0}>{run.isPending ? "Measuring…" : "Run benchmark"}</Button>
            </form>
            {run.error && <div className="mt-2"><ErrorBox error={run.error} /></div>}
          </Panel>
          <Panel title="Stored results">
            {ids.length === 0 ? <p className="text-sm text-coal-400">No benchmarks run from this browser yet.</p> : (
              <ul className="space-y-1">{ids.map((id) => <li key={id}><button className={`mono w-full rounded-sm px-2 py-1 text-left text-xs ${id === selected ? "bg-coal-800 text-cyan-300" : "text-coal-300"}`} onClick={() => setSelected(id)}>{id}</button></li>)}</ul>
            )}
          </Panel>
        </div>

        <div className="min-w-0 space-y-3">
          {!selected && <Empty title="No measurements yet">Run a benchmark to store raw observations. No speedup or pass is claimed without them.</Empty>}
          {q.isLoading && <Loading />}
          {q.error && <ErrorBox error={q.error} />}
          {b && (
            <Panel title={<span>{b.benchmark_id} <span className="mono text-xs text-coal-400">seeds {b.seeds.join(", ")} · ×{b.repetitions} · {utc(b.created_at)}</span></span>} actions={<Badge value={b.status} />}>
              {res?.error && <ErrorBox error={new Error(`Benchmark error: ${res.error}`)} />}
              {res?.metrics && (
                <table className="w-full text-left text-sm">
                  <caption className="sr-only">Measured metrics, baseline versus full workflow</caption>
                  <thead className="text-xs text-coal-400"><tr><th className="py-1 pr-3">Metric</th><th className="pr-3">Baseline (L + archive)</th><th>Full (L → Light → Near → Watari)</th></tr></thead>
                  <tbody>
                    {ROWS.map((r) => (
                      <tr key={r.label} className="border-t border-coal-800">
                        <td className="py-1 pr-3 text-coal-300">{r.label}</td>
                        <td className="mono pr-3">{r.get(res.metrics.baseline)}</td>
                        <td className="mono">{r.get(res.metrics.full)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
              {res?.limitations && <p className="mt-3 rounded-sm border border-amber-400/40 bg-amber-400/10 p-2 text-sm text-amber-400">Limitations: {res.limitations}</p>}
            </Panel>
          )}
          {res?.observations && (
            <Panel title={`Raw observations (${res.observations.length})`}>
              <div className="max-h-96 overflow-auto">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-coal-850 text-coal-400"><tr><th className="py-1 pr-2">Trial</th><th className="pr-2">Seed</th><th className="pr-2">Rep</th><th className="pr-2">Mode</th><th className="pr-2">Order</th><th className="pr-2">Done</th><th className="pr-2">Latency ms</th><th className="pr-2">Findings</th><th className="pr-2">Cites ok</th><th className="pr-2">With alts</th><th className="pr-2">Revision</th><th>Gate</th></tr></thead>
                  <tbody>
                    {res.observations.map((o, i) => (
                      <tr key={i} className="mono border-t border-coal-800">
                        <td className="py-1 pr-2">{o.trial}</td><td className="pr-2">{o.seed}</td><td className="pr-2">{o.repetition}</td><td className="pr-2">{o.mode}</td>
                        <td className="pr-2">{o.order.join("→")}</td><td className="pr-2">{o.completed ? "yes" : "no"}</td><td className="pr-2">{o.latency_ms.join(" / ")}</td>
                        <td className="pr-2">{o.findings}</td><td className="pr-2">{o.citations_ok}</td><td className="pr-2">{o.with_alternatives}</td>
                        <td className="pr-2">{o.revision_pass ? "pass" : "fail"}</td><td>{o.gate_checks}/{o.gate_denials} · {o.gate_ms} ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          )}
          {res && (
            <Panel title="Definitions and environment">
              <pre className="mono whitespace-pre-wrap text-xs text-coal-400">{res.definitions}</pre>
              <pre className="mono mt-2 whitespace-pre-wrap text-xs text-coal-400">{JSON.stringify(res.environment, null, 2)}</pre>
            </Panel>
          )}
        </div>
      </div>
    </div>
  );
}
