import { AlertTriangle, Check, Copy, Info } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../services/api";

/** A bordered section. Hairlines instead of shadows; the title is set in the serif, like a report heading. */
export function Card({ title, actions, children }: { title?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-sm border border-stone-200 bg-white">
      {(title || actions) && (
        <header className="flex items-center justify-between gap-4 border-b border-stone-200 px-5 py-3">
          <h2 className="font-serif text-base font-semibold text-stone-900">{title}</h2>
          {actions}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function PageHeader({ title, description }: { title: string; description?: ReactNode }) {
  return (
    <div className="mb-8 border-b border-stone-200 pb-5">
      <h1 className="font-serif text-3xl font-semibold tracking-tight text-stone-900">{title}</h1>
      {description && <p className="mt-2 max-w-3xl text-[0.95rem] leading-relaxed text-stone-600">{description}</p>}
    </div>
  );
}

export function DetailList({ items }: { items: Array<[string, ReactNode]> }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-[max-content_1fr]">
      {items.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-xs font-medium uppercase tracking-wider text-stone-600 sm:pt-0.5">{label}</dt>
          <dd className="min-w-0 break-words text-sm text-stone-900">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function CopyButton({ value, label = "Copy" }: { value: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable: ignore */
    }
  };
  return (
    <button
      type="button"
      onClick={copy}
      title={label}
      aria-label={label}
      className="inline-flex shrink-0 items-center rounded-sm p-1 text-stone-600 hover:bg-stone-100 hover:text-stone-900"
    >
      {copied ? <Check className="h-4 w-4 text-ok-700" aria-hidden /> : <Copy className="h-4 w-4" aria-hidden />}
    </button>
  );
}

export function HashValue({ value }: { value: string }) {
  return (
    <span className="flex items-start gap-1">
      <code className="break-all font-mono text-xs leading-5 text-stone-800">{value}</code>
      <CopyButton value={value} label="Copy SHA-256" />
    </span>
  );
}

export function ErrorAlert({ error, title = "Request failed" }: { error: Error; title?: string }) {
  const code = error instanceof ApiError ? error.code : null;
  return (
    <div role="alert" className="flex gap-3 rounded-sm border border-danger-200 bg-danger-50 p-4 text-sm text-danger-800">
      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
      <div>
        <p className="font-medium">
          {title}
          {code && <span className="ml-2 font-mono text-xs text-danger-700">[{code}]</span>}
        </p>
        <p className="mt-1">{error.message}</p>
      </div>
    </div>
  );
}

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return (
    <p className="flex items-center gap-2 text-sm text-stone-600" role="status">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-stone-300 border-t-accent-text" aria-hidden />
      {label}
    </p>
  );
}

// --- buttons and fields -------------------------------------------------------------------------------------

const BUTTON_BASE =
  "inline-flex items-center justify-center gap-2 rounded-sm px-4 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50";

/** The primary action takes the accent of the workspace it appears in (red, blue or ochre). */
export function buttonClass(variant: "primary" | "secondary" | "danger" = "primary"): string {
  const variants = {
    primary: "bg-accent text-accent-ink hover:bg-accent-strong",
    secondary: "border border-stone-300 bg-white text-stone-900 hover:bg-stone-50",
    danger: "bg-danger-700 text-white hover:bg-danger-800",
  };
  return `${BUTTON_BASE} ${variants[variant]}`;
}

export const inputClass =
  "w-full rounded-sm border border-stone-300 bg-white px-3 py-2 text-sm placeholder:text-stone-500 focus:border-accent-text focus:outline-none focus:ring-1 focus:ring-accent-text";

/** One figure. Use inside a StatGrid so the figures share a single ruled strip. */
export function StatCard({ label, value, hint, icon }: { label: string; value: ReactNode; hint?: string; icon?: ReactNode }) {
  return (
    <div className="min-w-0 p-5">
      <p className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-stone-600">
        {icon}
        {label}
      </p>
      <p className="mt-2 font-serif text-3xl font-semibold tabular-nums text-stone-900">{value}</p>
      {hint && <p className="mt-1 text-xs text-stone-600">{hint}</p>}
    </div>
  );
}

/** Figures in one ruled strip, separated by hairlines rather than separate cards. */
export function StatGrid({ children, cols = 4 }: { children: ReactNode; cols?: 3 | 4 }) {
  const lg = cols === 3 ? "lg:grid-cols-3" : "lg:grid-cols-4";
  return (
    <div
      className={`grid grid-cols-2 divide-x divide-y divide-stone-200 overflow-hidden rounded-sm border border-stone-200 bg-white ${lg} lg:divide-y-0`}
    >
      {children}
    </div>
  );
}

/**
 * Says what is empty and what to do next. Pass `action` (a link or button) so an empty screen is never a dead end.
 */
export function EmptyState({
  children,
  action,
}: {
  children: ReactNode;
  action?: { to: string; label: string };
}) {
  return (
    <div className="flex flex-col items-start gap-3 py-2 sm:flex-row sm:items-center sm:justify-between">
      <p className="text-sm text-stone-600">{children}</p>
      {action && (
        <Link to={action.to} className="text-sm font-medium text-accent-text hover:underline">
          {action.label} →
        </Link>
      )}
    </div>
  );
}

export function InfoNote({ children }: { children: ReactNode }) {
  return (
    <div className="flex gap-3 border-l-2 border-stone-400 bg-stone-100 px-4 py-3 text-xs leading-relaxed text-stone-700">
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-stone-600" aria-hidden />
      <div>{children}</div>
    </div>
  );
}
