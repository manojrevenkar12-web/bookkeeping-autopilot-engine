import { pct, signed } from "../../lib/format";
import type { Snapshot } from "../../lib/types";

const KINDS: Record<string, string> = { capitalise: "Equipment that should be an asset", vat_rate: "VAT rate the supplier never charges", duplicate: "Duplicate invoice", amount_outlier: "Amount typed ×10" };

export function Revision({ data }: { data: Snapshot }) {
  const r = data.revision;
  const ro = data.rollout as Record<string, { estimate: number; lo: number; hi: number; truth: number }>;
  return (
    <section className="section" aria-labelledby="rev-h">
      <h2 id="rev-h">Year-end review, and what a rollout would measure</h2>
      <p className="lede">
        Within {pct(r.budget_share, 0)} of entries, the checks surface {pct(r.recall, 0)} of {r.planted.toLocaleString("en-GB")} planted mistakes. Sampling at random finds
        {" "}{pct(r.random_recall, 1)}; an LLM reading every entry finds {pct(r.llm_recall, 0)} and raises {r.llm_false_flags.toLocaleString("en-GB")} false flags.
      </p>
      <div className="scroll">
        <table>
          <thead><tr><th>Mistake</th><th>Planted</th><th>Found within budget</th></tr></thead>
          <tbody>
            {Object.entries(KINDS).map(([k, label]) => (
              <tr key={k}><td>{label}</td><td>{r.by_kind[k].planted.toLocaleString("en-GB")}</td><td>{pct(r.by_kind[k].found / Math.max(1, r.by_kind[k].planted), 0)}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3>Dossier-randomised rollout against assignment rules</h3>
      <div className="scroll">
        <table>
          <thead><tr><th>Engine minus rules, months 4 to 12</th><th>Estimate</th><th>95% interval</th><th>Truth in this simulation</th></tr></thead>
          <tbody>
            <tr><td>Accountant minutes per 100 invoices</td><td>{signed(ro.minutes_per_100.estimate)}</td><td>{signed(ro.minutes_per_100.lo)} to {signed(ro.minutes_per_100.hi)}</td><td>{signed(ro.minutes_per_100.truth)}</td></tr>
            <tr><td>Errors left per 1,000 invoices</td><td>{signed(ro.errors_per_1000.estimate)}</td><td>{signed(ro.errors_per_1000.lo)} to {signed(ro.errors_per_1000.hi)}</td><td>{signed(ro.errors_per_1000.truth)}</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}
