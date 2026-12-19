import http from "node:http";
import fs from "node:fs";
import {
  randomUUID,
  generateKeyPairSync,
  sign,
  verify,
  randomBytes,
  scryptSync,
  timingSafeEqual,
} from "node:crypto";
import { fileURLToPath } from "node:url";
process.chdir(fileURLToPath(new URL(".", import.meta.url)));
const { privateKey, publicKey } = generateKeyPairSync("ed25519");
const now = () => new Date().toISOString(),
  uid = randomUUID;
const agents = ["L", "Light", "Near", "Watari"].map((agent_id, i) => ({
  agent_id,
  passport_id: ["KT-L-001", "KT-LIGHT-002", "KT-NEAR-003", "KT-WATARI-004"][i],
  role: [
    "Lead investigator",
    "Alternative analyst",
    "Evidence verifier",
    "Archivist",
  ][i],
  revision: 1,
  status: "active",
}));
const b64 = (x) => Buffer.from(JSON.stringify(x)).toString("base64url");
function passport(a) {
  let iat = Math.floor(Date.now() / 1000),
    claims = {
      ...a,
      iss: "FOMO local demo",
      aud: "Synthetic lab",
      sub: a.agent_id,
      iat,
      exp: iat + 86400,
      kid: "local",
      policy_version: 1,
      engine_revision: "demo-1",
      capabilities: [
        "records.read",
        ["graph.read", "alternatives.write", "citations.check", "report.write"][
          agents.indexOf(a)
        ],
      ],
    };
  let m = b64({ alg: "EdDSA" }) + "." + b64(claims);
  let signed_jws =
    m + "." + sign(null, Buffer.from(m), privateKey).toString("base64url");
  return { claims, signed_jws, verification: check(signed_jws) };
}
function check(j) {
  let [h, p, s, t] = String(j).split(".");
  if (
    t !== undefined ||
    !s ||
    !verify(
      null,
      Buffer.from(h + "." + p),
      publicKey,
      Buffer.from(s, "base64url"),
    )
  )
    return { signature_valid: false, authorized: false, status: "invalid" };
  let c = JSON.parse(Buffer.from(p, "base64url")),
    authorized = c.exp > Date.now() / 1000;
  return {
    signature_valid: true,
    authorized,
    status: authorized ? "active" : "expired",
    agent_id: c.sub,
  };
}
const make = (scenario, seed, case_id = uid()) => ({
  scenario,
  seed,
  case_id,
  dataset_version: 1,
  runs: [],
  extra: [],
});
function edges(c) {
  return [
    ["A", "H", 100],
    ["B", "H", 101],
    ["C", "H", 99],
    ["H", "Z", 250],
  ]
    .map(([a, b, v], i) => ({
      id: "T0" + (i + 1),
      record_id: "T0" + (i + 1),
      source: "W-" + a,
      target: "W-" + b,
      amount_minor:
        100 *
        (v +
          ((c.seed - 42) % 17) * (i + 1) +
          (c.scenario === "normal_payments" ? i * 15 : 0)),
      timestamp_utc: new Date(Date.UTC(2026, 11, 1, 13, i * 12)).toISOString(),
      unit: "TXU",
    }))
    .filter((_, i) => c.scenario !== "missing_history" || i !== 1);
}
function run(
  c,
  scope = {
    wallet: "W-H",
    start_utc: "2026-12-01T12:00:00Z",
    end_utc: "2026-12-01T15:00:00Z",
  },
) {
  let r = {
    run_id: uid(),
    dataset_version: c.dataset_version,
    scope,
    started_at: now(),
    events: [],
    stamps: [],
    review_status: "pending",
    findings: [],
  };
  let rows, ids, alt;
  for (let a of agents) {
    let event = (event_type) =>
      r.events.push({
        event_type,
        agent: a.agent_id,
        timestamp_utc: now(),
        seq: r.events.length + 1,
        payload: { record_ids: ids || [] },
      });
    event("stage_started");
    let p = passport(a);
    if (!p.verification.authorized) throw Error("Passport denied");
    if (a.agent_id === "L") {
      rows = edges(c).filter(
        (x) =>
          [x.source, x.target].includes(scope.wallet) &&
          Date.parse(x.timestamp_utc) >= Date.parse(scope.start_utc) &&
          Date.parse(x.timestamp_utc) <= Date.parse(scope.end_utc),
      );
      ids = rows.map((x) => x.id);
    }
    if (a.agent_id === "Light")
      alt = {
        claim: "The wallet may process routine payments.",
        status:
          c.extra.includes("R05") && scope.wallet === "W-H"
            ? "plausible"
            : "unconfirmed",
        record_ids: [...c.extra],
      };
    if (
      a.agent_id === "Near" &&
      !ids.every((id) => edges(c).some((x) => x.id === id))
    )
      throw Error("Citation missing");
    if (a.agent_id === "Watari") {
      let sum = (k) =>
        rows.reduce(
          (n, x) => (x[k] === scope.wallet ? n + x.amount_minor : n),
          0,
        ) / 100;
      r.findings = [
        {
          finding_id: "F-01",
          claim:
            scope.wallet +
            " received " +
            sum("target") +
            " TXU and sent " +
            sum("source") +
            " TXU across " +
            rows.length +
            " observed transfers.",
          record_ids: ids,
          alternatives: [alt],
          uncertainty: [
            "Ownership and purpose remain unknown. The records cannot establish whether the outgoing funds came from these deposits.",
          ],
        },
      ];
    }
    r.stamps.push({
      agent_id: a.agent_id,
      passport_id: a.passport_id,
      signature_valid: p.verification.signature_valid,
      decision: "allowed",
      record_ids: ids,
      capability: p.claims.capabilities[1],
      timestamp_utc: now(),
    });
    event("stage_completed");
  }
  r.status = "completed";
  r.finished_at = now();
  c.runs.unshift(r);
  return r;
}
const users = new Map(),
  tokens = new Map(),
  cached = new Map();
