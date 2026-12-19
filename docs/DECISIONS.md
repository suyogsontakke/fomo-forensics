# FOMO — implementation decisions

The KIRA TRACE Concise PRD v2.1 governs scope. This file records only the details the PRD leaves open, and the
choices made to fill them. Requirements and their proof live in [acceptance.md](acceptance.md).

## Naming

- Public name everywhere a person reads it: **FOMO — Forensic Observation through Multi-agent Oversight**.
- Machine identifiers kept for compatibility: `DB_PATH=data/kira.db`, passport IDs `KT-L-001`, `KT-LIGHT-002`,
  `KT-NEAR-003`, `KT-WATARI-004`, issuer `kira-trace-agent-issuer`, audience `kira-trace-runtime`.

## Data and units

| Topic | Decision |
|---|---|
| Fictional date | 2026-03-14 (UTC). All timestamps are ISO-8601 with `Z`. |
| Amounts | Integer minor units, scale 100 (`1 TXU = 100`). Displayed as `300 TXU` or `300.50 TXU`. No floats anywhere in claims. |
| Fixtures | Generated from seed 42 by `backend/fixtures/generator.py`; checked-in JSON copies must equal the generator output (tested). Seeds 43 and 44 are generated on demand for the benchmark. |
| Unreleased context | R05 lives only in the fixture file until released. It is inserted into the case's records only by `POST /cases/{id}/evidence`, with `introduced_version=2`. Version 1 lookups filter on `introduced_version <= version` before any ID match, so a v1 request for `R05` returns it in `missing_ids`. |
| Duplicates and malformed records | Rejected on case creation (duplicate `tx_id`, missing field, non-integer or non-positive amount, bad timestamp, self-transfer). Parallel transfers between the same wallets are kept as separate MultiDiGraph edges keyed by `tx_id`. |

## Graph search

| Limit | Value | Behaviour at the limit |
|---|---|---|
| Hops | 3 | Paths of exactly 3 hops are returned; a 4th hop is never explored. |
| Paths | 100 | Exactly 100 → `truncated=false`; 101 → first 100 returned in stable order, `truncated=true`. |
| Window | 168 h | `end - start = 168 h` accepted; 168 h + 1 s rejected with 422 `INVALID_WINDOW`. Both window ends are inclusive. |
| Exploration budget | 20 000 steps | Exceeding it also marks the result truncated. |

- Each next hop must be strictly later than the previous one. Equal timestamps are never chained; the pair is
  reported in `ambiguous_ties`.
- Stable order: hop count, then first timestamp, then the `tx_id` sequence.
- A truncated search never supports a claim that no other path exists; the report says so.

## Pattern thresholds (`backend/services/patterns.py`)

| Rule | Threshold |
|---|---|
| Fan-in | At least 3 inbound transfers from distinct senders, all within 60 minutes. |
| Similar amounts | Each amount within ±2 % of the group median. |
| Later outflow | An outbound transfer after the last inbound, within 24 h and within the analyst's scope. |
| Established receipts (for the routine-processing alternative) | At least 10 receipts from at least 5 senders on at least 3 distinct days. |

The claim text is rebuilt from the cited records every time; Near recomputes it independently. Changing T02 to
100.50 TXU changes the claim to 300.50 TXU, and excluding 13:00–13:09 removes the finding (evaluation C01).

## Findings vocabulary

- Finding status: `supported_observation`, or no finding at all. A run with no review-worthy pattern completes
  with zero findings.
- Alternative status: `untested` (no record bears on it), `plausible` (a released record supports it),
  `contradicted` (a record contradicts it; accepted by the schema, but no current fixture produces it). A plausible alternative is never promoted to a fact.
- No probability scores. Uncertainty is a list of plain statements derived from records and gaps.

## Workflow (LangGraph)

- Route: `L → Light → Near → (retry L | Watari | fail)`. Near may request a targeted retry at most twice
  (`MAX_RETRIES = 2`). The retry names the unresolved check; L reruns only that candidate.
- Missing context is reported as uncertainty and does not fail the run. A failed factual check, a denied tool
  call, a timeout or exhausted retries fail the run with an `error_code` and an audit event. No report is written.
- One background worker thread runs one investigation at a time. One active run per case is enforced with a
  partial unique index; one global benchmark is enforced the same way.
- Report, findings, provenance and run completion commit in one transaction. Report rows are immutable
  (SQLite triggers reject UPDATE and DELETE). A later dataset version gets a new run and a new report.
- On startup, runs, evaluations and benchmarks left `running` are marked `failed` with `INTERRUPTED`.
- The optional Ollama summary is off (`ENABLE_OLLAMA=false`) and not needed. The core workflow uses no language model.

## Passports

- Ed25519 compact JWS (`alg=EdDSA`, `typ=JWT`, `kid`). This key system is separate from the analyst HS256 session JWT.
- The private key is stored under `PASSPORT_KEY_DIR`, outside the repository. Old public keys are kept so historical signatures stay verifiable.
- Gate order before each tool call: algorithm allowlist → trusted `kid` → signature → required claims → issuer
  and audience → `iat`/`exp` → active registry revision (catches revocation and rotation, rechecked every call) → policy
  and engine revision → role → capability → case, run and dataset version bound by the trusted runtime.
  A denial returns `PASSPORT_DENIED` with a reason code before the tool runs. Allowed and denied calls are both stamped.
