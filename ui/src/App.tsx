import { EmptyState, ErrorState, Skeleton } from "./components/States";
import { Bank } from "./features/bank/Bank";
import { CoverageCurve } from "./features/curve/CoverageCurve";
import { Gate } from "./features/gate/Gate";
import { DossierGrid } from "./features/grid/DossierGrid";
import { Outcomes } from "./features/outcomes/Outcomes";
import { Reading } from "./features/reading/Reading";
import { Revision } from "./features/revision/Revision";
import { useSnapshot } from "./lib/useSnapshot";

export function App() {
  const load = useSnapshot();
  if (load.state === "loading") {
    return (
      <main className="page">
        <Skeleton lines={2} />
        <Skeleton tall />
        <Skeleton lines={4} />
      </main>
    );
  }
  if (load.state === "error") return <main className="page"><ErrorState message={load.message} onRetry={load.retry} /></main>;
  const d = load.data;
  if (!d.table.length) {
    return <main className="page"><EmptyState title="No results yet">Run <code>bae heldout</code> (or <code>bae dev</code>), then <code>bae snapshot</code>.</EmptyState></main>;
  }
  return (
    <main className="page">
      <DossierGrid data={d} />
      <CoverageCurve data={d} />
      <Outcomes data={d} />
      <Gate data={d} />
      <Reading data={d} />
      <Bank data={d} />
      <Revision data={d} />
      <footer className="section note">
        <p>Every number comes from <code>reports/{d.source}.json</code> ({d.source === "heldout" ? "held-out seeds, run once" : "dev seeds"}), generated {d.generated}. Firms, documents, bank lines and models are simulated; see the README.</p>
      </footer>
    </main>
  );
}
