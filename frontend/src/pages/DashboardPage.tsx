import { FlaskConical, Images, ShieldQuestion, Upload } from "lucide-react";
import { Link } from "react-router-dom";
import { AttackCategoryChart } from "../components/AttackCategoryChart";
import { ClassificationLedger } from "../components/badges";
import { buttonClass, Card, EmptyState, ErrorAlert, PageHeader, Spinner, StatCard, StatGrid } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime } from "../lib/format";
import { api } from "../services/api";



function activityLink(eventType: string, entityId: string | null): string | null {
  if (!entityId) return null;
  if (eventType.startsWith("IMAGE_REGISTERED") || eventType.startsWith("REFERENCE") || eventType.startsWith("ORIGINAL")) return `/defender/images/${entityId}`;
  if (eventType.startsWith("ATTACK")) return `/attacker/experiments/${entityId}`;
  if (eventType.startsWith("VERIFICATION")) return `/defender/records/${entityId}`;
  return null;
}

export default function DashboardPage() {
  const { data, error, loading } = useAsync(() => api.summary(), []);
  return (
    <div className="space-y-6">
      <PageHeader
        title="Instructor overview"
        description="Both sides of the exercise: registered references, the attacker's experiments and the defender's verifications."
      />
      <div className="flex flex-wrap gap-2">
        <Link to="/attacker" className={buttonClass("secondary")}><FlaskConical className="h-4 w-4" /> Attacker workspace</Link>
        <Link to="/defender" className={buttonClass("secondary")}><ShieldQuestion className="h-4 w-4" /> Defender workspace</Link>
        <Link to="/overview/reports" className={buttonClass("secondary")}><Upload className="h-4 w-4 rotate-180" /> All reports &amp; exports</Link>
      </div>
      {loading && <Spinner />}
      {error && <ErrorAlert error={error} />}
      {data && (
        <>
          <StatGrid>
            <StatCard label="Registered images" value={data.totals.registered_images} icon={<Images className="h-4 w-4" />} />
            <StatCard label="Attack experiments" value={data.totals.attack_experiments ?? 0} hint={`${data.totals.image_versions ?? 0} modified versions stored`} icon={<FlaskConical className="h-4 w-4" />} />
            <StatCard label="Verification attempts" value={data.totals.verification_attempts ?? 0} icon={<ShieldQuestion className="h-4 w-4" />} />
            <StatCard label="Invalid signatures seen" value={data.signature_statuses?.INVALID ?? 0} hint="verifications whose reference failed signature checks" />
          </StatGrid>

          <Card title="Verification results">
            <ClassificationLedger counts={data.verification_classifications ?? {}} />
          </Card>

          <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <Card title="Attack category statistics">
              <AttackCategoryChart data={data.attack_categories ?? []} />
            </Card>
            <Card title="Recent activity">
              {data.recent_activity.length === 0 ? (
                <EmptyState>No activity yet.</EmptyState>
              ) : (
                <ul className="divide-y divide-stone-100">
                  {data.recent_activity.map((a) => {
                    const href = activityLink(a.event_type, a.entity_id);
                    return (
                      <li key={a.id} className="py-2 text-sm">
                        <p className="text-stone-800">{href ? <Link to={href} className="hover:underline">{a.description}</Link> : a.description}</p>
                        <p className="text-xs text-stone-600">{a.event_type} · {formatDateTime(a.created_at)}</p>
                      </li>
                    );
                  })}
                </ul>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
