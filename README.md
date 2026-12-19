# FOMO — Forensic Observation through Multi-agent Oversight

A local forensic workstation for TECHNEX'26 Agentic Arena, Round 2, CYBER-01 CryptoForensics, built to the
KIRA TRACE Concise PRD v2.1. Four supervised agents trace fictional transfers, challenge their own reading,
verify every number against source records, and archive a report that an analyst accepts or returns. When new
evidence arrives, FOMO re-reads the same facts, shows exactly what changed, and keeps the original report
untouched.

Everything is synthetic and offline. FOMO never queries real wallets, blockchains or identity services, uses no
paid APIs and needs no language model.

- What was proved and how: [docs/acceptance.md](docs/acceptance.md)
- Decisions on details the PRD left open: [docs/DECISIONS.md](docs/DECISIONS.md)
- Stored measurements: [docs/results/](docs/results/)

## Requirements

Windows 10/11 with Python 3.12 (`py -3.12`) and Node.js 20 or later. The browser end-to-end test also uses
Microsoft Edge, which ships with Windows.

## 1. Prepare `.env` privately (once)

Copy `.env.example` to `.env` and replace each placeholder:
- `JWT_SECRET`: a long random value. For example, `python -c "import secrets; print(secrets.token_urlsafe(48))"` prints one.
- `INVITE_CODE`: a private code you give only to analysts.
- `PASSPORT_KEY_DIR`: a folder **outside** this repository, for example `C:/Users/<you>/.fomo-passport-keys`.

The server refuses to start while any placeholder remains. Never commit `.env`, `data/` or the key folder
(`.gitignore` already excludes them). The setup steps never overwrite an existing `.env`, key or database.

## 2. Install, initialise, test and run (Windows PowerShell, from the repository root)

```powershell
py -3.12 -m venv .venv
```
```powershell
.\.venv\Scripts\Activate.ps1
```
```powershell
python -m pip install -r backend/requirements.txt
```
```powershell
python -m backend.passports init
```
```powershell
python -m pytest backend/tests -q
```
```powershell
npm --prefix frontend ci
```
```powershell
npm --prefix frontend run build
```
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. The server listens on 127.0.0.1 only and uses one worker.

`passports init` creates the Ed25519 signing key in `PASSPORT_KEY_DIR` and issues the four agent passports.
If they already exist it changes nothing.

### Development mode

Run the API as above, then in a second terminal:

```powershell
npm --prefix frontend run dev
```

Vite serves http://localhost:5173 and proxies `/api` and `/health` to port 8000. `CORS_ORIGINS` already allows it.

## 3. Create the first analyst

Open http://127.0.0.1:8000/register and enter a username, a password of at least 12 characters and the
`INVITE_CODE` from your `.env`, then sign in. The invite code is never shown in the UI, logs or API responses.
To close registration afterwards, set `ENABLE_REGISTRATION=false` in `.env` and restart.

The session token is kept in browser memory only, so reloading the page signs you out. This is deliberate.

## 4. Demonstrate the change of mind (R05)

1. **Mission Control**: create a case with scenario *Shared payment hub*, seed 42.
2. **Inspector**: the scope is already W-H, 2026-03-14 12:00–18:00 UTC. Click **Investigate**.
   - Watch the ordered events: L traces, Light challenges, Near verifies, Watari archives.
   - Open T01–T04 from the graph, the table or the evidence drawer.
3. **Findings**: F-01 is a *supported observation*: 300 TXU in across T01–T03, then 250 TXU out (T04). The
   alternative "routine payment processing" is **untested**, and R05 is not visible anywhere.
4. **Evidence board**: click **Release R05 (expected v1)**. FOMO creates dataset v2 and starts a new run on
   the same scope.
   - When it finishes, the board threads R05 to the alternative, now **plausible**.
   - The version comparison lists unchanged facts, the revised interpretation, the new evidence and what is
     still unknown (the purpose of T04).
5. Click **Open original v1 report**. The snapshot is unchanged. **Accept** is refused with `STALE_REVIEW`.
6. Switch the report to the latest run and accept or return it with a note. Download the JSON or open the
   printable HTML.
7. **Full run detail & passport stamps** shows each agent's pinned passport and every allowed or denied tool call.

The *Missing history* and *Normal payments* scenarios show how FOMO reports gaps, and a valid investigation that finds nothing worth reviewing.

## 5. Optional: public reference library (Olostep)

