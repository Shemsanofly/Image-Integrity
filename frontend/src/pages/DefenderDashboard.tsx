import { ShieldQuestion, Upload } from "lucide-react";
import { Link } from "react-router-dom";
import { ClassificationBadge } from "../components/badges";
import { buttonClass, Card, EmptyState, ErrorAlert, PageHeader, Spinner, StatCard } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime } from "../lib/format";
import { api } from "../services/api";
import type { Classification } from "../types/api";

const CLASSES: Classification[] = ["AUTHENTIC", "MODIFIED", "UNKNOWN", "REFERENCE_UNTRUSTED", "INVALID_FILE"];

function activityLink(eventType: string, entityId: string | null): string | null {
  if (!entityId) return null;
  if (eventType.startsWith("VERIFICATION")) return `/defender/records/${entityId}`;
  if (eventType.startsWith("IMAGE_REGISTERED") || eventType.startsWith("REFERENCE")) return `/defender/images/${entityId}`;
  return null;
}

export default function DefenderDashboard() {
  const { data: s, error, loading } = useAsync(() => api.summary("defense"), []);
  return (
    <div className="space-y-6">
      <PageHeader
        title="Defender dashboard"
        description="Blue team view: trusted references and verification outcomes. The attacker's experiments are not visible here."
      />
      <div className="flex flex-wrap gap-2">
        <Link to="/defender/register" className={buttonClass("secondary")}><Upload className="h-4 w-4" /> Register image</Link>
        <Link to="/defender/verify" className={buttonClass("primary")}><ShieldQuestion className="h-4 w-4" /> Verify a received file</Link>
      </div>
      {loading && <Spinner />}
      {error && <ErrorAlert error={error} />}
      {s && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <StatCard label="Trusted references" value={s.totals.registered_images} />
            <StatCard label="Verifications" value={s.totals.verification_attempts ?? 0} />
            <StatCard label="Invalid signatures seen" value={s.signature_statuses?.INVALID ?? 0} hint="references that failed signature checks" />
          </div>
          <Card title="Verification results">
            <ul className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {CLASSES.map((c) => (
                <li key={c} className="rounded-md border border-slate-200 p-3">
                  <ClassificationBadge value={c} />
                  <p className="mt-2 text-2xl font-semibold tabular-nums" data-testid={`count-${c}`}>{s.verification_classifications?.[c] ?? 0}</p>
                </li>
              ))}
            </ul>
          </Card>
          <Card title="Recent defensive activity">
            {s.recent_activity.length === 0 ? (
              <EmptyState>No activity yet.</EmptyState>
            ) : (
              <ul className="divide-y divide-slate-100">
                {s.recent_activity.map((a) => {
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
        </>
      )}
    </div>
  );
}
