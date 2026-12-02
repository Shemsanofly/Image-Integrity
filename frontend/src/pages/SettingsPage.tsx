import { KeyRound, Save, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { buttonClass, Card, CopyButton, DetailList, ErrorAlert, inputClass, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { formatBytes } from "../lib/format";
import { api, readToken, saveToken } from "../services/api";
import { useSession } from "../session";
import { roleLabel } from "../workspaces";

const LIMITATIONS = [
  "SHA-256 detects byte-level differences, not the intent behind them.",
  "Changing a single pixel changes the file hash.",
  "Recompressing an image can change its hash even if it looks identical.",
  "Removing or editing metadata changes the hash.",
  "Converting PNG to JPEG (or any format change) changes the hash.",
  "A different image without a trusted registration is UNKNOWN, not MODIFIED.",
  "Perceptual hashes can suggest visually similar images but cannot establish authenticity.",
  "A valid digital signature protects the reference record only while the private signing key is protected.",
  "A digital signature does not prove who took the photograph or whether the original image was truthful.",
];

export default function SettingsPage() {
  const info = useAsync(() => api.systemInfo(), []);
  const key = useAsync(() => api.publicKey(), []);
  const [token, setToken] = useState(readToken() ?? "");
  const [saved, setSaved] = useState<string | null>(null);
  const session = useSession();

  const save = (event: FormEvent) => {
    event.preventDefault();
    saveToken(token.trim() || null);
    setSaved(token.trim() ? "Token saved in this browser." : "Token cleared.");
    session.refresh();
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Settings" description="Connection settings for this browser and read-only information about the server configuration." />
      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Role token">
          <form onSubmit={save} className="space-y-3">
            <p className="text-sm text-slate-600">
              The token decides your role: <strong>attacker</strong> (<code className="font-mono text-xs">IIS_ATTACKER_TOKEN</code>),{" "}
              <strong>defender</strong> (<code className="font-mono text-xs">IIS_DEFENDER_TOKEN</code>) or <strong>instructor</strong>{" "}
              (<code className="font-mono text-xs">IIS_API_TOKEN</code>). It is sent with every request and stored only in this browser.
            </p>
            <p className="text-sm" data-testid="settings-role">
              Current role: <strong>{roleLabel(session.me)}</strong>
            </p>
            {info.data && (
              <p className="text-sm">
                Server authentication: <strong>{info.data.auth_enabled ? "enabled" : "disabled (local lab mode)"}</strong>
              </p>
            )}
            <label htmlFor="api-token" className="sr-only">API token</label>
            <input id="api-token" type="password" autoComplete="off" className={inputClass} value={token} onChange={(e) => { setToken(e.target.value); setSaved(null); }} placeholder="Bearer token" />
            <div className="flex gap-2">
              <button type="submit" className={buttonClass("primary")}><Save className="h-4 w-4" /> Save</button>
              <button type="button" className={buttonClass("secondary")} onClick={() => { setToken(""); saveToken(null); setSaved("Token cleared."); session.refresh(); }}>
                <Trash2 className="h-4 w-4" /> Clear
              </button>
            </div>
            {saved && <p className="text-sm text-teal-700" role="status">{saved}</p>}
          </form>
        </Card>

        <Card title="Server configuration">
          {info.loading && <Spinner />}
          {info.error && <ErrorAlert error={info.error} />}
          {info.data && (
            <DetailList
              items={[
                ["Version", `API ${info.data.api_version} · schema v${info.data.schema_version} · ${info.data.environment}`],
                ["Fingerprint", info.data.hash_algorithm],
                ["Reference signatures", `${info.data.signing_algorithm}, key ${info.data.signing_key_id}`],
                ["Supported formats", info.data.supported_formats.join(", ")],
                ["Max upload", formatBytes(info.data.max_upload_bytes)],
                ["Max image size", `${info.data.max_image_pixels.toLocaleString()} pixels`],
                ["Max attack output", formatBytes(info.data.max_attack_output_bytes)],
                ["Isolated decoder", `${info.data.decode_timeout_seconds} s timeout, ${info.data.decode_memory_limit_mb} MiB memory limit`],
                ["ExifTool", info.data.exiftool_available ? "available" : "not installed (WebP/TIFF metadata attacks unavailable)"],
              ]}
            />
          )}
        </Card>
      </div>

      <Card title="Reference signing public key" actions={key.data ? <CopyButton value={key.data.public_key_pem} label="Copy public key" /> : undefined}>
        {key.data && (
          <div className="space-y-2">
            <p className="flex items-center gap-2 text-sm text-slate-600">
              <KeyRound className="h-4 w-4" /> {key.data.algorithm} · key ID <code className="font-mono text-xs">{key.data.key_id}</code>
            </p>
            <pre className="overflow-x-auto rounded bg-slate-50 p-3 font-mono text-xs">{key.data.public_key_pem}</pre>
            <p className="text-xs text-slate-500">Anyone can use this key to verify reference signatures independently. The private key never leaves the server.</p>
          </div>
        )}
      </Card>

      <Card title="Important technical limitations">
        <ul className="list-disc space-y-1 pl-5 text-sm text-slate-700">
          {LIMITATIONS.map((l) => <li key={l}>{l}</li>)}
        </ul>
        <p className="mt-3 text-sm text-slate-600">This application verifies file integrity. It is not an antivirus or malware scanner.</p>
      </Card>
    </div>
  );
}