FOMO can ground its search for innocent explanations in public AML guidance, fetched once with
[Olostep](https://www.olostep.com/) and pinned by source URL, retrieval time and content hash. The app and the
agents stay offline. The operator fetches the library, and analysts release a reference into a case like R05.

1. Put your Olostep key in `.env` as `OLOSTEP_API_KEY=...`. Only the CLI reads it; the web app never does.
2. Preview the two fixed questions and the estimated cost. This step is offline:
   ```powershell
   python -m backend.references plan
   ```
3. Fetch. This spends credits: 20 per question, plus Olostep's reported cost for each source snapshot.
   ```powershell
   python -m backend.references fetch --yes
   ```
4. Check the pack. This step is also offline:
   ```powershell
   python -m backend.references show
   ```

In a case, the evidence board then offers **Release P01** and **Release P02** next to R05. Light cites a matching
reference on the alternative it informs ("what records would distinguish this"). Near checks that a reference is
never counted as support and never makes an alternative plausible on its own. The report freezes the reference's
question, sources and hashes. Only the fixed questions are sent to Olostep, never case data.

## 6. Evaluation and benchmark

- **Evaluation** page: runs suite `cyber01_v2` (12 checks, seed 42), each in its own temporary workspace.
  Stored result: 12/12.
- **Benchmark** page: compares the baseline (L plus a basic archive) against the full four-agent workflow on
  seeds 42–44 × 3 repetitions, serially and in alternating order. It reports latency, citation accuracy,
  alternatives coverage, revision pass rate and gate statistics, with the raw observations. Only one
  benchmark runs at a time.

## 7. Tests

```powershell
python -m pytest backend/tests -q
```
```powershell
npm --prefix frontend test
```
```powershell
npm --prefix frontend run typecheck
```
```powershell
npm --prefix frontend run build; npm --prefix frontend run e2e
```

The end-to-end tests (2) start their own isolated server on 127.0.0.1:8799 with a temporary database, temporary keys
and a fixed test invite, and build a reference pack from a fake Olostep transport. They never touch `data/kira.db` or your key folder.

## 8. Passport operations (operator only, CLI)

```powershell
python -m backend.passports list
```
```powershell
python -m backend.passports rotate near
```
```powershell
python -m backend.passports rotate near --new-key
```
```powershell
python -m backend.passports revoke near
```
```powershell
python -m backend.passports issue near
```

- Passports are valid for 30 days (`PASSPORT_TTL_DAYS`).
- Rotation supersedes the old revision: old signatures stay verifiable, but any new tool call with them is denied.
- Revocation is rechecked before every tool call, including in the middle of a run.
- No HTTP route can issue, rotate or revoke a passport.

## 9. Backup and reset

Stop the server first.

- **Backup**: copy `data/kira.db`, `data/references/pack.json` (and `data/kira.db-wal` / `-shm` if present) and the `PASSPORT_KEY_DIR`
  folder to a safe place. The database holds analysts, cases, immutable reports and the audit trail. The key
  folder holds the signing keys, which you need to verify historical passports.
- **Reset cases and analysts**: move `data/kira.db*` elsewhere, then run `python -m backend.passports init`.
  This creates a fresh database and re-issues passports with the existing key.
- **Reset keys too**: also move the key folder elsewhere. Old reports will then fail historical signature
  checks, so keep a backup if you may need them.

## Sharing

Sharing is **off**. FOMO is meant to run on one machine. If you ever expose it temporarily over HTTPS (the PRD's
optional demo sharing), first do all of the following:
- set `ENABLE_REGISTRATION=false` and `ENABLE_DOCS=false`
- keep every operation except health behind authentication (already the case)
- keep the rate limits on
- serve fictional data only

Stop sharing when the demo ends. There is no permanent hosting.

## Security notes and limits

- Analyst sessions: one-hour HS256 bearer tokens, revocable at logout. Passwords use Argon2id.
- Inputs: strict schemas, 64 KiB body limit, parameterised SQL.
- Exports: HTML reports are autoescaped and served under a restrictive Content-Security-Policy.
- Agent passports use a separate Ed25519 key system. A server-side gate checks every tool call and records
  each decision.
- SQLite audit integrity holds against the application, not against someone with administrator access to this
  machine, who could edit the database file directly.

See [docs/acceptance.md](docs/acceptance.md) for the remaining limitations.

## Layout

```
backend/   FastAPI app, LangGraph workflow, agents, passports, services, migrations, fixtures, tests
frontend/  React + TypeScript + Vite + Tailwind client, Vitest unit tests, Playwright e2e
docs/      PRD text, acceptance table, decisions, measured results
data/      local database (git-ignored)
```
