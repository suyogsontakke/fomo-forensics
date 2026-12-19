import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { RunEvent, RunStatus } from "../api/types";

/**
 * Ordered event stream for one run. Polls once per second while the run is active. The cursor (after_seq)
 * advances only after a batch has been appended in order, and responses for a run that is no longer selected
 * are discarded so a late reply can never overwrite newer state.
 */
export function useRunEvents(caseId: number, runId: string | null) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [status, setStatus] = useState<RunStatus | null>(null);
  const [error, setError] = useState<unknown>(null);
  const cursor = useRef(0);
  const current = useRef<string | null>(null);

  useEffect(() => {
    current.current = runId;
    cursor.current = 0;
    setEvents([]);
    setStatus(null);
    setError(null);
    if (!runId) return;
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;

    const tick = async () => {
      try {
        const res = await api.events(caseId, runId, cursor.current, ctrl.signal);
        if (current.current !== runId) return; // stale response for a previously selected run
        const fresh = res.events.filter((e) => e.seq > cursor.current).sort((a, b) => a.seq - b.seq);
        if (fresh.length) {
          setEvents((prev) => [...prev, ...fresh]);
          cursor.current = fresh[fresh.length - 1].seq;
        }
        setStatus(res.run_status);
        setError(null);
        const active = res.run_status === "queued" || res.run_status === "running";
        if (active || res.events.length === 500) timer = setTimeout(tick, active ? 1000 : 0);
      } catch (e) {
        if ((e as Error).name === "AbortError") return;
        setError(e);
        timer = setTimeout(tick, 3000);
      }
    };
    tick();
    return () => { ctrl.abort(); if (timer) clearTimeout(timer); };
  }, [caseId, runId]);

  return { events, status, error };
}
