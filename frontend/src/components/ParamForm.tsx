import type { FormField, FormValues } from "../lib/schemaForm";
import type { ImageSummary } from "../types/api";
import { ImageSelect } from "./ImageSelect";
import { inputClass } from "./ui";

interface Props {
  fields: FormField[];
  values: FormValues;
  errors: Record<string, string>;
  onChange: (name: string, value: string | boolean) => void;
  images: ImageSummary[];
  currentImageId: string;
}

function rangeHint(field: FormField): string | null {
  if (field.min === undefined && field.max === undefined) return null;
  const lo = field.min !== undefined ? `${field.exclusiveMin ? ">" : "≥"} ${field.min}` : null;
  const hi = field.max !== undefined && field.max < 1e15 ? `${field.exclusiveMax ? "<" : "≤"} ${field.max}` : null;
  return [lo, hi].filter(Boolean).join(", ");
}

export function ParamForm({ fields, values, errors, onChange, images, currentImageId }: Props) {
  if (fields.length === 0) return <p className="text-sm text-stone-600">This operation has no parameters.</p>;
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {fields.map((field) => {
        const id = `param-${field.name}`;
        const value = values[field.name];
        const error = errors[field.name];
        const hint = [field.description, rangeHint(field), !field.required && field.nullable ? "optional" : null]
          .filter(Boolean)
          .join(" · ");
        const wide = field.kind === "json" || field.kind === "image";
        return (
          <div key={field.name} className={wide ? "sm:col-span-2" : ""}>
            {field.kind === "boolean" ? (
              <label htmlFor={id} className="flex items-center gap-2 pt-6 text-sm text-stone-700">
                <input id={id} type="checkbox" checked={value === true} onChange={(e) => onChange(field.name, e.target.checked)} />
                {field.label}
              </label>
            ) : (
              <>
                <label htmlFor={id} className="mb-1 block text-sm font-medium text-stone-700">
                  {field.label}
                  {field.required && <span className="text-danger-600"> *</span>}
                </label>
                {field.kind === "select" && (
                  <select id={id} className={inputClass} value={String(value ?? "")} onChange={(e) => onChange(field.name, e.target.value)}>
                    {(!field.required || value === "") && <option value="">{field.required ? "Choose…" : "Default"}</option>}
                    {field.options?.map((o) => (
                      <option key={o} value={o}>
                        {o}
                      </option>
                    ))}
                  </select>
                )}
                {(field.kind === "integer" || field.kind === "number") && (
                  <input
                    id={id}
                    type="number"
                    step={field.kind === "integer" ? 1 : "any"}
                    className={inputClass}
                    value={String(value ?? "")}
                    placeholder={field.required ? "" : "default"}
                    onChange={(e) => onChange(field.name, e.target.value)}
                  />
                )}
                {field.kind === "text" && (
                  <input id={id} type="text" maxLength={field.maxLength} className={inputClass} value={String(value ?? "")} onChange={(e) => onChange(field.name, e.target.value)} />
                )}
                {field.kind === "datetime" && (
                  <input id={id} type="datetime-local" className={inputClass} value={String(value ?? "")} onChange={(e) => onChange(field.name, e.target.value)} />
                )}
                {field.kind === "color" && (
                  <div className="flex items-center gap-2">
                    <input id={id} type="color" className="h-9 w-14 rounded border border-stone-300" value={String(value)} onChange={(e) => onChange(field.name, e.target.value)} />
                    <code className="font-mono text-xs text-stone-700">{String(value)}</code>
                  </div>
                )}
                {field.kind === "image" && (
                  <ImageSelect id={id} images={images} value={String(value ?? "")} excludeId={currentImageId} onChange={(v) => onChange(field.name, v)} placeholder="Choose another registered image" />
                )}
                {field.kind === "json" && (
                  <textarea id={id} rows={4} className={`${inputClass} font-mono text-xs`} value={String(value ?? "")} onChange={(e) => onChange(field.name, e.target.value)} />
                )}
              </>
            )}
            {hint && (
              <p className="mt-1 text-xs text-stone-600">
                {field.kind === "datetime" && !/UTC/.test(hint) ? `${hint} · interpreted as UTC` : hint}
              </p>
            )}
            {error && <p className="mt-1 text-xs font-medium text-danger-700">{error}</p>}
          </div>
        );
      })}
    </div>
  );
}
