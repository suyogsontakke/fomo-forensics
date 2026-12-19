import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { AgentId } from "../api/types";
import { AgentEmblem } from "../components/AgentEmblem";
import { Badge, Button, Crumbs, ErrorBox, Loading, Panel } from "../components/ui";
import { useOwnerKey } from "../lib/auth";
import { utc } from "../lib/format";

export default function AgentDetail() {
  const { agentId = "" } = useParams();
  const owner = useOwnerKey();
  const q = useQuery({ queryKey: [owner, "agent", agentId], queryFn: () => api.agentPassport(agentId) });
  const check = useMutation({ mutationFn: (jws: string) => api.verifyPassport(jws) });
  const p = q.data;

  return (
    <div>
      <Crumbs items={[{ to: "/agents", label: "Passport Bureau" }, { label: p?.name ?? agentId }]} />
      {q.isLoading && <Loading />}
      {q.error && <ErrorBox error={q.error} />}
      {p && (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
          <div className="space-y-4">
            <div className="dossier flex flex-wrap items-start gap-4 rounded-sm p-5">
              <AgentEmblem agent={p.agent_id as AgentId} size={110} title={`${p.name} emblem`} />
              <div className="min-w-0 flex-1">
                <h1 className="font-serif text-3xl font-semibold">{p.name}</h1>
                <p className="mono text-sm text-ink-soft">{p.passport_id} · revision {p.revision} · {p.status}</p>
                <p className="mt-2">{p.responsibility}</p>
                <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 text-sm">
                  <dt className="text-ink-soft">Role</dt><dd>{p.claims.role}</dd>
                  <dt className="text-ink-soft">Team · mode</dt><dd>{p.claims.team} · {p.claims.mode}</dd>
                  <dt className="text-ink-soft">Issuer</dt><dd className="mono">{p.claims.iss}</dd>
                  <dt className="text-ink-soft">Audience</dt><dd className="mono">{p.claims.aud}</dd>
                  <dt className="text-ink-soft">Issued</dt><dd className="mono">{utc(p.issued_at)}</dd>
                  <dt className="text-ink-soft">Expires</dt><dd className="mono">{utc(p.expires_at)}</dd>
                  <dt className="text-ink-soft">Policy · engine</dt><dd className="mono">v{p.claims.policy_version} · {p.claims.engine_revision}</dd>
                  <dt className="text-ink-soft">Key id</dt><dd className="mono">{p.kid}</dd>
                  <dt className="text-ink-soft">JWT id</dt><dd className="mono break-all">{p.claims.jti}</dd>
                </dl>
              </div>
            </div>
            <Panel title="Capabilities (exact allowlist)">
              <ul className="flex flex-wrap gap-1.5">{p.claims.capabilities.map((c) => <li key={c} className="mono rounded-sm border border-cyan-600/50 px-2 py-0.5 text-xs text-cyan-300">{c}</li>)}</ul>
              <p className="mt-2 text-xs text-coal-400">Anything not listed is denied by the gateway before execution (CAPABILITY_NOT_GRANTED). A passport never grants access to a case on its own: each call is also bound to the run’s case and dataset version.</p>
            </Panel>
            <Panel title="Revision history">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-coal-400"><tr><th className="py-1 pr-3">Rev</th><th className="pr-3">Status</th><th className="pr-3">Issued</th><th className="pr-3">Expires</th><th className="pr-3">Revoked</th><th>Key</th></tr></thead>
                <tbody>
                  {p.history.map((h) => (
                    <tr key={h.revision} className="border-t border-coal-800">
                      <td className="mono py-1 pr-3">{h.revision}</td>
                      <td className="pr-3"><Badge value={h.status === "active" ? "completed" : h.status === "revoked" ? "failed" : "queued"} label={h.status} /></td>
                      <td className="mono pr-3 text-xs">{utc(h.issued_at)}</td>
                      <td className="mono pr-3 text-xs">{utc(h.expires_at)}</td>
                      <td className="mono pr-3 text-xs">{utc(h.revoked_at)}</td>
                      <td className="mono text-xs">{h.kid}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          </div>
          <div className="space-y-3">
            <Panel title="Two separate checks">
              <div className="grid gap-2">
                <div className={`rounded-sm border px-3 py-2 ${p.eligibility.signature_valid ? "border-moss-400/50 bg-moss-400/10" : "border-crimson-600/60 bg-crimson-700/15"}`}>
                  <p className="text-xs text-coal-400">Signature</p>
                  <p className="font-semibold">{p.eligibility.signature_valid ? "Valid Ed25519 signature from a trusted key" : "Signature does not verify"}</p>
                </div>
                <div className={`rounded-sm border px-3 py-2 ${p.eligibility.authorized ? "border-moss-400/50 bg-moss-400/10" : "border-amber-400/50 bg-amber-400/10"}`}>
                  <p className="text-xs text-coal-400">Current eligibility</p>
                  <p className="font-semibold">{p.eligibility.authorized ? "Eligible for new tool calls" : "Not eligible"} <span className="mono text-xs">({p.eligibility.reason_code})</span></p>
                </div>
              </div>
              <Button className="mt-3" variant="ghost" onClick={() => check.mutate(p.signed_jws)} disabled={check.isPending}>Re-verify now</Button>
              {check.data && <p className="mono mt-2 text-xs text-coal-300" aria-live="polite">signature_valid={String(check.data.signature_valid)} authorized={String(check.data.authorized)} reason={check.data.reason_code} at {check.data.checked_at}</p>}
              {check.error && <ErrorBox error={check.error} />}
            </Panel>
            <Panel title="Signed passport (public, verification only)">
              <p className="mono max-h-40 overflow-auto break-all rounded-sm bg-coal-950 p-2 text-[11px] text-coal-400">{p.signed_jws}</p>
              <p className="mt-2 text-xs text-coal-400">Issuing, rotating and revoking are operator-only CLI actions (<span className="mono">python -m backend.passports</span>). The private key never leaves the server’s key directory. <Link className="text-cyan-300 underline" to="/agents">All agents</Link></p>
            </Panel>
          </div>
        </div>
      )}
    </div>
  );
}
