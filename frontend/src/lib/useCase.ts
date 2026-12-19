import { useCallback, useMemo } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useOwnerKey } from "./auth";

/** The case header comes from the owner's case list (there is no per-case GET among the 25 operations). */
export function useCase() {
  const { caseId: raw } = useParams();
  const caseId = Number(raw);
  const owner = useOwnerKey();
  const cases = useQuery({
    queryKey: [owner, "cases"],
    queryFn: ({ signal }) => api.cases(signal),
    refetchInterval: (q) => (q.state.data?.some((c) => c.latest_run && ["queued", "running"].includes(c.latest_run.status)) ? 1500 : false),
  });
  const kase = cases.data?.find((c) => c.case_id === caseId);
  const runs = useQuery({
    queryKey: [owner, "case", caseId, "runs"],
    queryFn: ({ signal }) => api.runs(caseId, signal),
    enabled: Number.isFinite(caseId) && !!kase,
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "queued" || r.status === "running") ? 1000 : false),
  });
  return {
    caseId, owner, kase, cases, runs,
    notFound: cases.isSuccess && !kase,
  };
}

/** Selection lives in the URL (?sel=T01,T02&run=...) so it survives switching between graph, records and findings. */
export function useSelection() {
  const [params, setParams] = useSearchParams();
  const selected = useMemo(() => new Set((params.get("sel") ?? "").split(",").filter(Boolean)), [params]);
  const runParam = params.get("run");
  const set = useCallback((ids: Iterable<string>) => {
    setParams((p) => {
      const next = new URLSearchParams(p);
      const list = [...ids];
      if (list.length) next.set("sel", list.join(",")); else next.delete("sel");
      return next;
    }, { replace: true });
  }, [setParams]);
  const toggle = useCallback((id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id); else next.add(id);
    set(next);
  }, [selected, set]);
  const setRun = useCallback((runId: string | null) => {
    setParams((p) => {
      const next = new URLSearchParams(p);
      if (runId) next.set("run", runId); else next.delete("run");
      return next;
    }, { replace: true });
  }, [setParams]);
  const query = params.toString();
  return { selected, set, toggle, runParam, setRun, query: query ? `?${query}` : "" };
}
