import { AnimatePresence, motion } from "framer-motion";
import { useState } from "react";
import { eur, pct } from "../../lib/format";
import type { Row, Snapshot } from "../../lib/types";
import { SERIES } from "../../theme/tokens";

const MAIN = ["manual", "assignment_rules", "llm_agent", "engine"];
const COLS: Array<[string, (r: Row) => string]> = [
  ["Posted alone (last quarter)", (r) => pct(r.coverage_last_quarter, 0)],
  ["Right when posted alone", (r) => pct(r.auto_precision)],
  ["Errors left / 1,000", (r) => r.errors_per_1000.toFixed(1)],
  ["Suggestions corrected", (r) => pct(r.correction_rate, 0)],
  ["Bank lines matched alone", (r) => pct(r.match_coverage, 0)],
  ["Accountant min / 100", (r) => r.minutes_per_100.toFixed(0)],
  ["Cost / invoice", (r) => eur(r.eur_per_invoice)],
];

export function Outcomes({ data }: { data: Snapshot }) {
  const [open, setOpen] = useState(false);
  const main = MAIN.map((d) => data.table.find((r) => r.design === d)).filter((r): r is Row => Boolean(r));
  const abl = data.table.filter((r) => !MAIN.includes(r.design));
  const row = (r: Row, ablation: boolean) => (
    <motion.tr key={r.design} initial={ablation ? { opacity: 0 } : false} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
      <td>
        {r.design in SERIES && <span className="swatch" style={{ background: SERIES[r.design as keyof typeof SERIES] }} />}
        {ablation ? `Engine ${data.labels[r.design]}` : data.labels[r.design]}
      </td>
      {COLS.map(([k, f]) => <td key={k}>{f(r)}</td>)}
    </motion.tr>
  );
  return (
    <section className="section" aria-labelledby="out-h">
      <h2 id="out-h">A year of purchase invoices, four ways</h2>
      <p className="lede">
        {data.invoices_per_design.toLocaleString("en-GB")} invoices per design across {data.dossiers} dossiers and seeds {data.seeds.join(", ")}: the same
        documents, bank lines and model errors for every design. Minutes include fixing at year end what was posted wrong.
      </p>
      <div className="scroll">
        <table>
          <thead><tr><th>Design</th>{COLS.map(([k]) => <th key={k}>{k}</th>)}</tr></thead>
          <tbody>
            {main.map((r) => row(r, false))}
            <AnimatePresence>{open && abl.map((r) => row(r, true))}</AnimatePresence>
          </tbody>
        </table>
      </div>
      <button className="toggle" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        {open ? "Hide the ablations" : `Show ${abl.length} ablations: the engine with one part removed`}
      </button>
    </section>
  );
}
