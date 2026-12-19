"""Public reference library (Olostep). Every test uses a fake Olostep transport: no network, no credits."""
from __future__ import annotations

import json
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import references as refs
from backend.agents.near import _references_ok
from backend.db import connect, migrate
from backend.main import create_app
from backend.passports import PassportEnv
from backend.passports.issuer import init as init_passports
from backend.references import __main__ as cli
from backend.references.olostep import Olostep, OlostepError

from .conftest import HUB, Api, make_settings

KEY = "olostep_test_" + "k" * 24


def fake_olostep(calls: list, summary: str = "Processors aggregate customer payments <script>alert(1)</script>\x07",
                 status: int = 200):
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        calls.append((req.method, req.url.path, req.headers.get("authorization"), body))
        if status != 200:
            return httpx.Response(status, json={"error": {"code": "credits_exhausted", "message": "no credits"}},
                                  headers={"Retry-After": "3"})
        if req.url.path == "/v1/answers":
            content = {"summary": summary, "legitimate_indicators": ["Merchant agreement", "NOT_FOUND", "x" * 900],
                       "distinguishing_records": ["Settlement report linking payouts to orders", "Processor agreement"],
                       "limitations": "NOT_FOUND"}
            return httpx.Response(200, json={"id": "answer_1", "object": "answer", "created": 1, "metadata": {},
                                             "task": body["task"], "result": {
                                                 "json_content": json.dumps(content), "json_hosted_url": "https://h/x",
                                                 "sources": ["https://www.fatf-gafi.org/guidance", "http://insecure.example",
                                                             "javascript:alert(1)", "https://www.fincen.gov/advisory"]}})
        if req.url.path == "/v1/scrapes":
            return httpx.Response(200, json={"id": "scrape_1", "object": "scrape", "created": 1, "metadata": {},
                                             "url_to_scrape": body["url_to_scrape"], "credits_consumed": 1,
                                             "result": {"markdown_content": f"# page {body['url_to_scrape']}",
                                                        "page_metadata": {"status_code": 200, "title": "Guidance"}}})
        return httpx.Response(404, json={"error": {"code": "not_found", "message": "?"}})
    return httpx.MockTransport(handler)


def build_pack(path, calls=None, **kw):
    calls = [] if calls is None else calls
    with Olostep(KEY, transport=fake_olostep(calls, **kw)) as client:
        entries = refs.fetch(client, sorted(refs.CATALOG))
    refs.write_pack(path, entries)
    return entries


# ----------------------------------------------------------------- client and pack

def test_client_follows_documented_contract():
    calls: list = []
    with Olostep(KEY, transport=fake_olostep(calls)) as c:
        a = c.answer("task text", refs.JSON_FORMAT)
        s = c.scrape_markdown("https://www.fatf-gafi.org/guidance")
    (m1, p1, auth1, b1), (m2, p2, _, b2) = calls
    assert (m1, p1, auth1) == ("POST", "/v1/answers", f"Bearer {KEY}")
    assert b1 == {"task": "task text", "json_format": refs.JSON_FORMAT}
    assert a["answer_id"] == "answer_1" and a["content"]["limitations"] == "NOT_FOUND"
    assert (m2, p2, b2) == ("POST", "/v1/scrapes", {"url_to_scrape": "https://www.fatf-gafi.org/guidance",
                                                    "formats": ["markdown"]})
    assert s["status_code"] == 200 and s["markdown"].startswith("# page")


def test_client_errors_are_mapped_and_key_required():
    with pytest.raises(OlostepError) as e:
        Olostep("")
    assert e.value.code == "missing_api_key"
    with Olostep(KEY, transport=fake_olostep([], status=402)) as c, pytest.raises(OlostepError) as e:
        c.answer("t", {})
    assert e.value.status == 402 and e.value.code == "credits_exhausted" and KEY not in str(e.value)
    with Olostep(KEY, transport=fake_olostep([], status=429)) as c, pytest.raises(OlostepError) as e:
        c.answer("t", {})
    assert "retry after 3 s" in str(e.value)


