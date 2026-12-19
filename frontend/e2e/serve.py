"""Isolated FOMO server for the browser end-to-end test: temporary database and passport keys, fixed test
invite. Never touches data/kira.db or the operator's key directory. Run from the repository root."""
import os
import secrets
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
work = Path(tempfile.mkdtemp(prefix="fomo-e2e-"))
os.environ.update({
    "DB_PATH": str(work / "e2e.db"),
    "PASSPORT_KEY_DIR": str(work / "keys"),
    "JWT_SECRET": secrets.token_urlsafe(48),
    "INVITE_CODE": "e2e-test-invite-001",
    "CORS_ORIGINS": "http://127.0.0.1:8799",
})

from backend.config import get_settings  # noqa: E402
from backend.db import connect, migrate  # noqa: E402
from backend.passports import PassportEnv  # noqa: E402
from backend.passports.issuer import init  # noqa: E402

s = get_settings()
conn = connect(s.db_path)
migrate(conn)
init(conn, PassportEnv.from_settings(s))
conn.close()

import uvicorn  # noqa: E402

uvicorn.run("backend.main:app", host="127.0.0.1", port=8799, workers=1, log_level="warning")
