from __future__ import annotations

import threading
import uuid


def test_replay_changed_body_and_missing_key(api, db):
    key = str(uuid.uuid4())
    h = api.h(**{"Idempotency-Key": key})
    a = api.c.post("/api/cases", json={"scenario": "normal_payments", "seed": 7}, headers=h)
    b = api.c.post("/api/cases", json={"scenario": "normal_payments", "seed": 7}, headers=h)
    assert a.status_code == b.status_code == 201
    assert a.json() == b.json() and b.headers.get("Idempotent-Replayed") == "true"
    assert db.execute("SELECT count(*) FROM cases").fetchone()[0] == 1
    c = api.c.post("/api/cases", json={"scenario": "normal_payments", "seed": 8}, headers=h)
    assert c.status_code == 409 and c.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert api.c.post("/api/cases", json={"scenario": "normal_payments"}, headers=api.h()).status_code == 422
    bad = api.c.post("/api/cases", json={"scenario": "normal_payments"}, headers=api.h(**{"Idempotency-Key": "nope"}))
    assert bad.status_code == 422


def test_keys_are_scoped_per_owner(env, api):
    from .conftest import Api
    _, client, s = env
    other = Api(client, s).signup("analyst2")
    key = str(uuid.uuid4())
    a = api.c.post("/api/cases", json={"scenario": "missing_history"}, headers=api.h(**{"Idempotency-Key": key}))
    b = other.c.post("/api/cases", json={"scenario": "missing_history"}, headers=other.h(**{"Idempotency-Key": key}))
    assert a.status_code == b.status_code == 201 and a.json()["case_id"] != b.json()["case_id"]


def test_concurrent_duplicate_submissions_create_one_case(api, db):
    key = str(uuid.uuid4())
    results = []

    def go():
        r = api.c.post("/api/cases", json={"scenario": "shared_payment_hub", "seed": 42},
                       headers=api.h(**{"Idempotency-Key": key}))
        results.append((r.status_code, r.json()))
    threads = [threading.Thread(target=go) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert db.execute("SELECT count(*) FROM cases").fetchone()[0] == 1
    codes = sorted(c for c, _ in results)
    assert set(codes) <= {201, 409} and 201 in codes
    created = {body["case_id"] for c, body in results if c == 201}
    assert len(created) == 1