def test_entries_are_bounded_cleaned_and_hold_no_secret(tmp_path):
    calls: list = []
    entries = build_pack(tmp_path / "pack.json", calls)
    text = (tmp_path / "pack.json").read_text(encoding="utf-8")
    assert KEY not in text
    # The only data sent out are the fixed catalog questions: no wallet, case or amount.
    sent = [b for _, path, _, b in calls if path == "/v1/answers"]
    assert [b["task"] for b in sent] == [refs.CATALOG[k]["task"] for k in sorted(refs.CATALOG)]
    assert not any(w in json.dumps(sent) for w in ("W-H", "W-A", "TXU", "T01", "case"))
    e = entries[0]
    assert "\x07" not in e["summary"] and e["releasable"]
    assert e["legitimate_indicators"][0] == "Merchant agreement" and "NOT_FOUND" not in e["legitimate_indicators"]
    assert all(len(x) <= 300 for x in e["legitimate_indicators"])
    assert e["not_found_fields"] == ["limitations"]
    assert [s["url"] for s in e["sources"]] == ["https://www.fatf-gafi.org/guidance", "https://www.fincen.gov/advisory"]
    assert all(len(s["markdown_sha256"]) == 64 for s in e["sources"])
    assert e["credits"] == {"answer": 20, "scrapes": 2}


def test_unverifiable_summary_is_not_releasable(tmp_path):
    build_pack(tmp_path / "pack.json", summary="NOT_FOUND")
    assert refs.releasable(tmp_path / "pack.json") == {}


def test_tampered_pack_entries_are_rejected(tmp_path):
    path = tmp_path / "pack.json"
    build_pack(path)
    pack = json.loads(path.read_text(encoding="utf-8"))
    pack["entries"][0]["summary"] = "edited after fetch"
    pack["entries"][1]["task"] = "a different question"
    pack["entries"][1]["entry_sha256"] = refs.entry_hash(pack["entries"][1])
    path.write_text(json.dumps(pack), encoding="utf-8")
    ok, problems = refs.load_pack(path)
    assert ok == {} and any("hash mismatch" in p for p in problems) and any("catalog question" in p for p in problems)


def test_cli_spends_nothing_without_yes(tmp_path, monkeypatch, capsys):
    s = make_settings(tmp_path, OLOSTEP_API_KEY=KEY, REFERENCE_PACK=str(tmp_path / "pack.json"))
    calls: list = []
    monkeypatch.setattr(cli, "get_settings", lambda: s)
    monkeypatch.setattr(cli, "Olostep", lambda key, base: Olostep(key, base, transport=fake_olostep(calls)))
    assert cli.main(["fetch"]) == 1 and calls == [] and not (tmp_path / "pack.json").exists()
    out = capsys.readouterr().out
    assert "Nothing was sent" in out and "2 x 20 credits" in out and KEY not in out
    assert cli.main(["fetch", "--yes", "--only", "P01"]) == 0 and calls
    assert set(refs.load_pack(tmp_path / "pack.json")[0]) == {"P01"}
    assert KEY not in capsys.readouterr().out
    assert cli.main(["show"]) == 0


# ----------------------------------------------------------------- in a case

@pytest.fixture
def ref_api(tmp_path):
    pack = tmp_path / "pack.json"
    build_pack(pack)
    s = make_settings(tmp_path, REFERENCE_PACK=str(pack))
    conn = connect(s.db_path)
    migrate(conn)
    init_passports(conn, PassportEnv.from_settings(s))
    conn.close()
    app = create_app(s)
    with TestClient(app) as client:
        app.state.auth_rate_limit = 1000
        yield Api(client, s).signup("refanalyst")


def _release(api, cid, fixture, version):
    r = api.c.post(f"/api/cases/{cid}/evidence", json={"fixture_id": fixture, "expected_version": version},
                   headers=api.h(key=True))
    assert r.status_code == 200, r.text
    return api.wait(cid, r.json()["run_id"])


def _alt(api, cid, run_id):
    f = api.c.get(f"/api/cases/{cid}/findings?run_id={run_id}", headers=api.h()).json()["findings"][0]
    return f, f["alternatives"][0]


