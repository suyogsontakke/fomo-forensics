// Original FOMO investigator emblems (hand-built SVG, no franchise artwork). Each seal encodes the agent's job:
// L traces (lens over a path), Light challenges (balance of two explanations), Near verifies (an interlocking
// check cube), Watari archives (sealed ledger with key). Mood: ink, paper and a single crimson thread.
import type { ReactElement } from "react";
import type { AgentId } from "../api/types";

const motif: Record<AgentId, ReactElement> = {
  l: (
    <g>
      <path d="M18 70 L36 52 L50 60 L72 34" fill="none" stroke="#b4444a" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
      {[[18, 70], [36, 52], [50, 60], [72, 34]].map(([x, y]) => <circle key={`${x}`} cx={x} cy={y} r="3.2" fill="#24211c" />)}
      <circle cx="54" cy="44" r="15" fill="rgba(139,227,232,.08)" stroke="#24211c" strokeWidth="3" />
      <path d="M65 55 L76 66" stroke="#24211c" strokeWidth="5" strokeLinecap="round" />
    </g>
  ),
  light: (
    <g stroke="#24211c" strokeWidth="2.5" fill="none" strokeLinecap="round">
      <path d="M48 24 V72 M34 72 H62" />
      <path d="M22 36 H74" />
      <path d="M22 36 L14 54 H30 Z" fill="#f3eddf" />
      <path d="M74 36 L66 54 H82 Z" fill="#f3eddf" />
      <circle cx="48" cy="24" r="3" fill="#b4444a" stroke="none" />
      <path d="M14 54 Q22 62 30 54" stroke="#b4444a" />
    </g>
  ),
  near: (
    <g stroke="#24211c" strokeWidth="2.5" fill="none" strokeLinejoin="round">
      <path d="M48 20 L72 33 L72 61 L48 74 L24 61 L24 33 Z" fill="#f3eddf" />
      <path d="M24 33 L48 46 L72 33 M48 46 V74" />
      <path d="M33 54 L40 61 L60 40" stroke="#b4444a" strokeWidth="3.5" strokeLinecap="round" />
    </g>
  ),
  watari: (
    <g stroke="#24211c" strokeWidth="2.5" fill="none" strokeLinejoin="round" strokeLinecap="round">
      <rect x="22" y="24" width="40" height="50" rx="2" fill="#f3eddf" />
      <path d="M30 36 H54 M30 44 H54 M30 52 H46" />
      <circle cx="66" cy="62" r="9" fill="#9a2f35" stroke="#7d2328" />
      <path d="M62 62 H70 M66 58 V66" stroke="#f3eddf" strokeWidth="2" />
    </g>
  ),
};

export function AgentEmblem({ agent, size = 72, title }: { agent: AgentId; size?: number; title?: string }) {
  return (
    <svg viewBox="0 0 96 96" width={size} height={size} role="img" aria-label={title ?? `${agent} emblem`}>
      <circle cx="48" cy="48" r="45" fill="#f3eddf" stroke="#d6c9ab" strokeWidth="2" />
      <circle cx="48" cy="48" r="39" fill="none" stroke="#24211c" strokeOpacity=".25" strokeDasharray="2 3" />
      {motif[agent]}
    </svg>
  );
}
