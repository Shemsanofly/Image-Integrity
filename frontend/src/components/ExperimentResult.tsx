import { ArrowRight, Download, FileText, ShieldQuestion } from "lucide-react";
import { AuthImage } from "./AuthImage";
import { useSession } from "../session";
import { Link } from "react-router-dom";
import { formatBytes, formatDateTime } from "../lib/format";
import { api, downloadAuthorized, openAuthorized } from "../services/api";
import type { Experiment } from "../types/api";
import { StatusBadge } from "./badges";
import { buttonClass, DetailList, HashValue } from "./ui";

function DetailValue({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span className="text-stone-500">—</span>;
  if (typeof value === "boolean") return <span>{value ? "yes" : "no"}</span>;
  if (typeof value === "object") return <code className="break-all font-mono text-xs">{JSON.stringify(value)}</code>;
  return <span>{String(value)}</span>;
}

export function ExperimentResult({ experiment }: { experiment: Experiment }) {
  const e = experiment;
  const output = e.output;
  const { me } = useSession();
  // Handing a file straight to the defender's workspace is a shortcut only where one person may use both
  // workspaces (admin, or local-lab mode). Otherwise the attacker downloads the file and hands it over.
  const canHandOver = Boolean(me?.defender_workspace);
  const outputName = output ? `tampered-${e.id.slice(0, 8)}.${(output.image_format ?? "bin").toLowerCase().replace("jpeg", "jpg")}` : "";
  return (
    <div className="space-y-5" data-testid="experiment-result">
      <div className="flex flex-wrap items-center gap-3">
        <StatusBadge value={e.execution_status} />
        <span className="text-sm font-medium text-stone-800">
          {e.attack_type} / {e.operation}
        </span>
        <span className="text-xs text-stone-600">{formatDateTime(e.created_at)}</span>
      </div>
      {e.error_message && (
        <p className="rounded-md border border-danger-200 bg-danger-50 p-3 text-sm text-danger-800">{e.error_message}</p>
      )}

      <DetailList
        items={[
          ["Experiment ID", <code key="id" className="font-mono text-xs">{e.id}</code>],
          ["Original SHA-256", <HashValue key="o" value={e.original_sha256} />],
          ["Modified SHA-256", e.modified_sha256 ? <HashValue key="m" value={e.modified_sha256} /> : "— (no output)"],
          [
            "Fingerprint",
            e.hash_changed === null ? (
              "—"
            ) : e.hash_changed ? (
              <span key="c" className="font-medium text-danger-700">Changed: the output is a different file</span>
            ) : (
              <span key="c" className="font-medium text-stone-700">Unchanged: output is byte-identical to the original</span>
            ),
          ],
          ["Output", output ? `${output.is_decodable ? output.image_format : "does not decode"} · ${formatBytes(output.file_size)}` : "none"],
        ]}
      />

      <div className="grid gap-4 sm:grid-cols-2">
        <figure>
          <figcaption className="mb-1 text-xs font-medium uppercase tracking-wide text-stone-600">Registered original</figcaption>
          <AuthImage src={api.imageContentUrl(e.original_image_id)} alt="Registered original" className="max-h-64 w-full rounded border border-stone-200 bg-stone-100 object-contain" />
        </figure>
        <figure>
          <figcaption className="mb-1 text-xs font-medium uppercase tracking-wide text-stone-600">Attack output</figcaption>
          {output?.is_decodable ? (
            <AuthImage src={output.download_url} alt="Attack output" className="max-h-64 w-full rounded border border-stone-200 bg-stone-100 object-contain" />
          ) : (
            <div className="flex h-40 items-center justify-center rounded border border-dashed border-stone-300 bg-stone-50 p-4 text-center text-sm text-stone-600">
              {output ? "The output no longer decodes as an image (corrupted sample)." : "No output was produced."}
            </div>
          )}
        </figure>
      </div>

      <details className="rounded border border-stone-200 bg-stone-50 p-3 text-sm">
        <summary className="cursor-pointer font-medium text-stone-700">Parameters and result details</summary>
        <div className="mt-3 space-y-4">
          <pre className="overflow-x-auto font-mono text-xs">{JSON.stringify(e.parameters, null, 2)}</pre>
          <DetailList items={Object.entries(e.result_details).map(([k, v]) => [k, <DetailValue key={k} value={v} />])} />
        </div>
      </details>

      <div className="flex flex-wrap gap-2">
        {output && (
          <button type="button" onClick={() => downloadAuthorized(output.download_url, outputName)} className={buttonClass("danger")}>
            <Download className="h-4 w-4" /> Download tampered file
          </button>
        )}
        {output && canHandOver && (
          <Link to={`/defender/verify?experiment=${e.id}`} className={buttonClass("secondary")} title="Lab shortcut: opens the defender workspace with this file loaded">
            <ShieldQuestion className="h-4 w-4" /> Hand over to defender <ArrowRight className="h-4 w-4" />
          </Link>
        )}
        <button type="button" onClick={() => openAuthorized(api.reportUrl("experiments", e.id, "html"))} className={buttonClass("secondary")}>
          <FileText className="h-4 w-4" /> Report
        </button>
      </div>
    </div>
  );
}
