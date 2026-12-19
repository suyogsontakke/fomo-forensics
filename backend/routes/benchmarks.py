from __future__ import annotations

import json
import sqlite3
import uuid

from fastapi import APIRouter, Depends, Header

from ..db import tx, utcnow
from ..deps import conn_dep, current_user, penv_dep, settings_dep
from ..errors import conflict, not_found
from ..schemas import BenchmarkIn
from ..services.benchmark import run_benchmark
from ..services.idempotency import run_idempotent
from .cases import _json

router = APIRouter(prefix="/benchmarks", tags=["benchmark"])


def _out(row) -> dict:
    return {"benchmark_id": row["id"], "suite": row["suite"], "seeds": json.loads(row["seeds_json"]),
            "repetitions": row["repetitions"], "status": row["status"], "created_at": row["created_at"],
            "finished_at": row["finished_at"], "results": json.loads(row["results_json"]) if row["results_json"] else None}


@router.post("")
def create(body: BenchmarkIn, user=Depends(current_user), conn=Depends(conn_dep), penv=Depends(penv_dep),
           settings=Depends(settings_dep), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    def handler():
        bid = f"bench_{uuid.uuid4().hex[:12]}"
        try:
            with tx(conn):
                conn.execute("INSERT INTO benchmarks(id, owner_id, suite, seeds_json, repetitions, status, created_at) "
                             "VALUES (?,?,?,?,?, 'running', ?)", (bid, user["id"], body.suite, json.dumps(body.seeds),
                                                                 body.repetitions, utcnow()))
        except sqlite3.IntegrityError:
            raise conflict("BENCHMARK_RUNNING", "Another benchmark is running; one global benchmark at a time")
        try:
            res, status = run_benchmark(penv, body.seeds, body.repetitions, settings.RUN_TIMEOUT_SECONDS), "completed"
        except Exception as e:
            res, status = {"error": type(e).__name__}, "failed"
        with tx(conn):
            conn.execute("UPDATE benchmarks SET status=?, results_json=?, finished_at=? WHERE id=?",
                         (status, json.dumps(res), utcnow(), bid))
        return 200, _out(conn.execute("SELECT * FROM benchmarks WHERE id=?", (bid,)).fetchone())
    status, payload, replayed = run_idempotent(conn, user["id"], "benchmarks.create", idempotency_key,
                                               body.model_dump(), handler)
    return _json(status, payload, replayed)


@router.get("/{benchmark_id}")
def get_benchmark(benchmark_id: str, user=Depends(current_user), conn=Depends(conn_dep)):
    row = conn.execute("SELECT * FROM benchmarks WHERE id=? AND owner_id=?", (benchmark_id, user["id"])).fetchone()
    if row is None:
        raise not_found("Benchmark")
    return _out(row)
