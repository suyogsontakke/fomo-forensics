<div align="center">
  <img src="https://i.postimg.cc/cH6mJfct/FOMO-White.png" alt="FOMO Logo" width="220" />
  <h1>FOMO — Forensic Observation through Multi-agent Oversight</h1>
  <p>
    <strong>TECHNEX'26 Agentic Arena × Olostep · Round 2 · CYBER-01 CryptoForensics</strong>
  </p>
  <p>
    <em>Built to the KIRA TRACE Concise PRD v2.1 · 100% synthetic data · offline agents · no language model</em>
  </p>

  <p>
    <img src="https://img.shields.io/badge/TECHNEX'26-Agentic_Arena-crimson?style=flat-square" alt="TECHNEX'26 Agentic Arena"/>
    <img src="https://img.shields.io/badge/Partner-Olostep_Integrated-ff6b35?style=flat-square" alt="Olostep Integrated"/>
    <img src="https://img.shields.io/badge/Track-CYBER--01_CryptoForensics-blue?style=flat-square" alt="CYBER-01 CryptoForensics"/>
    <img src="https://img.shields.io/badge/Mode-Offline_%26_Synthetic-brightgreen?style=flat-square" alt="Offline and Synthetic"/>
    <img src="https://img.shields.io/badge/Stack-FastAPI_%7C_LangGraph_%7C_React_%7C_TypeScript-blueviolet?style=flat-square" alt="Tech Stack"/>
  </p>

  <strong>Local server: <code>http://127.0.0.1:8000</code></strong> ·
  <strong><a href="docs/acceptance.md">Acceptance proof</a></strong> ·
  <strong><a href="docs/DECISIONS.md">Design decisions</a></strong> ·
  <strong><a href="docs/results/">Measured results</a></strong>
</div>

---

## 🖼️ Architecture & Workflow

```mermaid
flowchart LR
    UI["React + Vite UI<br/>(analyst)"] -->|"Bearer JWT · REST /api"| API["FastAPI<br/>auth · validation · idempotency"]
    API -->|"reserve run<br/>pin dataset + passports"| W["One background worker"]
    W --> G["LangGraph workflow"]
    subgraph G["LangGraph workflow"]
      direction LR
      L["L<br/>tracer"] --> LI["Light<br/>challenger"] --> N["Near<br/>verifier"]
      N -->|"failed check<br/>(max 2 retries)"| L
      N --> WA["Watari<br/>archivist"]
    end
    G -->|"every tool call"| GATE["Passport gate<br/>Ed25519 JWS · capability · case/run/version"]
    GATE --> DB[("SQLite<br/>cases · versions · audit · reports")]
    WA -->|"atomic commit"| DB
    DB -->|"poll events + report"| UI
    UI -->|"accept / return"| API
```

Any denied tool call, timeout or verification that still fails after two retries ends the run as **failed**, with a reason code and audit events, and **no report** is written.

---

## 📖 Table of Contents

<details><summary>Table of Contents</summary>

