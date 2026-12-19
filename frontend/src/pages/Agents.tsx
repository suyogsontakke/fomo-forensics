import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { AgentEmblem } from "../components/AgentEmblem";
import { PassportScanner } from "../components/PassportScanner";
import { Badge, ErrorBox, Loading, Panel } from "../components/ui";
import { useOwnerKey } from "../lib/auth";
import { utc } from "../lib/format";

export default function Agents() {
  const owner = useOwnerKey();
  const q = useQuery({ queryKey: [owner, "agents"], queryFn: api.agents });
  return (
    <div>
      <h1 className="font-serif text-2xl font-semibold text-ivory-100">Passport Bureau</h1>
      <p className="mb-4 text-sm text-coal-400">The four agent identities. Each tool call is checked against the run’s pinned, signed passport before it executes.</p>
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
        <ul className="grid gap-3 md:grid-cols-2" aria-label="Agents">
          {q.data?.map((a) => (
            <li key={a.agent_id} className="dossier rounded-sm p-4">
              <div className="flex items-start gap-3">
                <AgentEmblem agent={a.agent_id} size={76} title={`${a.name} emblem`} />
                <div className="min-w-0">
                  <h2 className="font-serif text-xl font-semibold"><Link className="hover:underline" to={`/agents/${a.agent_id}`}>{a.name}</Link></h2>
                  <p className="mono text-xs text-ink-soft">{a.passport_id} · rev {a.revision ?? "—"} · {a.role}</p>
                  <p className="mt-1 text-sm">{a.responsibility}</p>
                </div>
              </div>
              <ul className="mt-3 flex flex-wrap gap-1">{a.capabilities.map((c) => <li key={c} className="mono rounded-sm border border-ink/20 px-1.5 py-0.5 text-[11px]">{c}</li>)}</ul>
              <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-ink-soft">
                {a.eligibility ? (
                  <>
                    <Badge value={a.eligibility.signature_valid ? "completed" : "failed"} label={a.eligibility.signature_valid ? "signature valid" : "signature invalid"} />
                    <Badge value={a.eligibility.authorized ? "completed" : "plausible"} label={a.eligibility.authorized ? "eligible" : `not eligible · ${a.eligibility.reason_code}`} />
                  </>
                ) : <Badge value="failed" label="no passport issued" />}
                <span>expires {utc(a.expires_at)}</span>
              </div>
            </li>
          ))}
        </ul>
        <Panel title="Passport scanner"><PassportScanner compact /></Panel>
      </div>
    </div>
  );
}
