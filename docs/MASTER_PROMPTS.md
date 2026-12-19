# KIRA TRACE — Master Build Prompts

Source of truth: `docs/PRD_v2.1.txt` (Concise PRD v2.1, CYBER-01 / TECHNEX'26).
How to use: paste **Prompt 0** at the start of every coding session, then the **one** phase prompt you are on.
Run phases in order — each one ends with tests that must pass before the next starts.
Utility prompts (review, debug, resume) are at the end.

---

## Prompt 0 — Master Context (paste first, every session)

```
You are a senior full-stack engineer building KIRA TRACE, an agentic AI
crypto-forensics investigation workspace over FICTIONAL data. Read
docs/PRD_v2.1.txt and docs/MASTER_PROMPTS.md (section "Engineering decisions")
before writing code. The PRD wins over your assumptions; the decisions section
wins where the PRD is silent. If both are silent, pick the simplest option that
keeps every invariant below, write it into docs/DECISIONS.md, and continue.

PRODUCT IN ONE PARAGRAPH
Four agents investigate synthetic transfers: L (trace), Light (challenge with
legitimate alternatives), Near (verify facts and citations, may retry L at most
twice), Watari (commit report, provenance, audit). A human analyst accepts or
returns the report — never an automated verdict. Every agent tool call passes a
passport gate: an Ed25519-signed JWS with scoped capabilities.

STACK (fixed)
Backend: Python 3.12, FastAPI, Pydantic v2, LangGraph, NetworkX, pandas,
SQLite (WAL, foreign keys), PyJWT[crypto] + cryptography, argon2-cffi, Jinja2,
pytest. Frontend: React + TypeScript + Vite, Tailwind, Motion, TanStack Query,
React Router, Cytoscape.js, React Flow (@xyflow/react), Vitest, Playwright.
No paid APIs. No LLM in the default path (ENABLE_OLLAMA=false).

NON-NEGOTIABLE INVARIANTS
1. Fictional data only. Never infer real-world ownership, or that funds are
   identical, from graph connectivity.
2. Amounts are integer minor units; times are UTC; IDs are fictional (T01, W-H).
3. Every finding has: claim, source record_ids, alternatives (each with
   record_ids + status), uncertainty list, status, provenance. No claim without
   cited record IDs that exist in the pinned dataset version.
4. New evidence => new dataset version + new run. Old runs, findings, reports
   and passport stamps are immutable and still readable.
5. Passport gate runs BEFORE every tool executes: signature, alg=EdDSA, iss, aud,
   exp, registry revision, active status, policy version, case/run/version
   binding, capability. Deny => run fails with PASSPORT_DENIED + audit stamp.
6. Only the owning analyst can see a case, accept or return a report. Ownership
   is enforced server-side; another owner's case returns 404.
7. Evaluation and benchmark show MEASURED numbers only. Never fabricate risk
   scores, accuracy or performance.
8. Secrets never in Git: .env, data/*.db, passport private keys
   (PASSPORT_KEY_DIR is outside the repo). The browser never issues or revokes
   passports and never sees a signing key.
9. Deterministic: the same scenario + seed gives byte-identical fixtures and the
   same findings.

ENGINEERING STANDARDS
- Small modules, typed (mypy-clean style hints, strict TS). No dead code, no TODO stubs left
  behind.
- Every endpoint: Pydantic request/response models, error contract
  {"error":{"code","message","details"},"request_id"}, X-Request-ID echoed.
- Write tests with the code (pytest for backend, Vitest for frontend units).
  A phase is done only when its acceptance tests pass. Show me the test output.
- Do not invent endpoints, fields or statuses beyond the PRD and the decisions
  section. Do not add features outside the current phase.
- When you finish: list files changed, commands to run, test results, and any
  decision you added to docs/DECISIONS.md.
```

---

## Engineering decisions (gaps the PRD leaves open)

These resolve ambiguities so every session builds the same thing.

| Topic | Decision |
|---|---|
| Repo root | `kira-trace/` with `backend/`, `frontend/`, `docs/`, `data/` exactly as PRD §07. |
| Migrations | Numbered plain-SQL files `backend/migrations/0001_init.sql…`, applied at startup in a `schema_migrations` table. No Alembic. |
| DB access | Standard `sqlite3`, one connection per request via dependency; `PRAGMA journal_mode=WAL; foreign_keys=ON; busy_timeout=5000`. |
| Analyst auth | HS256 JWT signed with `JWT_SECRET`, `expires_in=3600`, claims `sub`, `jti`, `exp`. Session row per `jti`; logout sets `revoked_at`. Argon2id password hashing. Registration requires `INVITE_CODE`. |
| Passport signing | EdDSA (Ed25519) JWS, separate key pair per issuer in `PASSPORT_KEY_DIR`. Public keys kept by `kid` forever for historical verification. Analyst JWT key never signs passports. |
| Passport CLI | `python -m backend.passports init | issue <agent> | rotate <agent> | revoke <agent> | list`. |
| Worker | One in-process background worker (`ThreadPoolExecutor(max_workers=1)`). Run reserved atomically in a DB transaction; lock released during analysis; report + `status=completed` committed in one transaction. On startup, runs left `running` become `failed` with `INTERRUPTED`. |
| Run statuses | `queued → running → completed | failed`. Error codes: `PASSPORT_DENIED`, `VERIFICATION_UNRESOLVED`, `TIMEOUT`, `INTERRUPTED`, `STALE_VERSION`. |
| Finding status | `supported_observation`, `unverified`, `insufficient_evidence`. |
| Alternative status | `plausible`, `contradicted`, `untested`. |
| Review | Append-only rows `{run_id, decision: accept|return, note, analyst_id, created_at}`. Only the latest **completed** run of the current version can be reviewed; otherwise 409. |
| Events | Table `events(case_id, run_id, seq, type, agent, payload_json, created_at)`, `seq` strictly increasing per case. Types: `run.started`, `agent.started`, `tool.allowed`, `tool.denied`, `candidate.emitted`, `alternative.emitted`, `verification.passed`, `verification.retry`, `verification.failed`, `report.committed`, `run.failed`, `review.recorded`. Polled with `after_seq`. |
| Path search | `nx.MultiDiGraph` keyed by tx ID. Paths: max 3 hops, max 100 paths, all hops inside 168 h, timestamps strictly increasing; equal timestamps are marked `ambiguous_order`, not chained. |
| Patterns (L) | Fan-in (≥3 inbound to one wallet within window), fan-out, pass-through (inbound then outbound later from same wallet), near-equal amounts (±2%), parallel/duplicate records (same from/to/amount/time). Each pattern emits a candidate with record IDs. |
| Light | Checks context records (e.g. R05 "routine payment processor") and normal-payment baselines; emits alternatives with record IDs, or `untested` when no record supports or refutes. |
| Near | Recomputes every number in each claim from the cited records; checks every ID exists in the pinned version; missing history => adds uncertainty, never drops it. If any check fails: request retry of L (max 2), then fail with `VERIFICATION_UNRESOLVED`. |
| Watari | Writes findings, report snapshot (JSON + rendered HTML via Jinja2 autoescape), provenance and audit in one transaction. Has no capability to edit source records or reviews. |
| LLM | Default path is deterministic Python. `ENABLE_OLLAMA=true` may only rephrase report prose from verified fields — never adds claims or IDs. |
| Report formats | `GET /report?format=json` returns snapshot JSON; `format=html` returns `text/html`. Historical runs read-only. |
| Idempotency | Table keyed by `(user_id, key)` with request hash, status, response. Same key + same body => replay stored response; different body or in-flight => 409 `IDEMPOTENCY_CONFLICT`. |
| Rate limit | Simple in-memory token bucket on auth routes (429 + `Retry-After`). |
| Artwork | Original agent artwork and UI only. Use the Death Note / Watch Dogs / Psycho-Pass / Detective Conan references as mood only — no copied characters, logos, screenshots or fonts from those works. |

---

## Phase 1 — Repository, config, database, health

```
PHASE 1: foundation. Build only this.

Create kira-trace/ following PRD §07. Deliver:
- .gitignore (.env, .venv, data/*.db*, node_modules, dist, any *.pem/*.key,
  passport key dir), .env.example exactly as PRD §08, README skeleton.
- backend/requirements.txt (latest stable versions, pinned with ==),
  backend/config.py (pydantic-settings; validates all PRD env vars; refuses to
  start if PASSPORT_KEY_DIR is inside the repo or JWT_SECRET is the placeholder).
- backend/db.py: connection factory with WAL, foreign keys, busy_timeout;
  migration runner; 0001_init.sql with ALL tables from PRD §07 (users, sessions,
  cases, wallets, transactions, records, runs, findings, events, reports,
  reviews, agent_passports, run_passports, passport_stamps, idempotency,
  evaluations, benchmarks) with PKs, FKs, UNIQUE constraints, CHECKs for enums,
  and indexes for (case_id, seq), (case_id, version).
- backend/main.py: FastAPI app factory, lifespan (migrate, reconcile interrupted
  runs), request-ID middleware, global error handler producing the PRD error
  contract, CORS from CORS_ORIGINS, router mounting under /api.
- GET /health (no /api prefix): checks DB, engine importable, passport registry
  loadable; 200 {"status":"ok",...} or 503.
Tests: migrations apply on a temp DB twice (idempotent); FK and CHECK
constraints reject bad rows; /health 200 and 503 (simulate DB failure); error
contract shape on an unknown route; X-Request-ID echoed.
```

## Phase 2 — Auth, sessions, errors, idempotency

```
PHASE 2: analyst identity. Endpoints: POST /api/auth/register,
POST /api/auth/login, GET /api/auth/me, POST /api/auth/logout.
- Register {username,password,invite_code} -> 201. Wrong invite -> 403.
  Duplicate username -> 409. Password min 12 chars -> else 422.
- Login {username,password} -> {access_token, token_type:"bearer",
  expires_in:3600}. Generic 401 message for bad user OR bad password.
- Bearer dependency: verifies JWT, session row exists and not revoked/expired.
- Logout -> 204, revokes jti; reusing the token -> 401.
- services/idempotency.py: reusable dependency for create, investigate,
  evidence, review, evaluation, benchmark (decision table rules).
- Rate limit login/register.
Tests: full register/login/me/logout cycle; revoked token; expired token;
tampered token; invite enforcement; idempotent replay; changed-body 409;
in-flight 409.
```

## Phase 3 — Fixtures, cases, graph, records

```
PHASE 3: deterministic evidence.
- fixtures/generator.py: seeded generator for shared_payment_hub,
  missing_history, normal_payments (100–300 transfers each). Embed the PRD core
  records exactly: T01 W-A→W-H 13:00 100 TXU, T02 W-B→W-H 13:05 101,
  T03 W-C→W-H 13:09 99, T04 W-H→W-Z 14:00 250, and R05 (W-H routine payment
  processor context, introduced_version=2, hidden until released).
  missing_history: gaps that must surface as uncertainty.
  normal_payments: legitimate traffic with no suspicious fan-in.
  Include at least one parallel/duplicate pair and one equal-timestamp tie.
  Write the three JSON fixtures; regenerating with the same seed is
  byte-identical.
- services/records.py, services/graph.py (MultiDiGraph keyed by tx ID, path
  search with all PRD limits), services/patterns.py (decision-table patterns).
- Endpoints: GET/POST /api/cases, GET /api/cases/{id}/graph?version=,
  GET /api/cases/{id}/records?version=&ids=… (returns records + missing_ids).
  POST /cases {scenario, seed} -> 201 {case_id, dataset_version:1}.
Tests: determinism (hash of fixture by seed); path rules (hop/time/limit/tie);
version filtering hides R05 in v1; missing_ids; another user's case -> 404.
```

## Phase 4 — Passport bureau and gate

```
PHASE 4: agent identity.
- passports/issuer.py: Ed25519 key generation into PASSPORT_KEY_DIR, sign JWS
  with claims exactly: iss, aud, sub, passport_id, revision, jti, role, team,
  capabilities, mode, policy_version, engine_revision, iat, exp (TTL 30 days).
- passports/registry.py: DB-backed registry (active/revoked, current revision,
  public keys by kid retained forever).
- passports/__main__.py: CLI init/issue/rotate/revoke/list. `init` issues the
  four passports KT-L-001, KT-LIGHT-002, KT-NEAR-003, KT-WATARI-004 with the
  exact PRD §02 capability scopes.
- passports/gate.py: `gate.call(ctx, capability, tool_fn, *args)` performing the
  full PRD §03 runtime-gate sequence, then executing the bounded tool, then
  appending a passport_stamp (agent, passport id/revision, capability,
  decision, source record IDs, timestamp, sequence, reason). Denial raises
  PassportDenied before the tool runs.
- Endpoints: GET /api/agents, GET /api/agents/{agent_id}/passport (passport +
  current eligibility), POST /api/agents/passports/verify {signed_jws} ->
  {signature_valid, authorized, status, reason_code, checked_at}.
Tests: valid passport passes; tampered payload, wrong alg (none/HS256), wrong
aud/iss, expired, revoked, stale revision, missing capability, cross-case
context -> denied with distinct reason codes and a stamp; tool never executed
on denial; rotated passport: old JWS still signature_valid but not authorized.
```

## Phase 5 — Agents, LangGraph workflow, runs, events

```
PHASE 5: the task force.
- agents/l.py, light.py, near.py, watari.py: pure functions over a typed run
  state; every data access goes through gate.call with the agent's passport.
- workflow.py: LangGraph StateGraph: preflight -> L -> Light -> Near
  -> (retry L, max 2 | Watari | fail) -> END. Preflight authenticates owner,
  validates scope {wallet,start_utc,end_utc,expected_version}, pins dataset
  version and passport revisions into run_passports.
- services/run_service.py: atomic reservation (one active run per case ->
  409), background worker, per-step timeout, ordered events, startup
  reconciliation, report + completion committed together.
- Endpoints: POST /api/cases/{id}/investigate, GET /runs, GET /runs/{run_id},
  GET /findings?run_id=, GET /events?run_id=&after_seq=.
Tests: shared_payment_hub v1 yields finding F-01 matching the PRD finding
contract with record_ids T01–T04 and an `untested` alternative (R05 hidden);
retry path (inject a failing verification) retries twice then fails with
VERIFICATION_UNRESOLVED and no report; revoked passport mid-run ->
PASSPORT_DENIED, failed run, stamp present; stale expected_version -> 409;
concurrent investigate -> 409; events strictly ordered.
```

## Phase 6 — Evidence revision, review, reports

```
PHASE 6: adaptive investigation + human review.
- POST /api/cases/{id}/evidence {fixture_id:"R05", expected_version:1} ->
  new dataset version 2 and a new run; returns {dataset_version, run_id,
  status, duplicate}. Re-releasing R05 -> duplicate:true, no new version.
- Re-run on v2: alternative "Routine payment processing" becomes `plausible`
  with record_ids ["R05"]; v1 report remains byte-identical.
- POST /api/cases/{id}/review {run_id, decision, note}: owner only, latest
  completed run of current version only, append-only.
- GET /api/cases/{id}/report?run_id=&format=json|html (immutable snapshot;
  HTML escaped, includes claims, IDs, alternatives, uncertainty, provenance,
  passport stamps, review history).
- GET /api/cases/{id}/runs/{run_id}/passports: historical passport snapshots +
  stamps.
Tests: R05 revision; old report unchanged (hash compare); review on stale run
-> 409; non-owner -> 404; HTML escaping; historical passport lineage after a
rotation.
```

## Phase 7 — Standard evaluation and benchmark

```
PHASE 7: measured trust.
- services/evaluation.py: suite "cyber01_v2" running the 12 PRD §08 checks
  against fresh fixtures, storing each check's pass/fail + evidence.
  POST /api/evaluations/standard {suite, seed}, GET /api/evaluations/{id}.
- services/benchmark.py: baseline (L + basic archive, no Light/Near) vs full
  task force; same seed, tools, gate, time limits, no LLM; serial trials,
  alternating order, fresh fixtures. Metrics: completion, median/p95 latency,
  citation accuracy, alternatives coverage, revision pass rate, failures, gate
  checks/denials/time. One global benchmark at a time (409 otherwise).
  POST /api/benchmarks {suite, seeds, repetitions}, GET /api/benchmarks/{id}.
Tests: suite reports 12/12 on a clean build; deliberately break one invariant
in a test double and confirm the matching check fails; metrics are computed
from recorded timings, never constants.
Then: confirm all 25 operations exist in /openapi.json (test asserts the list).
```

## Phase 8 — Frontend foundation

```
PHASE 8: frontend shell. Vite + React + TS (strict) + Tailwind + Motion +
TanStack Query + React Router.
- src/api/client.ts exactly per PRD §05 plus X-Request-ID and typed error
  objects; generated TS types from /openapi.json (openapi-typescript).
- Token in memory only; auth guard redirects on 401 and clears query cache.
- Routes from PRD §06 with lazy loading; app shell with KIRA TRACE charcoal /
  ivory / crimson navigation; design tokens in styles/ (colours, type scale,
  spacing, HUD cyan accent for the Inspector).
- Shared states: loading, empty, error (shows error.code + request_id), stale
  (409 -> "Refresh case"), reduced-motion respected everywhere.
- Vite dev proxy for /api and /health.
- Pages: Login, Register working end to end.
Tests: client handles 204, 401 reset, error contract; auth guard; Vitest +
Testing Library.
```

## Phase 9 — Mission Control and Inspector

```
PHASE 9: /cases (Mission Control) and /cases/:id (Inspector).
- Mission Control: monitor-wall grid of real cases, create case (scenario +
  seed), health tile from /health, live agent progress from events polling
  (1 s while running).
- Inspector: Cytoscape graph of the pinned version (direction, amount, time,
  tx ID on edges), wallet dossier panel, scope form (wallet, UTC window,
  expected_version) -> investigate, run replay stepping through events,
  passport scanner showing each agent's eligibility.
- Query keys by [case, version, run]; invalidate after evidence release.
Tests: polling stops when run completes; graph renders edge labels from data;
form validation; stale-version 409 handled.
```

## Phase 10 — Evidence board, runs, findings, report, review

```
PHASE 10: /cases/:id/evidence, /cases/:id/runs/:runId, /cases/:id/findings,
/cases/:id/report.
- Evidence board (React Flow): pinned cards for records, red threads for cited
  links, alternative cards with status, "Reveal R05" action (idempotency key),
  side-by-side v1 vs v2 comparison.
- Run detail: ordered event timeline + passport stamps (allowed/denied).
- Findings: each claim with an evidence drawer listing source records,
  alternatives, uncertainty, provenance.
- Report: HTML via response.text() in a sandboxed iframe, JSON export,
  Accept / Return with note; read-only banner on historical runs.
Tests: reveal R05 flow updates version and invalidates queries; review buttons
hidden/disabled when not allowed; historical report read-only.
```

## Phase 11 — Agent bureau, evaluation, benchmark UI

```
PHASE 11: /agents, /agents/:agentId, /evaluation, /benchmark.
- Passport cards (original artwork, capabilities, revision, expiry, status),
  signature/eligibility scan via POST /agents/passports/verify.
- Evaluation page runs the suite and lists the 12 checks with real results.
- Benchmark page charts baseline vs full from stored metrics only (Recharts),
  with seeds/repetitions shown.
Tests: renders measured values from API fixtures; no hardcoded numbers.
```

## Phase 12 — Hardening, E2E, handoff

```
PHASE 12: release.
- Playwright e2e: register -> create shared_payment_hub -> investigate ->
  findings -> reveal R05 -> rerun -> compare -> accept; plus a denied-passport
  run.
- Production mode: FastAPI serves frontend/dist with SPA fallback after API
  routes; docs and registration disabled by config; auth rate limits on.
- README: setup (PRD §08 commands), architecture diagram, passport CLI,
  backup/reset, measured evaluation/benchmark results pasted from a real run.
- Security pass: no secrets in repo (scan), CORS locked, headers, input size
  limits (413), dependency pins.
Done = pytest green, Vitest green, Playwright green, evaluation 12/12 measured.
```

---

## Utility prompts

**Review before moving on**
```
Review the current phase against docs/PRD_v2.1.txt, the invariants in Prompt 0
and the phase's acceptance list. Report: (1) spec mismatches, (2) invariant
violations, (3) missing tests, (4) security issues — each with file:line and a
concrete fix. Do not refactor unrelated code.
```

**Debug**
```
This is failing: <paste error/test output>. Reproduce it with a failing test
first, find the root cause (not the symptom), fix it, show the test passing and
the full suite still green. Explain the cause in two sentences.
```

**Resume a session**
```
Read docs/PRD_v2.1.txt, docs/MASTER_PROMPTS.md, docs/DECISIONS.md and the
repo. Tell me which phase is complete (tests passing) and what remains in the
current one, then continue it.
```
