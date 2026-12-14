import { ShieldQuestion, Upload } from "lucide-react";
import { useSession } from "../session";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ClassificationBadge } from "../components/badges";
import { ImageSelect } from "../components/ImageSelect";
import { buttonClass, Card, DetailList, EmptyState, ErrorAlert, InfoNote, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { formatBytes, formatDateTime } from "../lib/format";
import { api } from "../services/api";

export default function VerifyPage() {
  const [params] = useSearchParams();
  const experimentId = params.get("experiment");
  const navigate = useNavigate();
  const images = useAsync(() => api.listImages(200, 0), []);
  const recent = useAsync(() => api.listVerifications({ limit: 10 }), []);
  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState<string | null>(null);
  const [reference, setReference] = useState(params.get("reference") ?? "");
  const [loadingFile, setLoadingFile] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const { me } = useSession();
  // Lab records can locate the reference of a file produced in the attack lab. The server never uses them for
  // the defender role; admin and local-lab mode may choose. Default on, so the classic lab demonstration works.
  const labRecordsAvailable = me?.role === "admin" || me?.role === "lab";
  const [useLabRecords, setUseLabRecords] = useState(true);

  useEffect(() => {
    if (!experimentId) return;
    let active = true;
    setLoadingFile(true);
    api
      .getExperiment(experimentId)
      .then((exp) => api.experimentOutputFile(exp).then((f) => ({ exp, f })))
      .then(({ exp, f }) => {
        if (!active) return;
        setFile(f);
        setSource(`Output of experiment ${exp.attack_type} / ${exp.operation} (${exp.id.slice(0, 8)})`);
      })
      .catch((err: unknown) => active && setError(err instanceof Error ? err : new Error(String(err))))
      .finally(() => active && setLoadingFile(false));
    return () => {
      active = false;
    };
  }, [experimentId]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!file) return;
    setSubmitting(true);
    setError(null);
    try {
      const result = await api.verifyImage(file, reference || null, labRecordsAvailable && useLabRecords);
      navigate(`/defender/records/${result.id}`);
    } catch (err) {
      setError(err instanceof Error ? err : new Error(String(err)));
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Verify an image"
        description="Submit a file to check it against the trusted references. The result is based on SHA-256 comparison with a digitally signed reference; visual and metadata comparisons are shown as supporting evidence only."
      />
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Submission">
          <form onSubmit={submit} className="space-y-5">
            <label htmlFor="verify-file" className="flex cursor-pointer flex-col items-center justify-center rounded-sm border-2 border-dashed border-stone-300 px-6 py-8 text-center hover:border-stone-500">
              <Upload className="mb-2 h-7 w-7 text-stone-500" />
              <span className="text-sm font-medium text-stone-700">Choose the file to verify</span>
              <span className="mt-1 text-xs text-stone-600">Any file is accepted; invalid files are recorded as INVALID_FILE.</span>
              <input
                id="verify-file"
                type="file"
                className="sr-only"
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null);
                  setSource("Uploaded from this computer");
                }}
              />
            </label>
            {loadingFile && <Spinner label="Loading experiment output…" />}
            {file && (
              <DetailList
                items={[
                  ["File", file.name],
                  ["Size", formatBytes(file.size)],
                  ["Source", source ?? "—"],
                ]}
              />
            )}
            <div>
              <label htmlFor="verify-reference" className="mb-1 block text-sm font-medium text-stone-700">Expected reference (optional)</label>
              {images.data && (
                <ImageSelect id="verify-reference" images={images.data.items} value={reference} onChange={setReference} placeholder="Automatic: find by fingerprint" />
              )}
              <p className="mt-1 text-xs text-stone-600">
                Select the image this file is supposed to be to detect a modification or replacement made outside the lab. Automatic
                lookup only finds exact fingerprints and outputs of recorded experiments.
              </p>
            </div>
            {labRecordsAvailable ? (
              <label className="flex items-start gap-2 text-sm text-stone-700">
                <input type="checkbox" className="mt-1" checked={useLabRecords} onChange={(e) => setUseLabRecords(e.target.checked)} data-testid="use-lab-records" />
                <span>
                  Use the attack lab's records to locate the reference
                  <span className="block text-xs text-stone-600">
                    Instructor / lab-mode convenience. Untick to verify like a real recipient, who does not know how the file was
                    produced. The defender role never has this option.
                  </span>
                </span>
              </label>
            ) : (
              <p className="text-xs text-stone-600">
                As defender you do not see the attack lab's records: if the file is not exactly a registered image, choose the
                image it is supposed to be (or use the similarity hints on the result page).
              </p>
            )}
            {error && <ErrorAlert error={error} title="Verification not performed" />}
            <button type="submit" disabled={!file || submitting} className={buttonClass("primary")}>
              <ShieldQuestion className="h-4 w-4" />
              {submitting ? "Verifying…" : "Verify integrity"}
            </button>
          </form>
        </Card>

        <div className="space-y-6">
          <InfoNote>
            <p>
              <strong>AUTHENTIC</strong> means the bytes are identical to a registered file whose signed reference is valid. It does not
              mean the file is safe or that its content is truthful. This tool is not a malware scanner.
            </p>
          </InfoNote>
          <Card title="Recent verifications" actions={<Link to="/defender/reports" className="text-xs text-accent-text hover:underline">All records</Link>}>
            {recent.loading && <Spinner />}
            {recent.error && <ErrorAlert error={recent.error} />}
            {recent.data && recent.data.items.length === 0 && (
              <EmptyState>
                No verifications yet.
              </EmptyState>
            )}
            {recent.data && recent.data.items.length > 0 && (
              <ul className="divide-y divide-stone-100">
                {recent.data.items.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                    <Link to={`/defender/records/${r.id}`} className="max-w-[16rem] truncate text-accent-text hover:underline">{r.submitted_filename}</Link>
                    <span className="flex items-center gap-3">
                      <ClassificationBadge value={r.classification} />
                      <span className="text-xs text-stone-600">{formatDateTime(r.verified_at)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
