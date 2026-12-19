-- Public reference records (operator-fetched via Olostep, released into a case like R05).
-- A reference describes a typology in general: it has no wallet, so wallet_id becomes nullable
-- (the composite foreign key still applies whenever wallet_id is set). SQLite cannot alter a CHECK
-- constraint, so the table is rebuilt; no other table references records.
CREATE TABLE records_v2 (
  case_id            INTEGER NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
  record_id          TEXT NOT NULL,
  kind               TEXT NOT NULL CHECK (kind IN ('context','coverage_gap','reference')),
  wallet_id          TEXT,
  category           TEXT NOT NULL,
  summary            TEXT NOT NULL,
  source             TEXT NOT NULL,
  observed_utc       TEXT NOT NULL,
  received_utc       TEXT NOT NULL,
  details_json       TEXT NOT NULL DEFAULT '{}',
  introduced_version INTEGER NOT NULL DEFAULT 1 CHECK (introduced_version >= 1),
  PRIMARY KEY (case_id, record_id),
  FOREIGN KEY (case_id, wallet_id) REFERENCES wallets(case_id, wallet_id),
  CHECK ((kind = 'reference') = (wallet_id IS NULL))
);
INSERT INTO records_v2 SELECT case_id, record_id, kind, wallet_id, category, summary, source, observed_utc,
  received_utc, details_json, introduced_version FROM records;
DROP TABLE records;
ALTER TABLE records_v2 RENAME TO records;
CREATE TRIGGER trg_records_no_update BEFORE UPDATE ON records BEGIN SELECT RAISE(ABORT, 'evidence records are immutable'); END;
