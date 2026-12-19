import { useState as state, useEffect as effect, useRef } from "react";
import { motion, useReducedMotion } from "motion/react";
import { timing as t } from "../lib/motion";
import { Eye, X } from "lucide-react";
export function Envelope({ name, done }) {
  const reduce = useReducedMotion();
  effect(() => {
    let id = setTimeout(done, reduce ? 600 : 2500);
    return () => clearTimeout(id);
  }, []);
  return (
    <div className="stack">
      <motion.div
        className="paper envelope"
        animate={
          reduce
            ? {}
            : {
                rotateX: [0, 0, 70, 0, 0, 0],
                y: [0, 0, 10, 0, 0, 140],
                opacity: [1, 1, 1, 1, 1, 0],
              }
        }
        transition={{ duration: 2.5 }}
      >
        <motion.div
          className="fold"
          initial={reduce ? false : { rotateX: 180 }}
          animate={{ rotateX: 0 }}
          transition={{ delay: 1.05, duration: 0.45 }}
        />
        <motion.div
          className="letter"
          animate={
            reduce ? { opacity: 0 } : { opacity: [1, 1, 0], y: [0, 0, 50] }
          }
          transition={{ duration: 1.4, times: [0, 0.6, 1] }}
        >
          <h2>Invitation accepted</h2>
          {name} · {new Date().toISOString().slice(0, 10)} UTC
        </motion.div>
        <motion.b
          className="seal"
          initial={reduce ? false : { scale: 1.5, opacity: 0 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ delay: 1.5, ...t.spring, type: "spring" }}
        >
          <Eye />
        </motion.b>
      </motion.div>
      <p role="status">Account sealed. Sign in to continue.</p>
      <button autoFocus onClick={done}>
        Skip
      </button>
    </div>
  );
}
export function Modal({ children, close, title }: any) {
  let ref = useRef<HTMLDialogElement>(null);
  effect(() => {
    let d = ref.current!,
      prev = document.activeElement as HTMLElement;
    d.showModal();
    return () => {
      d.close();
      prev?.focus();
    };
  }, []);
  return (
    <dialog
      aria-modal="true"
      aria-label={title}
      ref={ref}
      onCancel={close}
      onClick={(e) => e.target === ref.current && close()}
    >
      <motion.div className="paper stack" layoutId={title}>
        <div className="row">
          <h2>{title}</h2>
          <button aria-label="Close" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </motion.div>
    </dialog>
  );
}
export function stamps(v) {
  return [
    v?.signature_valid === true
      ? "SIGNATURE VALID"
      : v?.signature_valid === false
        ? "SIGNATURE INVALID"
        : "SIGNATURE UNKNOWN",
    v?.authorized === true
      ? "ELIGIBLE"
      : ["REVOKED", "EXPIRED", "ROTATED"].find((x) =>
          (v?.reason_code + " " + v?.status).toUpperCase().includes(x),
        ) || (v?.authorized === false ? "INELIGIBLE" : "UNKNOWN"),
  ];
}
export function Passport({ p, portrait }: any) {
  let [back, flip] = state(false),
    [skip, set] = state(false),
    reduce = useReducedMotion() || skip,
    c = p.claims;
  return (
    <div className="stack book">
      {!reduce && !back && c && (
        <motion.div
          className="cover sleeve stack"
          animate={{ rotateY: -160, opacity: [1, 1, 0] }}
          transition={{ duration: 0.7 }}
        >
          <Eye />
          FOMO · PASSPORT
        </motion.div>
      )}
      <motion.div
        key={String(back) + skip}
        className="paper stack"
        initial={reduce ? false : { rotateY: back ? 150 : -75 }}
        animate={{ rotateY: 0 }}
        transition={{ duration: t.slow, delay: reduce || back ? 0 : 0.65 }}
      >
        {!reduce && <div className="scan passportScan" />}
        {back ? (
          <>
            <h2>Credential claims</h2>
            <pre>
              {JSON.stringify(
                Object.fromEntries(
                  [
                    "iss",
                    "aud",
                    "sub",
                    "revision",
                    "policy_version",
                    "engine_revision",
                    "iat",
                    "exp",
                    "kid",
                  ].map((k) => [k, c[k] ?? "Unknown"]),
                ),
                null,
                2,
              )}
            </pre>
            <code style={{ userSelect: "none" }}>
              {p.signed_jws?.slice(0, 12)}…
            </code>
            Revision history ·{" "}
            {p.history?.map((x) => x.revision).join(", ") || "Unavailable"}
          </>
        ) : (
          <>
            {c && (
              <>
                <div className="line">
                  {portrait}
                  <div>
                    <small>{c.passport_id}</small>
                    <h1>{c.sub}</h1>
                    {pretty(c.role)}
                  </div>
                </div>
                <p>
                  {c.iss} → {c.aud} · Revision {c.revision}
                </p>
                {["iat", "exp"].map((k) => (
                  <code key={k}>
                    {k === "iat" ? "Issued" : "Expires"} ·{" "}
                    {new Date(c[k] * 1000).toUTCString()}
                  </code>
                ))}
                <div className="line">
                  {c.capabilities?.map((x) => (
                    <code key={x}>{x}</code>
                  ))}
                </div>
              </>
            )}
            <div className="line">
              {stamps(p.verification || p.eligibility || p).map((s, i) => (
                <motion.strong
                  className="stamp"
                  key={s}
                  initial={reduce ? false : { scale: 1.6, opacity: 0 }}
                  animate={{ scale: 1, opacity: 1, rotate: i ? 3 : -3 }}
                  transition={{
                    delay: reduce ? 0 : 1.3 + i * 0.3,
                    duration: t.quick,
                  }}
                >
                  {s}
                </motion.strong>
              ))}
            </div>
          </>
        )}
      </motion.div>
      <div className="line">
        {c && (
          <button onClick={() => flip(!back)}>
            Card {back ? "front" : "back"}
          </button>
        )}
        {!reduce && <button onClick={() => set(true)}>Skip</button>}
      </div>
    </div>
  );
}
export const pretty = (x) =>
  x?.replaceAll("_", " ").replace(/^./, (s) => s.toUpperCase());
