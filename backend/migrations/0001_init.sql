-- FOMO initial schema (PRD v2.1 page 7). Amounts are integer minor units (1 TXU = 100 minor).

CREATE TABLE users (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  username      TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(username) BETWEEN 3 AND 32),
  password_hash TEXT NOT NULL,
  created_at    TEXT NOT NULL
);

CREATE TABLE sessions (
  jti        TEXT PRIMARY KEY,
  user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  issued_at  TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  revoked_at TEXT
);

CREATE TABLE cases (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  scenario        TEXT NOT NULL CHECK (scenario IN ('shared_payment_hub','missing_history','normal_payments')),
  seed            INTEGER NOT NULL,
  current_version INTEGER NOT NULL DEFAULT 1 CHECK (current_version >= 1),
  fixture_sha256  TEXT NOT NULL,
  created_at      TEXT NOT NULL
);
CREATE INDEX ix_cases_owner ON cases(owner_id);

CREATE TABLE wallets (
  case_id   INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  wallet_id TEXT NOT NULL,
  label     TEXT NOT NULL,
  PRIMARY KEY (case_id, wallet_id)
);

CREATE TABLE transactions (
  case_id            INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  tx_id              TEXT NOT NULL,
  from_wallet        TEXT NOT NULL,
  to_wallet          TEXT NOT NULL,
  amount_minor       INTEGER NOT NULL CHECK (amount_minor > 0),
  unit               TEXT NOT NULL,
  timestamp_utc      TEXT NOT NULL,
  observed_utc       TEXT NOT NULL,
  received_utc       TEXT NOT NULL,
  source             TEXT NOT NULL,
  introduced_version INTEGER NOT NULL DEFAULT 1 CHECK (introduced_version >= 1),
  PRIMARY KEY (case_id, tx_id),
  CHECK (from_wallet <> to_wallet),
  FOREIGN KEY (case_id, from_wallet) REFERENCES wallets(case_id, wallet_id),
  FOREIGN KEY (case_id, to_wallet) REFERENCES wallets(case_id, wallet_id)
);
CREATE INDEX ix_tx_case_time ON transactions(case_id, timestamp_utc);

-- Non-transfer evidence (context records, coverage gaps). Unreleased fixtures are NOT stored
-- until released, so version-1 responses cannot leak them.
CREATE TABLE records (
  case_id            INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  record_id          TEXT NOT NULL,
  kind               TEXT NOT NULL CHECK (kind IN ('context','coverage_gap')),
  wallet_id          TEXT NOT NULL,
  category           TEXT NOT NULL,
  summary            TEXT NOT NULL,
  source             TEXT NOT NULL,
  observed_utc       TEXT NOT NULL,
  received_utc       TEXT NOT NULL,
  details_json       TEXT NOT NULL DEFAULT '{}',
  introduced_version INTEGER NOT NULL DEFAULT 1 CHECK (introduced_version >= 1),
  PRIMARY KEY (case_id, record_id),
  FOREIGN KEY (case_id, wallet_id) REFERENCES wallets(case_id, wallet_id)
);

CREATE TABLE runs (
  id              TEXT PRIMARY KEY,
  case_id         INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  dataset_version INTEGER NOT NULL,
  status          TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed')),
  wallet          TEXT NOT NULL,
  start_utc       TEXT NOT NULL,
  end_utc         TEXT NOT NULL,
  trigger         TEXT NOT NULL DEFAULT 'analyst',
  policy_version  INTEGER NOT NULL,
  engine_revision TEXT NOT NULL,
  retry_count     INTEGER NOT NULL DEFAULT 0,
  error_code      TEXT,
  error_message   TEXT,
  created_at      TEXT NOT NULL,
  started_at      TEXT,
  finished_at     TEXT
);
CREATE INDEX ix_runs_case ON runs(case_id, created_at);
-- One active run per case, enforced by the database.
CREATE UNIQUE INDEX ux_runs_one_active ON runs(case_id) WHERE status IN ('queued','running');

CREATE TABLE findings (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id            TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  finding_id        TEXT NOT NULL,
  dataset_version   INTEGER NOT NULL,
  claim             TEXT NOT NULL,
  record_ids_json   TEXT NOT NULL,
  alternatives_json TEXT NOT NULL,
  uncertainty_json  TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN ('supported_observation','unverified','insufficient_evidence')),
  provenance_json   TEXT NOT NULL,
  facts_json        TEXT NOT NULL,
  UNIQUE (run_id, finding_id)
);

CREATE TABLE events (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id         INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  run_id          TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  seq             INTEGER NOT NULL CHECK (seq >= 1),
  type            TEXT NOT NULL,
  agent           TEXT,
  tool            TEXT,
  decision        TEXT,
  record_ids_json TEXT NOT NULL DEFAULT '[]',
  outcome         TEXT,
  rationale       TEXT,
  created_at      TEXT NOT NULL,
  UNIQUE (run_id, seq)
);

