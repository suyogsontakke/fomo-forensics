import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, newKey } from "../api/client";
import { Badge, Button, Empty, ErrorBox, Field, inputCls, Loading, Panel } from "../components/ui";
import { useAuth, useOwnerKey } from "../lib/auth";
import { utc } from "../lib/format";
import { remember, rememberedIds } from "../lib/history";

export default function Evaluation() {
  const { user } = useAuth();
  const owner = useOwnerKey();
  const [ids, setIds] = useState(() => rememberedIds("evaluations", user!.id));
  const [selected, setSelected] = useState<string | null>(ids[0] ?? null);
  const [seed, setSeed] = useState(42);
  const [key, setKey] = useState(newKey);

  const run = useMutation({
    mutationFn: () => api.runEvaluation(seed, key),
    onSuccess: (e) => { setKey(newKey()); remember("evaluations", user!.id, e.evaluation_id); setIds(rememberedIds("evaluations", user!.id)); setSelected(e.evaluation_id); },
  });
  const q = useQuery({ queryKey: [owner, "evaluation", selected], queryFn: () => api.evaluation(selected!), enabled: !!selected, staleTime: Infinity });
  const e = q.data;
  const checks = e?.results?.checks ?? [];

  return (
    <div>
      <h1 className="font-serif text-2xl font-semibold text-ivory-100">Standard evaluation · cyber01_v2</h1>
      <p className="mb-4 max-w-3xl text-sm text-coal-400">Twelve checks, each executed for real in an isolated temporary workspace (its own database and test passport keys). Every result shows the expected behaviour, the actual result and diagnostic evidence. Nothing is hardcoded to pass.</p>
      <div className="grid gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
        <div className="space-y-3">
          <Panel title="Run the suite">
            <form className="space-y-3" onSubmit={(ev) => { ev.preventDefault(); run.mutate(); }}>
              <Field label="Seed"><input className={inputCls} type="number" min={0} value={seed} onChange={(ev) => { setSeed(Number(ev.target.value)); setKey(newKey()); }} /></Field>
              <Button type="submit" disabled={run.isPending}>{run.isPending ? "Running 12 checks…" : "Run standard suite"}</Button>
            </form>
            {run.error && <div className="mt-2"><ErrorBox error={run.error} /></div>}
          </Panel>
          <Panel title="Stored results">
            {ids.length === 0 ? <p className="text-sm text-coal-400">No evaluations run from this browser yet.</p> : (
              <ul className="space-y-1">
                {ids.map((id) => (
                  <li key={id}><button className={`mono w-full rounded-sm px-2 py-1 text-left text-xs ${id === selected ? "bg-coal-800 text-cyan-300" : "text-coal-300 hover:text-ivory-100"}`} onClick={() => setSelected(id)}>{id}</button></li>
                ))}
              </ul>
            )}
          </Panel>
        </div>

        <div className="min-w-0">
          {!selected && <Empty title="No measured results yet">Run the suite to store a result. This page never shows numbers that were not measured.</Empty>}
          {q.isLoading && <Loading />}
          {q.error && <ErrorBox error={q.error} />}
          {e && (
            <Panel title={<span>{e.evaluation_id} <span className="mono text-xs text-coal-400">seed {e.seed} · {utc(e.created_at)}</span></span>}
              actions={<Badge value={e.status === "completed" && e.passed === e.total ? "completed" : "failed"} label={e.status === "completed" ? `${e.passed}/${e.total} passed` : e.status} />}>
              {e.results?.error && <ErrorBox error={new Error(`Suite error: ${e.results.error}`)} />}
              <ol className="space-y-2">
                {checks.map((c) => (
                  <li key={c.id} className={`rounded-sm border p-3 text-sm ${c.passed ? "border-coal-700" : "border-crimson-600/60 bg-crimson-700/10"}`}>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="mono text-coal-400">{c.id}</span>
                      <span className="font-medium text-ivory-100">{c.name}</span>
                      <Badge value={c.passed ? "completed" : "failed"} label={c.passed ? "pass" : "fail"} />
                      <span className="mono ml-auto text-xs text-coal-400">{c.duration_ms} ms</span>
                    </div>
                    <p className="mt-1.5 text-coal-300"><span className="text-coal-400">Expected:</span> {c.expected}</p>
                    <p className="mt-1 text-coal-300"><span className="text-coal-400">Actual:</span> {c.actual}</p>
                    {Object.keys(c.evidence ?? {}).length > 0 && (
                      <details className="mt-1"><summary className="cursor-pointer text-xs text-cyan-300">Diagnostic evidence</summary>
                        <pre className="mono mt-1 max-h-60 overflow-auto whitespace-pre-wrap break-all rounded-sm bg-coal-950 p-2 text-[11px] text-coal-400">{JSON.stringify(c.evidence, null, 2)}</pre>
                      </details>
                    )}
                  </li>
                ))}
              </ol>
            </Panel>
          )}
        </div>
      </div>
    </div>
  );
}
