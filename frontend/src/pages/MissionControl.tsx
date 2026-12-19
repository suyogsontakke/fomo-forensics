import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { motion, MotionConfig } from "motion/react";
import { api, newKey } from "../api/client";
import type { CaseSummary, Scenario } from "../api/types";
import { AgentEmblem } from "../components/AgentEmblem";
import { Badge, Button, Empty, ErrorBox, Field, inputCls, Loading, Panel } from "../components/ui";
import { useOwnerKey } from "../lib/auth";
import { agentName, scenarioLabel, utc } from "../lib/format";
import { useRunEvents } from "../lib/useRunEvents";

const SCENARIOS: Scenario[] = ["shared_payment_hub", "missing_history", "normal_payments"];

export function MissionControl() {
  const owner = useOwnerKey();
  const qc = useQueryClient();
  const nav = useNavigate();
  const cases = useQuery({
    queryKey: [owner, "cases"],
    queryFn: ({ signal }) => api.cases(signal),
    refetchInterval: (q) => (q.state.data?.some((c) => c.latest_run && ["queued", "running"].includes(c.latest_run.status)) ? 2000 : false),
  });
  const health = useQuery({ queryKey: ["health"], queryFn: api.health, refetchInterval: 15000 });
  const [scenario, setScenario] = useState<Scenario>("shared_payment_hub");
  const [seed, setSeed] = useState(42);
  const [key, setKey] = useState(newKey);

  const create = useMutation({
    mutationFn: () => api.createCase(scenario, seed, key),
    onSuccess: (c) => {
      setKey(newKey());
      qc.invalidateQueries({ queryKey: [owner, "cases"] });
      nav(`/cases/${c.case_id}`);
    },
  });

  const active = cases.data?.find((c) => c.latest_run && ["queued", "running"].includes(c.latest_run.status)) ?? cases.data?.find((c) => c.latest_run);

  return (
    <MotionConfig reducedMotion="user">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-serif text-2xl font-semibold text-ivory-100">Mission Control</h1>
          <p className="text-sm text-coal-400">Owned cases, scenario briefs, service health and live agent activity.</p>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
        <div className="space-y-4">
          <Panel title="Open a new case" className="hud !rounded-none">
            <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
              <Field label="Scenario">
                <select className={inputCls} value={scenario} onChange={(e) => { setScenario(e.target.value as Scenario); setKey(newKey()); }}>
                  {SCENARIOS.map((s) => <option key={s} value={s}>{scenarioLabel[s]}</option>)}
                </select>
              </Field>
              <Field label="Seed">
                <input className={`${inputCls} w-28`} type="number" min={0} value={seed} onChange={(e) => { setSeed(Number(e.target.value)); setKey(newKey()); }} />
              </Field>
              <Button type="submit" disabled={create.isPending}>{create.isPending ? "Generating…" : "Create synthetic case"}</Button>
            </form>
            {create.error && <div className="mt-3"><ErrorBox error={create.error} /></div>}
          </Panel>

          {cases.isLoading && <Loading label="Loading cases" />}
          {cases.error && <ErrorBox error={cases.error} onRetry={() => cases.refetch()} />}
          {cases.data && cases.data.length === 0 && (
            <Empty title="No cases yet">Create a <strong>Shared payment hub</strong> case with seed 42 to follow the W-H demonstration.</Empty>
          )}
          <ul className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3" aria-label="Cases">
            {cases.data?.map((c, i) => (
              <motion.li key={c.case_id} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i * 0.03, 0.3) }}>
                <CaseMonitor c={c} />
              </motion.li>
            ))}
          </ul>
        </div>

        <div className="space-y-4">
          <Panel title="Service health" actions={health.data && <Badge value={health.data.status === "ok" ? "completed" : "failed"} label={health.data.status} />}>
            {health.isLoading && <Loading />}
            {health.error && <ErrorBox error={health.error} />}
            {health.data && (
              <ul className="space-y-1.5 text-sm">
                {Object.entries(health.data.checks).map(([k, v]) => (
                  <li key={k} className="flex items-start justify-between gap-2">
                    <span className="capitalize">{k}</span>
                    <span className={`mono text-xs ${v.ok ? "text-moss-400" : "text-crimson-300"}`}>{v.ok ? "ok" : "fail"}{v.revision ? ` · ${v.revision}` : ""}{!v.ok && v.detail ? ` · ${v.detail}` : ""}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel title="Agent activity">
            {active?.latest_run ? <Activity c={active} /> : <p className="text-sm text-coal-400">No runs yet. Start an investigation from a case.</p>}
          </Panel>
        </div>
      </div>
    </MotionConfig>
  );
}

function CaseMonitor({ c }: { c: CaseSummary }) {
  const r = c.latest_run;
  return (
    <article className="monitor flex h-full flex-col rounded-sm">
      <header className="flex items-center justify-between border-b border-coal-700 px-3 py-2">
        <span className="mono text-xs text-coal-400">CASE {String(c.case_id).padStart(3, "0")} · seed {c.seed} · v{c.current_version}</span>
        {r ? <Badge value={r.status} /> : <Badge value="queued" label="no run" />}
      </header>
      <div className="flex-1 px-3 py-2.5">
        <h3 className="font-serif text-lg text-ivory-100">{scenarioLabel[c.scenario]}</h3>
        <p className="mt-1 text-sm text-coal-300">{c.brief}</p>
        <p className="mt-2 text-xs text-coal-400">
          Scope <span className="mono text-coal-200">{c.suggested_scope.wallet}</span> · {utc(c.suggested_scope.start_utc)} → {utc(c.suggested_scope.end_utc, false)} · {c.transfer_count} transfers
        </p>
        {c.released.length > 0 && <p className="mt-1 text-xs text-amber-400">Released: <span className="mono">{c.released.join(", ")}</span></p>}
      </div>
      <footer className="flex flex-wrap gap-2 border-t border-coal-700 px-3 py-2 text-sm">
        <Link className="text-cyan-300 hover:underline" to={`/cases/${c.case_id}`}>Inspector</Link>
        <Link className="text-cyan-300 hover:underline" to={`/cases/${c.case_id}/evidence`}>Evidence board</Link>
        {r && <Link className="text-cyan-300 hover:underline" to={`/cases/${c.case_id}/runs/${r.run_id}`}>Latest run</Link>}
      </footer>
    </article>
  );
}

function Activity({ c }: { c: CaseSummary }) {
  const run = c.latest_run!;
  const { events } = useRunEvents(c.case_id, run.run_id);
  const last = [...events].reverse().slice(0, 6);
  return (
    <div>
      <p className="mb-2 text-xs text-coal-400">Case {c.case_id} · <span className="mono">{run.run_id}</span> · <Badge value={run.status} /></p>
      <ol className="space-y-1.5" aria-live="polite">
        {last.map((e) => (
          <li key={e.seq} className="flex items-center gap-2 text-sm">
            {e.agent ? <AgentEmblem agent={e.agent} size={22} title={agentName[e.agent]} /> : <span className="inline-block w-[22px]" />}
            <span className="mono text-xs text-coal-400">#{e.seq}</span>
            <span className="truncate">{e.type}{e.tool ? ` · ${e.tool}` : ""}</span>
          </li>
        ))}
        {last.length === 0 && <li className="text-sm text-coal-400">Waiting for events…</li>}
      </ol>
    </div>
  );
}