CREATE TABLE reports (
  run_id          TEXT PRIMARY KEY REFERENCES runs(id) ON DELETE CASCADE,
  case_id         INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  dataset_version INTEGER NOT NULL,
  json_snapshot   TEXT NOT NULL,
  html_snapshot   TEXT NOT NULL,
  sha256          TEXT NOT NULL,
  created_at      TEXT NOT NULL
);

CREATE TABLE reviews (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  case_id    INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  run_id     TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  analyst_id INTEGER NOT NULL REFERENCES users(id),
  decision   TEXT NOT NULL CHECK (decision IN ('accept','return')),
  note       TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE TABLE passport_keys (
  kid            TEXT PRIMARY KEY,
  public_key_pem TEXT NOT NULL,
  created_at     TEXT NOT NULL,
  retired_at     TEXT
);

CREATE TABLE agent_passports (
  passport_id TEXT NOT NULL,
  revision    INTEGER NOT NULL CHECK (revision >= 1),
  agent_id    TEXT NOT NULL,
  kid         TEXT NOT NULL REFERENCES passport_keys(kid),
  jws         TEXT NOT NULL,
  claims_json TEXT NOT NULL,
  status      TEXT NOT NULL CHECK (status IN ('active','superseded','revoked')),
  issued_at   TEXT NOT NULL,
  expires_at  TEXT NOT NULL,
  revoked_at  TEXT,
  PRIMARY KEY (passport_id, revision)
);
CREATE UNIQUE INDEX ux_passport_one_active ON agent_passports(agent_id) WHERE status = 'active';

CREATE TABLE run_passports (
  run_id      TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  agent_id    TEXT NOT NULL,
  passport_id TEXT NOT NULL,
  revision    INTEGER NOT NULL,
  jws         TEXT NOT NULL,
  claims_json TEXT NOT NULL,
  pinned_at   TEXT NOT NULL,
  PRIMARY KEY (run_id, agent_id)
);

CREATE TABLE passport_stamps (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id          TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  case_id         INTEGER NOT NULL,
  seq             INTEGER NOT NULL CHECK (seq >= 1),
  agent_id        TEXT NOT NULL,
  passport_id     TEXT NOT NULL,
  revision        INTEGER NOT NULL,
  capability      TEXT NOT NULL,
  tool            TEXT NOT NULL,
  decision        TEXT NOT NULL CHECK (decision IN ('allow','deny')),
  reason_code     TEXT NOT NULL,
  record_ids_json TEXT NOT NULL DEFAULT '[]',
  duration_ms     REAL NOT NULL DEFAULT 0,
  created_at      TEXT NOT NULL,
  UNIQUE (run_id, seq)
);

CREATE TABLE idempotency (
  user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  operation       TEXT NOT NULL,
  key             TEXT NOT NULL,
  request_hash    TEXT NOT NULL,
  status          TEXT NOT NULL CHECK (status IN ('in_flight','completed')),
  response_status INTEGER,
  response_json   TEXT,
  created_at      TEXT NOT NULL,
  PRIMARY KEY (user_id, operation, key)
);

CREATE TABLE evaluations (
  id           TEXT PRIMARY KEY,
  owner_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  suite        TEXT NOT NULL,
  seed         INTEGER NOT NULL,
  status       TEXT NOT NULL CHECK (status IN ('running','completed','failed')),
  passed       INTEGER,
  total        INTEGER,
  results_json TEXT,
  created_at   TEXT NOT NULL,
  finished_at  TEXT
);

CREATE TABLE benchmarks (
  id           TEXT PRIMARY KEY,
  owner_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  suite        TEXT NOT NULL,
  seeds_json   TEXT NOT NULL,
  repetitions  INTEGER NOT NULL,
  status       TEXT NOT NULL CHECK (status IN ('running','completed','failed')),
  results_json TEXT,
  created_at   TEXT NOT NULL,
  finished_at  TEXT
);
-- One global benchmark at a time.
CREATE UNIQUE INDEX ux_benchmarks_one_running ON benchmarks(status) WHERE status = 'running';

-- Immutability of historical evidence: append-only tables.
CREATE TRIGGER trg_reports_no_update BEFORE UPDATE ON reports BEGIN SELECT RAISE(ABORT, 'reports are immutable'); END;
CREATE TRIGGER trg_reports_no_delete BEFORE DELETE ON reports WHEN (SELECT count(*) FROM runs WHERE id = OLD.run_id) > 0 BEGIN SELECT RAISE(ABORT, 'reports are immutable'); END;
CREATE TRIGGER trg_reviews_no_update BEFORE UPDATE ON reviews BEGIN SELECT RAISE(ABORT, 'reviews are append-only'); END;
CREATE TRIGGER trg_stamps_no_update BEFORE UPDATE ON passport_stamps BEGIN SELECT RAISE(ABORT, 'stamps are append-only'); END;
CREATE TRIGGER trg_events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'events are append-only'); END;
CREATE TRIGGER trg_findings_no_update BEFORE UPDATE ON findings BEGIN SELECT RAISE(ABORT, 'findings are immutable'); END;
CREATE TRIGGER trg_run_passports_no_update BEFORE UPDATE ON run_passports BEGIN SELECT RAISE(ABORT, 'pinned passports are immutable'); END;
