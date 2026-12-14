import { AlertTriangle, Ban, CheckCircle2, FileWarning, HelpCircle, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import type { Classification, ExecutionStatus } from "../types/api";

// Colour is never the only carrier of meaning: every badge has an icon and a text label.
// Families: ok (verified), rust (changed), plum (cannot be trusted), danger (failed), stone (no verdict).
const CLASSIFICATION_STYLE: Record<Classification, { cls: string; icon: typeof CheckCircle2; label: string }> = {
  AUTHENTIC: { cls: "bg-ok-50 text-ok-800 ring-ok-200", icon: ShieldCheck, label: "Authentic" },
  MODIFIED: { cls: "bg-rust-50 text-rust-800 ring-rust-200", icon: ShieldAlert, label: "Modified" },
  UNKNOWN: { cls: "bg-stone-100 text-stone-800 ring-stone-300", icon: HelpCircle, label: "Unknown" },
  REFERENCE_UNTRUSTED: { cls: "bg-plum-50 text-plum-800 ring-plum-200", icon: AlertTriangle, label: "Reference untrusted" },
  INVALID_FILE: { cls: "bg-stone-200 text-stone-900 ring-stone-400", icon: FileWarning, label: "Invalid file" },
};

export function ClassificationBadge({ value, large = false }: { value: Classification; large?: boolean }) {
  const style = CLASSIFICATION_STYLE[value] ?? CLASSIFICATION_STYLE.UNKNOWN;
  const Icon = style.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm font-medium ring-1 ring-inset ${style.cls} ${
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
  SUCCESS: { cls: "bg-ok-50 text-ok-800 ring-ok-200", icon: CheckCircle2, label: "Success" },
  CORRUPTED_OUTPUT: { cls: "bg-plum-50 text-plum-800 ring-plum-200", icon: Ban, label: "Corrupted output" },
  FAILED: { cls: "bg-danger-50 text-danger-800 ring-danger-200", icon: XCircle, label: "Failed" },
};

export function StatusBadge({ value }: { value: ExecutionStatus }) {
  const style = STATUS_STYLE[value] ?? STATUS_STYLE.FAILED;
  const Icon = style.icon;
  return (
    <span className={`inline-flex items-center gap-1 rounded-sm px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${style.cls}`}>
      <Icon className="h-3.5 w-3.5" aria-hidden />
      {style.label}
    </span>
  );
}

export function SignatureBadge({ value }: { value: string }) {
  if (value === "VALID")
    return (
      <span className="inline-flex items-center gap-1 text-sm text-ok-800">
        <ShieldCheck className="h-4 w-4" aria-hidden /> Valid signature
      </span>
    );
  if (value === "INVALID")
    return (
      <span className="inline-flex items-center gap-1 text-sm text-danger-700">
        <ShieldAlert className="h-4 w-4" aria-hidden /> Invalid signature
      </span>
    );
  return (
    <span className="inline-flex items-center gap-1 text-sm text-stone-600">
      <HelpCircle className="h-4 w-4" aria-hidden /> Not checked
    </span>
  );
}

const CLASSIFICATION_ORDER: Classification[] = ["AUTHENTIC", "MODIFIED", "UNKNOWN", "REFERENCE_UNTRUSTED", "INVALID_FILE"];

const CLASSIFICATION_MEANING: Record<Classification, string> = {
  AUTHENTIC: "Bytes identical to a signed, registered reference.",
  MODIFIED: "Differs from the expected registered original.",
  UNKNOWN: "No expected image was named, so nothing was linked.",
  REFERENCE_UNTRUSTED: "The reference record fails its signature check.",
  INVALID_FILE: "Not a supported image. Recorded, never judged.",
};

/** The five verdicts as one ledger: badge, what the verdict means, and the count. Replaces a grid of tiles. */
export function ClassificationLedger({ counts }: { counts: Partial<Record<Classification, number>> }) {
  return (
    <ul className="divide-y divide-stone-200">
      {CLASSIFICATION_ORDER.map((c) => (
        <li key={c} className="grid grid-cols-[auto_1fr_auto] items-center gap-4 py-3">
          <ClassificationBadge value={c} />
          <p className="text-sm text-stone-700">{CLASSIFICATION_MEANING[c]}</p>
          <p className="font-serif text-2xl font-semibold tabular-nums text-stone-900" data-testid={`count-${c}`}>
            {counts[c] ?? 0}
          </p>
        </li>
      ))}
    </ul>
  );
}
