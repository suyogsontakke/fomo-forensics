"""Minimal server-side Olostep client (https://docs.olostep.com).

Only two documented endpoints are used:
  POST /v1/answers  {task, json_format} -> {id, created, result: {json_content (stringified JSON), sources}}
  POST /v1/scrapes  {url_to_scrape, formats} -> {id, result: {markdown_content, page_metadata}, credits_consumed}
Both are synchronous. The API key is sent only as a Bearer header and never logged, stored or returned.
This module is used by the operator CLI (`python -m backend.references`), never by the web app or agents.
"""
from __future__ import annotations

import json
from typing import Any

import httpx

NOT_FOUND = "NOT_FOUND"  # Answers returns this value for any field it could not verify


class OlostepError(RuntimeError):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"Olostep {status} {code}: {message}")
        self.status, self.code = status, code


class Olostep:
    def __init__(self, api_key: str, base_url: str = "https://api.olostep.com", timeout_s: float = 60.0,
                 transport: httpx.BaseTransport | None = None):
        if not api_key:
            raise OlostepError(0, "missing_api_key", "OLOSTEP_API_KEY is not set in .env")
        self._http = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout_s, transport=transport,
                                  headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                                           "User-Agent": "fomo-reference-library/1.0"})

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "Olostep":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            r = self._http.post(path, json=body)
        except httpx.TimeoutException as e:
            raise OlostepError(504, "timeout", "Olostep did not answer in time") from e
        except httpx.HTTPError as e:
            raise OlostepError(0, "network_error", type(e).__name__) from e
        if r.status_code != 200:
            code, message = "http_error", r.reason_phrase
            try:
                err = r.json()
                err = err.get("error", err) if isinstance(err, dict) else {}
                code = str(err.get("code") or err.get("type") or code)
                message = str(err.get("message") or message)[:300]
            except ValueError:
                pass
            if r.status_code == 429 and r.headers.get("Retry-After"):
                message += f" (retry after {r.headers['Retry-After']} s)"
            raise OlostepError(r.status_code, code, message)
        try:
            return r.json()
        except ValueError as e:
            raise OlostepError(502, "invalid_json", "Olostep returned a non-JSON body") from e

    def answer(self, task: str, json_format: dict[str, Any]) -> dict[str, Any]:
        """Returns {answer_id, created, content (parsed json_content), sources}."""
        data = self._post("/v1/answers", {"task": task, "json_format": json_format})
        result = data.get("result") or {}
        raw = result.get("json_content")
        try:
            content = json.loads(raw) if isinstance(raw, str) else (raw or {})
        except ValueError as e:
            raise OlostepError(502, "invalid_json_content", "result.json_content is not valid JSON") from e
        return {"answer_id": data.get("id"), "created": data.get("created"),
                "content": content if isinstance(content, dict) else {},
                "sources": [s for s in result.get("sources") or [] if isinstance(s, str)]}

    def scrape_markdown(self, url: str) -> dict[str, Any]:
        """Returns {scrape_id, markdown, status_code, title, credits_consumed}."""
        data = self._post("/v1/scrapes", {"url_to_scrape": url, "formats": ["markdown"]})
        result = data.get("result") or {}
        meta = result.get("page_metadata") or {}
        return {"scrape_id": data.get("id"), "markdown": result.get("markdown_content") or "",
                "status_code": meta.get("status_code"), "title": meta.get("title"),
                "credits_consumed": data.get("credits_consumed")}
