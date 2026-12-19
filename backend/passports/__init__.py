"""Agent passports: Ed25519-signed JWS credentials with scoped capabilities (PRD pages 2-3).

Keys and claims are separate from analyst JWTs. Private keys live in PASSPORT_KEY_DIR (outside Git);
public keys are retained in the database for historical verification."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

TEAM = "L Task Force"
MODE = "supervised"
ALGORITHM = "EdDSA"

AGENTS: dict[str, dict] = {
    "l": {"passport_id": "KT-L-001", "name": "L", "role": "tracer",
          "capabilities": ["graph.read", "records.read", "candidates.write"],
          "responsibility": "Select tracing and pattern tools; produce candidates with source IDs."},
    "light": {"passport_id": "KT-LIGHT-002", "name": "Light", "role": "challenger",
              "capabilities": ["records.read", "candidates.read", "alternatives.write"],
              "responsibility": "Test competing legitimate explanations; record counterevidence or untested status."},
    "near": {"passport_id": "KT-NEAR-003", "name": "Near", "role": "verifier",
             "capabilities": ["records.read", "candidates.read", "alternatives.read", "findings.verify",
                              "retry.request"],
             "responsibility": "Recompute claims and citations independently, preserve unknowns, request targeted retries."},
    "watari": {"passport_id": "KT-WATARI-004", "name": "Watari", "role": "archivist",
               "capabilities": ["findings.read", "reports.write", "audit.append"],
               "responsibility": "Archive verified output and provenance atomically; no source edits or review rights."},
}
AGENT_ORDER = ["l", "light", "near", "watari"]


@dataclass(frozen=True)
class PassportEnv:
    issuer: str
    audience: str
    ttl_days: int
    policy_version: int
    key_dir: Path

    @classmethod
    def from_settings(cls, s) -> "PassportEnv":
        return cls(s.PASSPORT_ISSUER, s.PASSPORT_AUDIENCE, s.PASSPORT_TTL_DAYS, s.PASSPORT_POLICY_VERSION, s.key_dir)
