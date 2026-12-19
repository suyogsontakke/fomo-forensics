<div align="center">
  <img src="https://i.postimg.cc/cH6mJfct/FOMO-White.png" alt="FOMO Logo" width="220" />
  <h1>FOMO — Forensic Observation through Multi-agent Oversight</h1>
  <p>
    <strong>TECHNEX'26 Agentic Arena × Olostep · Round 2 · CYBER-01 CryptoForensics</strong>
  </p>
  <p>
    <em>Built to the KIRA TRACE Concise PRD v2.1 · 100% Synthetic & Offline Agents</em>
  </p>

  <!-- GitHub badges -->
  <p>
    <img src="https://img.shields.io/badge/TECHNEX'26-Agentic_Arena-crimson?style=flat-square" alt="TECHNEX'26 Agentic Arena"/>
    <img src="https://img.shields.io/badge/Partner-Olostep_Integrated-ff6b35?style=flat-square" alt="Olostep Integrated"/>
    <img src="https://img.shields.io/badge/Track-CYBER--01_CryptoForensics-blue?style=flat-square" alt="CYBER-01 CryptoForensics"/>
    <img src="https://img.shields.io/badge/Mode-Offline_%26_Synthetic-brightgreen?style=flat-square" alt="Offline and Synthetic"/>
    <img src="https://img.shields.io/badge/Stack-FastAPI_%7C_LangGraph_%7C_React_%7C_TypeScript-blueviolet?style=flat-square" alt="Tech Stack"/>
  </p>

  <strong>Local Server: <code>http://127.0.0.1:8000</code></strong> ·
  <strong><a href="docs/acceptance.md">Acceptance Proof</a></strong> ·
  <strong><a href="docs/DECISIONS.md">Design Decisions</a></strong> ·
  <strong><a href="docs/results/">Measured Results</a></strong>
</div>

---

## 🖼️ Architecture & Workflow Preview

<div align="center">
  <p><em>Four-Stage Passport-Gated Agent Pipeline</em></p>
  <img src="docs/assets/workflow.png" alt="FOMO Four-Agent Pipeline" width="800"/>
</div>

---

## 📖 Table of Contents

<details><summary>Table of Contents</summary>

