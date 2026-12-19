import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, newKey, session } from "./client";

function respond(status: number, body?: unknown, headers: Record<string, string> = {}) {
  return vi.fn().mockResolvedValue(new Response(body === undefined ? null : typeof body === "string" ? body : JSON.stringify(body), { status, headers }));
}

afterEach(() => { vi.unstubAllGlobals(); session.set(null); });

describe("api client", () => {
  it("sends bearer, X-Request-ID and the caller's Idempotency-Key", async () => {
    const f = respond(201, { case_id: 1, dataset_version: 1 });
    vi.stubGlobal("fetch", f);
    session.set("tok");
    const key = newKey();
    await api.createCase("shared_payment_hub", 42, key);
    const [url, init] = f.mock.calls[0];
    expect(url).toBe("/api/cases");
    expect(init.headers.Authorization).toBe("Bearer tok");
    expect(init.headers["Idempotency-Key"]).toBe(key);
    expect(init.headers["X-Request-ID"]).toMatch(/^web-/);
    expect(JSON.parse(init.body)).toEqual({ scenario: "shared_payment_hub", seed: 42 });
  });

  it("repeats ids for records lookup and keeps the version", async () => {
    const f = respond(200, { records: [], missing_ids: [] });
    vi.stubGlobal("fetch", f);
    await api.records(3, 1, ["T01", "T02"]);
    expect(f.mock.calls[0][0]).toBe("/api/cases/3/records?version=1&ids=T01&ids=T02");
  });

  it("does not parse a 204 body", async () => {
    vi.stubGlobal("fetch", respond(204));
    session.set("tok");
    await expect(api.logout()).resolves.toBeUndefined();
  });

  it("maps the error contract and clears the token on 401", async () => {
    const cleared = vi.fn();
    session.onUnauthorized(cleared);
    session.set("tok");
    vi.stubGlobal("fetch", respond(401, { error: { code: "SESSION_REVOKED", message: "Session ended", details: {} }, request_id: "r1" }));
    const err = await api.me().catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("SESSION_REVOKED");
    expect(err.requestId).toBe("r1");
    expect(session.token).toBeNull();
    expect(cleared).toHaveBeenCalledOnce();
  });

  it("reads Retry-After on 429 and reports offline distinctly", async () => {
    vi.stubGlobal("fetch", respond(429, { error: { code: "RATE_LIMITED", message: "slow", details: {} }, request_id: "r" }, { "Retry-After": "7" }));
    const err = await api.login("a", "b").catch((e) => e);
    expect(err.status).toBe(429);
    expect(err.retryAfter).toBe(7);
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const off = await api.cases().catch((e) => e);
    expect(off.code).toBe("OFFLINE");
  });

  it("returns HTML reports as text", async () => {
    vi.stubGlobal("fetch", respond(200, "<html><body>&lt;script&gt;</body></html>", { "Content-Type": "text/html" }));
    session.set("tok");
    await expect(api.reportHtml(1, "run_000000000000")).resolves.toContain("&lt;script&gt;");
  });
});
