import { NavLink } from "react-router-dom";
import type { CaseSummary } from "../api/types";
import { scenarioLabel } from "../lib/format";
import { Badge } from "./ui";

export function CaseNav({ kase, query }: { kase: CaseSummary; query: string }) {
  const base = `/cases/${kase.case_id}`;
  const tabs = [
    { to: base, label: "Inspector", end: true },
    { to: `${base}/evidence`, label: "Evidence board" },
    { to: `${base}/findings`, label: "Findings" },
    { to: `${base}/report`, label: "Report & review" },
  ];
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div>
        <p className="mono text-xs text-coal-400">CASE {String(kase.case_id).padStart(3, "0")} · seed {kase.seed} · dataset v{kase.current_version}</p>
        <h1 className="font-serif text-2xl font-semibold text-ivory-100">{scenarioLabel[kase.scenario]}</h1>
      </div>
      <nav aria-label="Case views" className="flex flex-wrap items-center gap-1">
        {tabs.map((t) => (
          <NavLink key={t.to} to={`${t.to}${query}`} end={t.end}
            className={({ isActive }) => `rounded-sm px-2.5 py-1 text-sm ${isActive ? "bg-coal-800 text-cyan-300" : "text-coal-300 hover:text-ivory-100"}`}>{t.label}</NavLink>
        ))}
        {kase.latest_run && <span className="ml-2"><Badge value={kase.latest_run.status} label={`latest run ${kase.latest_run.status}`} /></span>}
      </nav>
    </div>
  );
}
