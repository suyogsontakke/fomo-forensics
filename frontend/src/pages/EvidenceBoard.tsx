import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Background, Controls, Handle, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { api, newKey } from "../api/client";
import type { Finding, FindingsPayload, RunSummary } from "../api/types";
import { CaseNav } from "../components/CaseNav";
import { RecordDrawer } from "../components/RecordDrawer";
import { Badge, Button, Empty, ErrorBox, Loading, Panel, RecordChip } from "../components/ui";
import { useCase, useSelection } from "../lib/useCase";
import { useRunEvents } from "../lib/useRunEvents";

type CardData = { kind: "record" | "claim" | "alt" | "reference"; title: string; body?: string; status?: string; isNew?: boolean };

function Card({ data }: NodeProps<Node<CardData>>) {
  const tone = data.kind === "claim" ? "border-ink/50" : data.kind === "alt" ? "border-amber-400/70"
    : data.kind === "reference" ? "border-dashed border-cyan-700/70" : data.isNew ? "border-crimson-600" : "border-ink/20";
  return (
    <div className={`dossier w-[230px] rounded-sm border-2 px-3 py-2 text-xs ${tone}`} style={{ transform: data.kind === "record" ? "rotate(-0.6deg)" : undefined }}>
      <Handle type="target" position={Position.Left} className="!bg-crimson-600" />
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className={`mono font-semibold ${data.kind === "reference" ? "text-cyan-800" : "text-crimson-700"}`}>{data.title}</span>
        {data.kind === "reference" && <span className="rounded-sm bg-cyan-900/15 px-1 text-[10px] uppercase text-cyan-900">public guidance</span>}
        {data.status && <span className="rounded-sm bg-ink/10 px-1 text-[10px] uppercase">{data.status.replaceAll("_", " ")}</span>}
        {data.isNew && <span className="rounded-sm bg-crimson-600 px-1 text-[10px] uppercase text-ivory-50">new in this version</span>}
      </div>
      {data.body && <p className="leading-snug text-ink">{data.body}</p>}
      <Handle type="source" position={Position.Right} className="!bg-crimson-600" />
    </div>
  );
}
const nodeTypes = { card: Card };

const isRef = (a: Finding["alternatives"][number], id: string) => (a.reference_ids ?? []).includes(id);

function board(f: Finding, newIds: Set<string>, recordText: Map<string, string>): { nodes: Node<CardData>[]; edges: Edge[] } {
  const nodes: Node<CardData>[] = [];
  const edges: Edge[] = [];
  const thread = { stroke: "#9a2f35", strokeWidth: 2 };
  f.record_ids.forEach((id, i) => {
    nodes.push({ id: `r-${id}`, type: "card", position: { x: 0, y: i * 92 }, data: { kind: "record", title: id, body: recordText.get(id) } });
    edges.push({ id: `e-${id}`, source: `r-${id}`, target: "claim", style: thread });
  });
  const midY = Math.max(0, (f.record_ids.length - 1) * 46);
  nodes.push({ id: "claim", type: "card", position: { x: 320, y: midY }, data: { kind: "claim", title: f.finding_id, body: f.claim, status: f.status } });
  const altCited = new Set<string>();
  f.alternatives.forEach((a, i) => {
    const y = i * 150;
    nodes.push({ id: `a-${a.alternative_id}`, type: "card", position: { x: 640, y }, data: { kind: "alt", title: `${a.alternative_id} · alternative`, body: a.claim, status: a.status } });
    edges.push({ id: `ea-${a.alternative_id}`, source: "claim", target: `a-${a.alternative_id}`, style: { ...thread, strokeDasharray: "6 4" } });
    a.record_ids.filter((id) => !f.record_ids.includes(id)).forEach((id, j) => {
      if (!altCited.has(id)) {
        altCited.add(id);
        nodes.push({ id: `r-${id}`, type: "card", position: { x: 960, y: y + j * 92 }, data: { kind: isRef(a, id) ? "reference" : "record", title: id, body: recordText.get(id), isNew: newIds.has(id) } });
      }
      // Public guidance hangs off the alternative on a cyan dotted thread: cited, never support.
      edges.push({ id: `ear-${a.alternative_id}-${id}`, source: `a-${a.alternative_id}`, target: `r-${id}`,
        style: isRef(a, id) ? { stroke: "#2b7f8c", strokeWidth: 2, strokeDasharray: "2 4" } : thread, animated: newIds.has(id) });
    });
  });
  return { nodes, edges };
}

