import { pct } from "../../lib/format";
import type { Snapshot } from "../../lib/types";
import { MAIN, SERIES } from "../../theme/tokens";

const KINDS: Record<string, string> = { single: "One invoice", grouped: "Several invoices, one transfer", instalment: "Paid in instalments" };

export function Bank({ data }: { data: Snapshot }) {
  return (
    <section className="section" aria-labelledby="bank-h">
      <h2 id="bank-h">Bank lines matched, including the awkward ones</h2>
      <div className="scroll">
        <table>
          <thead><tr><th>Payment</th>{MAIN.map((d) => <th key={d}><span className="swatch" style={{ background: SERIES[d] }} />{data.labels[d]}: matched alone, right</th>)}</tr></thead>
          <tbody>
            {Object.entries(KINDS).map(([k, label]) => (
              <tr key={k}>
                <td>{label}</td>
                {MAIN.map((d) => {
                  const c = data.matching[d][k];
                  return <td key={d}>{pct(c.coverage, 0)}, {pct(c.precision)}</td>;
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