- `POST /agents/passports/verify` reports `signature_valid` and `authorized` separately. It can't issue, rotate or
  revoke anything: there are no such routes, only the operator CLI.

## Analyst security

| Control | Value |
|---|---|
| Passwords | Argon2id (argon2-cffi defaults), minimum 12 characters. |
| Sessions | HS256 bearer, 3600 s, `jti` stored server-side; logout revokes it. Token kept in browser memory only (a reload signs out). |
| Registration | Requires `INVITE_CODE`; can be disabled with `ENABLE_REGISTRATION=false`. |
| Rate limit | 10 attempts per minute per client IP on login and register, then 429 with `Retry-After`. |
| Payloads | 64 KiB maximum body (413), strict Pydantic schemas (422). |
| Ownership | Another owner's case returns 404, never 403, so case IDs don't leak. |
| Origins | `CORS_ORIGINS` allowlist; the server binds to 127.0.0.1. |
| Startup | Refuses to start while any placeholder secret is still in `.env`. |
| Exports | The HTML report is rendered by Jinja2 with autoescape and served with a restrictive CSP. Notes and record text are always rendered as text in React. |
| Static files | Missing `/assets/*` files and the disabled `/docs` and `/openapi.json` return 404, never the SPA shell. |

## Idempotency

`Idempotency-Key` must be a UUID on case creation, investigation, evidence, review, evaluation and benchmark.
Keys are scoped by owner and operation. The same body replays the stored response. A different body, or a
duplicate while the first request is still in flight, returns 409. Releasing R05 again returns `duplicate: true`
and never creates a third version or another run.

## Frontend

- Query keys are scoped by owner, case, dataset version and run. Releasing evidence invalidates that case's keys.
  A response for an older version is ignored if a newer one arrived first.
- Event polling runs once a second while a run is active. The `after_seq` cursor advances only after a batch is processed.
- Selection is kept in the URL (`?sel=T01,T02&run=…`), so switching between graph, table, findings and evidence keeps it.
- No remote fonts or CDNs. The four agent emblems are original SVG seals. No franchise artwork, logos or
  characters are used; the reference titles in the PRD guided mood only.

## Public reference library (Olostep)

Added at the user's request after the build (TECHNEX'26 partnered with Olostep). The integration style was chosen
by the user so the PRD's rules still hold: the app runs offline, the API keeps exactly 25 operations, the four
agent allowlists are unchanged, and no case data leaves the machine.

| Topic | Decision |
|---|---|
| What it is | Public AML/forensics guidance for two fixed questions (P01 legitimate payment processing and settlement; P02 outflows larger than visible inflows when history is incomplete). Catalog in `backend/references/__init__.py`. |
| How it is fetched | Operator command `python -m backend.references fetch --yes`: `POST /v1/answers` (task + `json_format`) per question, then `POST /v1/scrapes` (markdown) for up to 4 cited https sources to pin each by SHA-256. `plan` and `show` are offline; `fetch` without `--yes` sends nothing. |
| What is sent | Only the fixed catalog questions. Never a wallet, amount, record ID or case detail (tested). |
| What is stored | `data/references/pack.json` (git-ignored, per installation): the structured answer, `NOT_FOUND` fields listed as unverifiable, source URLs with HTTP status, title and content hash, Olostep answer/scrape IDs, credits, and an entry hash. Page text is never stored, only its hash. The API key is never written. |
| Tamper check | Each entry's SHA-256 covers its whole content. An edited entry, a changed question or a non-https source is rejected on load and cannot be released. |
| Untrusted text | Control and bidi characters stripped, lengths bounded (summary 1200, items 300 × 6), rendered as text only; source URLs are displayed, not linked; HTML report autoescapes. |
| Entering a case | Released by the analyst through the existing evidence operation (`fixture_id` `P01`/`P02`), exactly like R05: new dataset version, new run on the same scope, earlier reports byte-identical. Stored as a record of kind `reference` with no wallet (migration `0002`, which also makes evidence records immutable). |
| Agent use | Light reads released references through its existing `records.read` capability (tool `reference_records`) and attaches a matching one to the alternative it informs (`reference_ids`, `reference_guidance`). It cites the reference; it never adds it to `supporting_ids` and never changes the status. |
| Verification | Near's new check `references_valid` fails the candidate (and triggers the usual targeted retry) if a cited reference is missing or not a reference, if a reference is used as support, or if an alternative is plausible without case evidence. Near adds an uncertainty line saying the reference is general and establishes nothing about the wallet. |
| Report | The immutable snapshot freezes each cited reference's question, summary, sources, hashes and Olostep IDs. |
| Tests | All tests use a fake Olostep transport (`httpx.MockTransport`): no network, no credits. The e2e server builds its pack the same way. |

## Benchmark

The definitions are in `backend/services/benchmark.py` (module docstring) and shown on the benchmark page.
Latency percentiles use the nearest-rank method. Baseline output is stored only inside the benchmark result, never
as a case report.
