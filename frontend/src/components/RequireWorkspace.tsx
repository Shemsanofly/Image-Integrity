import { Lock } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useSession } from "../session";
import { canEnter, roleLabel, WORKSPACES, type WorkspaceId } from "../workspaces";
import { ErrorAlert, Spinner } from "./ui";
import { SharedLayout, WorkspaceLayout } from "./WorkspaceLayout";

/** Renders a workspace page only if the session's role may use that workspace. */
export function RequireWorkspace({ id, children }: { id: WorkspaceId; children: ReactNode }) {
  const { me, loading, error } = useSession();
  const workspace = WORKSPACES[id];
  if (loading && !me) return <SharedLayout><Spinner /></SharedLayout>;
  if (error) return <SharedLayout><ErrorAlert error={error} title="Cannot reach the backend" /></SharedLayout>;
  if (!canEnter(me, id)) {
    return (
      <SharedLayout>
        <div className="mx-auto max-w-lg rounded-lg border border-slate-200 bg-white p-6 text-center shadow-sm" data-testid="not-permitted">
          <Lock className="mx-auto h-8 w-8 text-slate-400" />
          <h1 className="mt-3 text-lg font-semibold">{workspace.title} is not available</h1>
          <p className="mt-2 text-sm text-slate-600">
            You are signed in as <strong>{roleLabel(me)}</strong>. The server only allows this workspace for{" "}
            {id === "attacker" ? "the attacker role" : id === "defender" ? "the defender role" : "the admin role"}.
          </p>
          <div className="mt-4 flex justify-center gap-4 text-sm">
            <Link to="/" className="text-teal-700 hover:underline">Choose another workspace</Link>
            <Link to="/settings" className="text-teal-700 hover:underline">Change token</Link>
          </div>
        </div>
      </SharedLayout>
    );
  }
  return <WorkspaceLayout workspace={workspace}>{children}</WorkspaceLayout>;
}
