import { ArrowRight, BarChart3, Lock, ShieldCheck, Swords } from "lucide-react";
import { Link } from "react-router-dom";
import { ErrorAlert, Spinner } from "../components/ui";
import { RoleBanner } from "../components/WorkspaceLayout";
import { useSession } from "../session";
import { canEnter, roleLabel, WORKSPACES, type WorkspaceId } from "../workspaces";

const ICON = { attacker: Swords, defender: ShieldCheck, overview: BarChart3 } as const;
const CARD = {
  attacker: "border-rose-200 hover:border-rose-400",
  defender: "border-teal-200 hover:border-teal-400",
  overview: "border-indigo-200 hover:border-indigo-400",
} as const;
const ICON_COLOR = { attacker: "text-rose-700", defender: "text-teal-700", overview: "text-indigo-700" } as const;

export default function LandingPage() {
  const { me, loading, error } = useSession();
  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">Choose your workspace</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-600">
          The attacker and the defender work in separate workspaces. The attacker tampers with copies of registered
          images; the defender only sees the files handed over and must decide, from signed references, whether each is
          authentic. Integrity here means byte-for-byte identity, not safety or truthfulness.
        </p>
        {me && <p className="mt-2 text-sm text-slate-700">Signed in as <strong data-testid="role-label">{roleLabel(me)}</strong></p>}
      </div>
      <RoleBanner />
      {loading && !me && <Spinner />}
      {error && <ErrorAlert error={error} title="Cannot reach the backend" />}
      {me && (
        <div className="grid gap-6 md:grid-cols-3">
          {(["attacker", "defender", "overview"] as WorkspaceId[]).map((id) => {
            const ws = WORKSPACES[id];
            const Icon = ICON[id];
            const allowed = canEnter(me, id);
            const body = (
              <>
                <Icon className={`h-8 w-8 ${allowed ? ICON_COLOR[id] : "text-slate-300"}`} />
                <h2 className="mt-3 text-lg font-semibold text-slate-900">{ws.title}</h2>
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{ws.subtitle}</p>
                <p className="mt-3 text-sm text-slate-600">{ws.description}</p>
                <p className="mt-4 inline-flex items-center gap-1 text-sm font-medium">
                  {allowed ? (
                    <span className="inline-flex items-center gap-1 text-slate-900">Enter <ArrowRight className="h-4 w-4" /></span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-slate-400"><Lock className="h-4 w-4" /> Not available to your role</span>
                  )}
                </p>
              </>
            );
            return allowed ? (
              <Link key={id} to={ws.base} data-testid={`enter-${id}`} className={`block rounded-lg border-2 bg-white p-6 shadow-sm transition-colors ${CARD[id]}`}>
                {body}
              </Link>
            ) : (
              <div key={id} data-testid={`locked-${id}`} aria-disabled="true" className="rounded-lg border-2 border-slate-200 bg-slate-50 p-6">
                {body}
              </div>
            );
          })}
        </div>
      )}
      {me && !me.authenticated && (
        <p className="text-sm text-slate-600">
          The server requires a role token. Enter the attacker, defender or admin token in{" "}
          <Link to="/settings" className="text-teal-700 hover:underline">Settings</Link>.
        </p>
      )}
    </div>
  );
}
