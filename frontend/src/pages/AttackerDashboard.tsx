import { Download, FlaskConical, Target } from "lucide-react";
import { Link } from "react-router-dom";
import { AttackCategoryChart } from "../components/AttackCategoryChart";
import { ExperimentTable } from "../components/ExperimentTable";
import { buttonClass, Card, EmptyState, ErrorAlert, InfoNote, PageHeader, Spinner, StatCard, StatGrid } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";

export default function AttackerDashboard() {
  const summary = useAsync(() => api.summary("attacks"), []);
  const recent = useAsync(() => api.listExperiments({ limit: 8 }), []);
  const s = summary.data;
  return (
    <div className="space-y-6">
      <PageHeader
        title="Attacker dashboard"
        description="Red team view: your tampering experiments. You cannot see how the defender classified your files — hand them over and find out."
      />
      <div className="flex flex-wrap gap-2">
        <Link to="/attacker/targets" className={buttonClass("secondary")}><Target className="h-4 w-4" /> Choose a target</Link>
        <Link to="/attacker/lab" className={buttonClass("danger")}><FlaskConical className="h-4 w-4" /> Attack lab</Link>
      </div>
      {summary.loading && <Spinner />}
      {summary.error && <ErrorAlert error={summary.error} />}
      {s && (
        <>
          <StatGrid>
            <StatCard label="Targets available" value={s.totals.registered_images} />
            <StatCard label="Experiments" value={s.totals.attack_experiments ?? 0} />
            <StatCard label="Successful" value={s.experiment_statuses?.SUCCESS ?? 0} />
            <StatCard label="Corrupted outputs" value={s.experiment_statuses?.CORRUPTED_OUTPUT ?? 0} hint="files that no longer decode" />
          </StatGrid>
          <Card title="Experiments by category">
            {s.attack_categories ? <AttackCategoryChart data={s.attack_categories} /> : <EmptyState>Not available.</EmptyState>}
          </Card>
        </>
      )}
      <Card title="Recent experiments" actions={<Link to="/attacker/experiments" className="text-xs text-accent-text hover:underline">All experiments</Link>}>
        {recent.loading && <Spinner />}
        {recent.error && <ErrorAlert error={recent.error} />}
        {recent.data && recent.data.items.length === 0 && <EmptyState action={{ to: "/attacker/lab", label: "Open the attack lab" }}>No experiments yet. A tampered copy appears here once an attack has run.</EmptyState>}
        {recent.data && recent.data.items.length > 0 && <ExperimentTable items={recent.data.items} showImage />}
      </Card>
      <InfoNote>
        <p className="flex items-center gap-1">
          <Download className="h-3.5 w-3.5" /> To hand a tampered file to the defender, download it from the experiment and give it to them
          (e-mail, USB, chat) — exactly as a real recipient would receive it.
        </p>
      </InfoNote>
    </div>
  );
}
