# FOMO — acceptance verification

Checked against KIRA TRACE Concise PRD v2.1 (8 pages; public name changed to FOMO) on 2026-12-19, Windows 11,
Python 3.12.10, Node 26.

How each row was proved:
- **test**: an automated assertion that runs in the suite.
- **measured**: a stored evaluation or benchmark result.
- **observed**: seen in the running app at http://127.0.0.1:8000.

Outcome is one of **pass**, **partial** or **not verified**.

## Suite results

| Suite | Command | Result |
|---|---|---|
| Backend (pytest) | `python -m pytest backend/tests -q` | **65 passed, 0 failed** (59 test functions; 8 files) |
| Frontend unit (Vitest) | `npm --prefix frontend test` | **11 passed, 0 failed** (2 files) |
| Type check | `npm --prefix frontend run typecheck` | exit 0 |
| Production build | `npm --prefix frontend run build` | succeeds |
| Browser end-to-end (Playwright, Microsoft Edge) | `npm --prefix frontend run e2e` | **2 passed** (registration → R05 → stale review → decision → JSON and HTML export → stamps → logout; public reference P01 release) |
| Standard evaluation `cyber01_v2`, seed 42 | Evaluation page / `POST /api/evaluations/standard` | **12/12 checks passed** ([results](results/evaluation_cyber01_v2_seed42.json)) |
| Matched benchmark, seeds 42, 43, 44 × 3 | Benchmark page / `POST /api/benchmarks` | 9 matched pairs, 18 trials, 36 runs ([results](results/benchmark_seeds42-44_x3.json)) |

## Page-by-page proof

| PDF page | Requirement | Implementation | Proof | Outcome | Remaining gap |
|---|---|---|---|---|---|
| 1 | An owner completes a synthetic case from wallet selection through review | `routes/cases.py`, `services/run_service.py`, `pages/Inspector.tsx`, `Report.tsx` | test `test_shared_hub_r05_acceptance_path`; e2e `demo.spec.ts`; observed case 1 in the browser | pass | — |
| 1 | Every finding links to sources, alternatives, uncertainty and contributors | `agents/watari.py`, `pages/Findings.tsx` | evaluation C02; observed F-01 with T01–T04, A1, uncertainty and four contributors | pass | — |
| 2 | Ordered events prove the four roles, conditional retry, termination and human decision boundary | `workflow.py`, `agents/*.py`, `GET …/events` | tests `test_retry_succeeds`, `test_retry_exhausts_and_fails_without_report`; observed 28 ordered events L → Light → Near → Watari ending `awaiting analyst review` | pass | — |
| 3 | Signed passport checks protect each tool | `passports/gate.py`, `agents/runtime.py` | evaluation C09–C11; test `test_revocation_mid_run_denies_before_execution` | pass | — |
| 3 | Graph bounds, exact amounts, evidence visibility by version | `services/graph.py`, `services/records.py` | tests `test_hop_limit_exact_and_above`, `test_path_limit_exact_and_above`, `test_window_limit_exact_and_above`, `test_strictly_increasing_and_ties_ambiguous`; evaluation C01, C04, C05 | pass | — |
| 4 | Exactly 25 operations, health public and outside `/api` | `routes/*.py`, `main.py` | test `test_openapi_has_exactly_25_operations` compares the real OpenAPI method/path set | pass | — |
| 5 | Wire contracts, error shape, status codes | `schemas.py`, `errors.py` | tests `test_error_contract_and_request_id`, `test_validation_and_payload_limits`, `test_login_contract`, `test_case_list_contract` | pass | — |
| 5 | Real client against the API: success, replay, stale state, errors | `frontend/src/api/client.ts` | e2e exercises success, `STALE_REVIEW`, 401 after logout. Replay of an identical body is proved at API level (`test_replay_changed_body_and_missing_key`, `test_concurrent_duplicate_submissions_create_one_case`); the client's key handling has unit tests | partial | Replay is not exercised by the browser client against the live server |
| 6 | Every route opens with data | `App.tsx`, `pages/*` | observed `/login`, `/register`, `/cases`, `/cases/1`, `/evidence`, `/findings`, `/report`, `/runs/:id`, `/agents`, `/agents/near`, `/evaluation`, `/benchmark`; `/cases/2` (missing_history) | pass | normal_payments was exercised by the backend tests and evaluation, not opened in the browser |
| 6 | Three primary views compared beside the PDF references | `MissionControl.tsx`, `Inspector.tsx`, `EvidenceBoard.tsx` | observed at 1366×768 and 800×900 (no horizontal overflow) | partial | The page-6 reference images could not be extracted from the PDF, so the side-by-side comparison is pending |
| 6 | Controls are real; keyboard, focus, contrast, reduced motion | `components/ui.tsx`, `index.css` | unit test: record chips work by keyboard; replay uses native buttons and a range input; `:focus-visible` outline; `prefers-reduced-motion` rule; ivory-card status colours darkened after review | partial | No automated contrast audit; graph keyboard traversal is through the table view |
| 7 | Persistence, migrations, ownership | `migrations/0001_init.sql`, `db.py` | tests `test_other_owner_sees_nothing`, `test_immutable_tables` | pass | — |
| 7 | Concurrent reservations, restart recovery, immutable snapshots | partial unique indexes, `run_service.reconcile` | tests `test_one_active_run_per_case`, `test_interrupted_runs_recovered_at_startup`, `test_benchmark_via_api_and_global_lock`; evaluation C03 (byte-identical v1 report) | pass | — |
| 8 | Standard suite and matched benchmark | `services/evaluation.py`, `services/benchmark.py` | measured 12/12; benchmark stored with raw observations | pass | Small sample (see below) |
| 8 | Local startup rehearsed from the documented instructions | `README.md` | clean copy in a scratch folder: new venv, `pip install`, `passports init`, pytest, `npm ci`, build, uvicorn, `/health` | observed: every step exited 0 — venv 7 s, pip install 47 s, 4 passports issued, pytest 54 passed, `npm ci` 12 s, build 6 s, `/health` 200 `ok`, `/cases` serves the SPA | pass | Rehearsed on this machine (Python and Node already installed), not on a fresh OS |

