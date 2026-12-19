import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Finding } from "../api/types";
import { AgentEmblem } from "../components/AgentEmblem";
import { CaseNav } from "../components/CaseNav";
import { RecordDrawer } from "../components/RecordDrawer";
import { Badge, Empty, ErrorBox, inputCls, Loading, Panel, RecordChip } from "../components/ui";
import { agentName } from "../lib/format";
import { useCase, useSelection } from "../lib/useCase";

export default function Findings() {
  const { caseId, owner, kase, cases, runs, notFound } = useCase();
  const sel = useSelection();
  const completed = (runs.data ?? []).filter((r) => r.status === "completed");
  const runId = sel.runParam && completed.some((r) => r.run_id === sel.runParam) ? sel.runParam : completed[0]?.run_id;
  const q = useQuery({
    queryKey: [owner, "case", caseId, "run", runId, "findings"],
    queryFn: ({ signal }) => api.findings(caseId, runId!, signal),
    enabled: !!runId,
    staleTime: Infinity,
  });

  if (notFound) return <Empty title="Case not found">It does not exist or belongs to another analyst.</Empty>;
  if (cases.isLoading || !kase) return cases.error ? <ErrorBox error={cases.error} /> : <Loading />;

  return (
    <div>
      <CaseNav kase={kase} query={sel.query} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="min-w-0 space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <label className="flex items-center gap-2">Completed run
              <select className={`${inputCls} mono w-auto`} value={runId ?? ""} onChange={(e) => sel.setRun(e.target.value)} disabled={!completed.length}>
                {completed.map((r) => <option key={r.run_id} value={r.run_id}>{r.run_id} · dataset v{r.dataset_version}</option>)}
              </select>
            </label>
            {runId && <Link className="text-cyan-300 underline" to={`/cases/${caseId}/runs/${runId}`}>Run events & stamps</Link>}
          </div>
          {!completed.length && <Empty title="No completed run yet">Start an investigation from the <Link className="text-cyan-300 underline" to={`/cases/${caseId}`}>Inspector</Link>.</Empty>}
          {q.isLoading && <Loading />}
          {q.error && <ErrorBox error={q.error} />}
          {q.data && q.data.findings.length === 0 && <Empty title="No review-worthy pattern">The verified run produced no claims for this scope.</Empty>}
          {q.data?.findings.map((f) => <FindingCard key={f.finding_id} f={f} selected={sel.selected} onOpen={(id) => sel.set([id])} />)}
        </div>
        <div className="xl:sticky xl:top-4 xl:self-start">
          {/* Citations resolve against the finding's own dataset version, so historical runs show historical records. */}
          <RecordDrawer caseId={caseId} version={q.data?.dataset_version ?? kase.current_version} ids={[...sel.selected]} onClose={sel.selected.size ? () => sel.set([]) : undefined} />
        </div>
      </div>
    </div>
  );
}

export function FindingCard({ f, selected, onOpen }: { f: Finding; selected?: Set<string>; onOpen?: (id: string) => void }) {
  return (
    <Panel title={<span className="flex items-center gap-2"><span className="mono">{f.finding_id}</span><Badge value={f.status} /><span className="mono text-xs text-coal-400">dataset v{f.dataset_version}</span></span>}>
      <p className="font-serif text-lg leading-snug text-ivory-100">{f.claim}</p>
      <div className="mt-2 flex flex-wrap items-center gap-1.5 text-sm">
        <span className="text-coal-400">Sources:</span>
        {f.record_ids.map((id) => <RecordChip key={id} id={id} onOpen={onOpen} active={selected?.has(id)} />)}
      </div>

      <h3 className="mt-4 text-sm font-semibold text-coal-200">Alternative explanations</h3>
      {f.alternatives.length === 0 && <p className="text-sm text-coal-400">None recorded (baseline output).</p>}
      <ul className="mt-1 space-y-2">
        {f.alternatives.map((a) => (
          <li key={a.alternative_id} className="rounded-sm border border-coal-700 p-2.5 text-sm">
            <div className="flex flex-wrap items-center gap-2"><span className="mono text-xs text-coal-400">{a.alternative_id}</span><span className="text-coal-200">{a.claim}</span><Badge value={a.status} /></div>
            <p className="mt-1 text-coal-400">{a.rationale}</p>
            <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-coal-400">
              {a.record_ids.length > 0 && <span>Cites {a.record_ids.map((id) => <RecordChip key={id} id={id} onOpen={onOpen} />)}</span>}
              {a.supporting_ids.length > 0 && <span>Supporting {a.supporting_ids.map((id) => <RecordChip key={id} id={id} onOpen={onOpen} />)}</span>}
              {a.contradicting_ids.length > 0 && <span>Contradicting {a.contradicting_ids.map((id) => <RecordChip key={id} id={id} onOpen={onOpen} />)}</span>}
            </div>
            <p className="mt-1 text-xs text-coal-300"><span className="text-coal-400">Would distinguish:</span> {a.distinguishing_evidence}</p>
            {a.reference_ids && a.reference_ids.length > 0 && (
              <div className="mt-1.5 rounded-sm border border-dashed border-cyan-700/50 px-2 py-1.5 text-xs text-coal-300">
                <span className="text-cyan-300">Public guidance</span> {a.reference_ids.map((id) => <RecordChip key={id} id={id} onOpen={onOpen} />)}
                <span className="text-coal-400"> (general, via Olostep; informs what to look for, never counted as support)</span>
                {a.reference_guidance && a.reference_guidance.length > 0 && (
                  <ul className="mt-1 list-disc pl-4">{a.reference_guidance.map((g) => <li key={g}>{g}</li>)}</ul>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>

      <h3 className="mt-4 text-sm font-semibold text-coal-200">Uncertainty</h3>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-sm text-coal-300">{f.uncertainty.map((u) => <li key={u}>{u}</li>)}</ul>

      {Object.keys(f.checks).length > 0 && (
        <>
          <h3 className="mt-4 text-sm font-semibold text-coal-200">Independent verification (Near)</h3>
          <ul className="mt-1 flex flex-wrap gap-1.5">{Object.entries(f.checks).map(([k, v]) => <li key={k}><Badge value={v ? "completed" : "failed"} label={`${k} ${v ? "✓" : "✗"}`} /></li>)}</ul>
        </>
      )}

      <h3 className="mt-4 text-sm font-semibold text-coal-200">Contributors</h3>
      <ul className="mt-1 grid gap-1.5 sm:grid-cols-2">
        {f.provenance.map((p) => (
          <li key={p.agent} className="flex items-center gap-2 text-sm">
            <AgentEmblem agent={p.agent} size={26} title={agentName[p.agent]} />
            <span><Link className="text-cyan-300 hover:underline" to={`/agents/${p.agent}`}>{agentName[p.agent]}</Link> <span className="mono text-xs text-coal-400">{p.passport_id} r{p.revision}</span><br /><span className="text-xs text-coal-400">{p.action}</span></span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