function user(username, password) {
  let salt = randomBytes(16),
    u = {
      username,
      salt,
      hash: scryptSync(password, salt, 32),
      cases: [],
      results: {},
    };
  users.set(username, u);
  return u;
}
let demo = user("analyst", uid()),
  sample = make("shared_payment_hub", 42, "014");
run(sample);
sample.extra.push("R05");
sample.dataset_version++;
run(sample);
demo.cases = [
  sample,
  make("missing_history", 43, "013"),
  make("normal_payments", 44, "012"),
];
const fail = (status, message) => {
  throw { status, message };
};
function api(path, q, b, token, key) {
  if (path === "health") return { status: "ok", demo: true };
  if (path === "auth/register") {
    if (
      !/^[a-zA-Z0-9_-]{3,32}$/.test(b.username) ||
      b.password.length < 8 ||
      b.invite_code !== "FOMO"
    )
      fail(
        422,
        "Use a 3–32 character username, 8+ character password and demo invitation FOMO.",
      );
    if (users.has(b.username)) fail(409, "Username taken");
    user(b.username, b.password);
    return { username: b.username };
  }
  if (path === "auth/login" || path === "demo") {
    let u = path === "demo" ? demo : users.get(b.username);
    if (
      !u ||
      (path !== "demo" &&
        !timingSafeEqual(u.hash, scryptSync(b.password, u.salt, 32)))
    )
      fail(401, "Invalid credentials");
    let access_token = uid();
    tokens.set(access_token, u);
    return { access_token };
  }
  let u = tokens.get(token);
  if (!u) fail(401, "Sign in again");
  if (path === "auth/me") return { username: u.username };
  if (path === "auth/logout") {
    tokens.delete(token);
    return {};
  }
  let [group, id, op, rid, sub] = path.split("/");
  if (group === "agents") {
    if (!id) return { items: agents };
    if (id === "passports") return check(b.signed_jws);
    return passport(
      agents.find((a) => a.agent_id === id) || fail(404, "Unknown agent"),
    );
  }
  if (group === "evaluations" || group === "benchmarks") {
    if (!b) return u.results[id] || fail(404, "Result unavailable");
    let times = [],
      checks = [];
    for (let seed of b.seeds || [b.seed])
      for (let i = 0; i < (b.repetitions || 1); i++) {
        let start = performance.now(),
          c = make("shared_payment_hub", seed),
          r = run(c);
        times.push(performance.now() - start);
        checks = [
          [
            "All four credentials allowed",
            r.stamps.length === 4 &&
              r.stamps.every((s) => s.decision === "allowed"),
          ],
          ["Four transfers cited", r.findings[0].record_ids.length === 4],
          ["Alternative recorded", !!r.findings[0].alternatives.length],
        ].map(([expected, passed]) => ({ expected, passed }));
      }
    times.sort((a, b) => a - b);
    let k = uid();
    return (u.results[k] = b.seeds
      ? {
          benchmark_id: k,
          results: [
            {
              mode: "Local analysis",
              attempts: times.length,
              median_ms: times[Math.floor(times.length / 2)],
              p95_ms: times[Math.ceil(times.length * 0.95) - 1],
            },
          ],
        }
      : { evaluation_id: k, checks });
  }
  if (group !== "cases") fail(404, "Unknown endpoint");
  if (!id) {
    if (!b)
      return {
        items: u.cases.map(({ runs, extra, ...c }) => ({
          ...c,
          latest_run: runs[0],
        })),
      };
    let c = make(b.scenario, b.seed);
    u.cases.unshift(c);
    return c;
  }
  let c =
    u.cases.find((x) => x.case_id === id) || fail(404, "Case unavailable");
  let r = c.runs.find(
    (x) =>
      x.run_id === (rid || q.get("run_id") || b?.run_id || c.runs[0]?.run_id),
  );
  let dataset_version = Number(q.get("version") || c.dataset_version),
    rows = edges(c);
  if (b?.expected_version && b.expected_version !== c.dataset_version)
    fail(409, "STALE_VERSION");
  if (op === "graph")
    return {
      dataset_version,
      edges: rows.map((data) => ({ data })),
      nodes: [...new Set(rows.flatMap((x) => [x.source, x.target]))].map(
        (id) => ({ data: { id } }),
      ),
    };
  if (op === "records")
    return {
      items: [
        ...rows.map((content) => ({
          record_id: content.id,
          content,
          introduced_version: 1,
        })),
        ...c.extra
          .slice(0, dataset_version - 1)
          .map((record_id, i) => ({
            record_id,
            introduced_version: i + 2,
            content: [
              "Service record • W-H is registered as a payment terminal in this fixture.",
              "Guidance • Shared wallets may consolidate deposits.",
              "Guidance • Timing alone cannot establish ownership.",
            ][["R05", "P01", "P02"].indexOf(record_id)],
            source_type: "Local synthetic fixture",
          })),
      ].filter((x) => q.getAll("ids").includes(x.record_id)),
    };
  if (op === "investigate") return run(c, b);
  if (op === "evidence") {
    if (
      !["R05", "P01", "P02"].includes(b.fixture_id) ||
      c.extra.includes(b.fixture_id)
    )
      fail(409, "Fixture unavailable");
    c.extra.push(b.fixture_id);
    c.dataset_version++;
    return run(c, c.runs[0]?.scope);
  }
  if (op === "runs" && !rid) return { items: c.runs };
  if (!r) fail(404, "Run missing");
  if (op === "events") return { items: r.events };
  if (op === "review") {
    if (r !== c.runs[0] || r.review_status !== "pending")
      fail(409, "Run already reviewed or stale");
    r.review_status = b.decision === "accept" ? "accepted" : "returned";
    r.note = b.note;
  }
  return { ...r, case_id: id, synthetic: true };
}
http
  .createServer(async (req, res) => {
    try {
      let { pathname, searchParams } = new URL(req.url, "http://localhost");
      if (pathname.startsWith("/api/") || pathname === "/health") {
        let data = "";
        for await (let chunk of req) {
          data += chunk;
          if (data.length > 65536) fail(422, "Request too large");
        }
        let path = pathname.replace(/^\/(api\/)?/, ""),
          token = req.headers.authorization?.slice(7),
          k = token + path + req.headers["idempotency-key"];
        let out =
          cached.get(k) ||
          api(path, searchParams, data ? JSON.parse(data) : null, token);
        if (req.headers["idempotency-key"]) cached.set(k, out);
        res.writeHead(
          path === "auth/register" || (path === "cases" && data) ? 201 : 200,
          { "Content-Type": "application/json", "Cache-Control": "no-store" },
        );
        if (searchParams.get("format") === "html")
          return res.end(
            '<!doctype html><meta charset="utf-8"><h1>FOMO · Synthetic report</h1><pre>' +
              JSON.stringify(out, null, 2)
                .replaceAll("&", "&amp;")
                .replaceAll("<", "&lt;") +
              "</pre>",
          );
        return res.end(JSON.stringify(out));
      }
      let file = /^\/assets\/[\w.-]+$/.test(pathname)
        ? "dist" + pathname
        : "dist/index.html";
      res.setHeader(
        "Content-Type",
        {
          js: "text/javascript",
          css: "text/css",
          woff2: "font/woff2",
          webp: "image/webp",
          svg: "image/svg+xml",
        }[file.split(".").pop()] || "text/html",
      );
      res.end(fs.readFileSync(file));
    } catch (e) {
      res.writeHead(e.status || 400);
      res.end(JSON.stringify({ error: { message: e.message } }));
    }
  })
  .listen(Number(process.env.PORT || 8799), "127.0.0.1", () =>
    console.log("FOMO demo http://127.0.0.1:" + (process.env.PORT || 8799)),
  );
