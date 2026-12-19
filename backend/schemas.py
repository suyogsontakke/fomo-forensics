"""Typed request/response contracts (PRD pages 4-5). Field names are the wire contract."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

UTC_PATTERN = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$"
Scenario = Literal["shared_payment_hub", "missing_history", "normal_payments"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- auth
class RegisterIn(Strict):
    username: str = Field(pattern=r"^[A-Za-z0-9_.@-]{3,64}$")
    password: str = Field(min_length=12, max_length=128)
    invite_code: str | None = Field(default=None, max_length=128)


class LoginIn(Strict):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_in: int


class UserOut(BaseModel):
    id: int
    username: str


# ---- cases
class CaseCreateIn(Strict):
    scenario: Scenario
    seed: int = Field(default=42, ge=0, le=2_147_483_647)


class CaseCreateOut(BaseModel):
    case_id: int
    dataset_version: int


class CaseOut(BaseModel):
    case_id: int
    scenario: Scenario
    seed: int
    current_version: int
    created_at: str
    brief: str
    suggested_scope: dict[str, str]
    releasable: list[str]
    references: list[dict[str, Any]] = []
    released: list[str]
    latest_run: dict[str, Any] | None
    transfer_count: int


class InvestigateIn(Strict):
    wallet: str = Field(pattern=r"^W-[A-Z0-9]{1,8}$")
    start_utc: str = Field(pattern=UTC_PATTERN)
    end_utc: str = Field(pattern=UTC_PATTERN)
    expected_version: int = Field(ge=1)


class RunOut(BaseModel):
    run_id: str
    case_id: int
    status: Literal["queued", "running", "completed", "failed"]
    dataset_version: int
    scope: dict[str, str]
    trigger: str
    retry_count: int
    error_code: str | None
    error_message: str | None
    created_at: str
    started_at: str | None
    finished_at: str | None
    policy_version: int
    engine_revision: str


class RunDetailOut(RunOut):
    reviews: list[dict[str, Any]]
    report_sha256: str | None
    pinned_passports: list[dict[str, Any]]
    is_latest_for_version: bool
    reviewable: bool


class EvidenceIn(Strict):
    fixture_id: str = Field(pattern=r"^[A-Z]\d{2,3}$")
    expected_version: int = Field(ge=1)


class EvidenceOut(BaseModel):
    dataset_version: int
    run_id: str | None
    status: str | None
    duplicate: bool


class ReviewIn(Strict):
    run_id: str = Field(pattern=r"^run_[0-9a-f]{12}$")
    decision: Literal["accept", "return"]
    note: str = Field(default="", max_length=1000)


class ReviewOut(BaseModel):
    review_id: int
    run_id: str
    decision: str
    note: str
    created_at: str


# ---- agents
class VerifyIn(Strict):
    signed_jws: str = Field(min_length=10, max_length=8192)


class VerifyOut(BaseModel):
    signature_valid: bool
    authorized: bool
    status: str
    reason_code: str
    checked_at: str
    claims: dict[str, Any] | None


# ---- evaluation / benchmark
class EvaluationIn(Strict):
    suite: Literal["cyber01_v2"]
    seed: int = Field(default=42, ge=0, le=2_147_483_647)


class BenchmarkIn(Strict):
    suite: Literal["cyber01_v2"]
    seeds: list[int] = Field(min_length=1, max_length=3)
    repetitions: int = Field(default=1, ge=1, le=3)
