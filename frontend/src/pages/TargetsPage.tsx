import { Crosshair, ImageOff } from "lucide-react";
import { Link } from "react-router-dom";
import { AuthImage } from "../components/AuthImage";
import { buttonClass, Card, EmptyState, ErrorAlert, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { formatBytes, shortHash } from "../lib/format";
import { api } from "../services/api";

export default function TargetsPage() {
  const { data, error, loading } = useAsync(() => api.listImages(200, 0), []);
  return (
    <div className="space-y-6">
      <PageHeader
        title="Targets"
        description="Images the defender has registered. You may attack copies of them; the registered originals cannot be changed."
      />
      {loading && <Spinner />}
      {error && <ErrorAlert error={error} />}
      {data && data.items.length === 0 && (
        <EmptyState>
          <ImageOff className="mr-1 inline h-4 w-4" /> No targets yet — the defender has not registered any image.
        </EmptyState>
      )}
      {data && data.items.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {data.items.map((img) => (
            <Card key={img.id}>
              <AuthImage src={api.imageContentUrl(img.id)} alt={img.original_filename} className="h-40 w-full rounded border border-slate-200 bg-slate-100 object-contain" />
              <p className="mt-3 truncate text-sm font-medium text-slate-900">{img.original_filename}</p>
              <p className="text-xs text-slate-500">
                {img.image_format} · {img.width}×{img.height} · {formatBytes(img.file_size).split(" (")[0]} ·{" "}
                <code className="font-mono">{shortHash(img.sha256, 10)}</code>
              </p>
              <Link to={`/attacker/lab?image=${img.id}`} className={`${buttonClass("danger")} mt-3 w-full`} data-testid="attack-target">
                <Crosshair className="h-4 w-4" /> Attack a copy
              </Link>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
