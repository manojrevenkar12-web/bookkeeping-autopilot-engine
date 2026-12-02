import { pct } from "../../lib/format";
import type { Snapshot } from "../../lib/types";

const FORMATS: Record<string, string> = { facturx: "Factur-X e-invoice", pdf: "PDF with text", scan: "Scan or photo" };
const DESIGNS: Record<string, string> = { engine: "This engine", no_checks: "Engine without arithmetic checks", llm_agent: "Document model reads everything" };

export function Reading({ data }: { data: Snapshot }) {
  const ex = data.extraction;
  return (
    <section className="section" aria-labelledby="read-h">
      <h2 id="read-h">Read with the simplest reader that is reliable</h2>
      <p className="lede">
        Factur-X is parsed, text PDFs are read by rules, and every reading is checked by arithmetic. Only readings that fail go to the document model.
      </p>
      <div className="scroll">
        <table>
          <thead><tr><th>Reader</th>{Object.values(FORMATS).map((f) => <th key={f}>{f}: read right</th>)}<th>Sent to the model</th></tr></thead>
          <tbody>
            {Object.entries(DESIGNS).map(([d, label]) => {
              const rows = ex[d] as Record<string, { read_right: number; model_share: number; n: number }>;
              const total = Object.keys(FORMATS).reduce((a, f) => a + (rows[f]?.n ?? 0), 0);
              const model = Object.keys(FORMATS).reduce((a, f) => a + (rows[f] ? rows[f].model_share * rows[f].n : 0), 0);
              return (
                <tr key={d}>
                  <td>{label}</td>
                  {Object.keys(FORMATS).map((f) => <td key={f}>{pct(rows[f]?.read_right)}</td>)}
                  <td>{pct(total ? model / total : 0)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
