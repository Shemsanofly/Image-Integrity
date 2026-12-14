import { ArrowRight, Lock } from "lucide-react";
import { Link } from "react-router-dom";
import { ErrorAlert, Spinner } from "../components/ui";
import { RoleBanner } from "../components/WorkspaceLayout";
import { useSession } from "../session";
import { canEnter, roleLabel, WORKSPACES, type WorkspaceId } from "../workspaces";

const ORDER: WorkspaceId[] = ["attacker", "defender", "overview"];

/**
 * The start page is a ruled list, not a row of identical cards. Each row carries its side's accent through
 * data-workspace, so the same colour rules apply here as inside the workspace.
 */
export default function LandingPage() {
  const { me, loading, error } = useSession();
  return (
    <div className="space-y-10">
      <header className="max-w-3xl space-y-4">
        <p className="text-xs font-medium uppercase tracking-wider text-stone-600">Exercise start</p>
        <h1 className="font-serif text-4xl font-semibold tracking-tight text-stone-900">Choose your workspace</h1>
        <p className="text-[1.02rem] leading-relaxed text-stone-700">
          The attacker and the defender work in separate workspaces. The attacker tampers with copies of registered
          images; the defender sees only the files handed over and must decide, from signed references, whether each is
          authentic. Integrity here means byte-for-byte identity, not safety or truthfulness.
        </p>
        {me && (
          <p className="text-sm text-stone-700">
            Signed in as <strong className="font-medium text-stone-900" data-testid="role-label">{roleLabel(me)}</strong>
          </p>
        )}
      </header>

      <RoleBanner />
      {loading && !me && <Spinner />}
      {error && <ErrorAlert error={error} title="Cannot reach the backend" />}

      {me && (
        <ol className="divide-y divide-stone-200 border-y border-stone-200">
          {ORDER.map((id, index) => {
            const ws = WORKSPACES[id];
            const allowed = canEnter(me, id);
            const row = (
              <div className="grid gap-4 py-6 md:grid-cols-[3rem_1fr_auto] md:items-start md:gap-6">
                <span className="font-serif text-lg tabular-nums text-stone-500" aria-hidden>
                  {String(index + 1).padStart(2, "0")}
                </span>
                <div className="min-w-0">
                  <p className="font-serif text-xl font-semibold text-stone-900">{ws.title}</p>
                  <p className="mt-1 text-xs uppercase tracking-wider text-stone-600">{ws.subtitle}</p>
                  <p className="mt-3 max-w-2xl text-sm leading-relaxed text-stone-700">{ws.description}</p>
                </div>
                <p className="inline-flex items-center gap-1.5 text-sm font-medium md:pt-1">
                  {allowed ? (
                    <span className="inline-flex items-center gap-1.5 text-accent-text">
                      Enter <ArrowRight className="h-4 w-4" aria-hidden />
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 text-stone-600">
                      <Lock className="h-4 w-4" aria-hidden /> Not available to your role
                    </span>
                  )}
                </p>
              </div>
            );
            return (
              <li key={id} data-workspace={id} className="border-l-4 border-accent pl-5 md:pl-6">
                {allowed ? (
                  <Link to={ws.base} data-testid={`enter-${id}`} className="block rounded-sm transition-colors hover:bg-stone-100">
                    {row}
                  </Link>
                ) : (
                  <div data-testid={`locked-${id}`} aria-disabled="true" className="opacity-80">
                    {row}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      )}

      {me && !me.authenticated && (
        <p className="text-sm text-stone-700">
          The server requires a role token. Enter the attacker, defender or admin token in{" "}
          <Link to="/settings" className="font-medium text-accent-text hover:underline">Settings</Link>.
        </p>
      )}
    </div>
  );
}
