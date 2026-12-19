import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";

const links = [
  { to: "/cases", label: "Mission Control" },
  { to: "/agents", label: "Passport Bureau" },
  { to: "/evaluation", label: "Evaluation" },
  { to: "/benchmark", label: "Benchmark" },
];

export function Shell() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  return (
    <div className="flex min-h-full flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-cyan-600 focus:px-3 focus:py-1 focus:text-coal-950">Skip to content</a>
      <nav aria-label="Primary" className="no-print flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-coal-700 bg-coal-950 px-5 py-2.5">
        <NavLink to="/cases" className="flex items-baseline gap-2" aria-label="FOMO home">
          <span className="font-serif text-xl font-semibold tracking-tight text-ivory-100">FOMO</span>
          <span className="hidden text-xs text-coal-400 lg:inline">Forensic Observation through Multi-agent Oversight</span>
        </NavLink>
        <ul className="flex flex-wrap gap-1">
          {links.map((l) => (
            <li key={l.to}>
              <NavLink to={l.to} className={({ isActive }) =>
                `rounded-sm px-2.5 py-1 text-sm ${isActive ? "bg-coal-800 text-cyan-300" : "text-coal-300 hover:text-ivory-100"}`}>{l.label}</NavLink>
            </li>
          ))}
        </ul>
        <div className="ml-auto flex items-center gap-3 text-sm">
          <span className="text-coal-400">Synthetic data only</span>
          <span className="mono text-coal-200">{user?.username}</span>
          <button className="text-coal-300 underline-offset-2 hover:text-crimson-300 hover:underline" onClick={async () => { await logout(); nav("/login"); }}>Sign out</button>
        </div>
      </nav>
      <main id="main" className="mx-auto w-full max-w-[1500px] flex-1 px-5 py-5">
        <Outlet />
      </main>
    </div>
  );
}
