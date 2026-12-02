import { pct } from "../../lib/format";
import type { Snapshot } from "../../lib/types";

export function Gate({ data }: { data: Snapshot }) {
  const g = data.guarantee;
  const rows: Array<[string, string, string]> = [["normal", "engine", "Certified per firm"], ["normal", "raw_threshold", "Fixed 0.9 threshold"],
    ["unusual_conventions", "engine", "Certified per firm"], ["unusual_conventions", "raw_threshold", "Fixed 0.9 threshold"]];
  return (
    <section className="section" aria-labelledby="gate-h">
      <h2 id="gate-h">A threshold each firm has earned</h2>
      <p className="lede">
        Thresholds are tested from strictest to loosest on entries reviewed whatever their score, and the loosest one whose lower bound still clears
        {" "}{pct(g.target, 0)} is used. A fixed threshold posts more, and sometimes lets a firm slip below what it was promised.
      </p>
      <div className="scroll">
        <table>
          <thead><tr><th>Firms</th><th>Gate</th><th>Posted alone (last quarter)</th><th>Right when posted alone</th><th>Firm-quarters below {pct(g.target, 0)}</th><th>Worst firm-quarter</th></tr></thead>
          <tbody>
            {rows.map(([w, d, name]) => {
              const c = (g as unknown as Record<string, Record<string, { coverage_last_quarter: number; auto_precision: number; below_target: number; cells: number; worst: number | null }>>)[w][d];
              return (
                <tr key={w + d}>
                  <td>{w === "normal" ? "As simulated" : "Unusual habits (stress)"}</td>
                  <td>{name}</td>
                  <td>{pct(c.coverage_last_quarter, 0)}</td>
                  <td>{pct(c.auto_precision)}</td>
                  <td className={c.below_target ? "bad" : undefined}>{c.below_target} of {c.cells}</td>
                  <td>{pct(c.worst)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