- [🚀 About This Project](#-about-this-project)
- [🌐 Olostep Integration](#-olostep-integration-agentic-arena--olostep)
- [🤖 Agent Workflow](#-agent-workflow-l--light--near--watari)
- [🧪 Synthetic Scenarios](#-synthetic-scenarios)
- [🛠️ Solution Overview & Architecture](#️-solution-overview--architecture)
- [🧰 Installation & Setup](#-installation--setup)
- [⚙️ Configuration Reference](#️-configuration-reference)
- [🔍 Walkthrough: Change-of-Mind Demo (R05)](#-walkthrough-change-of-mind-demo-r05)
- [🔌 API at a Glance](#-api-at-a-glance-25-operations)
- [📊 Evaluation, Benchmarks & Testing](#-evaluation-benchmarks--testing)
- [🔐 Passport Operations & Security](#-passport-operations--security)
- [🩺 Troubleshooting](#-troubleshooting)
- [⚠️ Known Limitations](#️-known-limitations)
- [💾 Backup & Reset](#-backup--reset)
- [📄 Documentation & References](#-documentation--references)

</details>

---

## 🚀 About This Project

**FOMO** is a local forensic workstation for **TECHNEX'26 Agentic Arena, Round 2, CYBER-01 CryptoForensics**, built to the **KIRA TRACE Concise PRD v2.1**.

**The problem.** Hundreds of transfers can hide meaningful relationships, while shared payment hubs and incomplete histories can make legitimate activity look suspicious.

**What FOMO does.** Four supervised agents trace fictional transfers, challenge their own reading with innocent explanations, recompute every number from the source records, and archive a report that a human analyst **accepts or returns**. When new evidence arrives, FOMO creates a new dataset version, runs the same scope again, shows what changed, and leaves the original report **byte-for-byte untouched**.

**What it never does.** FOMO never queries real wallets, blockchains or identity services, and the investigation engine uses **no language model**: every claim is generated deterministically from records, so runs are reproducible from a scenario and seed. Findings describe observable records only. They never claim that the same funds moved, that wallets share an owner, or that anyone is guilty or innocent.

---

## 🌐 Olostep Integration (Agentic Arena × Olostep)

<div align="center">
  <a href="https://www.olostep.com/">
    <img src="https://www.olostep.com/images/olostep-logo-cropped.svg" alt="Olostep Logo" width="220" />
  </a>
  <p><em>Official collaboration partner · Web data infrastructure for AI agents</em></p>
</div>

FOMO uses **[Olostep](https://www.olostep.com/)** as an **operator-fetched, content-hashed public reference library** (`data/references/pack.json`). This grounds the agents' reasoning without breaking the offline guarantee.

### How FOMO uses Olostep
- **Fixed questions only.** The catalog holds two generic AML questions: **P01**, legitimate payment processing and settlement, and **P02**, outflows larger than visible inflows when history is incomplete. Case records, wallet IDs, amounts and analyst data are never sent (covered by tests).
- **Two documented endpoints.** `POST /v1/answers` returns a structured answer with sources. `POST /v1/scrapes` pins up to four cited **https** sources each, by URL, HTTP status, title and SHA-256 of the page text. The page text itself is never stored.
- **Tamper-evident pack.** Each entry carries a SHA-256 over its whole content. An edited entry, a changed question or a non-https source is rejected when the pack loads and cannot be released.
- **Released like evidence.** On the Evidence board an analyst releases `P01` or `P02` the same way as `R05`, which creates a new dataset version and a new run.
- **Guidance, never proof.** **Light** attaches a matching reference to the alternative it informs, to show *which records would tell the explanations apart*. **Near** fails verification if a reference is ever used as support, or if an alternative is marked plausible without case evidence.
- **Offline runtime.** Only the operator CLI reads `OLOSTEP_API_KEY`. The FastAPI server and all four agents never touch the network.

### Run the Olostep reference CLI

Add `OLOSTEP_API_KEY=...` to `.env`, then:

```powershell
# 1. Preview the two fixed questions and the estimated cost (offline, sends nothing)
python -m backend.references plan

# 2. Fetch and pin (spends credits: 20 per question plus snapshot cost). Without --yes nothing is sent.
python -m backend.references fetch --yes            # optional: --only P01, --no-snapshots

# 3. Check the local pack: lists each entry and rejects any that were tampered with (offline)
python -m backend.references show
```

Without a pack the app works normally; only `R05` is offered for release.

---

## 🤖 Agent Workflow (L → Light → Near → Watari)

Every tool call goes through the passport gate. The gate checks the agent's Ed25519 passport, its capability and its binding to the case, run and dataset version **before** the tool runs. Allowed and denied calls are both stamped in the audit log.

| Stage | Agent · Passport | Role | What it does | Capabilities |
| :--- | :--- | :--- | :--- | :--- |
| **1** | **L** · `KT-L-001` | *Tracer* | Builds the transfer graph for the selected wallet and UTC window, traces time-ordered paths (≤ 3 hops, ≤ 100 paths, ≤ 168 h) and proposes candidates: **fan-in** (≥ 3 near-equal receipts from distinct senders within 60 min, then an outflow), **outflow exceeding visible inflow**, and **parallel transfers**. Every candidate cites its transfer IDs. | `graph.read` `records.read` `candidates.write` |
| **2** | **Light** · `KT-LIGHT-002` | *Challenger* | Tests innocent explanations for each candidate, such as *routine payment processing*, *established recurring receipts* or *balance held from before the archive window*. Each one is marked **plausible** (with the supporting case records) or **untested**, and says what evidence would distinguish it. Cites Olostep guidance when it has been released. | `records.read` `candidates.read` `alternatives.write` |
| **3** | **Near** · `KT-NEAR-003` | *Verifier* | Recomputes every count, total, direction and the exact claim text from the cited records, and checks that every ID exists in the pinned version and in scope. A failed check sends **L** back to that candidate (at most twice). Missing context becomes stated **uncertainty**, not a failure. | `records.read` `candidates.read` `alternatives.read` `findings.verify` `retry.request` |
| **4** | **Watari** · `KT-WATARI-004` | *Archivist* | Commits findings, provenance, the report snapshot (canonical JSON + escaped HTML, SHA-256) and run completion in **one transaction**. It cannot edit source records or record review decisions. | `findings.read` `reports.write` `audit.append` |
| **5** | **Analyst** | *Human* | Accepts or returns the **latest** completed report for the **current** dataset version. Older reports are read-only (`409 STALE_REVIEW`). | — |

---

## 🧪 Synthetic Scenarios

Each scenario is generated from a seed (default `42`, any `0–2147483647`) and holds 100–300 transfers. The same scenario and seed always produce byte-identical fixtures. Amounts are stored as integer minor units (1 TXU = 100).

| Scenario | Suggested scope | Expected outcome (seed 42) |
| :--- | :--- | :--- |
| `shared_payment_hub` | `W-H`, 2026-03-14 12:00–18:00 UTC | **F-01**: 3 transfers into W-H totalling 300 TXU (T01–T03, 13:00–13:09), then 250 TXU to W-Z at 14:00 (T04). The *routine payment processing* alternative is **untested** until **R05** is released, then **plausible**. Includes deliberate parallel transfers (T900/T901) and a timestamp tie (T902/T903). |
| `missing_history` | `W-M`, 2026-03-14 00:00 – 03-15 00:00 UTC | W-M sends 400 TXU against 150 TXU of visible inflow. The coverage-gap record **G01** makes *balance held from before the archive window* plausible, and the 250 TXU of unknown source is listed as uncertainty. |
| `normal_payments` | `W-S`, 2026-03-13 00:00 – 03-14 00:00 UTC | A merchant with varied daily receipts and one evening settlement. A **valid run with no review-worthy pattern**: finding nothing is a correct result. |

---

## 🛠️ Solution Overview & Architecture

### Technology stack

<div align="center">
  <p>
    <img src="https://cdn.jsdelivr.net/gh/devicons/devicon/icons/python/python-original.svg" alt="Python" width="46" height="46" />&nbsp;&nbsp;
    <img src="https://cdn.jsdelivr.net/gh/devicons/devicon/icons/fastapi/fastapi-original.svg" alt="FastAPI" width="46" height="46" />&nbsp;&nbsp;
    <img src="https://cdn.jsdelivr.net/gh/devicons/devicon/icons/react/react-original.svg" alt="React" width="46" height="46" />&nbsp;&nbsp;
    <img src="https://cdn.jsdelivr.net/gh/devicons/devicon/icons/typescript/typescript-original.svg" alt="TypeScript" width="46" height="46" />&nbsp;&nbsp;
    <img src="https://cdn.jsdelivr.net/gh/devicons/devicon/icons/vitejs/vitejs-original.svg" alt="Vite" width="46" height="46" />&nbsp;&nbsp;
    <img src="https://cdn.jsdelivr.net/gh/devicons/devicon/icons/tailwindcss/tailwindcss-original.svg" alt="Tailwind CSS" width="46" height="46" />&nbsp;&nbsp;
    <img src="https://cdn.jsdelivr.net/gh/devicons/devicon/icons/sqlite/sqlite-original.svg" alt="SQLite" width="46" height="46" />
  </p>
  <sub>Python 3.12 · FastAPI · LangGraph · NetworkX · pandas · React 19 · TypeScript · Vite · Tailwind CSS · SQLite · Olostep</sub>
</div>

| Area | Technologies | Purpose |
| :--- | :--- | :--- |
| **Backend** | Python 3.12, FastAPI, Uvicorn, Pydantic v2 | REST API (25 operations), strict schemas, error contract, idempotency, single-worker local serving. |
| **Orchestration** | LangGraph | `L → Light → Near → (retry L ≤ 2 \| Watari \| fail)` state graph. |
| **Analysis** | NetworkX, pandas | MultiDiGraph keyed by transaction ID; bounded time-respecting path search; pattern detection. |
| **Frontend** | React 19, TypeScript, Vite, Tailwind CSS, TanStack Query | Case list, investigation workspace, Evidence board, Findings, Report, Agents, Evaluation, Benchmark. |
| **Visualisation** | Cytoscape.js, React Flow, Motion | Transaction network with timeline replay, pinned evidence board, passport animations (respects reduced motion). |
| **Reports** | Jinja2 (autoescape) | Immutable HTML snapshot served with a restrictive CSP, alongside canonical JSON. |
| **Web data** | **Olostep** (operator CLI only) | Pinned, hashed public AML guidance (`P01` / `P02`). |
| **Security** | Ed25519 JWS passports (PyJWT + cryptography), HS256 sessions, Argon2id | Agent passport gate kept separate from revocable 1-hour analyst sessions. |
| **Storage** | SQLite (WAL, foreign keys, immutability triggers) | Cases, dataset versions, runs, events, findings, immutable reports, append-only reviews, passport registry and stamps. |
| **Testing** | Pytest, Vitest, Playwright | Backend unit/integration tests, frontend unit tests, browser end-to-end tests against an isolated server. |

### Repository layout

```text
backend/
  main.py              app factory, middleware, error handlers, /health, SPA serving
  workflow.py          LangGraph graph (full + baseline)
  agents/              l.py · light.py · near.py · watari.py · facts.py · runtime.py
  passports/           issuer (CLI), registry (verify), gate (runtime checks)
  services/            runs, records, graph, patterns, reports, auth, idempotency, evaluation, benchmark
  references/          Olostep client + reference-pack CLI
  routes/              auth · cases · agents · evaluation · benchmarks
  migrations/          0001_init.sql · 0002_reference_records.sql
  fixtures/            deterministic generator + seed-42 JSON copies
  templates/           report.html.j2
  tests/               pytest suite
frontend/
  src/App.tsx          application shell, routes and pages
  src/motion/          Network (Cytoscape graph + table) · Signature (passport, modal)
  tests/               Vitest unit tests · Playwright spec
  e2e/                 isolated e2e server (serve.py) + spec
docs/                  PRD text, acceptance table, decisions, measured results
data/                  local database and reference pack (git-ignored)
```

---

## 🧰 Installation & Setup

### Prerequisites
- **Windows 10/11** (the commands below use PowerShell; Linux and macOS work with the usual `source .venv/bin/activate`)
- **Python 3.12** (`py -3.12`)
- **Node.js 20+**
- **Microsoft Edge** or Chrome (only for the Playwright end-to-end tests)

### 1. Prepare `.env` privately (once)

Copy `.env.example` to `.env` and replace each placeholder:
- `JWT_SECRET`: a random value of at least 32 characters. Generate one with:
  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
- `INVITE_CODE`: a private code of at least 8 characters that you give only to analysts.
- `PASSPORT_KEY_DIR`: a folder **outside** this repository, for example `C:/Users/<you>/.fomo-passport-keys`.
- `OLOSTEP_API_KEY` *(optional)*: used only by the `python -m backend.references` CLI. The web app never reads it.

The server **refuses to start** while any required placeholder remains or the key folder is inside the repository. Never commit `.env`, `data/` or the key folder (`.gitignore` already excludes them).

### 2. Install, initialise, test and run

From the repository root in **Windows PowerShell**:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m backend.passports init          # signing key + four agent passports (idempotent)
python -m pytest backend/tests -q
npm --prefix frontend ci
npm --prefix frontend run build           # type check, then production build into frontend/dist
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** and check **http://127.0.0.1:8000/health**: it should return `"status": "ok"` with the database, registry and engine checks all `ok`. The server listens on `127.0.0.1` only and uses one worker.

> **Development mode:** keep the API running as above, then run `npm --prefix frontend run dev` in a second terminal. Vite serves `http://localhost:5173` and proxies `/api` and `/health` to port 8000 (set `FOMO_API` to point it elsewhere). `start.ps1` starts both together.

### 3. Create the first analyst

1. Open `http://127.0.0.1:8000/register`.
2. Enter a username (3–32 characters: letters, digits, `_ . @ -`), a password of at least **12 characters**, and the **invite code** from your `.env`.
3. Sign in. The session token is kept in browser memory only, so **reloading the page signs you out** by design. Sessions last one hour and **Sign out** revokes them server-side.
4. *(Optional)* To close registration afterwards, set `ENABLE_REGISTRATION=false` in `.env` and restart.

> **Demo workspace (optional):** set `ENABLE_DEMO=true` to show **Open demo workspace** on the sign-in page. It opens a ready-made seed-42 shared-hub case without registration, so leave it **off** whenever the app is reachable by anyone else.

---

## ⚙️ Configuration Reference

| Variable | Default | Meaning |
| :--- | :--- | :--- |
| `DB_PATH` | `data/kira.db` | SQLite database (relative paths resolve from the repo root). |
| `JWT_SECRET` | *required* | Analyst session signing secret, ≥ 32 characters. |
| `INVITE_CODE` | *required* | Code required to register, ≥ 8 characters. |
| `CORS_ORIGINS` | Vite dev origins | Comma-separated allowlist for the dev server. |
| `PASSPORT_KEY_DIR` | *required* | Folder for the Ed25519 private key, outside the repo. |
| `PASSPORT_ISSUER` / `PASSPORT_AUDIENCE` | `kira-trace-agent-issuer` / `kira-trace-runtime` | Passport `iss` / `aud` claims. |
| `PASSPORT_TTL_DAYS` | `30` | Passport validity (1–365 days). |
| `PASSPORT_POLICY_VERSION` | `1` | Passports carrying another policy version are denied. |
| `ENABLE_REGISTRATION` | `true` | Set to `false` to close registration. |
| `ENABLE_DEMO` | `false` | Show the unauthenticated demo workspace. |
| `ENABLE_DOCS` | `true` | Serve `/docs` and `/openapi.json`. Turn off when sharing. |
| `RUN_TIMEOUT_SECONDS` | `30` | Per-run time limit enforced by the gate. |
| `MAX_BODY_BYTES` | `65536` | Request body limit (larger bodies get `413`). |
| `OLOSTEP_API_KEY` | empty | Operator CLI only. |
| `REFERENCE_PACK` | `data/references/pack.json` | Local Olostep reference pack. |
| `ENABLE_OLLAMA` | `false` | Reserved; no language model is used. |

---

## 🔍 Walkthrough: Change-of-Mind Demo (R05)

1. **Cases:** click **New case**, choose *Shared payment hub*, seed `42`, then **Create case**.
2. **Workspace:** the scope is pre-filled (`W-H`, 2026-03-14 12:00–18:00 UTC). Click **Run investigation**.
   - The task-force panel shows **L → Light → Near → Watari** completing, and the footer shows **Passports verified**.
   - Click a transfer such as `T01` in the network graph or table to open its source record. Use the timeline slider to replay the transfers in order.
3. **Findings:** `F-01` is a *supported observation*: 300 TXU in across `T01–T03`, then 250 TXU out in `T04`. The alternative *Routine payment processing* is **untested**, and `R05` is not visible anywhere in version 1.
4. **Evidence board:** click **R05 · Service record +** (and optionally **P01** / **P02** if you fetched the Olostep pack). FOMO creates dataset **v2** and runs the same scope again.
   - `R05` is threaded to the alternative, which is now **plausible**. `T01–T04` stay attached, and the purpose of `T04` is still listed as unknown.
   - **Version comparison** shows *V2 vs V1*, what changed in the finding, and links to both reports.
5. **Original report:** open the **V1 report**. Its snapshot is unchanged and it is marked **Historical run · Read only**; the API rejects any review of it with `409 STALE_REVIEW`.
6. **Reports:** on the latest report, add a note and choose **Accept** or **Return**, then **Export HTML** or **Export JSON**. The JSON export matches the report's `X-Report-SHA256` hash.
7. **Audit:** **View audit** opens the run page with the ordered event log and, for each agent, its pinned passport and every allowed or denied tool call.

> Try *Missing history* to see how FOMO reports coverage gaps, and *Normal payments* for a valid investigation that finds nothing worth reviewing.

---

## 🔌 API at a Glance (25 operations)

Base `http://127.0.0.1:8000/api`; `/health` sits at the origin. Everything except register, login and health needs `Authorization: Bearer <token>`. Interactive docs are at `/docs` when `ENABLE_DOCS=true`.

| Group | Operations |
| :--- | :--- |
| **Auth** | `POST /auth/register` · `POST /auth/login` · `GET /auth/me` · `POST /auth/logout` |
| **Cases** | `GET/POST /cases` · `GET /cases/{id}/graph` · `GET /cases/{id}/records` · `POST /cases/{id}/investigate` · `GET /cases/{id}/runs` · `GET /cases/{id}/runs/{run_id}` · `GET /cases/{id}/findings` · `POST /cases/{id}/evidence` · `POST /cases/{id}/review` · `GET /cases/{id}/report?format=json\|html` · `GET /cases/{id}/events?after_seq=` · `GET /cases/{id}/runs/{run_id}/passports` |
| **Quality** | `POST /evaluations/standard` · `GET /evaluations/{id}` · `POST /benchmarks` · `GET /benchmarks/{id}` |
| **Agents** | `GET /agents` · `GET /agents/{agent_id}/passport` · `POST /agents/passports/verify` |
| **Health** | `GET /health` (returns `503` if the database, registry or engine check fails) |

**Conventions**
- **Errors** always look like `{"error":{"code","message","details"},"request_id"}`. Send `X-Request-ID` to trace a request.
- **Idempotency:** create, investigate, evidence, review, evaluation and benchmark require an `Idempotency-Key` (UUID). The same key with the same body replays the stored response; a changed body or an in-flight duplicate returns `409`.
- **Concurrency:** `expected_version` guards against stale state (`409 STALE_VERSION`). Each case allows one active run (`409 RUN_ACTIVE`), and only one benchmark runs at a time.
- **Ownership:** another analyst's case returns `404`, never `403`, so case IDs don't leak.

---

## 📊 Evaluation, Benchmarks & Testing

**Evaluation page:** runs the standard suite **`cyber01_v2`**, 12 real checks, each in its own temporary workspace (database and test passport keys). Each check records the expected behaviour, the actual result and diagnostic evidence.

| # | Check | # | Check |
| :- | :- | :- | :- |
| C01 | Citation & numeric accuracy | C07 | Owner-only and stale review rejection |
| C02 | Complete findings, alternatives, unknowns, provenance | C08 | Deterministic seeded results |
| C03 | R05 revision + byte-identical historical report | C09 | Valid passport accepted |
| C04 | Time-ordered paths incl. tied timestamps | C10 | Tampered / `alg=none` / expired / revoked denied |
| C05 | Parallel transfers kept, duplicates rejected | C11 | Cross-case and out-of-scope calls denied |
| C06 | Missing-history uncertainty | C12 | Passport lineage after rotation & revocation |

Stored result (seed 42): **12/12** — [docs/results/evaluation_cyber01_v2_seed42.json](docs/results/evaluation_cyber01_v2_seed42.json).

**Benchmark page:** compares the **baseline** (L plus a basic archive) with the **full** four-agent workflow. Both use the same fixtures, gate, tools, hardware and time limit, with no language model, serial trials in alternating order, and a fresh workspace per trial. Seeds `42–44 × 3` repetitions = 9 matched pairs ([stored result](docs/results/benchmark_seeds42-44_x3.json)):

| Metric | Baseline | Full |
| :--- | :---: | :---: |
| Completion (v1 and v2) | 9/9 | 9/9 |
| Median / p95 latency per run | 21.98 / 32.15 ms | 31.45 / 45.20 ms |
| Citation accuracy | 18/18 | 18/18 |
| Alternatives coverage | 0/18 | **18/18** |
| Revision pass (R05 plausible, v1 unchanged) | 0/9 | **9/9** |
| Gate checks / denials | 144 / 0 | 306 / 0 |

The full workflow is about 9.5 ms slower per run. No speedup is claimed: the extra time buys alternatives testing and correct revision handling. With 18 latency samples per mode on one machine, the percentiles are indicative only.

### Running the tests

```powershell
python -m pytest backend/tests -q            # backend unit + integration tests
npm --prefix frontend test                   # Vitest unit tests
npm --prefix frontend run build              # TypeScript type check + production build
npm --prefix frontend run e2e                # Playwright browser tests (Edge by default)
```

The end-to-end tests start an isolated server on `127.0.0.1:8799` with a temporary database, temporary passport keys, a fixed test invite and a **fake** Olostep transport (no network, no credits). They never touch `data/kira.db` or your key folder. To use another browser, set `BROWSER_PATH` to its executable.

---

## 🔐 Passport Operations & Security

Each agent passport is an **Ed25519-signed JWS** carrying `iss, aud, sub, passport_id, revision, jti, role, team, capabilities, mode, policy_version, engine_revision, iat, exp`. Before **every** tool call the gate checks: algorithm allowlist → trusted key → signature → required claims → issuer/audience → expiry → current registry revision (catches revocation and rotation, even mid-run) → policy → role → capability → case, run and dataset-version binding. A denial happens **before** the tool runs and fails the run with `PASSPORT_DENIED` and a reason code.

Passports are valid for **30 days** (`PASSPORT_TTL_DAYS`). `/health` reports passports that are expiring or expired. Renew them before they expire, or every run will be denied. Rotation supersedes the old revision: historical signatures stay verifiable, while new tool calls with the old revision are denied. **No HTTP route can issue, rotate or revoke a passport**; the browser can only verify one.

```powershell
python -m backend.passports list              # all revisions, status and expiry
python -m backend.passports renew             # reissue all four passports (e.g. before expiry)
python -m backend.passports rotate near       # new revision for one agent
python -m backend.passports rotate near --new-key   # also rotate the signing key
python -m backend.passports revoke near       # denied from the next tool call on
python -m backend.passports issue near        # issue a fresh revision after revocation
```

### Sharing & security notes
Sharing is **off** by default (the server binds to `127.0.0.1`). If you expose FOMO temporarily over HTTPS for a demo:
- Set `ENABLE_REGISTRATION=false`, `ENABLE_DEMO=false` and `ENABLE_DOCS=false`.
- Keep every operation except health behind authentication, and keep the rate limits on.
- Serve fictional data only, and stop sharing when the demo ends.

**Built-in safeguards:** invite-only registration • Argon2id password hashing • 1-hour revocable HS256 sessions held in memory only • 10 auth attempts per minute per IP (then `429` with `Retry-After`) • strict schemas, 64 KiB body limit and parameterised SQL • immutable reports and append-only reviews enforced by SQLite triggers • autoescaped HTML exports with a restrictive CSP • security headers (`nosniff`, `no-referrer`, `X-Frame-Options: DENY`) • server-side Ed25519 passport gate.

---

## 🩺 Troubleshooting

| Symptom | Cause and fix |
| :--- | :--- |
| `RuntimeError: Refusing to start: …` | A placeholder is still in `.env`, `JWT_SECRET` is shorter than 32 characters, or `PASSPORT_KEY_DIR` is inside the repo. Fix the value named in the message. |
| `/health` returns `503`, registry not ok | Passports are missing, expired, or the private key is not in `PASSPORT_KEY_DIR`. Run `python -m backend.passports init` (or `renew`). |
| Runs fail with `PASSPORT_DENIED … EXPIRED` | Passports are older than `PASSPORT_TTL_DAYS`. Run `python -m backend.passports renew`. |
| Runs fail with `INTERRUPTED` | The server stopped mid-run; startup recovery marks such runs failed. Run the investigation again. |
| `409 RUN_ACTIVE` | The case already has a queued or running investigation; wait for it to finish. |
| `409 STALE_VERSION` / `STALE_REVIEW` | Another action changed the case, or you are reviewing a superseded run. Refresh and use the latest run. |
| `429 RATE_LIMITED` on sign-in | Too many attempts from your IP; wait for the `Retry-After` seconds. |
| `P01` / `P02` not offered | No valid reference pack. Run `python -m backend.references fetch --yes`, then check it with `show`. |
| Signed out after reload | Expected: the session token is kept in memory only. |

---

## ⚠️ Known Limitations

- **Audit integrity holds against the application, not against an administrator.** Someone with file access can edit `data/kira.db` or drop the immutability triggers. Hash chains and external anchoring are out of scope.
- **One worker.** Investigations run one at a time on a single background thread; evaluations and benchmarks run inside their HTTP request and can take a while.
- **`contradicted` alternatives** are supported by the schema, but no current fixture produces one.
- **No language model.** The optional Ollama summary (`ENABLE_OLLAMA`) is not implemented; the deterministic text is always used.
- **Olostep** has been exercised against a fake transport in tests. A live fetch spends credits and is up to the operator.
- **Synthetic only.** FOMO is a demonstration over fictional wallets and the fictional unit TXU. It makes no real-world attribution.

---

## 💾 Backup & Reset

Stop the server first.

- **Backup:** copy `data/kira.db` (plus `data/kira.db-wal` / `-shm` if present), `data/references/pack.json`, and `PASSPORT_KEY_DIR`.
- **Reset cases and analysts:** move `data/kira.db*` elsewhere, then run `python -m backend.passports init`.
- **Reset keys too:** also move `PASSPORT_KEY_DIR` elsewhere. Old reports will then fail historical signature checks, because their public keys live only in the old database.

---

## 📄 Documentation & References

- **What was proved and how:** [docs/acceptance.md](docs/acceptance.md)
- **Decisions on open PRD details:** [docs/DECISIONS.md](docs/DECISIONS.md)
- **Product requirements:** [docs/PRD_v2.1.txt](docs/PRD_v2.1.txt)
- **Stored measurements:** [docs/results/](docs/results/)
- **Official docs:** [FastAPI](https://fastapi.tiangolo.com/) · [LangGraph](https://langchain-ai.github.io/langgraph/) · [NetworkX](https://networkx.org/) · [pandas](https://pandas.pydata.org/) · [Cytoscape.js](https://js.cytoscape.org/) · [React Flow](https://reactflow.dev/) · [PyJWT](https://pyjwt.readthedocs.io/) · [Olostep](https://docs.olostep.com/)
