import {useMemo} from 'react';
import pic0 from "./assets/agents/0.webp";
import pic1 from "./assets/agents/1.webp";
import pic2 from "./assets/agents/2.webp";
import pic3 from "./assets/agents/3.webp";
const portraits = [pic0, pic1, pic2, pic3];
import { useState as S, useEffect as E, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  BrowserRouter,
  Link as A,
  useNavigate,
  useLocation,
} from "react-router-dom";
import {
  QueryClient,
  QueryClientProvider,
  useQuery,
} from "@tanstack/react-query";
import {
  ReactFlow,
  Controls,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import { motion, MotionConfig, AnimatePresence } from "motion/react";
import {
  Eye,
  EyeOff,
  FolderOpen,
  Users,
  Layers,
  FileText,
  ChartColumn,
  Play,
  ShieldCheck,
  Plus,
  ArrowUpRight,
  CheckCircle2,
  CreditCard,
  ChevronDown,
} from "lucide-react";
import { api, session, token } from "./api/client";
import { Network, Table } from "./motion/Network";
import { Envelope, Modal, Passport, pretty } from "./motion/Signature";
import "@xyflow/react/dist/style.css";
import "@fontsource/inter/latin-400.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/barlow-semi-condensed/latin-700.css";
import "@fontsource/jetbrains-mono/latin-400.css";
import "./index.css";
const client = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
});
let owner = "",
  last = "",
  selections = {};
const scenarios = ["shared_payment_hub", "missing_history", "normal_payments"],
  brief = [
    "Trace incoming deposits and a subsequent payment.",
    "Assess a gap in the transfer history.",
    "Examine a routine settlement pattern.",
  ],
  names = ["L", "Light", "Near", "Watari"];