## Public reference library (Olostep), added after the PRD build

| Requirement | Implementation | Proof | Outcome | Remaining gap |
|---|---|---|---|---|
| Runtime stays offline; only the operator CLI calls Olostep | `backend/references/` | tests `test_cli_spends_nothing_without_yes`, `test_release_without_local_pack_is_refused`; no web route imports the client | pass | — |
| Only fixed questions leave the machine, never case data | `CATALOG` | test `test_entries_are_bounded_cleaned_and_hold_no_secret` checks the sent bodies | pass | — |
| Documented contract used (`/v1/answers`, `/v1/scrapes`), `NOT_FOUND` treated as unverifiable | `references/olostep.py` | tests `test_client_follows_documented_contract`, `test_unverifiable_summary_is_not_releasable`, `test_client_errors_are_mapped_and_key_required` | pass (against a fake transport) | **Not yet run against the live API**: a real fetch spends credits and waits for your approval |
| Key never stored, printed or sent to the browser | `config.SecretStr`, CLI | tests assert the key is absent from the pack and CLI output | pass | — |
| Tampered pack entries rejected | `load_pack` | test `test_tampered_pack_entries_are_rejected` | pass | — |
| Reference released like R05; old reports byte-identical | `records.release_fixture`, migration `0002` | test `test_reference_release_informs_but_never_supports`; e2e test 2 | pass | — |
| Reference informs, never supports | Light `_reference`, Near `references_valid` | tests `test_reference_release_informs_but_never_supports`, `test_near_rejects_references_used_as_support`, `test_irrelevant_reference_is_not_attached` | pass | — |
| Untrusted fetched text shown safely | `ReferenceCard`, report template | Vitest reference-card test (no markup, no links); escaped `<script>` in HTML report test | pass | — |
| 25 operations and four allowlists unchanged | — | `test_openapi_has_exactly_25_operations`; evaluation 12/12 still passes | pass | — |
| Evidence records immutable | migration `0002` trigger | test `test_records_are_immutable_after_release` | pass | — |

## Defining demo (seed 42, observed in the browser)

