import { CheckCircle2, FileImage, Info, ShieldCheck, Upload, XCircle } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { Link } from "react-router-dom";
import { Card, DetailList, ErrorAlert, HashValue, PageHeader, Spinner } from "../components/ui";
import { formatBytes, formatDateTime, prettyJson } from "../lib/format";
import { isWebCryptoAvailable, sha256Hex } from "../lib/hash";
import { api, ApiError } from "../services/api";
import type { ImageRegistration } from "../types/api";

const ACCEPT = "image/jpeg,image/png,image/gif,image/webp,image/bmp,image/tiff";

export default function RegisterPage() {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [localHash, setLocalHash] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<ImageRegistration | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!file) return;
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    let active = true;
    setLocalHash(null);
    if (isWebCryptoAvailable()) {
      sha256Hex(file)
        .then((hash) => active && setLocalHash(hash))
        .catch(() => active && setLocalHash(null));
    }
    return () => {
      active = false;
      URL.revokeObjectURL(url);
    };
  }, [file]);

  const choose = (selected: File | null | undefined) => {
    setResult(null);
    setError(null);
    setFile(selected ?? null);
    if (!selected) setPreviewUrl(null);
  };

  const onDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files[0]);
  };

  const submit = async () => {
    if (!file) return;
    setSubmitting(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.registerImage(file));
    } catch (err) {
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setSubmitting(false);
    }
  };

  const duplicateId =
    error instanceof ApiError && error.code === "duplicate_image"
      ? (error.details.existing_image_id as string | undefined)
      : undefined;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Register an image"
        description="Registration creates a trusted reference: the server validates the file, computes its SHA-256 fingerprint, stores the original under a random name, and signs a canonical reference record with its Ed25519 key."
      />

      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="1. Select image">
          <label
            htmlFor="file-input"
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-md border-2 border-dashed px-6 py-10 text-center ${
              dragging ? "border-teal-500 bg-teal-50" : "border-slate-300 hover:border-slate-400"
            }`}
          >
            <Upload className="mb-2 h-8 w-8 text-slate-400" />
            <span className="text-sm font-medium text-slate-700">Drop an image here or click to browse</span>
            <span className="mt-1 text-xs text-slate-500">JPEG, PNG, GIF, WebP, BMP or TIFF. SVG is not accepted.</span>
            <input
              id="file-input"
              ref={inputRef}
              type="file"
              accept={ACCEPT}
              className="sr-only"
              onChange={(e) => choose(e.target.files?.[0])}
            />
          </label>

          {file && (
            <div className="mt-5 space-y-4">
              {previewUrl && (
                <img
                  src={previewUrl}
                  alt="Local preview of the selected file"
                  className="max-h-64 rounded border border-slate-200 bg-slate-100 object-contain"
                />
              )}
              <DetailList
                items={[
                  ["File name", file.name],
                  ["Size", formatBytes(file.size)],
                  ["Declared type", file.type || "—"],
                  [
                    "Local SHA-256",
                    localHash ? <HashValue value={localHash} /> : <span className="text-slate-500">computing…</span>,
                  ],
                ]}
              />
              <p className="flex gap-2 text-xs text-slate-500">
                <Info className="h-4 w-4 shrink-0" />
                The declared type and file extension are not trusted. The server identifies the real format from the
                file content.
              </p>
              <button
                type="button"
                onClick={submit}
                disabled={submitting}
                className="inline-flex items-center gap-2 rounded-md bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-60"
              >
                <ShieldCheck className="h-4 w-4" />
                {submitting ? "Registering…" : "Register as trusted reference"}
              </button>
            </div>
          )}
        </Card>

        <Card title="2. Registration result">
          {submitting && <Spinner label="Validating, hashing and signing…" />}
          {!submitting && !result && !error && (
            <p className="flex items-center gap-2 text-sm text-slate-500">
              <FileImage className="h-4 w-4" />
              No registration yet.
            </p>
          )}
          {error && (
            <div className="space-y-3">
              <ErrorAlert error={error} title="Registration rejected" />
              {duplicateId && (
                <Link to={`/images/${duplicateId}`} className="text-sm text-teal-700 hover:underline">
                  View the already registered image
                </Link>
              )}
            </div>
          )}
          {result && <RegistrationResult result={result} localHash={localHash} />}
        </Card>
      </div>
    </div>
  );
}

function RegistrationResult({ result, localHash }: { result: ImageRegistration; localHash: string | null }) {
  const { image, trusted_reference: ref } = result;
  const hashMatches = localHash === null ? null : localHash === image.sha256;
  return (
    <div className="space-y-5">
      <div className="flex gap-3 rounded-md border border-teal-200 bg-teal-50 p-4 text-sm text-teal-900">
        <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-teal-700" />
        <div>
          <p className="font-medium">Trusted reference created and signed</p>
          <p className="mt-1">
            Image ID <code className="font-mono text-xs">{image.id}</code>
          </p>
        </div>
      </div>

      <DetailList
        items={[
          ["Server SHA-256", <HashValue key="h" value={image.sha256} />],
          [
            "Local vs server",
            hashMatches === null ? (
              "Local hash unavailable"
            ) : hashMatches ? (
              <span className="inline-flex items-center gap-1 text-teal-700">
                <CheckCircle2 className="h-4 w-4" /> Identical: the server received exactly the bytes you selected
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-red-700">
                <XCircle className="h-4 w-4" /> Different: the uploaded bytes changed in transit
              </span>
            ),
          ],
          ["Detected format", `${image.image_format} (${image.mime_type})`],
          [
            "Extension check",
            result.extension_matches_content
              ? "File extension agrees with content"
              : "File extension does NOT match the detected content format",
          ],
          ["Dimensions", `${image.width} × ${image.height} px`],
          ["File size", formatBytes(image.file_size)],
          ["Registered at", formatDateTime(image.registered_at)],
          ["Signature", `${ref.signature_algorithm}, key ${ref.signing_key_id}`],
        ]}
      />

      <details className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
        <summary className="cursor-pointer font-medium text-slate-700">Signed canonical record and signature</summary>
        <pre className="mt-3 overflow-x-auto whitespace-pre-wrap break-all font-mono text-slate-800">
          {prettyJson(ref.canonical_record)}
        </pre>
        <p className="mt-3 font-medium text-slate-700">Signature (base64)</p>
        <code className="block break-all font-mono text-slate-800">{ref.digital_signature}</code>
      </details>

      <div className="flex flex-wrap gap-4 text-sm">
        <Link to={`/images/${image.id}`} className="text-teal-700 hover:underline">
          Open image record
        </Link>
        <Link to={`/lab?image=${image.id}`} className="text-teal-700 hover:underline">
          Open in offensive lab
        </Link>
      </div>
    </div>
  );
}
