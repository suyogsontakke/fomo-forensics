import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { api } from "../api/client";
import type { AgentId } from "../api/types";
import { agentName } from "../lib/format";
import { Button, ErrorBox } from "./ui";

const AGENTS: AgentId[] = ["l", "light", "near", "watari"];

/** Verification only. The browser can inspect a signed passport but can never issue one or authorize a tool call. */
export function PassportScanner({ compact = false }: { compact?: boolean }) {
  const [jws, setJws] = useState("");
  const load = useMutation({ mutationFn: (a: AgentId) => api.agentPassport(a), onSuccess: (p) => setJws(p.signed_jws) });
  const scan = useMutation({ mutationFn: () => api.verifyPassport(jws.trim()) });
  const r = scan.data;
  const agent = r?.claims && (AGENTS as string[]).includes(r.claims.sub) ? (r.claims.sub as AgentId) : undefined;

  return (
    <div className="space-y-2 text-sm">
      <div className="flex flex-wrap gap-1.5">
        <span className="text-coal-400">Load current:</span>
        {AGENTS.map((a) => (
          <button key={a} type="button" className="rounded-sm border border-coal-600 px-1.5 py-0.5 text-xs hover:border-cyan-400" onClick={() => { scan.reset(); load.mutate(a); }}>{agentName[a]}</button>
        ))}
      </div>
      <label className="block">
        <span className="sr-only">Signed passport (JWS)</span>
        <textarea
          className="mono h-20 w-full resize-y rounded-sm border border-coal-600 bg-coal-950 p-2 text-[11px] text-coal-300"
          placeholder="Paste a signed passport (compact JWS) to verify"
          value={jws} onChange={(e) => { setJws(e.target.value); scan.reset(); }} spellCheck={false}
        />
      </label>
      <Button type="button" onClick={() => scan.mutate()} disabled={jws.trim().length < 10 || scan.isPending}>{scan.isPending ? "Scanning…" : "Scan passport"}</Button>
      {(load.error || scan.error) && <ErrorBox error={load.error ?? scan.error} />}
      {r && (
        <div className={`grid gap-2 ${compact ? "" : "sm:grid-cols-2"}`} aria-live="polite">
          <div className={`rounded-sm border px-2.5 py-2 ${r.signature_valid ? "border-moss-400/50 bg-moss-400/10" : "border-crimson-600/60 bg-crimson-700/15"}`}>
            <p className="text-xs text-coal-400">Signature (historical integrity)</p>
            <p className="font-semibold">{r.signature_valid ? "Valid signature" : "Invalid signature"}</p>
          </div>
          <div className={`rounded-sm border px-2.5 py-2 ${r.authorized ? "border-moss-400/50 bg-moss-400/10" : "border-amber-400/50 bg-amber-400/10"}`}>
            <p className="text-xs text-coal-400">Eligibility (current registry)</p>
            <p className="font-semibold">{r.authorized ? "Eligible now" : "Not eligible now"}</p>
          </div>
          <p className="mono text-xs text-coal-400 sm:col-span-2">reason {r.reason_code} · status {r.status} · checked {r.checked_at}</p>
          {r.claims && (
            <p className="text-xs sm:col-span-2">
              <span className="mono">{r.claims.passport_id}</span> rev {r.claims.revision} · {r.claims.role}
              {agent && <> · <Link className="text-cyan-300 underline" to={`/agents/${agent}`}>Open {agentName[agent]} passport</Link></>}
            </p>
          )}
        </div>
      )}
    </div>
  );
}
