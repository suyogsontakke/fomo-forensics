import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { AgentEmblem } from "../components/AgentEmblem";
import { CaseNav } from "../components/CaseNav";
import { EventLog } from "../components/EventLog";
import { RecordDrawer } from "../components/RecordDrawer";
import { Badge, Empty, ErrorBox, Loading, Panel } from "../components/ui";
import { agentName, utc } from "../lib/format";
import { useCase, useSelection } from "../lib/useCase";
import { useRunEvents } from "../lib/useRunEvents";

export default function RunDetail() {
  const { runId = "" } = useParams();
  const { caseId, owner, kase, cases, notFound } = useCase();
  const sel = useSelection();
  const { events, status } = useRunEvents(caseId, runId);
  const detail = useQuery({
    queryKey: [owner, "case", caseId, "run", runId, "detail", status],
    queryFn: ({ signal }) => api.run(caseId, runId, signal),
    enabled: !!kase,
  });
  const pp = useQuery({
    queryKey: [owner, "case", caseId, "run", runId, "passports", status],
    queryFn: ({ signal }) => api.runPassports(caseId, runId, signal),
    enabled: !!kase,
  });

  if (notFound) return <Empty title="Case not found">It does not exist or belongs to another analyst.</Empty>;
  if (cases.isLoading || !kase) return cases.error ? <ErrorBox error={cases.error} /> : <Loading />;
  if (detail.error) return <><CaseNav kase={kase} query={sel.query} /><ErrorBox error={detail.error} /></>;
  const d = detail.data;

  return (
    <div>
      <CaseNav kase={kase} query={sel.query} />
      <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
        <h2 className="mono text-lg text-ivory-100">{runId}</h2>
        {d && <><Badge value={status ?? d.status} /><span className="text-coal-400">dataset v{d.dataset_version} · {d.trigger} · retries {d.retry_count}</span>
          {d.error_code && <span className="mono text-crimson-300">{d.error_code}: {d.error_message}</span>}
          <span className="mono text-coal-400">{d.scope.wallet} · {utc(d.scope.start_utc)} → {utc(d.scope.end_utc)}</span>
          {d.report_sha256 && <Link className="text-cyan-300 underline" to={`/cases/${caseId}/report?run=${runId}`}>Report</Link>}</>}
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_420px]">
        <Panel title={`Ordered events (${events.length})`}>
          <EventLog events={events} onOpen={(id) => sel.set([id])} />
        </Panel>
        <div className="space-y-3">
          <Panel title="Pinned passports (historical snapshot)">
            {pp.isLoading && <Loading />}
            {pp.error && <ErrorBox error={pp.error} />}
            <ul className="space-y-2">
              {pp.data?.passports.map((p) => (
                <li key={p.agent_id} className="flex items-start gap-2 text-sm">
                  <AgentEmblem agent={p.agent_id} size={30} title={agentName[p.agent_id]} />
                  <div className="min-w-0">
                    <Link className="text-cyan-300 hover:underline" to={`/agents/${p.agent_id}`}>{agentName[p.agent_id]}</Link>{" "}
                    <span className="mono text-xs text-coal-400">{p.passport_id} rev {p.revision}</span>
                    <div className="mt-0.5 flex flex-wrap gap-1.5 text-xs">
                      <Badge value={p.historical_signature_valid ? "completed" : "failed"} label={p.historical_signature_valid ? "signature valid" : "signature invalid"} />
                      <Badge value={p.current_eligibility.authorized ? "completed" : "plausible"} label={p.current_eligibility.authorized ? "eligible now" : `not eligible now · ${p.current_eligibility.reason_code}`} />
                    </div>
                  </div>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs text-coal-400">A valid historical signature shows what this run was allowed to do. Current eligibility is separate and can change after rotation or revocation.</p>
          </Panel>
          <RecordDrawer caseId={caseId} version={d?.dataset_version ?? kase.current_version} ids={[...sel.selected]} onClose={sel.selected.size ? () => sel.set([]) : undefined} />
        </div>
      </div>

      <Panel title={`Passport stamps (${pp.data?.stamps.length ?? 0}) — every allowed and denied tool call`} className="mt-4">
        {pp.data && pp.data.stamps.length === 0 && <p className="text-sm text-coal-400">No gate decisions recorded.</p>}
        {pp.data && pp.data.stamps.length > 0 && (
          <div className="max-h-[480px] overflow-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-coal-850 text-xs text-coal-400">
                <tr><th className="py-1 pr-3">#</th><th className="pr-3">UTC</th><th className="pr-3">Agent</th><th className="pr-3">Passport</th><th className="pr-3">Scope</th><th className="pr-3">Tool</th><th className="pr-3">Decision</th><th className="pr-3">Reason</th><th>Sources</th></tr>
              </thead>
              <tbody>
                {pp.data.stamps.map((s) => (
                  <tr key={s.seq} className={`border-t border-coal-800 ${s.decision === "deny" ? "bg-crimson-700/15" : ""}`}>
                    <td className="mono py-1 pr-3 text-coal-400">{s.seq}</td>
                    <td className="mono pr-3 text-xs">{utc(s.created_at)}</td>
                    <td className="pr-3">{agentName[s.agent_id]}</td>
                    <td className="mono pr-3 text-xs">{s.passport_id} r{s.revision}</td>
                    <td className="mono pr-3 text-xs">{s.capability}</td>
                    <td className="mono pr-3 text-xs">{s.tool}</td>
                    <td className="pr-3"><Badge value={s.decision} /></td>
                    <td className="mono pr-3 text-xs">{s.reason_code}</td>
                    <td className="mono text-xs text-coal-400">{s.record_ids.slice(0, 6).join(", ")}{s.record_ids.length > 6 ? ` +${s.record_ids.length - 6}` : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
