"""Runtime configuration. Names and defaults follow PRD v2.1 page 8."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_NAME = "FOMO — Forensic Observation through Multi-agent Oversight"
APP_SHORT = "FOMO"
ENGINE_REVISION = "fomo-engine-1.0.0"
PLACEHOLDERS = {"<random-secret>", "<private-code>", "<private-directory-outside-repo>", ""}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    DB_PATH: str = "data/kira.db"
    JWT_SECRET: str = "<random-secret>"
    INVITE_CODE: str = "<private-code>"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
    PASSPORT_KEY_DIR: str = "<private-directory-outside-repo>"
    PASSPORT_ISSUER: str = "kira-trace-agent-issuer"
    PASSPORT_AUDIENCE: str = "kira-trace-runtime"
    PASSPORT_TTL_DAYS: int = 30
    PASSPORT_POLICY_VERSION: int = 1
    ENABLE_OLLAMA: bool = False
    # Implementation choices (documented in docs/DECISIONS.md)
    ENABLE_REGISTRATION: bool = True
    ENABLE_DOCS: bool = True
    RUN_TIMEOUT_SECONDS: float = 30.0
    MAX_BODY_BYTES: int = 65536
    # Optional public reference library (operator-fetched with Olostep; the app itself stays offline)
    OLOSTEP_API_KEY: SecretStr = SecretStr("")
    OLOSTEP_BASE_URL: str = "https://api.olostep.com"
    REFERENCE_PACK: str = "data/references/pack.json"

    @field_validator("PASSPORT_TTL_DAYS")
    @classmethod
    def _ttl(cls, v: int) -> int:
        if not 1 <= v <= 365:
            raise ValueError("PASSPORT_TTL_DAYS must be 1..365")
        return v

    @property
    def db_path(self) -> Path:
        p = Path(self.DB_PATH)
        return p if p.is_absolute() else REPO_ROOT / p

    @property
    def reference_pack(self) -> Path:
        p = Path(self.REFERENCE_PACK)
        return p if p.is_absolute() else REPO_ROOT / p

    @property
    def key_dir(self) -> Path:
        return Path(self.PASSPORT_KEY_DIR).expanduser().resolve()

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def problems(self) -> list[str]:
        """Configuration errors that must block startup."""
        out = []
        if self.JWT_SECRET in PLACEHOLDERS or len(self.JWT_SECRET) < 32:
            out.append("JWT_SECRET must be a random secret of at least 32 characters")
        if self.INVITE_CODE in PLACEHOLDERS or len(self.INVITE_CODE) < 8:
            out.append("INVITE_CODE must be set (8+ characters)")
        if self.PASSPORT_KEY_DIR in PLACEHOLDERS:
            out.append("PASSPORT_KEY_DIR must be set to a private directory outside the repository")
        else:
            try:
                self.key_dir.relative_to(REPO_ROOT)
                out.append("PASSPORT_KEY_DIR must be outside the repository")
            except ValueError:
                pass
        return out


@lru_cache
def get_settings() -> Settings:
    return Settings()
