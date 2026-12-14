import { ArrowLeft, ShieldCheck, ShieldQuestion } from "lucide-react";
import { AuthImage } from "../components/AuthImage";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { buttonClass, Card, DetailList, ErrorAlert, HashValue, PageHeader, Spinner } from "../components/ui";
import type { ReferenceCheck } from "../types/api";
import { useAsync } from "../hooks/useAsync";
import { useSession } from "../session";
import { formatBytes, formatDateTime, prettyJson, shortHash } from "../lib/format";
import { api, openAuthorized } from "../services/api";

export default function ImageDetailPage() {
  const { imageId = "" } = useParams();
  const image = useAsync(() => api.getImage(imageId), [imageId]);
  const { me } = useSession();
  const showVersions = Boolean(me?.attacker_workspace);
  const versions = useAsync(
    () => (showVersions ? api.getImageVersions(imageId) : Promise.resolve([])),
    [imageId, showVersions],
  );
  const [check, setCheck] = useState<ReferenceCheck | null>(null);
  const [checkError, setCheckError] = useState<Error | null>(null);
  const [checking, setChecking] = useState(false);

  const runCheck = async () => {
    setChecking(true);
    setCheckError(null);
    try {
      setCheck(await api.verifyReference(imageId));
    } catch (err) {
      setCheckError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setChecking(false);
    }
  };

  return (
    <div className="space-y-6">
      <Link to="/defender/images" className="inline-flex items-center gap-1 text-sm text-stone-700 hover:text-stone-900">
        <ArrowLeft className="h-4 w-4" /> Trusted references
      </Link>
      {image.loading && <Spinner />}
      {image.error && <ErrorAlert error={image.error} title="Could not load image" />}
      {image.data && (
        <>
          <PageHeader title={image.data.original_filename} description={`Image ID ${image.data.id}`} />
          <div className="flex flex-wrap gap-2">
            <Link to={`/defender/verify?reference=${image.data.id}`} className={buttonClass("secondary")}>
              <ShieldQuestion className="h-4 w-4" /> Verify a file against this image
            </Link>
            <button type="button" onClick={runCheck} disabled={checking} className={buttonClass("secondary")}>
              <ShieldCheck className="h-4 w-4" /> {checking ? "Checking…" : "Check reference signature"}
            </button>
          </div>
          {checkError && <ErrorAlert error={checkError} />}
          {check && (
            <div
              role="status"
              data-testid="reference-check"
              className={`rounded-md border p-4 text-sm ${check.trusted ? "border-ok-200 bg-ok-50 text-ok-700" : "border-danger-200 bg-danger-50 text-danger-800"}`}
            >
              <p className="font-medium">
                {check.trusted ? "Trusted reference: signature valid and consistent with the database." : "Reference NOT trusted."}
              </p>
              {check.reasons.length > 0 && <ul className="mt-2 list-disc pl-5">{check.reasons.map((r) => <li key={r}>{r}</li>)}</ul>}
              <p className="mt-2 text-xs">
                Signing key {check.signing_key_id ?? "—"} (trusted key {check.trusted_key_id}) · stored original{" "}
                {check.stored_original_intact ? "intact" : "does NOT match its fingerprint"}
              </p>
            </div>
          )}
          <div className="grid gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
            <Card title="Registered original">
              <AuthImage
                src={api.imageContentUrl(image.data.id)}
                alt={`Registered original ${image.data.original_filename}`}
                className="max-h-[28rem] w-full rounded border border-stone-200 bg-stone-100 object-contain"
              />
            </Card>
            <Card title="File details">
              <DetailList
                items={[
                  ["SHA-256", <HashValue key="h" value={image.data.sha256} />],
                  ["Format", `${image.data.image_format} (${image.data.mime_type})`],
                  ["Dimensions", `${image.data.width} × ${image.data.height} px`],
                  ["File size", formatBytes(image.data.file_size)],
                  ["Registered at", formatDateTime(image.data.registered_at)],
                  ...(image.data.version_count !== null
                    ? [["Attack versions (lab)", String(image.data.version_count)] as [string, string]]
                    : []),
                ]}
              />
            </Card>
          </div>

          <Card title="Trusted reference">
            {image.data.trusted_reference ? (
              <div className="space-y-4">
                <DetailList
                  items={[
                    ["Reference ID", <code key="r" className="font-mono text-xs">{image.data.trusted_reference.id}</code>],
                    ["Algorithm", image.data.trusted_reference.signature_algorithm],
                    ["Signing key", <code key="k" className="font-mono text-xs">{image.data.trusted_reference.signing_key_id}</code>],
                    ["Created", formatDateTime(image.data.trusted_reference.created_at)],
                  ]}
                />
                <div>
                  <p className="mb-1 text-xs font-medium uppercase tracking-wide text-stone-600">Canonical record (signed)</p>
                  <pre className="overflow-x-auto rounded bg-stone-50 p-3 font-mono text-xs text-stone-800">
                    {prettyJson(image.data.trusted_reference.canonical_record)}
                  </pre>
                </div>
                <div>
                  <p className="mb-1 text-xs font-medium uppercase tracking-wide text-stone-600">Signature (base64)</p>
                  <code className="block break-all font-mono text-xs text-stone-800">
                    {image.data.trusted_reference.digital_signature}
                  </code>
                </div>
              </div>
            ) : (
              <p className="text-sm text-danger-700">No trusted reference record exists for this image.</p>
            )}
          </Card>

          {showVersions && (
          <Card title="Attack versions (visible to instructor / lab mode only)">
            {versions.loading && <Spinner />}
            {versions.error && <ErrorAlert error={versions.error} />}
            {versions.data && versions.data.length === 0 && (
              <p className="text-sm text-stone-600">
                No attack versions have been produced from this image. Versions are copies created in the attacker
                workspace; the registered original is never changed.
              </p>
            )}
            {versions.data && versions.data.length > 0 && (
              <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-stone-200 text-xs uppercase tracking-wide text-stone-600">
                  <tr>
                    <th className="py-2 pr-4 font-medium">Attack</th>
                    <th className="py-2 pr-4 font-medium">Status</th>
                    <th className="py-2 pr-4 font-medium">Format</th>
                    <th className="py-2 pr-4 font-medium">Size</th>
                    <th className="py-2 pr-4 font-medium">SHA-256</th>
                    <th className="py-2 font-medium">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100">
                  {versions.data.map((v) => (
                    <tr key={v.id}>
                      <td className="py-2 pr-4">
                        {v.attack_type ? (
                          <span>
                            <span className="text-stone-600">{v.attack_type} / </span>
                            {v.operation}
                          </span>
                        ) : (
                          <span className="font-mono text-xs">{shortHash(v.id, 8)}</span>
                        )}
                      </td>
                      <td className="py-2 pr-4 text-xs font-medium">{v.execution_status ?? "—"}</td>
                      <td className="py-2 pr-4">{v.is_decodable ? v.image_format : "undecodable"}</td>
                      <td className="py-2 pr-4">{formatBytes(v.file_size).split(" (")[0]}</td>
                      <td className="py-2 pr-4 font-mono text-xs" title={v.sha256}>
                        {v.content_url ? (
                          <a href={v.content_url} onClick={(ev) => { ev.preventDefault(); void openAuthorized(v.content_url!); }} className="text-accent-text hover:underline">
                            {shortHash(v.sha256, 16)}
                          </a>
                        ) : (
                          shortHash(v.sha256, 16)
                        )}
                      </td>
                      <td className="py-2 whitespace-nowrap">{formatDateTime(v.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </Card>
          )}
        </>
      )}
    </div>
  );
}
