import { AlertTriangle, CheckCircle2, FileText, Repeat, XCircle } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { formatBytes, formatDateTime } from "../lib/format";
import { useSession } from "../session";
import { AuthImage } from "./AuthImage";
import { api, downloadAuthorized, fetchBlob, openAuthorized } from "../services/api";
import type { Verification } from "../types/api";
import { ClassificationBadge, SignatureBadge } from "./badges";
import { buttonClass, Card, DetailList, EmptyState, ErrorAlert, HashValue } from "./ui";

const RESOLUTION_TEXT: Record<string, string> = {
  explicit: "Selected by you as the expected image",
  registered_sha256_match: "Exact fingerprint match with a registered image",
  lab_version: "Identified as the output of a recorded lab experiment",
};

function yesNo(value: boolean | null | undefined) {
  if (value === null || value === undefined) return "—";
  return value ? "yes" : "no";
}

function Preview({ title, src, fallback }: { title: string; src: string | null; fallback: string }) {
  return (
    <figure>
      <figcaption className="mb-1 text-xs font-medium uppercase tracking-wide text-slate-500">{title}</figcaption>
      {src ? (
        <AuthImage src={src} alt={title} className="max-h-64 w-full rounded border border-slate-200 bg-slate-100 object-contain" />
      ) : (
        <div className="flex h-40 items-center justify-center rounded border border-dashed border-slate-300 bg-slate-50 p-4 text-center text-sm text-slate-500">
          {fallback}
        </div>
      )}
    </figure>
  );
}