export default function EvidenceBoard() {
  const { caseId, owner, kase, cases, runs, notFound } = useCase();
  const sel = useSelection();
  const qc = useQueryClient();
  const [key, setKey] = useState(newKey);
  const [findingIdx, setFindingIdx] = useState(0);

  const completed = (runs.data ?? []).filter((r) => r.status === "completed");
  const version = kase?.current_version ?? 1;
  const current: RunSummary | undefined = completed.find((r) => r.dataset_version === version);
  const previous: RunSummary | undefined = completed.find((r) => r.dataset_version < version);
  const pending = (runs.data ?? []).find((r) => r.status === "queued" || r.status === "running");
  const live = useRunEvents(caseId, pending?.run_id ?? null);

  useEffect(() => {
    if (live.status === "completed" || live.status === "failed") qc.invalidateQueries({ queryKey: [owner, "case", caseId, "runs"] });
  }, [live.status, owner, caseId, qc]);

  const fq = (run?: RunSummary) => ({
    queryKey: [owner, "case", caseId, "run", run?.run_id, "findings"],
    queryFn: ({ signal }: { signal: AbortSignal }) => api.findings(caseId, run!.run_id, signal),
    enabled: !!run,
    staleTime: Infinity, // a completed run's findings never change
  });
  const curF = useQuery(fq(current));
  const prevF = useQuery(fq(previous));

  const f = curF.data?.findings[Math.min(findingIdx, (curF.data?.findings.length ?? 1) - 1)];
  const allIds = useMemo(() => [...new Set([...(f?.record_ids ?? []), ...(f?.alternatives.flatMap((a) => a.record_ids) ?? [])])], [f]);
  const recs = useQuery({
    queryKey: [owner, "case", caseId, "v", current?.dataset_version, "records", allIds],
    queryFn: ({ signal }) => api.records(caseId, current!.dataset_version, allIds, signal),
    enabled: !!current && allIds.length > 0,
  });
  const recordText = useMemo(() => {
    const m = new Map<string, string>();
    recs.data?.records.forEach((r) => m.set(r.record_id, r.record_type === "transfer" ? `${r.from_wallet} → ${r.to_wallet} · ${r.amount_display} · ${r.timestamp_utc.slice(11, 16)} UTC` : r.summary));
    return m;
  }, [recs.data]);

  const newIds = useMemo(() => {
    if (!prevF.data || !curF.data) return new Set<string>();
    const before = new Set(prevF.data.findings.flatMap((x) => [...x.record_ids, ...x.alternatives.flatMap((a) => a.record_ids)]));
    return new Set(curF.data.findings.flatMap((x) => [...x.record_ids, ...x.alternatives.flatMap((a) => a.record_ids)]).filter((id) => !before.has(id)));
  }, [prevF.data, curF.data]);

  const flow = useMemo(() => (f ? board(f, newIds, recordText) : null), [f, newIds, recordText]);

  const release = useMutation({
    mutationFn: (fixture: string) => api.releaseEvidence(caseId, fixture, version, key),
    onSuccess: (r) => {
      setKey(newKey());
      if (r.run_id) sel.setRun(r.run_id);
      qc.invalidateQueries({ queryKey: [owner, "cases"] });
      qc.invalidateQueries({ queryKey: [owner, "case", caseId, "runs"] });
    },
  });

  if (notFound) return <Empty title="Case not found">It does not exist or belongs to another analyst.</Empty>;
  if (cases.isLoading || !kase) return cases.error ? <ErrorBox error={cases.error} /> : <Loading label="Opening case" />;

  const unreleased = kase.releasable.filter((r) => !kase.released.includes(r));

  return (
    <div>
      <CaseNav kase={kase} query={sel.query} />
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-4">
          <Panel
            title={<span>Evidence board {current && <span className="mono text-xs text-coal-400">· run {current.run_id} · dataset v{current.dataset_version}</span>}</span>}
            actions={curF.data && curF.data.findings.length > 1 && (
              <select className="rounded-sm border border-coal-600 bg-coal-950 px-1 text-xs" value={findingIdx} onChange={(e) => setFindingIdx(Number(e.target.value))} aria-label="Finding">
                {curF.data.findings.map((x, i) => <option key={x.finding_id} value={i}>{x.finding_id}</option>)}
              </select>
            )}
          >
            {pending && <p className="mb-2 text-sm text-cyan-300" role="status">Run {pending.run_id} ({pending.trigger}) is {live.status ?? pending.status}: {live.events.length} events so far.</p>}
            {!current && !pending && <Empty title="No completed run on this dataset version">Investigate from the <Link className="text-cyan-300 underline" to={`/cases/${caseId}`}>Inspector</Link> first.</Empty>}
            {curF.isLoading && <Loading />}
            {curF.error && <ErrorBox error={curF.error} />}
            {curF.data && curF.data.findings.length === 0 && (
              <Empty title="No review-worthy pattern">The run completed and verified, and found nothing that needs a claim. That is a valid outcome.</Empty>
            )}
            {flow && (
              <div className="h-[520px] rounded-sm" style={{ background: "repeating-linear-gradient(45deg,#2a2620,#2a2620 6px,#2d2922 6px,#2d2922 12px)" }}>
                <ReactFlow nodes={flow.nodes} edges={flow.edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.15 }}
                  nodesConnectable={false} edgesFocusable={false} proOptions={{ hideAttribution: true }}
                  onNodeClick={(_, n) => { if (n.id.startsWith("r-")) sel.set([n.id.slice(2)]); }}>
                  <Background color="#3a342b" gap={24} />
                  <Controls showInteractive={false} />
                </ReactFlow>
              </div>
            )}
            {f && (
              <p className="mt-2 text-xs text-coal-400">Red threads connect pinned source records to the claim (solid) and to alternative explanations (dashed). Click a record card to open it.</p>
            )}
          </Panel>

          <Comparison previous={previous} current={current} prev={prevF.data} cur={curF.data} caseId={caseId} onOpen={(id) => sel.set([id])} />
        </div>

        <div className="space-y-3">
          <Panel title="Release evidence">
            {unreleased.length === 0 && kase.releasable.length > 0 && <p className="text-sm text-coal-300">Released: <span className="mono">{kase.released.join(", ")}</span>. Releasing again would not create another version.</p>}
            {kase.releasable.length === 0 && <p className="text-sm text-coal-400">This scenario has no releasable context records.</p>}
            {unreleased.map((id) => {
              const ref = kase.references?.find((r) => r.record_id === id);
              return (
              <div key={id} className="space-y-2 border-b border-coal-800 pb-3 last:border-0">
                {ref ? (
                  <p className="text-sm text-coal-300">Release public reference <span className="mono text-cyan-300">{id}</span>, “{ref.title}”: general guidance fetched with Olostep on {ref.retrieved_utc.slice(0, 10)} from {ref.source_count} pinned source(s). Light cites it for what would distinguish an innocent explanation; it never counts as support. FOMO creates dataset v{version + 1} and re-runs the same scope.</p>
                ) : (
                  <p className="text-sm text-coal-300">Release <span className="mono text-crimson-300">{id}</span> into the case. FOMO creates dataset v{version + 1}, keeps every earlier report unchanged and re-runs the same scope.</p>
                )}
                <Button variant="danger" disabled={release.isPending || !current || !!pending} onClick={() => release.mutate(id)}>
                  {release.isPending ? "Releasing…" : `Release ${id} (expected v${version})`}
                </Button>
                {!current && <p className="text-xs text-coal-400">Needs a completed run on v{version} first.</p>}
              </div>
              );
            })}
            {release.error && <div className="mt-2"><ErrorBox error={release.error} /></div>}
            {release.data && <p className="mt-2 text-sm text-coal-300" role="status">{release.data.duplicate ? "Already released; no new version." : `Dataset v${release.data.dataset_version} created; run ${release.data.run_id} started.`}</p>}
          </Panel>
          <RecordDrawer caseId={caseId} version={current?.dataset_version ?? version} ids={[...sel.selected]} onClose={sel.selected.size ? () => sel.set([]) : undefined} />
        </div>
      </div>
    </div>
  );
}