def test_reference_release_informs_but_never_supports(ref_api):
    api = ref_api
    cid = api.create_case()
    case = api.c.get("/api/cases", headers=api.h()).json()[0]
    assert case["releasable"] == ["R05", "P01", "P02"]
    assert [r["record_id"] for r in case["references"]] == ["P01", "P02"] and case["references"][0]["provider"] == "olostep"

    run1 = api.investigate(cid)
    v1 = api.c.get(f"/api/cases/{cid}/report?run_id={run1['run_id']}&format=json", headers=api.h()).content
    assert api.c.get(f"/api/cases/{cid}/records?version=1&ids=P01", headers=api.h()).json()["missing_ids"] == ["P01"]

    # P01 alone: cited guidance, status stays untested, Near's reference check passes.
    run2 = _release(api, cid, "P01", 1)
    assert run2["status"] == "completed" and run2["dataset_version"] == 2
    f, a = _alt(api, cid, run2["run_id"])
    assert a["status"] == "untested" and a["supporting_ids"] == [] and a["reference_ids"] == ["P01"]
    assert "P01" in a["record_ids"] and a["reference_guidance"][0].startswith("P01: Settlement report")
    assert f["checks"]["references_valid"] is True
    assert any("P01 is general public guidance" in u and "W-H" in u for u in f["uncertainty"])
    rec = api.c.get(f"/api/cases/{cid}/records?version=2&ids=P01", headers=api.h()).json()["records"][0]
    assert rec["record_type"] == "reference" and rec["wallet_id"] is None and rec["details"]["provider"] == "olostep"
    events = api.c.get(f"/api/cases/{cid}/events?run_id={run2['run_id']}&after_seq=0", headers=api.h()).json()["events"]
    assert any(e["type"] == "alternative.referenced" and e["record_ids"] == ["P01"] for e in events)
    assert any(e["tool"] == "reference_records" and e["agent"] == "light" and e["decision"] == "allow" for e in events)

    # Then R05: plausible on case evidence only; P01 still cited as guidance.
    run3 = _release(api, cid, "R05", 2)
    _, a3 = _alt(api, cid, run3["run_id"])
    assert a3["status"] == "plausible" and a3["supporting_ids"] == ["R05"] and a3["reference_ids"] == ["P01"]

    # Old reports untouched; the report freezes the reference provenance and escapes fetched text.
    assert api.c.get(f"/api/cases/{cid}/report?run_id={run1['run_id']}&format=json", headers=api.h()).content == v1
    snap = api.c.get(f"/api/cases/{cid}/report?run_id={run3['run_id']}&format=json", headers=api.h()).json()
    assert [r["record_id"] for r in snap["references"]] == ["P01"]
    assert snap["references"][0]["sources"][0]["url"] == "https://www.fatf-gafi.org/guidance"
    html = api.c.get(f"/api/cases/{cid}/report?run_id={run3['run_id']}&format=html", headers=api.h()).text
    assert "&lt;script&gt;" in html and "<script>alert" not in html and "Public references cited" in html

    # Releasing again never creates another version.
    again = api.c.post(f"/api/cases/{cid}/evidence", json={"fixture_id": "P01", "expected_version": 3},
                       headers=api.h(key=True)).json()
    assert again["duplicate"] is True and again["dataset_version"] == 2


def test_irrelevant_reference_is_not_attached(ref_api):
    api = ref_api
    cid = api.create_case()
    api.investigate(cid)
    run = _release(api, cid, "P02", 1)  # incomplete-history guidance does not apply to a fan-in finding
    f, a = _alt(api, cid, run["run_id"])
    assert run["status"] == "completed" and "reference_ids" not in a and f["checks"]["references_valid"]


def test_release_without_local_pack_is_refused(api):
    cid = api.create_case()
    api.investigate(cid)
    r = api.c.post(f"/api/cases/{cid}/evidence", json={"fixture_id": "P01", "expected_version": 1},
                   headers=api.h(key=True))
    assert r.status_code == 422 and r.json()["error"]["code"] == "REFERENCE_NOT_AVAILABLE"
    case = api.c.get("/api/cases", headers=api.h()).json()[0]
    assert case["releasable"] == ["R05"] and case["current_version"] == 1


def test_near_rejects_references_used_as_support():
    recs = [{"record_id": "P01", "record_type": "reference"}, {"record_id": "R05", "record_type": "context"}]
    good = {"status": "untested", "supporting_ids": [], "reference_ids": ["P01"]}
    assert _references_ok([good], recs)
    assert not _references_ok([{"status": "plausible", "supporting_ids": ["P01"], "reference_ids": ["P01"]}], recs)
    assert not _references_ok([{"status": "plausible", "supporting_ids": [], "reference_ids": ["P01"]}], recs)
    assert not _references_ok([{"status": "untested", "supporting_ids": [], "reference_ids": ["R05"]}], recs)
    assert not _references_ok([{"status": "untested", "supporting_ids": [], "reference_ids": ["P09"]}], recs)


def test_records_are_immutable_after_release(ref_api):
    api = ref_api
    cid = api.create_case("missing_history")
    conn = connect(api.settings.db_path)
    try:
        assert conn.execute("SELECT count(*) FROM records WHERE case_id=?", (cid,)).fetchone()[0] >= 1
        with pytest.raises(Exception, match="immutable"):
            conn.execute("UPDATE records SET summary='x' WHERE case_id=?", (cid,))
    finally:
        conn.close()
