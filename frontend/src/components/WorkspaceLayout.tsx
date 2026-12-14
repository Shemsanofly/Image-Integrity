import {
  ArrowLeftRight, FileBarChart, FlaskConical, History, Images, LayoutDashboard, Lock, Settings, ShieldCheck,
  ShieldQuestion, Swords, Target, Upload,
} from "lucide-react";
import type { ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { useSession } from "../session";
import { roleLabel, type Workspace } from "../workspaces";

const ICONS = {
  dashboard: LayoutDashboard, targets: Target, lab: FlaskConical, history: History, register: Upload,
  images: Images, verify: ShieldQuestion, reports: FileBarChart,
} as const;

/** Shown once, on the start page and in Settings: the honest statement about local-lab mode. */
export function RoleBanner() {
  const { me } = useSession();
  if (!me || me.roles_enforced) return null;
  return (
    <div role="note" className="flex gap-3 border-l-2 border-stone-500 bg-stone-100 px-4 py-3 text-sm leading-relaxed text-stone-800">
      <Lock className="mt-0.5 h-4 w-4 shrink-0 text-stone-600" aria-hidden />
      <p>
        <strong className="font-medium">Local lab mode.</strong> Attacker and defender are separated in the interface
        only. To have the server enforce the roles, set <code className="font-mono text-[0.85em]">IIS_ATTACKER_TOKEN</code>{" "}
        and <code className="font-mono text-[0.85em]">IIS_DEFENDER_TOKEN</code> (see README) and enter a token in{" "}
        <Link to="/settings" className="font-medium text-accent-text underline underline-offset-2">Settings</Link>.
      </p>
    </div>
  );
}

/** A short, permanent status line in the sidebar, so the lab mode is never hidden without being stated. */
function SessionStatus() {
  const { me } = useSession();
  const enforced = Boolean(me?.roles_enforced);
  return (
    <p className="flex items-start gap-2 text-xs leading-snug text-side-muted">
      <span
        aria-hidden
        className={`mt-1 inline-block h-2 w-2 shrink-0 rounded-full ${enforced ? "bg-ok-200" : "border border-side-text"}`}
      />
      <span>
        Signed in as <span className="font-medium text-white">{roleLabel(me)}</span>
        {!enforced && <span className="block">Roles are not enforced by the server.</span>}
      </span>
    </p>
  );
}

const NAV_ITEM =
  "flex shrink-0 items-center gap-3 whitespace-nowrap border-l-2 px-3 py-2 text-sm transition-colors";
const NAV_ACTIVE = "border-side-text bg-white/10 font-medium text-white";
const NAV_IDLE = "border-transparent text-side-muted hover:bg-white/5 hover:text-white";

export function WorkspaceLayout({ workspace, children }: { workspace: Workspace; children: ReactNode }) {
  const Icon = workspace.id === "attacker" ? Swords : ShieldCheck;
  return (
    <div className="flex min-h-screen flex-col md:flex-row" data-workspace={workspace.id}>
      <aside className="flex shrink-0 flex-col bg-side text-stone-100 md:sticky md:top-0 md:h-screen md:w-64">
        <div className="flex items-start gap-3 px-5 pb-5 pt-6">
          <Icon className="mt-0.5 h-5 w-5 shrink-0 text-side-text" aria-hidden />
          <div>
            <p className="font-serif text-base font-semibold leading-tight text-white">{workspace.title}</p>
            <p className="mt-1 text-xs uppercase tracking-wider text-side-muted">{workspace.subtitle}</p>
          </div>
        </div>
        <nav
          className="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-1 md:flex-col md:overflow-visible md:pb-0"
          aria-label={workspace.title}
        >
          {workspace.nav.map(({ to, label, icon, end }) => {
            const NavIcon = ICONS[icon as keyof typeof ICONS] ?? LayoutDashboard;
            return (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) => `${NAV_ITEM} ${isActive ? NAV_ACTIVE : NAV_IDLE}`}
              >
                <NavIcon className="h-4 w-4" aria-hidden />
                {label}
              </NavLink>
            );
          })}
          <NavLink to="/settings" className={({ isActive }) => `${NAV_ITEM} ${isActive ? NAV_ACTIVE : NAV_IDLE}`}>
            <Settings className="h-4 w-4" aria-hidden /> Settings
          </NavLink>
        </nav>
        <div className="hidden space-y-4 border-t border-white/10 px-5 py-5 md:block">
          <SessionStatus />
          <Link to="/" className="inline-flex items-center gap-1.5 text-sm text-side-text hover:text-white hover:underline">
            <ArrowLeftRight className="h-3.5 w-3.5" aria-hidden /> Switch workspace
          </Link>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-5 py-8 md:px-12 md:py-10">
        <div className="mx-auto max-w-5xl">{children}</div>
      </main>
    </div>
  );
}

/** Neutral frame for pages shared by all roles (start page, settings). */
export function SharedLayout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b border-stone-200 bg-white px-6 py-4">
        <Link to="/" className="flex items-center gap-3">
          <ShieldCheck className="h-5 w-5 text-stone-900" aria-hidden />
          <span className="font-serif text-base font-semibold text-stone-900">Image Integrity</span>
          <span className="hidden text-xs uppercase tracking-wider text-stone-600 sm:inline">
            Offensive and defensive lab
          </span>
        </Link>
        <Link to="/settings" className="inline-flex items-center gap-1.5 text-sm text-stone-700 hover:text-stone-900 hover:underline">
          <Settings className="h-4 w-4" aria-hidden /> Settings
        </Link>
      </header>
      <main className="mx-auto max-w-5xl px-5 py-10 md:px-8 md:py-14">{children}</main>
    </div>
  );
}
