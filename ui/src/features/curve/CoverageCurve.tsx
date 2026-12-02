import { pct } from "../../lib/format";
import type { Snapshot } from "../../lib/types";
import { MAIN, SERIES } from "../../theme/tokens";

const W = 760, H = 260, L = 44, R = 200, T = 12, B = 30;

/** Coverage by month for the three designs, labelled at the line ends so colour is never the only cue. */
export function CoverageCurve({ data }: { data: Snapshot }) {
  const months = data.curve.engine.coverage.length;
  const x = (i: number) => L + (i * (W - L - R)) / (months - 1);
  const y = (v: number) => T + (1 - v) * (H - T - B);
  return (
    <section className="section" aria-labelledby="curve-h">
      <h2 id="curve-h">Coverage grows as accountants correct it</h2>
      <p className="lede">
        Assignment rules automate almost everything at once and keep their mistakes. The engine starts at zero, learns each firm's habits from reviews,
        and posts more each month only as the certificate allows.
      </p>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={MAIN.map((d) => `${data.labels[d]}: ${pct(data.curve[d].coverage[months - 1], 0)} in December`).join("; ")}
           style={{ width: "100%", maxWidth: W, height: "auto" }}>
        {[0, 0.25, 0.5, 0.75, 1].map((v) => (
          <g key={v}>
            <line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="var(--rule)" strokeWidth={1} />
            <text x={L - 8} y={y(v) + 4} textAnchor="end" fontSize={12} fill="var(--ink-soft)">{pct(v, 0)}</text>
          </g>
        ))}
        {Array.from({ length: months }, (_, i) => (
          <text key={i} x={x(i)} y={H - 8} textAnchor="middle" fontSize={12} fill="var(--ink-soft)">{i + 1}</text>
        ))}
        <rect x={x(0)} y={T} width={x(1) - x(0)} height={H - T - B} fill="var(--rule)" opacity={0.35} />
        {MAIN.map((d) => {
          const pts = data.curve[d].coverage;
          return (
            <g key={d}>
              <polyline fill="none" stroke={SERIES[d]} strokeWidth={2} points={pts.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
              {pts.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r={3.5} fill={SERIES[d]}><title>{`${data.labels[d]}, month ${i + 1}: ${pct(v, 0)}`}</title></circle>)}
              <text x={x(months - 1) + 10} y={y(pts[months - 1]) + 4} fontSize={13} fill="var(--ink)">{data.labels[d]} {pct(pts[months - 1], 0)}</text>
            </g>
          );
        })}
      </svg>
      <p className="note">Share of invoices posted with no accountant, by month. Shaded: shadow months.</p>
    </section>
  );
}
