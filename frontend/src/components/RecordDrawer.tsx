import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { EvidenceRecord, ReferenceRecord } from "../api/types";
import { useOwnerKey } from "../lib/auth";
import { txu, utc } from "../lib/format";
import { ErrorBox, Loading } from "./ui";

/** Source-record viewer. Always fetched at an explicit dataset version so historical citations resolve to the
 *  record as it existed for that run; IDs that version cannot see are shown as not visible, never guessed. */
export function RecordDrawer({ caseId, version, ids, onClose }: { caseId: number; version: number; ids: string[]; onClose?: () => void }) {
  const owner = useOwnerKey();
  const q = useQuery({
    queryKey: [owner, "case", caseId, "v", version, "records", ids],
    queryFn: ({ signal }) => api.records(caseId, version, ids, signal),
    enabled: ids.length > 0,
  });
  return (
    <aside aria-label="Evidence drawer" className="dossier rounded-sm p-3 text-sm">
      <div className="mb-2 flex items-center justify-between">
        <h3 className="font-serif text-base font-semibold">Source records <span className="mono text-xs text-ink-soft">dataset v{version}</span></h3>
        {onClose && <button className="text-xs text-ink-soft underline" onClick={onClose}>Close</button>}
      </div>
      {ids.length === 0 && <p className="text-ink-soft">Select a transfer, wallet, path or citation to inspect its source records.</p>}
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {q.data && (
        <ul className="space-y-2">
          {q.data.records.map((r) => <RecordCard key={r.record_id} r={r} />)}
          {q.data.missing_ids.map((m) => (
            <li key={m} className="rounded-sm border border-dashed border-ink/30 px-2 py-1.5 text-ink-soft">
              <span className="mono font-semibold">{m}</span> is not visible in dataset v{version}.
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}

export function RecordCard({ r }: { r: EvidenceRecord }) {
  if (r.record_type === "transfer") {
    return (
      <li className="rounded-sm border border-ink/15 bg-ivory-50 px-2.5 py-2">
        <div className="flex items-baseline justify-between gap-2">
          <span className="mono font-semibold text-crimson-700">{r.record_id}</span>
          <span className="mono">{txu(r.amount_minor)}</span>
        </div>
        <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs text-ink-soft">
          <dt>Direction</dt><dd className="mono text-ink">{r.from_wallet} → {r.to_wallet}</dd>
          <dt>Time</dt><dd className="mono text-ink">{utc(r.timestamp_utc)}</dd>
          <dt>Amount</dt><dd className="mono text-ink">{r.amount_minor} minor units ({r.unit}, scale 100)</dd>
          <dt>Observed</dt><dd className="mono">{utc(r.observed_utc)}</dd>
          <dt>Received</dt><dd className="mono">{utc(r.received_utc)}</dd>
          <dt>Source</dt><dd className="mono">{r.source}</dd>
          <dt>Version</dt><dd className="mono">introduced in v{r.introduced_version}</dd>
        </dl>
      </li>
    );
  }
  if (r.record_type === "reference") return <ReferenceCard r={r} />;
  return (
    <li className="rounded-sm border border-crimson-600/40 bg-ivory-50 px-2.5 py-2">
      <div className="flex items-baseline justify-between gap-2">
        <span className="mono font-semibold text-crimson-700">{r.record_id}</span>
        <span className="text-xs uppercase text-ink-soft">{r.kind === "coverage_gap" ? "coverage gap" : "context"} · {r.category}</span>
      </div>
      {/* Rendered as text: untrusted record content is never interpreted as HTML. */}
      <p className="mt-1 text-ink">{r.summary}</p>
      <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs text-ink-soft">
        <dt>Wallet</dt><dd className="mono text-ink">{r.wallet_id}</dd>
        <dt>Observed</dt><dd className="mono">{utc(r.observed_utc)}</dd>
        <dt>Source</dt><dd className="mono">{r.source}</dd>
        <dt>Version</dt><dd className="mono">introduced in v{r.introduced_version}</dd>
      </dl>
    </li>
  );
}

/** Public reference: general guidance with pinned sources. All fetched text is rendered as text, and source
 *  URLs are shown, not linked, so nothing fetched from the web becomes clickable inside the workstation. */
function ReferenceCard({ r }: { r: ReferenceRecord }) {
  const d = r.details;
  return (
    <li className="rounded-sm border border-dashed border-cyan-700/60 bg-ivory-50 px-2.5 py-2">
      <div className="flex items-baseline justify-between gap-2">
        <span className="mono font-semibold text-cyan-800">{r.record_id}</span>
        <span className="text-xs uppercase text-ink-soft">public reference · via Olostep</span>
      </div>
      <p className="mt-1 font-semibold text-ink">{d.title}</p>
      <p className="mt-1 text-xs text-ink-soft">General guidance. It describes the pattern, not any wallet in this case, and is never counted as support.</p>
      {d.summary && <p className="mt-1 text-ink">{d.summary}</p>}
      {d.distinguishing_records.length > 0 && (
        <>
          <p className="mt-1.5 text-xs font-semibold text-ink">Records that would distinguish legitimate activity</p>
          <ul className="list-disc pl-4 text-xs text-ink">{d.distinguishing_records.map((x) => <li key={x}>{x}</li>)}</ul>
        </>
      )}
      {d.legitimate_indicators.length > 0 && (
        <>
          <p className="mt-1.5 text-xs font-semibold text-ink">Legitimate indicators</p>
          <ul className="list-disc pl-4 text-xs text-ink">{d.legitimate_indicators.map((x) => <li key={x}>{x}</li>)}</ul>
        </>
      )}
      {d.limitations && <p className="mt-1 text-xs text-ink-soft">Limitations: {d.limitations}</p>}
      {d.not_found_fields.length > 0 && <p className="mt-1 text-xs text-ink-soft">Not verifiable by the source (NOT_FOUND): {d.not_found_fields.join(", ")}</p>}
      <p className="mt-1.5 text-xs font-semibold text-ink">Sources pinned at retrieval</p>
      <ul className="space-y-0.5 text-xs">
        {d.sources.map((s) => (
          <li key={s.url} className="mono break-all text-ink">
            {s.url}
            <span className="text-ink-soft">{s.status_code ? ` · HTTP ${s.status_code}` : ""}{s.markdown_sha256 ? ` · sha256 ${s.markdown_sha256.slice(0, 12)}…` : " · not pinned"}</span>
          </li>
        ))}
      </ul>
      <dl className="mt-1.5 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs text-ink-soft">
        <dt>Question sent</dt><dd className="text-ink">{d.task}</dd>
        <dt>Retrieved</dt><dd className="mono">{utc(d.retrieved_utc)} · {d.endpoint}</dd>
        <dt>Answer</dt><dd className="mono">{d.answer_id ?? "—"}</dd>
        <dt>Entry hash</dt><dd className="mono break-all">{d.entry_sha256}</dd>
        <dt>Version</dt><dd className="mono">introduced in v{r.introduced_version}</dd>
      </dl>
    </li>
  );
}