function Pic({ id = "L", big = false }) {
  return (
    <img
      alt=""
      className={big ? "portrait" : "avatar"}
      src={portraits[Math.max(0, names.indexOf(id))]}
    />
  );
}
function Logo() {
  return (
    <b className="logo">
      <svg viewBox="0 0 58 32">
        <path
          fill="currentColor"
          d="M0 14Q28 -12 58 14Q30 49 0 14M8 14Q30 37 50 14Q28 0 8 14"
        />
        <circle cx="29" cy="15" r="9" fill="currentColor" />
        <circle cx="30" cy="13" r="3" />
      </svg>
      FOMO
    </b>
  );
}
function get(path, extra = "", interval = false) {
  return useQuery<any>({
    queryKey: [owner, path, extra],
    queryFn: () => api(path),
    enabled: !!path,
    refetchInterval: interval ? 1200 : false,
  });
}
function Pending({ q }) {
  return q.error ? (
    <p role="alert">
      {q.error.message} <button onClick={() => q.refetch()}>Retry</button>
    </p>
  ) : q.isFetching ? (
    <p>Loading…</p>
  ) : null;
}
function action() {
  let [err, error] = S(""),
    [busy, set] = S(false);
  return {
    busy,
    msg: err ? (
      <p role="alert">
        {err}{" "}
        <button
          onClick={() => {
            client.invalidateQueries();
            error("");
          }}
        >
          Refresh
        </button>
      </p>
    ) : busy ? (
      <p role="status">Working…</p>
    ) : null,
    go: async (fn) => {
      if (busy) return;
      set(true);
      error("");
      try {
        await fn();
      } catch (e) {
        error(e.message);
      } finally {
        set(false);
      }
    },
  };
}
function Auth({ reg, demo, enter }) {
  let nav = useNavigate(),
    loc = useLocation(),
    [name, N] = S(loc.state?.name || ""),
    [show, T] = S(false),
    [sealed, F] = S(false),
    a = action();
  async function login(path, b) {
    let res = await api(path, b);
    session(res.access_token);
    let u = await api("auth/me");
    enter(u.username);
    nav(
      loc.pathname.startsWith("/cases/")
        ? loc.pathname + loc.search
        : path === "demo" && res.case_id
          ? "/cases/" + res.case_id
          : "/cases",
    );
  }
  return (
    <main className="auth">
      <aside>
        <Logo />
        <div>
          <small>F O R E N S I C　 W O R K S T A T I O N</small>
          <h1>
            Forensic Observation
            <br />
            through Multi-agent Oversight
          </h1>
        </div>
      </aside>
      <div>
        <AnimatePresence mode="wait">
          {sealed ? (
            <motion.div
              key="sealed"
              initial={{ rotateY: 90, opacity: 0 }}
              animate={{ rotateY: 0, opacity: 1 }}
              exit={{ rotateY: -90, opacity: 0 }}
              transition={{ duration: 0.35, ease: "easeInOut" }}
              style={{ transformStyle: "preserve-3d" }}
            >
              <Envelope
                name={name}
                done={() => {
                  F(false);
                  nav("/login", { state: { name } });
                }}
              />
            </motion.div>
          ) : (
            <motion.form
              key={reg ? "register" : "login"}
              initial={{ rotateY: reg ? 90 : -90, opacity: 0 }}
              animate={{ rotateY: 0, opacity: 1 }}
              exit={{ rotateY: reg ? -90 : 90, opacity: 0 }}
              transition={{ duration: 0.35, ease: "easeInOut" }}
              style={{ transformStyle: "preserve-3d" }}
              className="stack"
              onSubmit={(e) => {
                e.preventDefault();
                let b = Object.fromEntries(new FormData(e.currentTarget));
                a.go(async () => {
                  if (reg) {
                    await api("auth/register", {
                      username: b.username,
                      password: b.password,
                    });
                    F(true);
                  } else await login("auth/login", b);
                });
              }}
            >
              <Logo />
              <small>{demo ? "LOCAL DEMO / SYNTHETIC" : "ANALYST ACCESS"}</small>
              <h1>{reg ? "Create account" : "Sign in"}</h1>
              {loc.state?.name && "Account sealed. Sign in to continue."}
              <label>
                Username
                <input
                  name="username"
                  autoComplete="username"
                  required
                  value={name}
                  onChange={(e) => N(e.target.value)}
                />
              </label>
              <label>
                Password
                <div className="password">
                  <input
                    name="password"
                    type={show ? "text" : "password"}
                    autoComplete={reg ? "new-password" : "current-password"}
                    minLength={reg ? 12 : 1}
                    required
                  />
                  <button
                    type="button"
                    aria-label="Show password"
                    onClick={() => T(!show)}
                  >
                    {show ? <EyeOff /> : <Eye />}
                  </button>
                </div>
                {reg && <small>Use a password of 12+ characters.</small>}
              </label>
              {a.msg}
              <button className="primary" disabled={a.busy}>
                {reg ? "Create account" : "Sign in"}
              </button>
              {demo && !reg && (
                <button
                  type="button"
                  onClick={() => a.go(() => login("demo", {}))}
                >
                  Open demo workspace <ArrowUpRight />
                </button>
              )}
              <A to={reg ? "/login" : "/register"}>
                {reg ? "← Back to sign in" : "Create an account →"}
              </A>
            </motion.form>
          )}
        </AnimatePresence>
      </div>
    </main>
  );
}
function App() {
  let loc = useLocation(),
    nav = useNavigate(),
    [, group, id, page, rid] = loc.pathname.split("/"),
    [user, U] = S(""),
    health = get("health"),
    demo = health.data?.demo;
  owner = user;
  if (group === "cases" && id) last = id;
  let list = get(user ? "cases" : ""),
    caseItems = Array.isArray(list.data) ? list.data : list.data?.items || [],
    c = caseItems.find((x) => String(x.case_id) === id);
  function logout() {
    session();
    client.clear();
    last = "";
    selections = {};
    U("");
    nav("/login");
  }
  E(() => {
    window.addEventListener("expired", logout);
    return () => window.removeEventListener("expired", logout);
  }, []);
  E(() => {
    window.scrollTo(0, 0);
  }, [loc.pathname]);
  if (!user)
    return (
      <>
        <Auth reg={group === "register"} demo={demo} enter={U} />
        {health.error && (
          <div className="warning">
            Degraded · <Pending q={health} />
          </div>
        )}
      </>
    );
  let paths = [
      "/cases",
      "/agents",
      last ? "/cases/" + last + "/evidence" : "",
      last ? "/cases/" + last + "/report" : "",
      "/evaluation",
    ],
    active =
      page === "evidence"
        ? 2
        : page === "report"
          ? 3
          : group === "agents"
            ? 1
            : ["evaluation", "benchmark"].includes(group)
              ? 4
              : 0;
  let title =
    {
      agents: "Passport Bureau",
      evaluation: "Evaluation",
      benchmark: "Benchmark",
      evidence: "Evidence Board",
      findings: "Findings",
      report: "Case report",
      runs: "Investigation run",
    }[page || group] ||
    pretty(c?.scenario) ||
    "Cases";
  return (
    <>
      <nav>
        <A to="/cases">
          <Logo />
        </A>
        <div className="tabs">
          {["Cases", "Agents", "Evidence", "Reports", "Evaluation"].map(
            (x, i) => {
              let Icon = [FolderOpen, Users, Layers, FileText, ChartColumn][i];
              return paths[i] ? (
                <A
                  key={x}
                  className={i === active ? "chosen" : ""}
                  to={paths[i]}
                >
                  <Icon />
                  {x}
                  {i === active && <motion.i layoutId="underline" />}
                </A>
              ) : (
                <span key={x} title="Select a case first">
                  {x}
                </span>
              );
            },
          )}
        </div>
        <div className="line">
          <small className={health.data ? "green" : "gold"}>
            ●{" "}
            {health.error
              ? "Degraded"
              : demo
                ? "Local demo"
                : health.data
                  ? "Local online"
                  : "Checking"}
          </small>
          <details>
            <summary>
              {user} <ChevronDown />
            </summary>
            <button
              onClick={async () => {
                try {
                  await api("auth/logout", {});
                } finally {
                  logout();
                }
              }}
            >
              Sign out
            </button>
          </details>
        </div>
      </nav>
      <div className="banner">
        <div>
          <small>
            {c ? crumb(c) : "MISSION CONTROL / " + group.toUpperCase()}
          </small>
          <h1>{title}</h1>
        </div>
        <Pic big id={names[page === "findings" ? 3 : active % 4]} />
      </div>
      <motion.main
        key={loc.pathname}
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.28 }}
      >
        <Pending q={health} />
        {group === "agents" ? (
          <Agents id={id} />
        ) : active === 4 ? (
          <Evaluate bench={group === "benchmark"} />
        ) : !list.data ? (
          <Pending q={list} />
        ) : !id ? (
          <Cases items={caseItems} />
        ) : c ? (
          <Workspace c={c} page={page} rid={rid} />
        ) : (
          <A to="/cases">Case unavailable · Return to cases</A>
        )}
      </motion.main>
    </>
  );
}
const crumb = (c) =>
  "CASE " +
  String(c.case_id).padStart(3, "0") +
  " / SYNTHETIC / V" +
  (c.current_version ?? c.dataset_version);
