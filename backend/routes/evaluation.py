from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Depends, Header

from ..db import tx, utcnow
from ..deps import conn_dep, current_user, penv_dep, settings_dep
from ..errors import not_found
from ..schemas import EvaluationIn
from ..services.evaluation import run_suite
from ..services.idempotency import run_idempotent
from .cases import _json

router = APIRouter(prefix="/evaluations", tags=["evaluation"])


def _out(row) -> dict:
    return {"evaluation_id": row["id"], "suite": row["suite"], "seed": row["seed"], "status": row["status"],
            "passed": row["passed"], "total": row["total"], "created_at": row["created_at"],
            "finished_at": row["finished_at"], "results": json.loads(row["results_json"]) if row["results_json"] else None}


@router.post("/standard")
def standard(body: EvaluationIn, user=Depends(current_user), conn=Depends(conn_dep), penv=Depends(penv_dep),
             settings=Depends(settings_dep), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    def handler():
        eid = f"eval_{uuid.uuid4().hex[:12]}"
        with tx(conn):
            conn.execute("INSERT INTO evaluations(id, owner_id, suite, seed, status, created_at) VALUES (?,?,?,?, 'running', ?)",
                         (eid, user["id"], body.suite, body.seed, utcnow()))
        try:
            res = run_suite(penv, body.seed, settings.RUN_TIMEOUT_SECONDS)
            status = "completed"
        except Exception as e:
            res, status = {"error": type(e).__name__, "checks": []}, "failed"
        with tx(conn):
            conn.execute("UPDATE evaluations SET status=?, passed=?, total=?, results_json=?, finished_at=? WHERE id=?",
                         (status, res.get("passed"), res.get("total"), json.dumps(res), utcnow(), eid))
        return 200, _out(conn.execute("SELECT * FROM evaluations WHERE id=?", (eid,)).fetchone())
    status, payload, replayed = run_idempotent(conn, user["id"], "evaluations.standard", idempotency_key,
                                               body.model_dump(), handler)
    return _json(status, payload, replayed)


@router.get("/{evaluation_id}")
def get_evaluation(evaluation_id: str, user=Depends(current_user), conn=Depends(conn_dep)):
    row = conn.execute("SELECT * FROM evaluations WHERE id=? AND owner_id=?", (evaluation_id, user["id"])).fetchone()
    if row is None:
        raise not_found("Evaluation")
    return _out(row)
