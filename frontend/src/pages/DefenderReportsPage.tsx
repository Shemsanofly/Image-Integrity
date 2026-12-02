import { PageHeader } from "../components/ui";
import { VerificationHistory } from "./ReportsPage";

export default function DefenderReportsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Verification reports"
        description="Every verification with its evidence. Each record has a printable report; the full history can be exported as CSV."
      />
      <VerificationHistory />
    </div>
  );
}
