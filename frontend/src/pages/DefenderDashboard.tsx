import { ShieldQuestion, Upload } from "lucide-react";
import { Link } from "react-router-dom";
import { ClassificationLedger } from "../components/badges";
import { buttonClass, Card, EmptyState, ErrorAlert, PageHeader, Spinner, StatCard, StatGrid } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime } from "../lib/format";
import { api } from "../services/api";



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
          <StatGrid cols={3}>
            <StatCard label="Trusted references" value={s.totals.registered_images} />
            <StatCard label="Verifications" value={s.totals.verification_attempts ?? 0} />
            <StatCard label="Invalid signatures seen" value={s.signature_statuses?.INVALID ?? 0} hint="references that failed signature checks" />
          </StatGrid>
          <Card title="Verification results">
            <ClassificationLedger counts={s.verification_classifications ?? {}} />
          </Card>
          <Card title="Recent defensive activity">
            {s.recent_activity.length === 0 ? (
              <EmptyState action={{ to: "/defender/register", label: "Register an image" }}>No activity yet. Registrations and verifications are listed here.</EmptyState>
            ) : (
              <ul className="divide-y divide-stone-100">
                {s.recent_activity.map((a) => {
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
        </>
      )}
    </div>
  );
}
