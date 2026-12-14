import { Download, FileText } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ClassificationBadge, SignatureBadge } from "../components/badges";
import { ExperimentTable } from "../components/ExperimentTable";
import { buttonClass, Card, EmptyState, ErrorAlert, InfoNote, inputClass, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime, shortHash } from "../lib/format";
import { api, downloadAuthorized, openAuthorized } from "../services/api";

const PAGE = 25;

function Pager({ offset, total, onChange }: { offset: number; total: number; onChange: (o: number) => void }) {
  if (total <= PAGE) return null;
  return (
    <div className="mt-3 flex items-center gap-3 text-sm">
      <button type="button" className={buttonClass("secondary")} disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - PAGE))}>Previous</button>
      <span className="text-stone-600">{offset + 1}–{Math.min(offset + PAGE, total)} of {total}</span>
      <button type="button" className={buttonClass("secondary")} disabled={offset + PAGE >= total} onClick={() => onChange(offset + PAGE)}>Next</button>
    </div>
  );
}

export function VerificationHistory() {
  const [classification, setClassification] = useState("");
  const [offset, setOffset] = useState(0);
  const { data, error, loading } = useAsync(() => api.listVerifications({ classification, limit: PAGE, offset }), [classification, offset]);
  return (
    <Card
      title="Verification history"
      actions={
        <button type="button" onClick={() => downloadAuthorized(api.exportUrl("verifications"), "verifications.csv")} className={buttonClass("secondary")}>
          <Download className="h-4 w-4" /> Export CSV
        </button>
      }
    >
      <div className="mb-3 max-w-xs">
        <label htmlFor="filter-classification" className="sr-only">Filter by classification</label>
        <select id="filter-classification" className={inputClass} value={classification} onChange={(e) => { setOffset(0); setClassification(e.target.value); }}>
          <option value="">All classifications</option>
          {["AUTHENTIC", "MODIFIED", "UNKNOWN", "REFERENCE_UNTRUSTED", "INVALID_FILE"].map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
      {loading && <Spinner />}
      {error && <ErrorAlert error={error} />}
      {data && data.items.length === 0 && <EmptyState>No verification records.</EmptyState>}
      {data && data.items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-stone-200 text-xs uppercase tracking-wide text-stone-600">
              <tr>
                <th className="py-2 pr-4 font-medium">When</th>
                <th className="py-2 pr-4 font-medium">File</th>
                <th className="py-2 pr-4 font-medium">Classification</th>
                <th className="py-2 pr-4 font-medium">Signature</th>
                <th className="py-2 pr-4 font-medium">SHA-256</th>
                <th className="py-2 font-medium">Report</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {data.items.map((r) => (
                <tr key={r.id} className="hover:bg-stone-50">
                  <td className="whitespace-nowrap py-2 pr-4 text-stone-700">{formatDateTime(r.verified_at)}</td>
                  <td className="max-w-[14rem] truncate py-2 pr-4"><Link to={`/defender/records/${r.id}`} className="text-accent-text hover:underline">{r.submitted_filename}</Link></td>
                  <td className="py-2 pr-4"><ClassificationBadge value={r.classification} /></td>
                  <td className="py-2 pr-4"><SignatureBadge value={r.signature_status} /></td>
                  <td className="py-2 pr-4 font-mono text-xs">{r.submitted_sha256 ? shortHash(r.submitted_sha256, 12) : "—"}</td>
                  <td className="py-2">
                    <button type="button" onClick={() => openAuthorized(api.reportUrl("verification", r.id, "html"))} className="inline-flex items-center gap-1 text-accent-text hover:underline">
                      <FileText className="h-4 w-4" /> HTML
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && <Pager offset={offset} total={data.total} onChange={setOffset} />}
    </Card>
  );
}

export function ExperimentHistory() {
  const [status, setStatus] = useState("");
  const [attackType, setAttackType] = useState("");
  const [offset, setOffset] = useState(0);
  const { data, error, loading } = useAsync(
    () => api.listExperiments({ execution_status: status, attack_type: attackType, limit: PAGE, offset }),
    [status, attackType, offset],
  );
  return (
    <Card
      title="Experiment history"
      actions={
        <button type="button" onClick={() => downloadAuthorized(api.exportUrl("experiments"), "experiments.csv")} className={buttonClass("secondary")}>
          <Download className="h-4 w-4" /> Export CSV
        </button>
      }
    >
      <div className="mb-3 flex flex-wrap gap-3">
        <select aria-label="Filter by attack category" className={`${inputClass} max-w-xs`} value={attackType} onChange={(e) => { setOffset(0); setAttackType(e.target.value); }}>
          <option value="">All categories</option>
          {["pixel", "transform", "replace", "metadata", "compression", "binary"].map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <select aria-label="Filter by status" className={`${inputClass} max-w-xs`} value={status} onChange={(e) => { setOffset(0); setStatus(e.target.value); }}>
          <option value="">All statuses</option>
          {["SUCCESS", "CORRUPTED_OUTPUT", "FAILED"].map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>
      {loading && <Spinner />}
      {error && <ErrorAlert error={error} />}
      {data && data.items.length === 0 && <EmptyState>No experiments.</EmptyState>}
      {data && data.items.length > 0 && <ExperimentTable items={data.items} showImage />}
      {data && <Pager offset={offset} total={data.total} onChange={setOffset} />}
    </Card>
  );
}

export default function ReportsPage() {
  const summary = useAsync(() => api.summary(), []);
  return (
    <div className="space-y-6">
      <PageHeader
        title="All reports"
        description="Experiment and verification history with detailed evidence. Each record has a printable report; full histories can be exported as CSV."
      />
      {summary.data && (
        <Card title="Integrity statistics">
          <div className="overflow-x-auto">
            <table className="text-sm tabular-nums">
              <tbody>
                {Object.entries(summary.data.verification_classifications ?? {}).map(([k, v]) => (
                  <tr key={k}><td className="py-1 pr-6">{k}</td><td className="py-1 text-right font-medium">{v}</td></tr>
                ))}
                <tr className="border-t border-stone-200"><td className="py-1 pr-6">Total verifications</td><td className="py-1 text-right font-medium">{summary.data.totals.verification_attempts}</td></tr>
              </tbody>
            </table>
          </div>
          <div className="mt-4">
            <InfoNote>These are counts of recorded verifications, not detection-rate metrics. Controlled evaluation with a labelled dataset is a separate step.</InfoNote>
          </div>
        </Card>
      )}
      <VerificationHistory />
      <ExperimentHistory />
    </div>
  );
}
