import { motion } from "framer-motion";
import { pct } from "../../lib/format";
import type { Snapshot } from "../../lib/types";
import { RAMP, rampFor } from "../../theme/tokens";
import styles from "./DossierGrid.module.css";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** The hero: every client company of one seed, month by month, coloured by the share of its invoices posted alone. */
export function DossierGrid({ data }: { data: Snapshot }) {
  const e = data.table.find((r) => r.design === "engine")!;
  const r = data.table.find((r) => r.design === "assignment_rules")!;
  const m = data.table.find((r) => r.design === "manual");
  const dm = data.dossier_months;
  return (
    <header className={styles.band}>
      <div className={styles.inner}>
        <h1 className={styles.title}>Autopilot switches on dossier by dossier, when the books say it can.</h1>
        <p className="lede">
          Each column is a month; each row of cells is one client company of {data.firms} simulated accounting firms. The darker the cell, the more of that
          dossier's purchase invoices were posted with no accountant, and only above a threshold certified at {pct(data.guarantee.target, 0)} precision
          on the firm's own reviewed entries.
        </p>
        {dm ? (
          <div className={styles.wrap}>
            <span />
            <div className={styles.months} aria-hidden>{MONTHS.slice(0, dm.coverage[0].length).map((mo) => <span key={mo}>{mo}</span>)}</div>
            <span className={styles.axis}>{dm.dossiers.length} dossiers</span>
            <div role="img" aria-label={`Coverage by dossier and month for seed ${dm.seed}: none in the two shadow months, rising after.`}
                 className={styles.grid} style={{ ["--rows" as string]: dm.dossiers.length } as React.CSSProperties}>
              {dm.coverage[0].map((_, month) =>
                dm.coverage.map((row, i) => (
                  <motion.div key={`${month}-${i}`} className={styles.cell} style={{ background: rampFor(row[month]) }}
                              initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.35, delay: 0.05 * month, ease: [0.2, 0, 0, 1] }} />
                )),
              )}
            </div>
          </div>
        ) : null}
        <div className={styles.legend}>
          Posted alone: {RAMP.map((c, i) => <span key={c} style={{ background: c }} title={`${i * 20}-${(i + 1) * 20}%`} />)} 0% to 100%.
          <span className={styles.shadow} style={{ width: "auto", height: "auto" }}>January and February are shadow months: everything reviewed, nothing posted alone.</span>
        </div>
        <div className={styles.facts}>
          <div className={styles.fact}><strong>{pct(e.coverage_last_quarter, 0)}</strong><span>of invoices posted alone in the last quarter</span></div>
          <div className={styles.fact}><strong>{pct(e.auto_precision)}</strong><span>of those posted right: account, amounts, VAT</span></div>
          <div className={styles.fact}><strong>{e.errors_per_1000.toFixed(1)} vs {r.errors_per_1000.toFixed(1)}</strong><span>errors left per 1,000 invoices, vs assignment rules</span></div>
          {m && <div className={styles.fact}><strong>{e.minutes_per_100.toFixed(0)} vs {m.minutes_per_100.toFixed(0)}</strong><span>accountant minutes per 100 invoices, vs posting by hand</span></div>}
        </div>
      </div>
    </header>
  );
}
