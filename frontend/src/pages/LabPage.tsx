import { FlaskConical, Info } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ExperimentResult } from "../components/ExperimentResult";
import { ExperimentTable } from "../components/ExperimentTable";
import { ImageSelect } from "../components/ImageSelect";
import { ParamForm } from "../components/ParamForm";
import { buttonClass, Card, EmptyState, ErrorAlert, InfoNote, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { buildParameters, fieldsFromSchema, initialValues, type FormValues } from "../lib/schemaForm";
import { api, ApiError } from "../services/api";
import type { Experiment } from "../types/api";

export default function LabPage() {
  const [params, setParams] = useSearchParams();
  const imageId = params.get("image") ?? "";
  const images = useAsync(() => api.listImages(200, 0), []);
  const catalog = useAsync(() => api.attackCatalog(), []);
  const [historyNonce, setHistoryNonce] = useState(0);
  const history = useAsync(
    () => (imageId ? api.listExperiments({ image_id: imageId, limit: 20 }) : Promise.resolve(null)),
    [imageId, historyNonce],
  );

  const [category, setCategory] = useState("pixel");
  const [operationName, setOperationName] = useState("");
  const [values, setValues] = useState<FormValues>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<Experiment | null>(null);
  const [error, setError] = useState<Error | null>(null);

  const categoryInfo = catalog.data?.categories.find((c) => c.category === category);
  const operation = categoryInfo?.operations.find((o) => o.name === operationName) ?? categoryInfo?.operations[0];
  const fields = useMemo(() => (operation ? fieldsFromSchema(operation.parameters_schema) : []), [operation]);

  useEffect(() => {
    if (operation) {
      setOperationName(operation.name);
      setValues(initialValues(operation.parameters_schema));
      setErrors({});
    }
  }, [operation]);

  const selectedImage = images.data?.items.find((i) => i.id === imageId);

  const run = async (event: FormEvent) => {
    event.preventDefault();
    if (!operation || !imageId) return;
    const built = buildParameters(fields, values);
    setErrors(built.errors);
    if (Object.keys(built.errors).length) return;
    setRunning(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.runAttack(category, imageId, operation.name, built.parameters));
      setHistoryNonce((n) => n + 1);
    } catch (err) {
      if (err instanceof ApiError && Array.isArray(err.details.errors)) {
        const fieldErrors: Record<string, string> = {};
        for (const e of err.details.errors as { loc: unknown[]; msg: string }[]) {
          const key = typeof e.loc[0] === "string" ? e.loc[0] : "_form";
          fieldErrors[key] = e.msg;
        }
        setErrors(fieldErrors);
      }
      setError(err instanceof Error ? err : new Error(String(err)));
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Offensive laboratory"
        description="Simulate controlled tampering on a copy of a registered image. The registered original is never modified; every run is recorded as an experiment and its output stored as a new version."
      />
      {(images.error || catalog.error) && <ErrorAlert error={(images.error ?? catalog.error)!} />}
      {(images.loading || catalog.loading) && <Spinner />}

      {images.data && images.data.items.length === 0 && (
        <EmptyState>
          No registered images yet. <Link to="/register" className="text-teal-700 hover:underline">Register one first.</Link>
        </EmptyState>
      )}

      {images.data && images.data.items.length > 0 && catalog.data && (
        <div className="grid gap-6 xl:grid-cols-2">
          <Card title="1. Configure the attack">
            <form onSubmit={run} className="space-y-5">
              <div>
                <label htmlFor="lab-image" className="mb-1 block text-sm font-medium text-slate-700">Target image</label>
                <ImageSelect
                  id="lab-image"
                  images={images.data.items}
                  value={imageId}
                  onChange={(id) => {
                    setResult(null);
                    setParams(id ? { image: id } : {});
                  }}
                />
              </div>
              {selectedImage && (
                <img src={api.imageContentUrl(selectedImage.id)} alt="Selected original" className="max-h-40 rounded border border-slate-200 bg-slate-100 object-contain" />
              )}

              <div>
                <p className="mb-1 text-sm font-medium text-slate-700">Attack category</p>
                <div className="flex flex-wrap gap-2" role="tablist" aria-label="Attack category">
                  {catalog.data.categories.map((c) => (
                    <button
                      key={c.category}
                      type="button"
                      role="tab"
                      aria-selected={c.category === category}
                      onClick={() => {
                        setCategory(c.category);
                        setOperationName("");
                      }}
                      className={`rounded-md px-3 py-1.5 text-sm ${
                        c.category === category ? "bg-slate-900 text-white" : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      {c.title}
                    </button>
                  ))}
                </div>
              </div>

              {categoryInfo && (
                <div>
                  <label htmlFor="lab-operation" className="mb-1 block text-sm font-medium text-slate-700">Operation</label>
                  <select id="lab-operation" className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm" value={operation?.name ?? ""} onChange={(e) => setOperationName(e.target.value)}>
                    {categoryInfo.operations.map((o) => (
                      <option key={o.name} value={o.name}>{o.title}</option>
                    ))}
                  </select>
                  {operation && (
                    <p className="mt-1 flex gap-1 text-xs text-slate-500">
                      <Info className="h-3.5 w-3.5 shrink-0" />
                      {operation.description} {operation.reencodes_pixels ? "The image is decoded and re-encoded." : "Pixel data is not re-encoded."}
                    </p>
                  )}
                </div>
              )}

              {operation && (
                <ParamForm
                  fields={fields}
                  values={values}
                  errors={errors}
                  images={images.data.items}
                  currentImageId={imageId}
                  onChange={(name, value) => setValues((v) => ({ ...v, [name]: value }))}
                />
              )}
              {category === "metadata" && !catalog.data.exiftool_available && (
                <InfoNote>ExifTool is not installed: metadata attacks work for JPEG and PNG; WebP and TIFF will be recorded as failed.</InfoNote>
              )}
              {errors._form && <p className="text-sm font-medium text-red-700">{errors._form}</p>}

              <button type="submit" disabled={!imageId || running} className={buttonClass("danger")}>
                <FlaskConical className="h-4 w-4" />
                {running ? "Running…" : "Run attack on a copy"}
              </button>
            </form>
          </Card>

          <Card title="2. Result">
            {running && <Spinner label="Executing attack and checking the output…" />}
            {error && !running && <ErrorAlert error={error} title="Attack not executed" />}
            {!running && !error && !result && <EmptyState>Run an attack to see the before-and-after fingerprints.</EmptyState>}
            {result && !running && <ExperimentResult experiment={result} />}
          </Card>
        </div>
      )}

      {imageId && (
        <Card title="Experiment history for this image">
          {history.loading && <Spinner />}
          {history.error && <ErrorAlert error={history.error} />}
          {history.data && history.data.items.length === 0 && <EmptyState>No experiments yet.</EmptyState>}
          {history.data && history.data.items.length > 0 && <ExperimentTable items={history.data.items} />}
        </Card>
      )}
    </div>
  );
}
