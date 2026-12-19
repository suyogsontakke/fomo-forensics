import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, newKey } from "../api/client";
import { CaseNav } from "../components/CaseNav";
import { Badge, Button, Empty, ErrorBox, inputCls, Loading, Panel } from "../components/ui";
import { txu, utc } from "../lib/format";
import { useCase, useSelection } from "../lib/useCase";
import { FindingCard } from "./Findings";

function download(name: string, text: string, type: string) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function Report() {
  const { caseId, owner, kase, cases, runs, notFound } = useCase();
  const sel = useSelection();
  const qc = useQueryClient();
  const completed = (runs.data ?? []).filter((r) => r.status === "completed");
  const runId = sel.runParam && completed.some((r) => r.run_id === sel.runParam) ? sel.runParam : completed[0]?.run_id;

  const detail = useQuery({ queryKey: [owner, "case", caseId, "run", runId, "detail"], queryFn: ({ signal }) => api.run(caseId, runId!, signal), enabled: !!runId });
  const report = useQuery({ queryKey: [owner, "case", caseId, "run", runId, "report"], queryFn: () => api.reportJson(caseId, runId!), enabled: !!runId, staleTime: Infinity });

  const [note, setNote] = useState("");
  const [key, setKey] = useState(newKey);
  const review = useMutation({
    mutationFn: (decision: "accept" | "return") => api.review(caseId, runId!, decision, note, key),
    onSuccess: () => { setKey(newKey()); setNote(""); qc.invalidateQueries({ queryKey: [owner, "case", caseId, "run", runId, "detail"] }); },
  });
  const html = useMutation({
    mutationFn: () => api.reportHtml(caseId, runId!),
    onSuccess: (text) => {
      // Open the server-rendered, escaped report in its own document for printing. It is never injected into this page.
      const url = URL.createObjectURL(new Blob([text], { type: "text/html" }));
      window.open(url, "_blank", "noopener");
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    },
  });

  if (notFound) return <Empty title="Case not found">It does not exist or belongs to another analyst.</Empty>;
  if (cases.isLoading || !kase) return cases.error ? <ErrorBox error={cases.error} /> : <Loading />;
  const snap = report.data?.snapshot;
  const d = detail.data;

  return (
    <div>
      <CaseNav kase={kase} query={sel.query} />
      <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
        <label className="flex items-center gap-2">Report for run
          <select className={`${inputCls} mono w-auto`} value={runId ?? ""} onChange={(e) => sel.setRun(e.target.value)} disabled={!completed.length}>
            {completed.map((r) => <option key={r.run_id} value={r.run_id}>{r.run_id} · dataset v{r.dataset_version}{r.dataset_version !== kase.current_version ? " (historical)" : ""}</option>)}
          </select>
        </label>
        {report.data && (
          <>
            <Button variant="ghost" onClick={() => download(`fomo-case${caseId}-${runId}.json`, report.data!.text, "application/json")}>Download JSON</Button>
            <Button variant="ghost" onClick={() => html.mutate()} disabled={html.isPending}>Printable HTML</Button>
          </>
        )}
      </div>
      {!completed.length && <Empty title="No verified report yet">A report exists only after a run completes verification. <Link className="text-cyan-300 underline" to={`/cases/${caseId}`}>Open the Inspector</Link>.</Empty>}
      {(report.error || html.error) && <ErrorBox error={report.error ?? html.error} />}

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-3">
          {report.isLoading && <Loading label="Loading report snapshot" />}
          {snap && (
            <Panel title={<span>Report snapshot <span className="mono text-xs text-coal-400">sha256 {report.data?.sha256?.slice(0, 16)}…</span></span>}>
              <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
                <div><dt className="text-coal-400">Scope</dt><dd className="mono">{snap.scope.wallet} · {utc(snap.scope.start_utc)} → {utc(snap.scope.end_utc)}</dd></div>
                <div><dt className="text-coal-400">Dataset</dt><dd className="mono">v{snap.scope.dataset_version} · {snap.report_type}</dd></div>
                <div><dt className="text-coal-400">Observed in scope</dt><dd className="mono">{snap.observed.inbound_count} in ({txu(snap.observed.inbound_minor)}) · {snap.observed.outbound_count} out ({txu(snap.observed.outbound_minor)})</dd></div>
                <div><dt className="text-coal-400">Paths</dt><dd className="mono">{snap.observed.paths.length}{snap.observed.paths_truncated ? " (truncated: cannot support “no other path”)" : " (complete within limits)"}</dd></div>
                <div><dt className="text-coal-400">Gate</dt><dd className="mono">{snap.gate.checks} checks · {snap.gate.denied} denied</dd></div>
                <div><dt className="text-coal-400">Generated</dt><dd className="mono">{utc(snap.generated_at)}</dd></div>
              </dl>
              <p className="mt-3 rounded-sm border border-coal-700 p-2 text-sm text-coal-300">{snap.statement}</p>
            </Panel>
          )}
          {snap?.no_review_worthy_pattern && <Empty title="No review-worthy pattern">This verified run produced no claims.</Empty>}
          {snap?.findings.map((f) => <FindingCard key={f.finding_id} f={f} />)}
        </div>

        <div className="space-y-3">
          <Panel title="Analyst review">
            {d && (
              <>
                <p className="mb-2 text-sm text-coal-300">
                  {d.reviewable
                    ? "This is the latest completed run on the current dataset. You may accept it or return it."
                    : `Not reviewable: ${d.dataset_version !== kase.current_version ? `it was produced on dataset v${d.dataset_version}; the case is now v${kase.current_version}` : "a newer completed run exists"}. The snapshot stays as it was.`}
                </p>
                <label className="block text-sm"><span className="mb-1 block text-coal-300">Note (stored as text)</span>
                  <textarea className={`${inputCls} h-20`} maxLength={1000} value={note} onChange={(e) => { setNote(e.target.value); setKey(newKey()); }} />
                </label>
                <div className="mt-2 flex gap-2">
                  <Button onClick={() => review.mutate("accept")} disabled={review.isPending}>Accept</Button>
                  <Button variant="ghost" onClick={() => review.mutate("return")} disabled={review.isPending}>Return</Button>
                </div>
                {!d.reviewable && <p className="mt-2 text-xs text-coal-400">The server rejects a stale decision with STALE_REVIEW and changes nothing; the buttons stay available so that rule can be seen.</p>}
                {review.error && <div className="mt-2"><ErrorBox error={review.error} /></div>}
                {review.error instanceof ApiError && review.error.code === "STALE_REVIEW" && <p className="mt-1 text-xs text-coal-400">Open the current run’s report to decide.</p>}
                <h3 className="mt-4 text-sm font-semibold">Decisions (append-only)</h3>
                {d.reviews.length === 0 ? <p className="text-sm text-coal-400">None yet.</p> : (
                  <ul className="mt-1 space-y-1.5 text-sm">
                    {d.reviews.map((r) => (
                      <li key={r.review_id} className="rounded-sm border border-coal-700 px-2 py-1.5">
                        <Badge value={r.decision === "accept" ? "completed" : "failed"} label={r.decision} /> <span className="mono text-xs text-coal-400">{r.analyst} · {utc(r.created_at)}</span>
                        {r.note && <p className="mt-1 whitespace-pre-wrap break-words text-coal-300">{r.note}</p>}
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
            {detail.isLoading && <Loading />}
          </Panel>
        </div>
      </div>
    </div>
  );
}
