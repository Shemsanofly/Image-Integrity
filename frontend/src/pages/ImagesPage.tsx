import { ImageOff } from "lucide-react";
import { Link } from "react-router-dom";
import { Card, ErrorAlert, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { formatBytes, formatDateTime, shortHash } from "../lib/format";
import { api } from "../services/api";
import { AuthImage } from "../components/AuthImage";

export default function ImagesPage() {
  const { data, error, loading } = useAsync(() => api.listImages(200, 0), []);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Trusted references"
        description="Every image here has a trusted reference: its SHA-256 fingerprint inside a record signed by the server's Ed25519 key."
      />
      <Card title={data ? `${data.total} registered image${data.total === 1 ? "" : "s"}` : "Registered images"}>
        {loading && <Spinner />}
        {error && <ErrorAlert error={error} />}
        {data && data.items.length === 0 && (
          <p className="flex items-center gap-2 text-sm text-stone-600">
            <ImageOff className="h-4 w-4" /> No images registered yet.{" "}
            <Link to="/defender/register" className="text-accent-text hover:underline">
              Register one
            </Link>
          </p>
        )}
        {data && data.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-stone-200 text-xs uppercase tracking-wide text-stone-600">
                <tr>
                  <th className="py-2 pr-4 font-medium">Preview</th>
                  <th className="py-2 pr-4 font-medium">File</th>
                  <th className="py-2 pr-4 font-medium">Format</th>
                  <th className="py-2 pr-4 font-medium">Dimensions</th>
                  <th className="py-2 pr-4 font-medium">Size</th>
                  <th className="py-2 pr-4 font-medium">SHA-256</th>
                  <th className="py-2 font-medium">Registered</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-stone-100">
                {data.items.map((img) => (
                  <tr key={img.id} className="hover:bg-stone-50">
                    <td className="py-2 pr-4">
                      <AuthImage
                        src={api.imageContentUrl(img.id)}
                        alt=""
                        loading="lazy"
                        className="h-10 w-10 rounded border border-stone-200 bg-stone-100 object-cover"
                      />
                    </td>
                    <td className="max-w-xs truncate py-2 pr-4">
                      <Link to={`/defender/images/${img.id}`} className="font-medium text-accent-text hover:underline">
                        {img.original_filename}
                      </Link>
                    </td>
                    <td className="py-2 pr-4">{img.image_format}</td>
                    <td className="py-2 pr-4 whitespace-nowrap">
                      {img.width} × {img.height}
                    </td>
                    <td className="py-2 pr-4 whitespace-nowrap">{formatBytes(img.file_size).split(" (")[0]}</td>
                    <td className="py-2 pr-4">
                      <code className="font-mono text-xs" title={img.sha256}>
                        {shortHash(img.sha256, 16)}
                      </code>
                    </td>
                    <td className="py-2 whitespace-nowrap text-stone-700">{formatDateTime(img.registered_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
