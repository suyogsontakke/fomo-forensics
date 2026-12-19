import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { Button, ErrorBox, Field, inputCls } from "../components/ui";
import { useAuth } from "../lib/auth";

function Frame({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="grid min-h-full place-items-center bg-coal-950 px-4 py-10">
      <div className="w-full max-w-md">
        <p className="font-serif text-3xl font-semibold text-ivory-100">FOMO</p>
        <p className="mb-6 text-sm text-coal-400">Forensic Observation through Multi-agent Oversight · local, synthetic data only</p>
        <div className="dossier rounded-sm p-6">
          <h1 className="mb-4 font-serif text-xl font-semibold">{title}</h1>
          {children}
        </div>
      </div>
    </main>
  );
}

const ivoryInput = "w-full rounded-sm border border-ink/25 bg-ivory-50 px-2.5 py-1.5 text-ink focus:border-cyan-600";

export function LoginPage() {
  const { login, expiredNotice } = useAuth();
  const nav = useNavigate();
  const loc = useLocation() as { state?: { from?: string; registered?: string } };
  const [username, setU] = useState(loc.state?.registered ?? "");
  const [password, setP] = useState("");
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr(null);
    try { await login(username, password); nav(loc.state?.from ?? "/cases", { replace: true }); }
    catch (x) { setErr(x); }
    finally { setBusy(false); }
  };

  return (
    <Frame title="Analyst sign-in">
      {expiredNotice && <p role="status" className="mb-3 text-sm text-crimson-700">Your session ended. Sign in again.</p>}
      {loc.state?.registered && <p role="status" className="mb-3 text-sm text-ink-soft">Account created. Sign in to continue.</p>}
      <form onSubmit={submit} className="space-y-3 [&_span]:!text-ink-soft">
        <Field label="Username"><input className={ivoryInput} autoComplete="username" value={username} onChange={(e) => setU(e.target.value)} required /></Field>
        <Field label="Password"><input className={ivoryInput} type="password" autoComplete="current-password" value={password} onChange={(e) => setP(e.target.value)} required /></Field>
        {err !== null && <ErrorBox error={err} />}
        <Button type="submit" disabled={busy} className="w-full justify-center">{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
      <p className="mt-4 text-sm text-ink-soft">Have an invite code? <Link className="text-crimson-700 underline" to="/register">Register</Link></p>
    </Frame>
  );
}

export function RegisterPage() {
  const nav = useNavigate();
  const [username, setU] = useState("");
  const [password, setP] = useState("");
  const [invite, setI] = useState("");
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr(null);
    try { await api.register(username, password, invite); nav("/login", { state: { registered: username } }); }
    catch (x) { setErr(x); }
    finally { setBusy(false); }
  };

  return (
    <Frame title="Register with an invite">
      <form onSubmit={submit} className="space-y-3 [&_span]:!text-ink-soft">
        <Field label="Username" hint="3–32 letters, digits, dot, dash or underscore.">
          <input className={ivoryInput} autoComplete="username" value={username} onChange={(e) => setU(e.target.value)} pattern="[A-Za-z0-9_.\-]{3,32}" required />
        </Field>
        <Field label="Password" hint="At least 12 characters.">
          <input className={ivoryInput} type="password" autoComplete="new-password" minLength={12} value={password} onChange={(e) => setP(e.target.value)} required />
        </Field>
        <Field label="Invite code" hint="Issued privately by the operator of this FOMO instance.">
          <input className={ivoryInput} autoComplete="off" value={invite} onChange={(e) => setI(e.target.value)} required />
        </Field>
        {err !== null && <ErrorBox error={err} />}
        <Button type="submit" disabled={busy} className="w-full justify-center">{busy ? "Registering…" : "Create analyst account"}</Button>
      </form>
      <p className="mt-4 text-sm text-ink-soft">Already registered? <Link className="text-crimson-700 underline" to="/login">Sign in</Link></p>
    </Frame>
  );
}

export { inputCls };