export function VerificationResult({ verification }: { verification: Verification }) {
  const v = verification;
  const d = v.details;
  const comp = d.comparison;
  const pixels = comp.pixels;
  const meta = comp.metadata_differences;
  const navigate = useNavigate();
  const { me } = useSession();
  const [rechecking, setRechecking] = useState(false);
  const [recheckError, setRecheckError] = useState<Error | null>(null);

  const recheckAgainst = async (imageId: string) => {
    setRechecking(true);
    setRecheckError(null);
    try {
      const blob = await fetchBlob(v.links.submission);
      const file = new File([blob], v.submitted_filename, { type: blob.type });
      const result = await api.verifyImage(file, imageId, false);
      navigate(`/defender/records/${result.id}`);
    } catch (err) {
      setRecheckError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setRechecking(false);
    }
  };

  return (
    <div className="space-y-6" data-testid="verification-result">
      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center gap-3">
          <ClassificationBadge value={v.classification} large />
          <SignatureBadge value={v.signature_status} />
          <span className="text-xs text-slate-500">{formatDateTime(v.verified_at)}</span>
        </div>
        <p className="mt-3 max-w-4xl text-sm text-slate-700">{v.explanation}</p>
        {d.matches_other_registered_image && (
          <p className="mt-3 flex gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>
              The submitted bytes are exactly a different registered image:{" "}
              <Link className="underline" to={`/defender/images/${d.matches_other_registered_image.image_id}`}>
                {d.matches_other_registered_image.original_filename}
              </Link>{" "}
              (possible replacement).
            </span>
          </p>
        )}
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" onClick={() => openAuthorized(api.reportUrl("verification", v.id, "html"))} className={buttonClass("secondary")}>
            <FileText className="h-4 w-4" /> Printable report
          </button>
          <button type="button" onClick={() => downloadAuthorized(api.reportUrl("verification", v.id, "json", true), `verification-${v.id}.json`)} className={buttonClass("secondary")}>
            Download JSON
          </button>
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Fingerprint comparison (decides the classification)">
          {d.hash_comparison ? (
            <DetailList
              items={[
                ["Submitted SHA-256", <HashValue key="s" value={d.hash_comparison.submitted_sha256} />],
                [
                  "Signed reference SHA-256",
                  d.hash_comparison.signed_reference_sha256 ? <HashValue key="r" value={d.hash_comparison.signed_reference_sha256} /> : "— (reference not trusted)",
                ],
                [
                  "Result",
                  d.hash_comparison.match ? (
                    <span key="m" className="inline-flex items-center gap-1 font-medium text-teal-700"><CheckCircle2 className="h-4 w-4" /> Identical</span>
                  ) : (
                    <span key="m" className="inline-flex items-center gap-1 font-medium text-red-700"><XCircle className="h-4 w-4" /> Different</span>
                  ),
                ],
              ]}
            />
          ) : (
            <DetailList items={[["Submitted SHA-256", <HashValue key="s" value={d.submitted.sha256} />], ["Reference", "none associated"]]} />
          )}
        </Card>

        <Card title="Trusted reference">
          {d.reference ? (
            <DetailList
              items={[
                ["Image", <Link key="i" to={`/defender/images/${d.reference.image_id}`} className="text-teal-700 hover:underline">{d.reference.original_filename}</Link>],
                ["How it was found", RESOLUTION_TEXT[d.reference.resolution] ?? d.reference.resolution],
                ["Signature", <SignatureBadge key="sig" value={d.signature.status} />],
                ["Signing key", d.signature.signing_key_id ?? "—"],
                ["Stored original intact", yesNo(d.signature.stored_original_intact)],
                ...(d.signature.reasons.length
                  ? [["Problems", <ul key="r" className="list-disc pl-4 text-red-700">{d.signature.reasons.map((r) => <li key={r}>{r}</li>)}</ul>] as [string, ReactNode]]
                  : []),
                ...(d.reference.experiment_ids?.length
                  ? [["Experiments", <span key="e" className="flex flex-wrap gap-2">{d.reference.experiment_ids.map((id) => me?.attacker_workspace ? <Link key={id} to={`/attacker/experiments/${id}`} className="font-mono text-xs text-teal-700 hover:underline">{id.slice(0, 8)}</Link> : <code key={id} className="font-mono text-xs">{id.slice(0, 8)}</code>)}</span>] as [string, ReactNode]]
                  : []),
              ]}
            />
          ) : (
            <EmptyState>No trusted reference is associated with this file.</EmptyState>
          )}
        </Card>
      </div>

      <Card title="Submitted file">
        <DetailList
          items={[
            ["File name", d.submitted.filename],
            ["Size", formatBytes(d.submitted.file_size)],
            ["Valid image", yesNo(d.submitted.valid)],
            ["Format", d.submitted.format ?? "—"],
            ["Dimensions", d.submitted.width ? `${d.submitted.width} × ${d.submitted.height} px` : "—"],
            ...(d.submitted.validation_error ? [["Validation error", <span key="v" className="text-violet-800">{d.submitted.validation_error.message}</span>] as [string, ReactNode]] : []),
            ["Processing time", d.timing ? `${d.timing.total_ms.toFixed(1)} ms total · SHA-256 ${d.timing.hash_ms.toFixed(3)} ms` : "—"],
          ]}
        />
      </Card>

      <Card title="Supplementary evidence (never overrides the fingerprint result)">
        <div className="space-y-6">
          <div className="grid gap-4 md:grid-cols-3">
            <Preview title="Registered original" src={v.links.reference_content} fallback="No reference image." />
            <Preview title="Submitted file" src={d.submitted.valid ? v.links.submission : null} fallback="The submitted file does not decode as an image." />
            <Preview
              title="Differences (red)"
              src={v.links.difference_image}
              fallback={pixels?.available === false ? pixels.reason ?? "Not available." : pixels?.differing_pixels === 0 ? "No pixel differs." : "Not available."}
            />
          </div>

          {comp.available ? (
            <div className="grid gap-6 xl:grid-cols-2">
              <DetailList
                items={[
                  ["Same format", yesNo(comp.same_format)],
                  ["Same dimensions", yesNo(comp.same_dimensions)],
                  ["Size difference", comp.size_difference_bytes !== undefined ? `${comp.size_difference_bytes > 0 ? "+" : ""}${comp.size_difference_bytes} bytes` : "—"],
                  ["Perceptual distance", comp.perceptual_distance !== null && comp.perceptual_distance !== undefined ? `${comp.perceptual_distance} of 64 bits (similar ≤ ${comp.perceptual_similarity_threshold})` : "—"],
                  ["Differing pixels", pixels?.available ? `${pixels.differing_pixels?.toLocaleString()} of ${pixels.total_pixels?.toLocaleString()} (${pixels.differing_percent}%)` : pixels?.reason ?? "—"],
                  ["Differing by > " + (pixels?.significant_threshold ?? 8) + " levels", pixels?.available ? `${pixels.significant_pixels?.toLocaleString()} (${pixels.significant_percent}%)` : "—"],
                  ["Mean / max difference", pixels?.available ? `${pixels.mean_absolute_difference} / ${pixels.max_channel_difference}` : "—"],
                ]}
              />
              <div>
                <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Metadata differences</p>
                {meta && meta.identical ? (
                  <EmptyState>Metadata identical ({meta.unchanged_count} fields compared).</EmptyState>
                ) : meta ? (
                  <table className="w-full text-left text-xs">
                    <thead className="text-slate-500">
                      <tr><th className="py-1 pr-2 font-medium">Field</th><th className="py-1 pr-2 font-medium">Change</th><th className="py-1 pr-2 font-medium">Reference</th><th className="py-1 font-medium">Submitted</th></tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {Object.entries(meta.changed).map(([k, c]) => <tr key={k}><td className="py-1 pr-2 font-mono">{k}</td><td className="py-1 pr-2 text-amber-800">changed</td><td className="py-1 pr-2">{c.reference}</td><td className="py-1">{c.submitted}</td></tr>)}
                      {Object.entries(meta.added).map(([k, val]) => <tr key={k}><td className="py-1 pr-2 font-mono">{k}</td><td className="py-1 pr-2 text-teal-800">added</td><td className="py-1 pr-2">—</td><td className="py-1">{val}</td></tr>)}
                      {Object.entries(meta.removed).map(([k, val]) => <tr key={k}><td className="py-1 pr-2 font-mono">{k}</td><td className="py-1 pr-2 text-red-800">removed</td><td className="py-1 pr-2">{val}</td><td className="py-1">—</td></tr>)}
                    </tbody>
                  </table>
                ) : (
                  <EmptyState>Not available.</EmptyState>
                )}
              </div>
            </div>
          ) : (
            <EmptyState>{comp.reason}</EmptyState>
          )}

          {d.similar_registered_images.length > 0 && (
            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-slate-500">Visually similar registered images (hint only)</p>
              <ul className="space-y-2">
                {d.similar_registered_images.map((s) => (
                  <li key={s.image_id} className="flex flex-wrap items-center gap-3 text-sm">
                    <AuthImage src={api.imageContentUrl(s.image_id)} alt="" className="h-10 w-10 rounded border border-slate-200 object-cover" />
                    <Link to={`/defender/images/${s.image_id}`} className="text-teal-700 hover:underline">{s.original_filename}</Link>
                    <span className="text-xs text-slate-500">distance {s.perceptual_distance}/64</span>
                    <button type="button" disabled={rechecking} onClick={() => recheckAgainst(s.image_id)} className={buttonClass("secondary")}>
                      <Repeat className="h-4 w-4" /> Verify against this image
                    </button>
                  </li>
                ))}
              </ul>
              {recheckError && <div className="mt-2"><ErrorAlert error={recheckError} /></div>}
            </div>
          )}

          <ul className="list-disc space-y-1 pl-5 text-xs text-slate-600">
            {d.notes.map((n) => <li key={n}>{n}</li>)}
          </ul>
        </div>
      </Card>
    </div>
  );
}