function Comparison({ previous, current, prev, cur, caseId, onOpen }: {
  previous?: RunSummary; current?: RunSummary; prev?: FindingsPayload; cur?: FindingsPayload; caseId: number; onOpen: (id: string) => void;
}) {
  if (!previous || !current) {
    return (
      <Panel title="Version comparison">
        <p className="text-sm text-coal-400">A comparison appears once a later dataset version has a completed run (for example after releasing R05).</p>
      </Panel>
    );
  }
  if (!prev || !cur) return <Panel title="Version comparison"><Loading /></Panel>;

  const byId = new Map(prev.findings.map((f) => [f.finding_id, f]));
  const unchanged = cur.findings.filter((f) => { const p = byId.get(f.finding_id); return p && p.claim === f.claim && p.record_ids.join() === f.record_ids.join(); });
  const revised = cur.findings.flatMap((f) => f.alternatives.map((a) => {
    const before = byId.get(f.finding_id)?.alternatives.find((x) => x.alternative_id === a.alternative_id);
    return { f: f.finding_id, a, before };
  })).filter((x) => !x.before || x.before.status !== x.a.status || x.before.record_ids.join() !== x.a.record_ids.join());
  const prevIds = new Set(prev.findings.flatMap((f) => [...f.record_ids, ...f.alternatives.flatMap((a) => a.record_ids)]));
  const newEvidence = [...new Set(cur.findings.flatMap((f) => [...f.record_ids, ...f.alternatives.flatMap((a) => a.record_ids)]))].filter((id) => !prevIds.has(id));
  const unknowns = [...new Set(cur.findings.flatMap((f) => f.uncertainty))];

  const Col = ({ title, children }: { title: string; children: ReactNode }) => (
    <div className="dossier rounded-sm p-3 text-sm"><h3 className="mb-2 font-serif font-semibold">{title}</h3>{children}</div>
  );
  return (
    <Panel title={<span>Version comparison <span className="mono text-xs text-coal-400">v{previous.dataset_version} ({previous.run_id}) → v{current.dataset_version} ({current.run_id})</span></span>}
      actions={<Link className="text-xs text-cyan-300 underline" to={`/cases/${caseId}/report?run=${previous.run_id}`}>Open original v{previous.dataset_version} report</Link>}>
      <div className="grid gap-3 md:grid-cols-2 2xl:grid-cols-4">
        <Col title="Unchanged facts">
          {unchanged.length === 0 ? <p className="text-ink-soft">None carried over unchanged.</p> : unchanged.map((f) => (
            <div key={f.finding_id} className="mb-2"><p className="text-ink">{f.claim}</p><div className="mt-1 flex flex-wrap gap-1">{f.record_ids.map((id) => <RecordChip key={id} id={id} onOpen={onOpen} />)}</div></div>
          ))}
        </Col>
        <Col title="Revised interpretation">
          {revised.length === 0 ? <p className="text-ink-soft">No alternative changed.</p> : revised.map(({ f, a, before }) => (
            <div key={f + a.alternative_id} className="mb-2">
              <p className="text-ink">{a.claim}</p>
              <p className="mt-1 text-xs text-ink-soft">{before ? <><Badge value={before.status} /> → </> : "new → "}<Badge value={a.status} />
                {before && before.status === a.status && <span> (status unchanged)</span>}</p>
              {(a.reference_ids ?? []).filter((id) => !(before?.reference_ids ?? []).includes(id)).length > 0 && (
                <p className="mt-1 text-xs text-ink-soft">Public guidance added: {(a.reference_ids ?? []).filter((id) => !(before?.reference_ids ?? []).includes(id)).join(", ")}. It informs what evidence to look for; it is not support.</p>
              )}
              <p className="mt-1 text-xs text-ink-soft">{a.rationale}</p>
            </div>
          ))}
        </Col>
        <Col title="New evidence">
          {newEvidence.length === 0 ? <p className="text-ink-soft">No newly cited records.</p> : <div className="flex flex-wrap gap-1">{newEvidence.map((id) => <RecordChip key={id} id={id} onOpen={onOpen} />)}</div>}
        </Col>
        <Col title="Remaining unknowns">
          <ul className="list-disc space-y-1 pl-4 text-ink">{unknowns.map((u) => <li key={u}>{u}</li>)}</ul>
        </Col>
      </div>
      <p className="mt-3 text-xs text-coal-400">A plausible explanation is never promoted to a proven fact. The analyst decides the outcome.</p>
    </Panel>
  );
}
