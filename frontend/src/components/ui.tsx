import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Link } from "react-router-dom";
import { ApiError, describeError } from "../api/client";
import type { RunStatus } from "../api/types";

export function Button({ variant = "primary", className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" | "ivory" }) {
  const styles = {
    primary: "bg-cyan-600 text-coal-950 hover:bg-cyan-400 disabled:bg-coal-700 disabled:text-coal-400",
    ghost: "border border-coal-600 text-coal-200 hover:border-cyan-400 hover:text-cyan-300 disabled:opacity-50",
    danger: "bg-crimson-600 text-ivory-50 hover:bg-crimson-500 disabled:opacity-50",
    ivory: "border border-ink/30 text-ink hover:bg-ivory-200 disabled:opacity-50",
  }[variant];
  return <button className={`inline-flex items-center gap-2 px-3 py-1.5 text-sm font-medium rounded-sm transition-colors disabled:cursor-not-allowed ${styles} ${className}`} {...rest} />;
}

export function Panel({ title, actions, children, className = "", id }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section id={id} className={`monitor rounded-sm ${className}`} aria-label={typeof title === "string" ? title : undefined}>
      {(title || actions) && (
        <header className="flex items-center justify-between gap-3 border-b border-coal-700 px-4 py-2.5">
          <h2 className="text-sm font-semibold text-coal-200">{title}</h2>
          <div className="flex items-center gap-2">{actions}</div>
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

const statusStyle: Record<string, string> = {
  queued: "bg-coal-700 text-coal-200",
  running: "bg-cyan-600/20 text-cyan-300 border border-cyan-600/50",
  completed: "bg-moss-400/15 text-moss-400 border border-moss-400/40",
  failed: "bg-crimson-600/20 text-crimson-300 border border-crimson-600/50",
  supported_observation: "bg-moss-400/15 text-moss-400 border border-moss-400/40",
  plausible: "bg-amber-400/15 text-amber-400 border border-amber-400/40",
  untested: "bg-coal-700 text-coal-300 border border-coal-600",
  contradicted: "bg-crimson-600/20 text-crimson-300 border border-crimson-600/50",
  unverified: "bg-amber-400/15 text-amber-400 border border-amber-400/40",
  allow: "bg-moss-400/15 text-moss-400",
  deny: "bg-crimson-600/25 text-crimson-300",
};

export function Badge({ value, label }: { value: RunStatus | string; label?: string }) {
  return <span className={`inline-block rounded-sm px-1.5 py-0.5 text-xs font-medium mono ${statusStyle[value] ?? "bg-coal-700 text-coal-200"}`}>{label ?? value.replaceAll("_", " ")}</span>;
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const denied = error instanceof ApiError && error.status === 403;
  const offline = error instanceof ApiError && error.status === 0;
  return (
    <div role="alert" className="rounded-sm border border-crimson-600/60 bg-crimson-700/15 px-3 py-2 text-sm text-crimson-300">
      <strong className="mr-1">{denied ? "Denied." : offline ? "Offline." : "Problem."}</strong>
      {describeError(error)}
      {onRetry && <button className="ml-3 underline" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return <p role="status" className="text-sm text-coal-400">{label}…</p>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-sm border border-dashed border-coal-600 px-4 py-6 text-center">
      <p className="font-medium text-coal-200">{title}</p>
      {children && <div className="mt-1 text-sm text-coal-400">{children}</div>}
    </div>
  );
}

/** Clickable record ID chip; navigates to the record at the version it was cited in. */
export function RecordChip({ id, onOpen, active }: { id: string; onOpen?: (id: string) => void; active?: boolean }) {
  const cls = `mono inline-block rounded-sm px-1.5 py-0.5 text-xs border ${active ? "border-cyan-400 text-cyan-300 bg-cyan-600/15" : "border-crimson-600/60 text-crimson-300 hover:border-cyan-400 hover:text-cyan-300"}`;
  return onOpen ? <button type="button" className={cls} onClick={() => onOpen(id)} aria-label={`Open record ${id}`}>{id}</button> : <span className={cls}>{id}</span>;
}

export function Crumbs({ items }: { items: { to?: string; label: string }[] }) {
  return (
    <nav aria-label="Breadcrumb" className="mb-4 text-sm text-coal-400">
      {items.map((it, i) => (
        <span key={i}>
          {i > 0 && <span className="mx-1.5">/</span>}
          {it.to ? <Link className="hover:text-cyan-300" to={it.to}>{it.label}</Link> : <span className="text-coal-200">{it.label}</span>}
        </span>
      ))}
    </nav>
  );
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-coal-300">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-coal-400">{hint}</span>}
    </label>
  );
}

export const inputCls = "w-full rounded-sm border border-coal-600 bg-coal-950 px-2.5 py-1.5 text-coal-200 placeholder:text-coal-600 focus:border-cyan-400";