- [🚀 About This Project & Problem Statement](#-about-this-project--problem-statement)
- [🌐 Olostep Integration (Agentic Arena × Olostep)](#-olostep-integration-agentic-arena--olostep)
- [🤖 Agent Workflow (L → Light → Near → Watari)](#-agent-workflow-l--light--near--watari)
- [🛠️ Solution Overview & Architecture](#️-solution-overview--architecture)
  - [Technology Stack](#technology-stack)
  - [Repository Layout](#repository-layout)
- [🧰 Installation & Setup Guide](#-installation--setup-guide)
  - [Prerequisites](#prerequisites)
  - [1. Prepare `.env` Privately](#1-prepare-env-privately-once)
  - [2. Install, Initialize & Run](#2-install-initialize--run)
  - [3. Create the First Analyst](#3-create-the-first-analyst)
- [🔍 Walkthrough: Change of Mind Demo (R05)](#-walkthrough-change-of-mind-demo-r05)
- [📊 Evaluation, Benchmarks & Testing](#-evaluation-benchmarks--testing)
- [🔐 Passport Operations & Security](#-passport-operations--security)
- [💾 Backup & Reset](#-backup--reset)
- [📄 Documentation & References](#-documentation--references)

</details>

---

## 🚀 About This Project & Problem Statement

**FOMO** is a local forensic workstation for **TECHNEX'26 Agentic Arena, Round 2, CYBER-01 CryptoForensics**, built to the **KIRA TRACE Concise PRD v2.1**.

Four supervised agents trace fictional transfers, challenge their own reading, verify every number against source records, and archive a report that an analyst accepts or returns. When new evidence arrives, FOMO re-reads the same facts, shows exactly what changed, and keeps the original report untouched.

Everything is **synthetic and offline**. FOMO never queries real wallets, blockchains, or identity services, uses no paid LLM APIs, and keeps agent runs reproducible.

---

## 🌐 Olostep Integration (Agentic Arena × Olostep)

<div align="center">
  <a href="https://www.olostep.com/">
    <img src="https://www.olostep.com/images/olostep-logo-cropped.svg" alt="Olostep Logo" width="220" />
  </a>
  <p><em>Official Collaboration Partner Integration · Web Data Infrastructure for AI Agents</em></p>
</div>

To meaningfully ground FOMO's forensic reasoning without sacrificing its offline security guarantee, we integrated **[Olostep](https://www.olostep.com/)** as a **cryptographically pinned, operator-fetched public reference layer** (`data/references/pack.json`).

### How FOMO Uses Olostep
- **Zero Case Data Leakage:** Only fixed, public AML guidance questions are sent to Olostep via the operator CLI—never case records, wallet IDs, or analyst data.
- **Content-Hashed & Pinned:** Each retrieved source is pinned by its source URL, retrieval timestamp, and SHA content hash, then frozen inside archived forensic reports.
- **Adversarial Grounding:** Inside a case, analysts can release **`P01`** and **`P02`** alongside `R05` on the Evidence Board. **Light** cites matching AML guidance on alternative innocent explanations (*"what records would distinguish this"*), while **Near** strictly enforces that a reference is never counted as direct evidence and never makes an alternative plausible on its own.
- **Offline Runtime Guarantee:** Only the CLI reads `OLOSTEP_API_KEY`; the FastAPI server and all four agents stay 100% offline.

### Run the Olostep Reference CLI

Add `OLOSTEP_API_KEY=...` to `.env`, then run:

```powershell
# 1. Preview the two fixed questions and estimated cost (offline)
python -m backend.references plan

# 2. Fetch live snapshots via Olostep (20 credits/question + Olostep snapshot cost)
python -m backend.references fetch --yes

# 3. Verify the pinned local reference pack (offline)
python -m backend.references show
```

---

## 🤖 Agent Workflow (L → Light → Near → Watari)

Every investigation runs through a sequential, passport-gated pipeline where every tool call is verified and logged server-side against the agent's Ed25519 passport:

| Stage | Agent | Role | Description |
| :--- | :--- | :--- | :--- |
| **1** | **L** | *Tracer* | Maps synthetic transfer flows within the selected scope (e.g., `T01–T04` on wallet `W-H`) and logs baseline observations. |
| **2** | **Light** | *Challenger* | Challenges the initial reading by proposing alternative, innocent explanations (e.g., *routine payment processing*), citing pinned **Olostep** AML references when released, and listing records that would distinguish them. |
| **3** | **Near** | *Verifier* | Verifies every cited number, hash, and reference against source records. Ensures external AML references never count as direct support. |
| **4** | **Watari** | *Archivist* | Freezes findings, passport stamps, and source hashes (including frozen Olostep reference hashes) into an immutable report snapshot for analyst acceptance or return. |

---

## 🛠️ Solution Overview & Architecture

### Technology Stack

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
  <sub>Python 3.12 · FastAPI · React · TypeScript · Vite · Tailwind CSS · SQLite · Olostep</sub>
</div>

| Area | Technologies | Purpose |
| :--- | :--- | :--- |
| **Backend** | Python 3.12, FastAPI, LangGraph, Uvicorn | Multi-agent orchestration, API endpoints, audit trail, and single-worker local serving. |
| **Frontend** | React, TypeScript, Vite, Tailwind CSS | Mission Control, Inspector graph, Evidence Board, Findings, and printable report UI. |
| **Web Data Layer** | **Olostep** (CLI Reference Fetcher) | Pinned, hashed public AML guidance snapshots (`P01`/`P02`) for grounding innocent alternatives. |
| **Security & Auth** | Ed25519 Passports, HS256 JWT, Argon2id | Separate agent passport gate, revocable 1-hour analyst sessions, and password hashing. |
| **Storage** | SQLite (`data/kira.db`) | Cases, immutable reports, audit logs, and pinned reference packs. |
| **Testing** | Pytest, Vitest, Playwright (Edge) | Backend unit tests, frontend checks, and isolated end-to-end verification (including fake Olostep transport). |

### Repository Layout

```text
backend/   FastAPI app, LangGraph workflow, agents, passports, Olostep CLI, services, migrations, fixtures, tests
frontend/  React + TypeScript + Vite + Tailwind client, Vitest unit tests, Playwright e2e
docs/      PRD text, acceptance table, decisions, measured results, assets
data/      Local database and pinned Olostep reference pack (git-ignored)
```

---

## 🧰 Installation & Setup Guide

### Prerequisites
- **Windows 10/11**
- **Python 3.12** (`py -3.12`)
- **Node.js 20+**
- **Microsoft Edge** (ships with Windows; used for Playwright e2e tests)

### 1. Prepare `.env` Privately (Once)

Copy `.env.example` to `.env` and replace each placeholder:
- `JWT_SECRET` — A long random value. Generate one with:
  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
- `INVITE_CODE` — A private code you give only to analysts.
- `PASSPORT_KEY_DIR` — A folder **outside** this repository (e.g., `C:/Users/<you>/.fomo-passport-keys`).
- `OLOSTEP_API_KEY` *(optional)* — Only used by the `python -m backend.references` CLI; the web app never reads it.

The server refuses to start while any required placeholder remains. Never commit `.env`, `data/`, or the key folder (`.gitignore` already excludes them).

### 2. Install, Initialize & Run

Run in **Windows PowerShell** from the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
python -m backend.passports init
python -m pytest backend/tests -q
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. The server listens on `127.0.0.1` only and uses one worker.  
`passports init` creates the Ed25519 signing key in `PASSPORT_KEY_DIR` and issues the four agent passports (if they already exist, nothing is overwritten).

> **Development mode:** Keep the API running as above, then run `npm --prefix frontend run dev` in a second terminal. Vite serves `http://localhost:5173` and proxies `/api` and `/health` to port `8000`.

### 3. Create the First Analyst

1. Open `http://127.0.0.1:8000/register`.
2. Enter a username, a password of at least **12 characters**, and the `INVITE_CODE` from your `.env`.
3. Sign in. The session token is kept in browser memory only, so reloading the page signs you out by design.
4. *(Optional)* To close registration afterwards, set `ENABLE_REGISTRATION=false` in `.env` and restart.

---

## 🔍 Walkthrough: Change of Mind Demo (R05)

1. **Mission Control:** Create a case with scenario *Shared payment hub*, seed `42`.
2. **Inspector:** Scope is already `W-H`, `2026-03-14 12:00–18:00 UTC`. Click **Investigate**.
   - Watch the ordered events: **L** traces → **Light** challenges → **Near** verifies → **Watari** archives.
   - Open `T01–T04` from the graph, table, or evidence drawer.
3. **Findings:** `F-01` is a *supported observation* (`300 TXU` in across `T01–T03`, then `250 TXU` out in `T04`). The alternative *"routine payment processing"* is **untested**, and `R05` is not visible anywhere.
4. **Evidence Board:** Click **Release R05 (expected v1)** *(and optionally **Release P01** / **P02** if you fetched the Olostep reference pack)*. FOMO creates dataset `v2` and runs the same scope again.
   - `R05` threads to the alternative, now **plausible**.
   - The version comparison lists unchanged facts, the revised interpretation, new evidence, and what is still unknown (the purpose of `T04`).
5. **Original Report:** Click **Open original v1 report**. The snapshot is unchanged, and **Accept** is refused with `STALE_REVIEW`.
6. **Latest Report:** Switch to the latest run to accept or return it with a note, download JSON, or open the printable HTML.
7. **Audit Stamps:** Open **Full run detail & passport stamps** to inspect each agent's pinned passport and every allowed or denied tool call.

> Try *Missing history* to see how FOMO reports gaps, and *Normal payments* for a valid investigation that finds nothing worth reviewing.

---

## 📊 Evaluation, Benchmarks & Testing

- **Evaluation Page:** Runs suite `cyber01_v2` (12 checks, seed `42`), each in its own temporary workspace. Stored result: **12/12**.
- **Benchmark Page:** Compares the baseline (**L** + basic archive) against the full four-agent workflow on seeds `42–44 × 3` repetitions, reporting latency, citation accuracy, alternatives coverage, revision pass rate, and gate statistics.

```powershell
python -m pytest backend/tests -q
npm --prefix frontend test
npm --prefix frontend run typecheck
npm --prefix frontend run build; npm --prefix frontend run e2e
```

*The 2 end-to-end tests start an isolated server on `127.0.0.1:8799` with temporary database/keys and a fake Olostep transport. They never touch `data/kira.db` or your key folder.*

---

## 🔐 Passport Operations & Security

Passports are valid for 30 days (`PASSPORT_TTL_DAYS`). Rotation supersedes the old revision (historical signatures stay verifiable, new tool calls are denied). Revocation is rechecked before every tool call, including mid-run. **No HTTP route can issue, rotate, or revoke a passport.**

```powershell
python -m backend.passports list
python -m backend.passports rotate near
python -m backend.passports rotate near --new-key
python -m backend.passports revoke near
python -m backend.passports issue near
```

### Sharing & Security Notes
Sharing is **off** by default. If you ever expose FOMO temporarily over HTTPS for a demo:
- Set `ENABLE_REGISTRATION=false` and `ENABLE_DOCS=false`.
- Keep every operation except health behind authentication and keep rate limits on.
- Serve fictional data only, and stop sharing when the demo ends.

**Built-in Safeguards:** 1-hour revocable HS256 bearer tokens • Argon2id password hashing • Strict schemas with 64 KiB body limit & parameterized SQL • Autoescaped HTML exports with restrictive CSP • Server-side Ed25519 agent passport gate. *(SQLite audit integrity holds against the application, not against a machine administrator editing the database file directly.)*

---

## 💾 Backup & Reset

Stop the server first.

- **Backup:** Copy `data/kira.db`, `data/references/pack.json` (plus `data/kira.db-wal` / `-shm` if present), and `PASSPORT_KEY_DIR`.
- **Reset Cases & Analysts:** Move `data/kira.db*` elsewhere, then run `python -m backend.passports init`.
- **Reset Keys Too:** Also move `PASSPORT_KEY_DIR` elsewhere *(note: old reports will fail historical signature checks without the original keys)*.

---

## 📄 Documentation & References

- **What was proved and how:** [docs/acceptance.md](docs/acceptance.md)
- **Decisions on open PRD details:** [docs/DECISIONS.md](docs/DECISIONS.md)
- **Stored measurements:** [docs/results/](docs/results/)
- **Olostep Platform:** [olostep.com](https://www.olostep.com/)