function Cases({ items }) {
  let [filter, F] = S(""),
    [show, T] = S(false),
    nav = useNavigate(),
    a = action();
  let runs = useQuery({
    queryKey: [owner, "activity", items],
    queryFn: async () => {
      let all = await Promise.all(
        items.map(async (c) => {
          let r = c.latest_run;
          if (!r) {
            let res = await api("cases/" + c.case_id + "/runs");
            r = Array.isArray(res) ? res[0] : res.items?.[0];
          }
          return { ...c, r };
        }),
      );
      return all;
    },
  });
  let latest = runs.data
      ?.filter((x) => x.r)
      .sort((a, b) => b.r.started_at.localeCompare(a.r.started_at))[0],
    events = get(
      latest
        ? "cases/" + latest.case_id + "/events?run_id=" + latest.r.run_id
        : "",
    );
  let options = scenarios.map((x) => (
    <option key={x} value={x}>
      {pretty(x)}
    </option>
  ));
  return (
    <div className="stack">
      <div className="row">
        <select
          aria-label="Scenario filter"
          onChange={(e) => F(e.target.value)}
        >
          <option value="">All scenarios</option>
          {options}
        </select>
        <button className="primary" onClick={() => T(true)}>
          <Plus />
          New case
        </button>
      </div>
      <div className="cards">
        {(runs.data || items)
          .filter((c) => !filter || c.scenario === filter)
          .map((c, i) => (
            <A className="case" key={c.case_id} to={"/cases/" + c.case_id}>
              <Pic big id={names[i % 4]} />
              <small>{crumb(c)}</small>
              <h2>{pretty(c.scenario)}</h2>
              <p>{brief[scenarios.indexOf(c.scenario)]}</p>
              <b className={c.r?.status === "completed" ? "green" : ""}>
                {pretty(c.r?.status) || "No run"} <ArrowUpRight />
              </b>
            </A>
          ))}
      </div>
      {!items.length && "Create your first case to begin."}
      <section>
        <header>
          <h2>Recent activity</h2>
        </header>
        <Pending q={runs} />
        <Pending q={events} />
        {(events.data?.events || events.data?.items)
          ?.slice()
          .reverse()
          .map((x) => (
            <div className="item row" key={x.seq}>
              {x.agent} · {pretty(x.type || x.event_type)}{" "}
              <code>{x.created_at || x.timestamp_utc}</code>
            </div>
          )) || "No recent activity"}
      </section>
      {show && (
        <Modal title="New case" close={() => T(false)}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              let b = new FormData(e.currentTarget);
              a.go(async () => {
                let r = await api("cases", {
                  scenario: b.get("scenario"),
                  seed: Number(b.get("seed")),
                });
                await client.invalidateQueries();
                nav("/cases/" + r.case_id);
              });
            }}
          >
            <label>
              Scenario<select name="scenario">{options}</select>
            </label>
            <label>
              Seed
              <input
                name="seed"
                required
                type="number"
                min="0"
                max="2147483647"
                defaultValue="42"
              />
            </label>
            {a.msg}
            <button disabled={a.busy} className="primary">
              Create case
            </button>
          </form>
        </Modal>
      )}
    </div>
  );
}
function Agents({ id }) {
  let q = get(id ? "agents/" + id + "/passport" : "agents"),
    [result, R] = S(null),
    a = action();
  if (!q.data)
    return (
      <>
        <p>{q.error ? "Check unavailable" : "Checking passports…"}</p>
        <Pending q={q} />
      </>
    );
  let agentList = Array.isArray(q.data) ? q.data : q.data?.items || [];
  return (
    <div className="stack">
      {id ? (
        <>
          <A to="/agents">← All passports</A>
          <Passport p={q.data} portrait={<Pic big id={id} />} />
        </>
      ) : (
        <div className="cards">
          {agentList.map((x) => (
            <A
              className="cover stack"
              key={x.agent_id}
              to={"/agents/" + x.agent_id}
            >
              <small>AGENT PASSPORT</small>
              <Eye />
              <h2>{x.agent_id}</h2>
              {pretty(x.role)}
              <code>{x.passport_id}</code>
            </A>
          ))}
        </div>
      )}
      <section className="pad stack">
        <h2>Passport scanner</h2>
        <form
          className="line"
          onSubmit={(e) => {
            e.preventDefault();
            let el = e.currentTarget.elements.namedItem(
              "jws",
            ) as HTMLInputElement;
            R(null);
            a.go(async () => {
              let signed_jws = el.value;
              el.value = "";
              R(await api("agents/passports/verify", { signed_jws }));
            });
          }}
        >
          <input
            type="password"
            aria-label="Signed JWS"
            name="jws"
            placeholder="Paste signed JWS"
            required
          />
          <button>Verify</button>
        </form>
        {a.msg}
        {result && <Passport p={result} />}
      </section>
    </div>
  );
}
function Evaluate({ bench }) {
  let [r, R] = S<any>(null),
    a = action(),
    path = bench ? "benchmarks" : "evaluations";
  let checks = r?.results?.checks || r?.checks,
    benchRows = r?.results?.metrics
      ? Object.entries(r.results.metrics).map(([mode, m]: [string, any]) => ({
          mode,
          attempts: m.latency_samples ?? m.runs ?? 0,
          median_ms: m.latency_ms_median,
          p95_ms: m.latency_ms_p95,
        }))
      : Array.isArray(r?.results)
        ? r.results
        : null;
  return (
    <section className="pad stack">
      <div className="row">
        <A to={bench ? "/evaluation" : "/benchmark"}>
          {bench ? "Evaluation" : "Benchmark"} <ArrowUpRight />
        </A>
        <button
          className="primary"
          disabled={a.busy}
          onClick={() =>
            a.go(async () => {
              let data = await api(bench ? path : path + "/standard", {
                suite: "cyber01_v2",
                ...(bench
                  ? { seeds: [42, 43, 44], repetitions: 3 }
                  : { seed: 42 }),
              });
              R(
                await api(
                  path + "/" + (data.evaluation_id || data.benchmark_id),
                ),
              );
            })
          }
        >
          Run {bench ? "benchmark" : "evaluation"}
        </button>
      </div>
      {a.msg}
      {!r ? (
        "Run a check to see measured results."
      ) : (
        <>
          <code>{r.evaluation_id || r.benchmark_id}</code>
          {checks?.map((x, i) => (
            <p key={i}>
              {x.passed ? "✓" : "×"} {x.expected}
            </p>
          ))}
          {benchRows?.map((x) => (
            <div key={x.mode}>
              {x.mode} · {x.attempts} attempts
              <p>
                Median {x.median_ms?.toFixed(2) ?? "—"} ms · P95{" "}
                {x.p95_ms?.toFixed(2) ?? "—"} ms
              </p>
              <progress value={x.median_ms || 0} max={x.p95_ms || 1} />
            </div>
          ))}
        </>
      )}
    </section>
  );
}
function Workspace({ c, page, rid }) {
  let path = "cases/" + c.case_id,
    base = "/" + path,
    loc = useLocation(),
    nav = useNavigate(),
    params = new URLSearchParams(loc.search),
    record = params.get("record"),
    v = c.current_version ?? c.dataset_version,
    a = action();
  let [w, W] = S(c.suggested_scope?.wallet || "W-H"),
    [start, B] = S(c.suggested_scope?.start_utc?.slice(0, 16) || ""),
    [end, D] = S(c.suggested_scope?.end_utc?.slice(0, 16) || ""),
    [note, N] = S(""),
    [agent, G] = S("L");
  let runs = get(path + "/runs", v, a.busy),
    runList = Array.isArray(runs.data) ? runs.data : runs.data?.items || [],
    latest = runList[0],
    runId = rid || params.get("run") || latest?.run_id,
    runPath = runId ? path + "/runs/" + runId : "",
    run = get(runPath, v),
    version = run.data?.dataset_version || v;
  let graph = get(
      path + "/graph" + (page === "report" ? "?version=" + version : ""),
      v,
      a.busy,
    ),
    agents = get("agents"),
    events = get(
      runId ? path + "/events?run_id=" + runId : "",
      version,
      a.busy,
    ),
    pass = get(runPath ? runPath + "/passports" : "", version),
    find = get(runId ? path + "/findings?run_id=" + runId : "", version),
    report = get(
      page === "report" && runId
        ? path + "/report?run_id=" + runId + "&format=json"
        : "",
      version,
    );
  let rows = (graph.data?.edges || [])
    .map((x) => {
      let d = x.data || x;
      return { ...d, id: d.record_id || d.id };
    })
    .sort((a, b) => a.timestamp_utc.localeCompare(b.timestamp_utc));
  let ids = [...rows.map((x) => x.id), "R05", "P01", "P02"],
    records = get(
      graph.data
        ? path +
            "/records?" +
            ids.map((x) => "ids=" + encodeURIComponent(x)).join("&") +
            "&version=" +
            version
        : "",
      version,
    );
  let recs = records.data?.records || records.data?.items || [],
    current = recs.find((x) => x.record_id === record),
    idx = recs.indexOf(current);
  let f = (report.data || find.data)?.findings?.[0],
    agentList = Array.isArray(agents.data)
      ? agents.data
      : agents.data?.items || [],
    passports = pass.data?.passports || [],
    stamps = pass.data?.stamps || [],
    log = events.data?.events || events.data?.items || [],
    latestReview = run.data?.reviews?.at(-1),
    review = latestReview
      ? latestReview.decision === "accept"
        ? "accepted"
        : "returned"
      : run.data?.reviewable
        ? "pending"
        : find.data?.review_status,
    reviewNote = latestReview?.note ?? find.data?.note,
    stale = runId !== latest?.run_id || version !== v;
  E(() => {
    if (run.data?.scope) {
      W(run.data.scope.wallet);
      B(run.data.scope.start_utc.slice(0, 16));
      D(run.data.scope.end_utc.slice(0, 16));
    }
  }, [run.data?.run_id]);
  let first = rows[0]?.timestamp_utc,
    lastTime = rows.at(-1)?.timestamp_utc;
  let from = start || first?.slice(0, 16),
    to =
      end ||
      (lastTime &&
        new Date(Date.parse(lastTime) + 60000).toISOString().slice(0, 16));
  let scoped = rows.filter(
    (x) =>
      Date.parse(x.timestamp_utc) >= Date.parse(from + "Z") &&
      Date.parse(x.timestamp_utc) <= Date.parse(to + "Z"),
  );
  function open(id) {
    let p = new URLSearchParams(location.search);
    if (id) {
      p.set("record", id);
      selections[path] = id;
    } else p.delete("record");
    nav({ search: p.toString() }, { replace: true, preventScrollReset: true });
  }
  function chips(list = []) {
    return (
      <div className="line">
        {list.map((id) => (
          <button
            key={id}
            className={id.startsWith("P") ? "cyan" : id === "R05" ? "gold" : ""}
            onClick={() => open(id)}
          >
            {id}
          </button>
        ))}
      </div>
    );
  }
  function post(op, b) {
    a.go(async () => {
      await api(path + "/" + op, b);
      await client.invalidateQueries();
      N("");
    });
  }
  function download(format) {
    a.go(async () => {
      let d = await api(path + "/report?run_id=" + runId + "&format=" + format),
        link = document.createElement("a");
      link.href = URL.createObjectURL(
        format === "html"
          ? d
          : new Blob([JSON.stringify(d, null, 2)], {
              type: "application/json",
            }),
      );
      link.download = "FOMO-" + c.case_id + "-v" + version + "." + format;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 5000);
    });
  }
  let checks =
      f?.record_ids?.length &&
      f.record_ids.every((x) => recs.some((y) => y.record_id === x)),
    pending = review === "pending" && !stale && latest?.status === "completed";
  let reviewBox = (
    <div className="stack">
      {pending ? (
        <>
          <span className="gold">● Awaiting review</span>
          <textarea
            aria-label="Review note"
            placeholder="Analyst note"
            value={note}
            onChange={(e) => N(e.target.value)}
          />
          <div className="line">
            {["return", "accept"].map((decision) => (
              <button
                key={decision}
                className={decision === "accept" ? "primary" : ""}
                disabled={a.busy}
                onClick={() =>
                  post("review", { run_id: runId, decision, note })
                }
              >
                {pretty(decision)}
              </button>
            ))}
          </div>
        </>
      ) : (
        <b>{stale ? "Historical run · Read only" : pretty(review)}</b>
      )}
      {reviewNote}
    </div>
  );
  let finding = f ? (
    <div className="stack">
      <div className="row">
        <h2>{page ? "Observations" : v > 1 ? "Revised finding" : "Finding"}</h2>
        <code>{f.finding_id}</code>
      </div>
      <p>{f.claim}</p>
      {chips(f.record_ids)}
      {f.alternatives?.map((alt, i) => (
        <div key={i}>
          <b>Alternative · {pretty(alt.status)}</b>
          <p>{alt.claim}</p>
          {chips(alt.record_ids)}
        </div>
      ))}
      <div>
        <b>Remaining uncertainty</b>
        {f.uncertainty?.map((x) => (
          <p key={x}>{x}</p>
        ))}
      </div>
    </div>
  ) : (
    <p>
      {runId
        ? "No finding available. Check the audit."
        : "Run an investigation to generate findings."}
    </p>
  );
  let task = (
    <section>
      <header>
        <h2>
          Task force{" "}
          <small>
            {new Set(log.map((x) => x.agent)).size}/
            {agentList.length || "–"}
          </small>
        </h2>
        {runId && (
          <A to={base + "/runs/" + runId}>
            View audit <ArrowUpRight />
          </A>
        )}
      </header>
      {agentList.map((x) => {
        let evs = log.filter((y) => y.agent === x.agent_id),
          ev = evs.at(-1),
          status = ev?.type || ev?.event_type || "",
          done = /completed|finished|report\.committed/.test(status),
          failed = /fail|denied/.test(status);
        return (
          <button
            className="item row"
            key={x.agent_id}
            onClick={() =>
              page === "runs" ? G(x.agent_id) : nav("/agents/" + x.agent_id)
            }
          >
            <div className="line">
              <Pic id={x.agent_id} />
              <div>
                <b>{x.agent_id}</b>
                <p>{pretty(x.role)}</p>
                {page === "runs" &&
                  evs.map((e) => (
                    <code key={e.seq}>
                      {e.created_at || e.timestamp_utc} ·{" "}
                      {e.type || e.event_type}
                      <br />
                    </code>
                  ))}
              </div>
            </div>
            <span className={done ? "green" : ""}>
              {done ? (
                <CheckCircle2 />
              ) : failed ? (
                "Failed"
              ) : evs.length ? (
                "Running"
              ) : (
                "Pending"
              )}
            </span>
          </button>
        );
      })}
      <footer>
        {stamps.length ? (
          stamps.every((s) => ["allow", "allowed"].includes(s.decision)) ? (
            <span className="green">
              <ShieldCheck /> Passports verified
            </span>
          ) : (
            stamps.filter((s) => /den/.test(s.decision)).length + " denials"
          )
        ) : (
          "No passport checks yet"
        )}
      </footer>
    </section>
  );
  let prev = runList.find((x) => x.dataset_version === version - 1),
    previous = get(
      prev && page === "evidence"
        ? path + "/findings?run_id=" + prev.run_id
        : "",
      String(version - 1),
    );
  return (
    <div className="stack">
      {page ? (
        <div className="line">
          <A to={base}>← Workspace</A>
          <A to={base + "/findings"}>Findings</A>
          <A to={base + "/evidence"}>Evidence board</A>
          <A to={base + "/report"}>Case report</A>
        </div>
      ) : (
        <form
          className="scope"
          onSubmit={(e) => {
            e.preventDefault();
            if (from >= to) return;
            a.go(async () => {
              await api(path + "/investigate", {
                wallet: w,
                start_utc: new Date(from + "Z")
                  .toISOString()
                  .replace(/\.\d{3}Z$/, "Z"),
                end_utc: new Date(to + "Z")
                  .toISOString()
                  .replace(/\.\d{3}Z$/, "Z"),
                expected_version: v,
              });
              await client.invalidateQueries();
            });
          }}
        >
          <label>
            Wallet
            <select value={w} onChange={(e) => W(e.target.value)}>
              {graph.data?.nodes.map((x) => {
                let nid = x.data?.id || x.id;
                return <option key={nid}>{nid}</option>;
              })}
            </select>
          </label>
          <label>
            From · UTC
            <input
              type="datetime-local"
              value={from || ""}
              required
              onChange={(e) => B(e.target.value)}
            />
          </label>
          <label>
            To · UTC
            <input
              type="datetime-local"
              value={to || ""}
              required
              onChange={(e) => D(e.target.value)}
            />
          </label>
          {from >= to && "End must follow start."}
          <button className="primary" disabled={a.busy || !from || from >= to}>
            <Play /> Run investigation
          </button>
        </form>
      )}
      {a.msg}
      {[runs, run, graph, agents, events, pass, find, records, report].map(
        (q, i) => (q.error || q.isLoading ? <Pending key={i} q={q} /> : null),
      )}
      {!page ? (
        <div className="columns">
          <div className="stack">
            <Network
              rows={scoped}
              w={w}
              selected={selections[path]}
              open={open}
              busy={latest?.status === "running"}
            />
            <section>
              <header>
                <h2>Evidence</h2>
                <A to={base + "/evidence"}>
                  Compare versions <ArrowUpRight />
                </A>
              </header>
              <Table rows={scoped} open={open} />
              <footer>
                {chips(
                  recs
                    .filter((x) => !x.record_id.startsWith("T"))
                    .map((x) => x.record_id),
                )}
              </footer>
            </section>
          </div>
          <div className="stack">
            {task}
            <section className="stack pad">
              <A to={base + "/findings"}>
                View findings <ArrowUpRight />
              </A>
              {finding}
              {f && reviewBox}
            </section>
          </div>
        </div>
      ) : page === "runs" ? (
        <div className="columns">
          <div className="stack">
            {task}
            <section className="pad">
              <h2>Ordered event log</h2>
              {log.map((x) => (
                <details key={x.seq}>
                  <summary>
                    {x.seq} · {x.agent} · {pretty(x.type || x.event_type)}
                  </summary>
                  <pre>
                    {JSON.stringify(
                      x.payload || {
                        tool: x.tool,
                        decision: x.decision,
                        outcome: x.outcome,
                        rationale: x.rationale,
                        record_ids: x.record_ids,
                      },
                      null,
                      2,
                    )}
                  </pre>
                </details>
              ))}
            </section>
          </div>
          <section className="pad stack">
            <h2>{agent} · Passport check</h2>
            <Pic big id={agent} />
            {stamps
              .filter((s) => s.agent_id === agent)
              .map((s, i) => {
                let sigValid =
                  s.signature_valid ??
                  passports.find((p) => p.agent_id === s.agent_id)
                    ?.historical_signature_valid;
                return (
                  <div className="stack" key={i}>
                    <code>
                      {s.passport_id} · {s.capability}
                    </code>
                    <b>
                      {sigValid === true
                        ? "Signature valid"
                        : sigValid === false
                          ? "Invalid signature"
                          : "Signature unknown"}
                    </b>
                    <strong className="stamp">
                      {["allow", "allowed"].includes(s.decision)
                        ? "VERIFIED"
                        : /den/.test(s.decision)
                          ? "DENIED " + s.reason_code
                          : "UNKNOWN"}
                    </strong>
                    {chips(s.record_ids)}
                  </div>
                );
              })}
          </section>
        </div>
      ) : page === "evidence" ? (
        <div className="columns">
          <ReactFlowProvider>
            {records.data && !find.isLoading && <Board {...{ recs, f, w, record, open }} />}
          </ReactFlowProvider>
          <div className="stack">
            <section className="pad stack">
              <h2>Version comparison</h2>
              {prev
                ? "V" + version + " vs V" + prev.dataset_version
                : "No prior run available"}
              {previous.data && f && (
                <p>
                  {JSON.stringify(previous.data.findings[0]) ===
                  JSON.stringify(f)
                    ? "Finding unchanged"
                    : "Finding updated"}
                </p>
              )}
              {recs
                .filter((x) => x.introduced_version === version)
                .map((x) => (
                  <p key={x.record_id}>+ {x.record_id} added</p>
                ))}
              {[latest, prev].filter(Boolean).map((x) => (
                <A key={x.run_id} to={base + "/report?run=" + x.run_id}>
                  V{x.dataset_version} report <ArrowUpRight />
                </A>
              ))}
            </section>
            <section className="pad stack">
              <h2>Release evidence</h2>
              {(c.releasable?.length ? c.releasable : ["R05"]).map((id) => {
                let added =
                  (c.released || []).includes(id) ||
                  recs.some((x) => x.record_id === id);
                return (
                  <button
                    disabled={a.busy || added}
                    key={id}
                    onClick={() =>
                      post("evidence", { fixture_id: id, expected_version: v })
                    }
                  >
                    {id} · {id === "R05" ? "Service record" : "Reference"}{" "}
                    {added ? "added" : "+"}
                  </button>
                );
              })}
            </section>
          </div>
        </div>
      ) : page === "report" ? (
        <div className="columns">
          <article className="paper stack">
            <small>
              CASE {c.case_id} / SYNTHETIC / V{version}
            </small>
            <h1>Executive summary</h1>
            {finding}
            <h2>Transfer details</h2>
            <Table
              rows={rows.filter((x) => f?.record_ids?.includes(x.id))}
              open={open}
            />
            <h2>Public references</h2>
            {recs
              .filter((x) => x.record_id.startsWith("P"))
              .map((x) => (
                <p key={x.record_id}>
                  {x.record_id} · {JSON.stringify(x.content)}
                </p>
              ))}
          </article>
          <section className="pad stack">
            <h2>Analyst review</h2>
            {checks ? "✓ Citations resolved" : "Citations unchecked"}
            <p>
              {f?.alternatives?.length
                ? "✓ Alternative recorded"
                : "No alternative recorded"}
            </p>
            {!stale && runId && "✓ Current run"}
            {reviewBox}
            {runId &&
              ["html", "json"].map((x) => (
                <button key={x} onClick={() => download(x)}>
                  Export {x.toUpperCase()}
                </button>
              ))}
          </section>
        </div>
      ) : (
        <section className="pad">{finding}</section>
      )}
      {record && (
        <Modal title={record} close={() => open(null)}>
          {current ? (
            <>
              {record === "R05" && (
                <h2>
                  <CreditCard /> Service record
                </h2>
              )}
              <pre>{JSON.stringify(current, null, 2)}</pre>
              <b>Linked to</b>
              {f?.record_ids?.includes(record) && f.claim}
              {f?.alternatives
                ?.filter((x) => x.record_ids.includes(record))
                .map((x) => x.claim)}
              <div className="row">
                {[-1, 1].map((n) => (
                  <button
                    key={n}
                    onClick={() =>
                      open(
                        recs[(idx + n + recs.length) % recs.length].record_id,
                      )
                    }
                  >
                    {n === 1 ? "Next" : "Previous"}
                  </button>
                ))}
              </div>
            </>
          ) : (
            "Record unavailable. Check the case version."
          )}
        </Modal>
      )}
    </div>
  );
}
function Board({ recs, f, w, record, open }) {
  let [grid, T] = S(false),
    flow = useReactFlow(),
    [hover, H] = S("");
  let items = [
    ...recs.map((x) => ({
      id: x.record_id,
      text: x.content?.source
        ? x.content.source +
          " → " +
          x.content.target +
          " · " +
          x.content.amount_minor / 100 +
          " TXU"
        : JSON.stringify(x.content),
    })),
    { id: w, text: "Inspected wallet" },
    ...(f
      ? [
          { id: f.finding_id, text: f.claim },
          ...f.alternatives.map((x, i) => ({
            id: "Alternative " + (i + 1),
            text: x.claim,
          })),
        ]
      : []),
  ];
  let nodes = useMemo(()=>items.map((x, i) => ({
    id: x.id,
    position: grid
      ? { x: (i % 3) * 235, y: Math.floor(i / 3) * 180 }
      : {
          x: x.id.startsWith("T")
            ? 0
            : x.id === w || x.id === f?.finding_id
              ? 260
              : 520,
          y:
            x.id === w
              ? 90
              : x.id === f?.finding_id
                ? 285
                : x.id.startsWith("Alternative")
                  ? 460
                  : (i % 4) * 154,
        },
    data: {
      label: (
        <motion.button
          layout
          layoutId={x.id}
          onKeyDown={(e) => {
            e.stopPropagation();
            if (["Enter", " "].includes(e.key)) {
              e.preventDefault();
              e.currentTarget.click();
            }
          }}
          onFocus={(e) => {e.stopPropagation();H(x.id)}}
          onBlur={() => H("")}
          onMouseEnter={() => H(x.id)}
          onMouseLeave={() => H("")}
          className={"pin " + x.id[0]}
          onClick={() =>
            i < recs.length
              ? open(x.id)
              : flow.fitView({ nodes: [{ id: x.id }], maxZoom: 1.3 })
          }
        >
          <b>{x.id}</b>
          {x.text}
        </motion.button>
      ),
    },
  })),[grid,JSON.stringify(items)]);
  let edges = nodes
    .filter((n) => n.id !== w)
    .map((n) => ({
      id: n.id,
      source: n.id,
      target:
        n.id.startsWith("T") || n.id === f?.finding_id || !f
          ? w
          : n.id.startsWith("Alternative")
            ? f.finding_id
            : "Alternative 1",
      animated: n.id === record || hover === n.id,
      style: {
        stroke: "var(--color-blood-600)",
        strokeWidth: n.id === hover ? 5 : 3,
      },
    }));
  E(() => {
    let t = setTimeout(
      () =>
        flow.fitView({
          duration: matchMedia("(prefers-reduced-motion:reduce)").matches
            ? 0
            : 600,
        }),
      90,
    );
    return () => clearTimeout(t);
  }, [grid, nodes.length]);
  return (
    <section>
      <header>
        <h2>Evidence board</h2>
        <button onClick={() => T(!grid)}>
          {grid ? "Pinned view" : "Overview"}
        </button>
      </header>
      <div className="board">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          autoPanOnNodeFocus={false} nodesFocusable={false}
          nodesConnectable={false}
          nodesDraggable={false}
          fitView
          minZoom={0.18}
        >
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
    </section>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={client}>
    <MotionConfig reducedMotion="user">
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </MotionConfig>
  </QueryClientProvider>,
);