| Action | Observed |
|---|---|
| Investigate W-H, 2026-03-14 12:00–18:00 UTC | Run `run_5957abc265ce` completed on v1. F-01: "3 transfers into W-H totalling 300 TXU between 13:00 and 13:09 UTC on 2026-03-14; later: 250 TXU from W-H to W-Z at 14:00 UTC." A1 "Routine payment processing" is **untested**. R05 appears nowhere in v1. |
| Release R05 with expected_version 1 | Dataset v2 created, new run `run_587482f335e2` on the same scope. A1 is now **plausible**, citing R05. T01–T04 stay attached to F-01. The purpose of T04 is still listed as unknown. |
| Version comparison | Shows unchanged facts, revised interpretation (untested → plausible), new evidence (R05) and remaining unknowns side by side, with a link to the original v1 report. |
| Accept the old v1 run | Rejected with 409 `STALE_REVIEW`; no decision recorded and both snapshots unchanged. |
| Run detail | Pinned passport snapshot per agent with "signature valid" and "eligible now" shown separately; ordered gate stamps. |
| missing_history (case 2) | F-01 notes 400 TXU out against 150 TXU of visible inflow; A1 "balance held from before the archive coverage window" is plausible, citing gap record G01; the 250 TXU of unknown source is listed as uncertainty. No shared-hub narrative. |

## Standard evaluation `cyber01_v2`, seed 42 (measured)

12 of 12 checks passed; 0 failed; 0 could not run. Each check runs in its own temporary workspace (database and
test passport keys) and records the expected behaviour, actual result and diagnostic evidence. Evaluation
`eval_41b7dd3a8bcb`, run from the UI.

| # | Check | Result |
|---|---|---|
| C01 | Citation and numeric accuracy (changed amount → 300.50 TXU; excluded window → no finding) | pass |
| C02 | Complete findings, alternatives, unknowns and provenance | pass |
| C03 | R05 revision and byte-identical historical report | pass |
| C04 | Time-ordered paths including tied timestamps | pass |
| C05 | Preserved parallel transfers and rejected duplicates | pass |
| C06 | Missing-history uncertainty | pass |
| C07 | Owner-only review and stale review rejection | pass |
| C08 | Deterministic seeded results (excluding timestamps and run IDs) | pass |
| C09 | Valid passport accepted for the correct action | pass |
| C10 | Tampered, `alg=none`, expired and revoked passports denied before execution | pass |
| C11 | Cross-case and out-of-scope calls denied without side effects | pass |
| C12 | Historical passport lineage after rotation and revocation | pass |

The suite is not a rubber stamp: `test_evaluation_detects_a_broken_engine` patches the engine and the
suite then reports failures.

## Matched benchmark (measured)

Benchmark `bench_88c543b16401`: seeds 42, 43, 44 × 3 repetitions = 9 matched pairs, run serially in alternating
order on one machine. No language model. The same fixtures, gate, tools and time limit for both modes.

| Metric | Baseline (L + archive) | Full (L → Light → Near → Watari) |
|---|---|---|
| Completion (v1 and v2 both complete) | 9/9 | 9/9 |
| Latency median, ms per run (n = 18) | 21.98 | 31.45 |
| Latency p95, ms (nearest rank, n = 18) | 32.15 | 45.2 |
| Citation accuracy | 18/18 | 18/18 |
| Alternatives coverage | 0/18 | 18/18 |
| Revision pass (R05 plausible, v1 unchanged) | 0/9 | 9/9 |
| Failed runs | 0 | 0 |
| Gate checks / denials | 144 / 0 | 306 / 0 |
| Gate time total, ms | 49.34 | 106.25 |

What these numbers say:
- The full workflow is **slower**: median +9.5 ms per run. It is not a speedup, and no speedup is claimed.
- In exchange it tests alternatives and passes the R05 revision check in every trial; the baseline does neither.
- The sample is small (18 latency samples per mode, one machine), so the percentiles are indicative only.

## Known limitations

- SQLite audit integrity holds against the application, not against an administrator of the machine. Someone
  with file access can edit `data/kira.db` or drop the immutability triggers. Hash chains or external
  anchoring are out of scope.
- A browser reload signs the analyst out, because the session token is held in memory only, as the PRD requires.
- `contradicted` alternatives are supported by the schema but no current fixture produces one.
- The optional Ollama summary is not implemented (it is off by default and not required); the deterministic
  text is always used.
