import { PageHeader } from "../components/ui";
import { ExperimentHistory } from "./ReportsPage";

export default function ExperimentsPage() {
  return (
    <div className="space-y-6">
      <PageHeader title="My experiments" description="Every attack attempt, with its parameters, fingerprints and output. Export as CSV for your report." />
      <ExperimentHistory />
    </div>
  );
}
