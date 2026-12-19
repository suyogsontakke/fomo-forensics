import cytoscape from "cytoscape";
import { useState as state, useRef, useEffect as effect } from "react";
import { useReducedMotion, motion } from "motion/react";
import {
  Maximize,
  Scan,
  Play,
  Pause,
  Minus,
  Plus,
  Network as Icon,
} from "lucide-react";
import { timing } from "../lib/motion";
export const total = (rows, w, key = "target") =>
  rows.reduce((n, x) => n + (x[key] === w ? x.amount_minor : 0), 0) / 100;
export function Table({ rows, open }: any) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {["Record", "From", "To", "Amount", "Time · UTC"].map((x) => (
              <th key={x}>{x}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((x) => (
            <tr key={x.id}>
              <td>
                <button onClick={() => open(x.id)}>{x.id}</button>
              </td>
              <td>{x.source}</td>
              <td>{x.target}</td>
              <td>
                {x.amount_minor / 100} {x.unit}
              </td>
              <td>{x.timestamp_utc.slice(11, 19)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <p>No transfers. Expand the UTC window.</p>}
    </div>
  );
}
export function Network({ rows, w, open, selected, busy }: any) {
  let [table, toggle] = state(false),
    [idx, set] = state(-1),
    [playing, play] = state(false),
    [view, update] = state<any>(null),
    cy = useRef<any>(null),
    box = useRef<HTMLDivElement>(null),
    panel = useRef<HTMLElement>(null),
    reduce = useReducedMotion();
  let times = [...new Set<string>(rows.map((x) => x.timestamp_utc))],
    end = times.length - 1,
    i = idx < 0 ? end : Math.min(end, idx),
    list = rows.filter((x) => x.timestamp_utc <= times[i]),
    nodes = [
      ...new Set<string>([w, ...rows.flatMap((x) => [x.source, x.target])]),
    ];
  effect(() => {
    if (!playing) return;
    if (i >= end) {
      play(false);
      return;
    }
    let id = setTimeout(() => set(i + 1), 1200);
    return () => clearTimeout(id);
  }, [i, playing, end]);
  let fit = (zoom = 0) => {
    let c = cy.current;
    if (!c) return;
    let opts = zoom
      ? {
          zoom: {
            level: c.zoom() * zoom,
            renderedPosition: { x: c.width() / 2, y: c.height() / 2 },
          },
        }
      : { fit: { eles: c.elements(), padding: 35 } };
    c.stop().animate(opts, { duration: reduce ? 1 : 280 });
  };
  effect(() => {
    if (table) return;
    let left = nodes.filter((a) => a !== w && rows.some((x) => x.source === a)),
      right = nodes.filter((a) => a !== w && !left.includes(a));
    let c = (cy.current = cytoscape({
      container: box.current,
      elements: [
        ...nodes.map((id) => {
          let side = left.includes(id) ? left : right;
          return {
            data: { id },
            position:
              id === w
                ? { x: 0, y: 0 }
                : {
                    x: (side === left ? -1 : 1) * 230,
                    y: (side.indexOf(id) - (side.length - 1) / 2) * 86,
                  },
          };
        }),
        ...rows.map((data) => ({ data })),
      ],
      style: [
        { selector: "node", style: { width: 54, height: 54, opacity: 0.001 } },
        {
          selector: "edge",
          style: { width: 18, opacity: 0.001, "curve-style": "bezier" },
        },
      ],
      layout: { name: "preset", padding: 35 },
      minZoom: 0.15,
      maxZoom: 3,
    }));
    let sync = () =>
      update({
        z: c.zoom(),
        p: Object.fromEntries(
          c.nodes().map((n) => [n.id(), n.renderedPosition()]),
        ),
      });
    c.on("viewport position", sync);
    sync();
    c.on("tap", "edge", (e) => {
      if (cy.current?.getElementById(e.target.id()).data("visible"))
        open(e.target.id());
    });
    let o = new ResizeObserver(() => {
      c.resize();
      c.fit(undefined, 35);
      sync();
    });
    o.observe(box.current!);
    return () => {
      o.disconnect();
      c.destroy();
      cy.current = null;
    };
  }, [table, w, JSON.stringify(rows)]);
  effect(() => {
    cy.current?.edges().forEach((e) => {
      e.data(
        "visible",
        list.some((x) => x.id === e.id()),
      );
    });
  }, [i, view?.z, rows]);
  let amount = total(list, w),
    out = total(list, w, "source"),
    match = list.some((x) => x.id === selected);
  return (
    <section ref={panel}>
      <header>
        <h2>
          <Icon />
          Transaction network
        </h2>
        <div className="line">
          {["Graph", "Table"].map((x, j) => (
            <button
              key={x}
              className={table === !!j ? "active" : ""}
              onClick={() => toggle(!!j)}
            >
              {x}
            </button>
          ))}
          <button
            aria-label="Fullscreen"
            onClick={() =>
              document.fullscreenElement
                ? document.exitFullscreen()
                : panel.current?.requestFullscreen()
            }
          >
            <Maximize />
          </button>
        </div>
      </header>
      {table ? (
        <Table rows={list} open={open} />
      ) : (
        <div className="graph">
          <div className="cy" ref={box} />
          <svg width="100%" height="100%" className="overlay">
            <defs>
              <marker
                id="arrow"
                markerWidth="7"
                markerHeight="7"
                refX="6"
                refY="3"
                orient="auto"
              >
                <path d="M0 0L6 3L0 6Z" fill="currentColor" />
              </marker>
            </defs>
            {view &&
              list.map((x, j) => {
                let a = view.p[x.source],
                  b = view.p[x.target];
                if (!a || !b) return null;
                let dx = b.x - a.x,
                  dy = b.y - a.y,
                  d = Math.hypot(dx, dy) || 1,
                  r = Math.min(d * 0.3, 30 * view.z + 4),
                  offset =
                    list
                      .filter(
                        (y) => x.source === y.source && x.target === y.target,
                      )
                      .indexOf(x) * 50;
                let mx = (a.x + b.x) / 2,
                  my = (a.y + b.y) / 2 - offset;
                let path =
                  "M" +
                  a.x +
                  " " +
                  a.y +
                  " Q" +
                  mx +
                  " " +
                  (my - offset) +
                  " " +
                  (b.x - (dx * r) / d) +
                  " " +
                  (b.y - (dy * r) / d);
                return (
                  <g
                    key={x.id}
                    opacity={!match || selected === x.id ? 1 : 0.25}
                    color={
                      x.id === selected
                        ? "var(--color-cyan-400)"
                        : "var(--color-fog-300)"
                    }
                  >
                    <motion.path
                      d={path}
                      stroke="currentColor"
                      strokeWidth="1.6"
                      fill="none"
                      markerEnd="url(#arrow)"
                      initial={reduce ? false : { pathLength: 0 }}
                      animate={{ pathLength: 1 }}
                      transition={{ duration: timing.slow }}
                    />
                    {!reduce && list.length <= 150 && (
                      <circle
                        key={String(selected === x.id)}
                        r="4"
                        fill="var(--color-cyan-400)"
                        opacity="0"
                      >
                        <animate
                          attributeName="opacity"
                          values="0;1;1;0"
                          dur="1s"
                        />
                        <animateMotion path={path} dur="1s" />
                      </circle>
                    )}
                    <text x={mx} y={my - 9}>
                      {x.amount_minor / 100} {x.unit}
                    </text>
                  </g>
                );
              })}
            {view &&
              nodes.map((n) => {
                let a = view.p[n],
                  hub = n === w;
                if (
                  !a ||
                  (!hub && !list.some((x) => [x.source, x.target].includes(n)))
                )
                  return null;
                return (
                  <g
                    key={n}
                    transform={
                      "translate(" +
                      a.x +
                      " " +
                      a.y +
                      ") scale(" +
                      Math.min(1.6, view.z) +
                      ")"
                    }
                  >
                    <circle
                      className={hub ? "hub " + (busy ? "pulse" : "") : ""}
                      r={hub ? 30 : 25}
                      fill={
                        hub ? "var(--color-blood-600)" : "var(--color-ink-800)"
                      }
                      stroke="currentColor"
                    />
                    {hub &&
                      [amount, out].map((m, k) => (
                        <motion.circle
                          key={k}
                          r={36 + k * 5}
                          fill="none"
                          stroke={
                            k
                              ? "var(--color-amber-400)"
                              : "var(--color-cyan-400)"
                          }
                          strokeWidth={3}
                          animate={{
                            pathLength:
                              m /
                              Math.max(
                                1,
                                total(rows, w),
                                total(rows, w, "source"),
                              ),
                          }}
                        />
                      ))}
                    <text y="5">{n}</text>
                  </g>
                );
              })}
          </svg>
          <div className="zoom">
            <button aria-label="Zoom in" onClick={() => fit(1.2)}>
              <Plus />
            </button>
            <button aria-label="Zoom out" onClick={() => fit(0.8)}>
              <Minus />
            </button>
            <button aria-label="Fit" onClick={() => fit()}>
              <Scan />
            </button>
          </div>
          <div className="scan" />
        </div>
      )}
      <footer>
        <div className="line">
          <button
            disabled={end < 0}
            aria-label={playing ? "Pause" : "Play"}
            onClick={() => {
              if (i === end) set(0);
              play(!playing);
            }}
          >
            {playing ? <Pause /> : <Play />}
          </button>
          <input
            type="range"
            aria-label="Timeline"
            min="0"
            max={Math.max(0, end)}
            value={Math.max(0, i)}
            onChange={(e) => {
              play(false);
              set(+e.target.value);
            }}
          />
          <code>{times[i]?.slice(11, 19)} UTC</code>
        </div>
        <div className="row">
          <small>Observed in scope · {w}</small>
          <code>
            <span className="cyan">↓ {amount} TXU</span>　
            <span className="gold">↑ {out} TXU</span>
          </code>
        </div>
        {list.filter((x) => x.timestamp_utc === times[i]).length > 1 &&
          "Same time (ambiguous order)"}
      </footer>
    </section>
  );
}
