import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion, MotionConfig } from "motion/react";
import { api, newKey } from "../api/client";
import type { GraphEdge } from "../api/types";
import { CaseNav } from "../components/CaseNav";
import { EventLog } from "../components/EventLog";
import { PassportScanner } from "../components/PassportScanner";
import { RecordDrawer } from "../components/RecordDrawer";
import { TransferGraph } from "../components/TransferGraph";
import { Badge, Button, Empty, ErrorBox, Field, inputCls, Loading, Panel } from "../components/ui";
import { fromInput, toInput, txu, utc } from "../lib/format";
import { useCase, useSelection } from "../lib/useCase";
import { useRunEvents } from "../lib/useRunEvents";

export default function Inspector() {
  const { caseId, owner, kase, cases, runs, notFound } = useCase();
  const sel = useSelection();
  const qc = useQueryClient();
  const version = kase?.current_version ?? 1;

  const [wallet, setWallet] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [scopeOnly, setScopeOnly] = useState(true);
  const [view, setView] = useState<"graph" | "table">("graph");
  const [key, setKey] = useState(newKey);

  useEffect(() => {
    if (kase && !wallet) {
      const s = kase.latest_run?.scope ?? kase.suggested_scope;
      setWallet(s.wallet); setStart(toInput(s.start_utc)); setEnd(toInput(s.end_utc));
    }
  }, [kase, wallet]);

  const graph = useQuery({
    queryKey: [owner, "case", caseId, "v", version, "graph"],
    queryFn: ({ signal }) => api.graph(caseId, version, signal),
    enabled: !!kase,
  });

  const runId = sel.runParam ?? runs.data?.[0]?.run_id ?? null;
  const run = runs.data?.find((r) => r.run_id === runId) ?? null;
  const { events, status: liveStatus } = useRunEvents(caseId, runId);
  const findings = useQuery({
    queryKey: [owner, "case", caseId, "run", runId, "findings"],
    queryFn: ({ signal }) => api.findings(caseId, runId!, signal),
    enabled: !!runId && (liveStatus ?? run?.status) === "completed",
  });

  const investigate = useMutation({
    mutationFn: () => api.investigate(caseId, { wallet, start_utc: fromInput(start), end_utc: fromInput(end), expected_version: version }, key),
    onSuccess: (r) => {
      setKey(newKey());
      sel.setRun(r.run_id);
      qc.invalidateQueries({ queryKey: [owner, "case", caseId, "runs"] });
      qc.invalidateQueries({ queryKey: [owner, "cases"] });
    },
  });

  useEffect(() => {
    if (liveStatus === "completed" || liveStatus === "failed") {
      qc.invalidateQueries({ queryKey: [owner, "case", caseId, "runs"] });
      qc.invalidateQueries({ queryKey: [owner, "cases"] });
    }
  }, [liveStatus, owner, caseId, qc]);

  const edges: GraphEdge[] = useMemo(() => {
    const all = graph.data?.edges ?? [];
    const s = fromInput(start), e = fromInput(end);
    const inWindow = (x: GraphEdge) => (!scopeOnly || (x.timestamp_utc >= s && x.timestamp_utc <= e));
    if (!scopeOnly) return all;
    // Scope view: transfers in the UTC window that are reachable from (or reach) the wallet within the window.
    const win = all.filter(inWindow);
    const keep = new Set<string>([wallet]);
    for (let i = 0; i < 3; i++) win.forEach((x) => { if (keep.has(x.source) || keep.has(x.target)) { keep.add(x.source); keep.add(x.target); } });
    return win.filter((x) => keep.has(x.source) && keep.has(x.target));
  }, [graph.data, start, end, scopeOnly, wallet]);

  const [cursor, setCursor] = useState(Number.MAX_SAFE_INTEGER);
  const [playing, setPlaying] = useState(false);
  const visible = Math.min(cursor, edges.length);
  useEffect(() => { setCursor(Number.MAX_SAFE_INTEGER); setPlaying(false); }, [edges]);
  useEffect(() => {
    if (!playing) return;
    if (visible >= edges.length) { setPlaying(false); return; }
    const t = setTimeout(() => setCursor(visible + 1), 700);
    return () => clearTimeout(t);
  }, [playing, visible, edges.length]);

  if (notFound) return <Empty title="Case not found">It does not exist or belongs to another analyst. <Link className="text-cyan-300 underline" to="/cases">Back to Mission Control</Link></Empty>;
  if (cases.isLoading || !kase) return cases.error ? <ErrorBox error={cases.error} /> : <Loading label="Opening case" />;

  const status = liveStatus ?? run?.status;
  const paths = findings.data?.findings.flatMap((f) => f.paths.map((p) => ({ finding: f.finding_id, p }))) ?? [];
  const wallets = [...new Set((graph.data?.nodes ?? []).map((n) => n.id))].sort();
  const current = visible > 0 && visible <= edges.length ? edges[visible - 1] : null;

  return (
    <MotionConfig reducedMotion="user">
      <CaseNav kase={kase} query={sel.query} />
      <p className="mb-3 max-w-4xl text-sm text-coal-300">{kase.brief}</p>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="min-w-0 space-y-3">
          {/* Scope controls above the graph */}
          <form className="hud flex flex-wrap items-end gap-3 px-4 py-3" onSubmit={(e) => { e.preventDefault(); investigate.mutate(); }} aria-label="Investigation scope">
            <Field label="Wallet">
              <select className={`${inputCls} mono w-32`} value={wallet} onChange={(e) => { setWallet(e.target.value); setKey(newKey()); }}>
                {wallets.map((w) => <option key={w} value={w}>{w}</option>)}
              </select>
            </Field>
            <Field label="Start (UTC)"><input className={`${inputCls} mono`} type="datetime-local" value={start} onChange={(e) => { setStart(e.target.value); setKey(newKey()); }} required /></Field>
            <Field label="End (UTC)"><input className={`${inputCls} mono`} type="datetime-local" value={end} onChange={(e) => { setEnd(e.target.value); setKey(newKey()); }} required /></Field>
            <div className="text-xs text-coal-400">Max window 168 h · 3 hops · 100 paths<br />pinned to dataset <span className="mono text-coal-200">v{version}</span></div>
            <Button type="submit" disabled={investigate.isPending || status === "running" || status === "queued"}>
              {status === "running" || status === "queued" ? "Run in progress…" : investigate.isPending ? "Starting…" : "Investigate"}
            </Button>
            {investigate.error && <div className="w-full"><ErrorBox error={investigate.error} /></div>}
          </form>

          <Panel
            title={<span>Transfer graph <span className="mono text-xs text-coal-400">· {edges.length} transfer{edges.length === 1 ? "" : "s"} · v{version}</span></span>}
            className="hud !rounded-none"
            actions={
              <>
                <label className="flex items-center gap-1.5 text-xs text-coal-300"><input type="checkbox" checked={scopeOnly} onChange={(e) => setScopeOnly(e.target.checked)} /> Scope only</label>
                <div role="group" aria-label="View" className="flex">
                  {(["graph", "table"] as const).map((v) => (
                    <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}
                      className={`border border-coal-600 px-2 py-0.5 text-xs capitalize ${view === v ? "bg-cyan-600/20 text-cyan-300" : "text-coal-300"}`}>{v}</button>
                  ))}
                </div>
              </>
            }
          >
            {graph.isLoading && <Loading label="Loading graph" />}
            {graph.error && <ErrorBox error={graph.error} />}
            {graph.data && edges.length === 0 && <Empty title="No transfers in this scope">Widen the UTC window or choose another wallet.</Empty>}
            {graph.data && edges.length > 0 && (view === "graph" ? (
              <div className="h-[min(62vh,620px)]">
                <TransferGraph edges={edges} focusWallet={wallet} visibleUntil={visible} selected={sel.selected}
                  onSelectEdge={(id) => sel.set([id])} onSelectWallet={(w) => setWallet(w)} />
              </div>
            ) : (
              <div className="max-h-[62vh] overflow-auto">
                <table className="w-full text-left text-sm">
                  <caption className="sr-only">Transfers in view, ordered by UTC time</caption>
                  <thead className="sticky top-0 bg-coal-850 text-xs text-coal-400"><tr><th className="py-1 pr-3">ID</th><th className="pr-3">From → To</th><th className="pr-3 text-right">Amount</th><th className="pr-3">UTC</th><th>Parallel #</th></tr></thead>
                  <tbody>
                    {edges.map((e, i) => (
                      <tr key={e.id} aria-selected={sel.selected.has(e.id)} className={`border-t border-coal-800 ${sel.selected.has(e.id) ? "bg-cyan-600/15" : ""} ${i >= visible ? "opacity-40" : ""}`}>
                        <td className="py-1 pr-3"><button className="mono text-crimson-300 hover:text-cyan-300" onClick={() => sel.toggle(e.id)}>{e.id}</button></td>
                        <td className="mono pr-3">{e.source} → {e.target}</td>
                        <td className="mono pr-3 text-right">{txu(e.amount_minor)}</td>
                        <td className="mono pr-3">{utc(e.timestamp_utc)}</td>
                        <td className="mono">{e.parallel_index}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}

            {/* Keyboard-operable replay timeline below the graph */}
            {edges.length > 0 && (
              <div className="mt-3 flex flex-wrap items-center gap-3 border-t border-coal-700 pt-3" aria-label="Replay timeline">
                <Button type="button" variant="ghost" onClick={() => { if (visible >= edges.length) setCursor(0); setPlaying((p) => !p); }}>{playing ? "Pause" : "Replay"}</Button>
                <Button type="button" variant="ghost" onClick={() => setCursor(Math.max(0, visible - 1))} aria-label="Step back">◀</Button>
                <Button type="button" variant="ghost" onClick={() => setCursor(Math.min(edges.length, visible + 1))} aria-label="Step forward">▶</Button>
                <label className="flex min-w-[220px] flex-1 items-center gap-2 text-xs text-coal-400">
                  <span className="sr-only">Transfers shown</span>
                  <input type="range" min={0} max={edges.length} value={visible} onChange={(e) => { setPlaying(false); setCursor(Number(e.target.value)); }} className="w-full accent-cyan-400"
                    aria-valuetext={current ? `${visible} of ${edges.length}: ${current.id} at ${utc(current.timestamp_utc)}` : `${visible} of ${edges.length}`} />
                </label>
                <span className="mono text-xs text-coal-300" aria-live="polite">{visible}/{edges.length}{current ? ` · ${current.id} · ${utc(current.timestamp_utc)}` : ""}</span>
              </div>
            )}
          </Panel>

          <Panel title="Run" actions={run && <Link className="text-xs text-cyan-300 underline" to={`/cases/${caseId}/runs/${run.run_id}`}>Full run detail & passport stamps</Link>}>
            {runs.data && runs.data.length > 0 ? (
              <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
                <label className="flex items-center gap-2">Run
                  <select className={`${inputCls} mono w-auto`} value={runId ?? ""} onChange={(e) => sel.setRun(e.target.value)}>
                    {runs.data.map((r) => <option key={r.run_id} value={r.run_id}>{r.run_id} · v{r.dataset_version} · {r.status}{r.trigger !== "analyst" ? ` · ${r.trigger}` : ""}</option>)}
                  </select>
                </label>
                {status && <Badge value={status} />}
                {run?.retry_count ? <span className="text-xs text-amber-400">retries: {run.retry_count}</span> : null}
                {run?.error_code && <span className="mono text-xs text-crimson-300">{run.error_code}</span>}
              </div>
            ) : <p className="mb-2 text-sm text-coal-400">No runs yet for this case.</p>}
            <div className="max-h-72 overflow-auto"><EventLog events={events} onOpen={(id) => sel.set([id])} max={60} /></div>
          </Panel>
        </div>

        {/* Contextual evidence drawer alongside the graph */}
        <div className="space-y-3">
          <motion.div layout>
            <RecordDrawer caseId={caseId} version={run?.dataset_version ?? version} ids={[...sel.selected]} onClose={sel.selected.size ? () => sel.set([]) : undefined} />
          </motion.div>
          <Panel title="Traced paths" actions={findings.data && <span className="text-xs text-coal-400">{findings.data.findings.length} finding(s)</span>}>
            {!runId && <p className="text-sm text-coal-400">Investigate to trace time-ordered paths.</p>}
            {runId && status !== "completed" && <p className="text-sm text-coal-400">{status === "failed" ? "Run failed: no verified paths." : "Waiting for the run to complete…"}</p>}
            {findings.data && paths.length === 0 && <p className="text-sm text-coal-400">No cited path in this run’s findings.</p>}
            <ul className="space-y-1">
              {paths.map(({ finding, p }, i) => {
                const active = p.every((id) => sel.selected.has(id)) && sel.selected.size === p.length;
                return (
                  <li key={i}>
                    <button type="button" onClick={() => sel.set(p)} aria-pressed={active}
                      className={`mono w-full rounded-sm border px-2 py-1 text-left text-xs ${active ? "border-cyan-400 bg-cyan-600/15 text-cyan-300" : "border-coal-700 text-coal-300 hover:border-cyan-400"}`}>
                      {finding}: {p.join(" → ")}
                    </button>
                  </li>
                );
              })}
            </ul>
            {findings.data && findings.data.findings.length > 0 && (
              <Link className="mt-2 inline-block text-xs text-cyan-300 underline" to={`/cases/${caseId}/findings${sel.query}`}>Open findings with sources</Link>
            )}
          </Panel>
          <Panel title="Passport scanner"><PassportScanner compact /></Panel>
        </div>
      </div>
    </MotionConfig>
  );
}
