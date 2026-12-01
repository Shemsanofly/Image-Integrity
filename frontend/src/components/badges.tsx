import { AlertTriangle, Ban, CheckCircle2, FileWarning, HelpCircle, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import type { Classification, ExecutionStatus } from "../types/api";

// Colour is never the only carrier of meaning: every badge has an icon and a text label.
const CLASSIFICATION_STYLE: Record<Classification, { cls: string; icon: typeof CheckCircle2; label: string }> = {
  AUTHENTIC: { cls: "bg-teal-50 text-teal-800 ring-teal-200", icon: ShieldCheck, label: "Authentic" },
  MODIFIED: { cls: "bg-red-50 text-red-800 ring-red-200", icon: ShieldAlert, label: "Modified" },
  UNKNOWN: { cls: "bg-slate-100 text-slate-700 ring-slate-200", icon: HelpCircle, label: "Unknown" },
  REFERENCE_UNTRUSTED: { cls: "bg-amber-50 text-amber-800 ring-amber-200", icon: AlertTriangle, label: "Reference untrusted" },
  INVALID_FILE: { cls: "bg-violet-50 text-violet-800 ring-violet-200", icon: FileWarning, label: "Invalid file" },
};

export function ClassificationBadge({ value, large = false }: { value: Classification; large?: boolean }) {
  const style = CLASSIFICATION_STYLE[value] ?? CLASSIFICATION_STYLE.UNKNOWN;
  const Icon = style.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md font-semibold ring-1 ring-inset ${style.cls} ${
        large ? "px-3 py-1.5 text-base" : "px-2 py-0.5 text-xs"
      }`}
      data-classification={value}
    >
      <Icon className={large ? "h-5 w-5" : "h-3.5 w-3.5"} aria-hidden />
      {large ? value : style.label}
    </span>
  );
}

const STATUS_STYLE: Record<ExecutionStatus, { cls: string; icon: typeof CheckCircle2; label: string }> = {
  SUCCESS: { cls: "bg-teal-50 text-teal-800 ring-teal-200", icon: CheckCircle2, label: "Success" },
  CORRUPTED_OUTPUT: { cls: "bg-violet-50 text-violet-800 ring-violet-200", icon: Ban, label: "Corrupted output" },
  FAILED: { cls: "bg-red-50 text-red-800 ring-red-200", icon: XCircle, label: "Failed" },
};

export function StatusBadge({ value }: { value: ExecutionStatus }) {
  const style = STATUS_STYLE[value] ?? STATUS_STYLE.FAILED;
  const Icon = style.icon;
  return (
    <span className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ${style.cls}`}>
      <Icon className="h-3.5 w-3.5" aria-hidden />
      {style.label}
    </span>
  );
}

export function SignatureBadge({ value }: { value: string }) {
  if (value === "VALID")
    return <span className="inline-flex items-center gap-1 text-sm text-teal-700"><ShieldCheck className="h-4 w-4" /> Valid signature</span>;
  if (value === "INVALID")
    return <span className="inline-flex items-center gap-1 text-sm text-red-700"><ShieldAlert className="h-4 w-4" /> Invalid signature</span>;
  return <span className="inline-flex items-center gap-1 text-sm text-slate-500"><HelpCircle className="h-4 w-4" /> Not checked</span>;
}
