import { FlaskConical, Images, ShieldQuestion, Upload } from "lucide-react";
import { Link } from "react-router-dom";
import { AttackCategoryChart } from "../components/AttackCategoryChart";
import { ClassificationBadge } from "../components/badges";
import { buttonClass, Card, EmptyState, ErrorAlert, PageHeader, Spinner, StatCard } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime } from "../lib/format";
import { api } from "../services/api";
import type { Classification } from "../types/api";

const CLASSIFICATIONS: Classification[] = ["AUTHENTIC", "MODIFIED", "UNKNOWN", "REFERENCE_UNTRUSTED", "INVALID_FILE"];

function activityLink(eventType: string, entityId: string | null): string | null {
  if (!entityId) return null;
  if (eventType.startsWith("IMAGE_REGISTERED") || eventType.startsWith("REFERENCE") || eventType.startsWith("ORIGINAL")) return `/images/${entityId}`;
  if (eventType.startsWith("ATTACK")) return `/lab/experiments/${entityId}`;
  if (eventType.startsWith("VERIFICATION")) return `/verify/records/${entityId}`;
  return null;
}

export default function DashboardPage() {
  const { data, error, loading } = useAsync(() => api.summary(), []);
  return (
    <div className="space-y-6">
      <PageHeader
        title="Dashboard"
        description="Overview of registered images, simulated attacks and integrity verifications."
      />
      <div className="flex flex-wrap gap-2">
        <Link to="/register" className={buttonClass("secondary")}><Upload className="h-4 w-4" /> Register image</Link>
        <Link to="/lab" className={buttonClass("secondary")}><FlaskConical className="h-4 w-4" /> Offensive lab</Link>
        <Link to="/verify" className={buttonClass("secondary")}><ShieldQuestion className="h-4 w-4" /> Verify image</Link>
      </div>
      {loading && <Spinner />}
      {error && <ErrorAlert error={error} />}
      {data && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard label="Registered images" value={data.totals.registered_images} icon={<Images className="h-4 w-4" />} />
            <StatCard label="Attack experiments" value={data.totals.attack_experiments} hint={`${data.totals.image_versions} modified versions stored`} icon={<FlaskConical className="h-4 w-4" />} />
            <StatCard label="Verification attempts" value={data.totals.verification_attempts} icon={<ShieldQuestion className="h-4 w-4" />} />
            <StatCard label="Invalid signatures seen" value={data.signature_statuses.INVALID ?? 0} hint="verifications whose reference failed signature checks" />
          </div>

          <Card title="Verification results">
            <ul className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {CLASSIFICATIONS.map((c) => (
                <li key={c} className="rounded-md border border-slate-200 p-3">
                  <ClassificationBadge value={c} />
                  <p className="mt-2 text-2xl font-semibold tabular-nums" data-testid={`count-${c}`}>{data.verification_classifications[c]}</p>
                </li>
              ))}
            </ul>
          </Card>

          <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <Card title="Attack category statistics">
              <AttackCategoryChart data={data.attack_categories} />
            </Card>
            <Card title="Recent activity">
              {data.recent_activity.length === 0 ? (
                <EmptyState>No activity yet.</EmptyState>
              ) : (
                <ul className="divide-y divide-slate-100">
                  {data.recent_activity.map((a) => {
                    const href = activityLink(a.event_type, a.entity_id);
                    return (
                      <li key={a.id} className="py-2 text-sm">
                        <p className="text-slate-800">{href ? <Link to={href} className="hover:underline">{a.description}</Link> : a.description}</p>
                        <p className="text-xs text-slate-500">{a.event_type} · {formatDateTime(a.created_at)}</p>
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
