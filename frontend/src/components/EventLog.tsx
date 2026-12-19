import type { RunEvent } from "../api/types";
import { agentName } from "../lib/format";
import { AgentEmblem } from "./AgentEmblem";
import { Badge, RecordChip } from "./ui";

/** Ordered run events exactly as recorded: tool, agent, decision, evidence references, outcome, rationale. */
export function EventLog({ events, onOpen, max }: { events: RunEvent[]; onOpen?: (id: string) => void; max?: number }) {
  const list = max ? events.slice(-max) : events;
  if (!list.length) return <p className="text-sm text-coal-400">No events recorded yet.</p>;
  return (
    <ol className="space-y-1" aria-label="Run events in order">
      {list.map((e) => (
        <li key={e.seq} className="grid grid-cols-[3rem_1.6rem_1fr] items-start gap-2 border-b border-coal-800 py-1.5 text-sm">
          <span className="mono pt-0.5 text-xs text-coal-400">#{e.seq}</span>
          {e.agent && agentName[e.agent] ? <AgentEmblem agent={e.agent} size={22} title={agentName[e.agent]} /> : <span />}
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className="mono text-coal-200">{e.type}</span>
              {e.agent && <span className="text-xs text-coal-400">{agentName[e.agent]}</span>}
              {e.tool && <span className="mono text-xs text-cyan-300">{e.tool}</span>}
              {e.decision && <Badge value={e.decision === "allow" || e.decision === "pass" ? "completed" : e.decision === "deny" || e.decision === "fail" ? "failed" : "queued"} label={e.decision} />}
              {e.record_ids.slice(0, 8).map((id) => <RecordChip key={id} id={id} onOpen={onOpen} />)}
              {e.record_ids.length > 8 && <span className="text-xs text-coal-400">+{e.record_ids.length - 8}</span>}
            </div>
            {(e.outcome || e.rationale) && (
              <p className="mt-0.5 text-xs text-coal-400">
                {e.outcome && <span className="text-coal-300">{e.outcome}</span>}
                {e.outcome && e.rationale && " — "}
                {e.rationale}
              </p>
            )}
          </div>
        </li>
      ))}
    </ol>
  );
}
