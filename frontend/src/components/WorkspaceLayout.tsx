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

export function RoleBanner() {
  const { me } = useSession();
  if (!me || me.roles_enforced) return null;
  return (
    <div role="note" className="mb-6 flex gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
      <Lock className="mt-0.5 h-4 w-4 shrink-0" />
      <p>
        <strong>Local lab mode:</strong> attacker and defender are separated in the interface only. To have the server
        enforce the roles, set <code className="font-mono">IIS_ATTACKER_TOKEN</code> and{" "}
        <code className="font-mono">IIS_DEFENDER_TOKEN</code> (see README) and enter a token in{" "}
        <Link to="/settings" className="underline">Settings</Link>.
      </p>
    </div>
  );
}

export function WorkspaceLayout({ workspace, children }: { workspace: Workspace; children: ReactNode }) {
  const { me } = useSession();
  const Icon = workspace.id === "attacker" ? Swords : ShieldCheck;
  return (
    <div className="flex min-h-screen flex-col md:flex-row" data-workspace={workspace.id}>
      <aside className={`flex shrink-0 flex-col text-slate-100 md:w-64 ${workspace.theme.sidebar}`}>
        <div className="flex items-center gap-2 px-5 py-5">
          <Icon className={`h-6 w-6 ${workspace.theme.accent}`} />
          <div>
            <p className="text-sm font-semibold leading-tight">{workspace.title}</p>
            <p className="text-xs text-slate-300/80">{workspace.subtitle}</p>
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-2 md:flex-col md:overflow-visible md:pb-0" aria-label={workspace.title}>
          {workspace.nav.map(({ to, label, icon, end }) => {
            const NavIcon = ICONS[icon as keyof typeof ICONS] ?? LayoutDashboard;
            return (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  `flex shrink-0 items-center gap-3 rounded-md px-3 py-2 text-sm ${
                    isActive ? workspace.theme.activeNav : "text-slate-300 hover:bg-white/10 hover:text-white"
                  }`
                }
              >
                <NavIcon className="h-4 w-4" />
                {label}
              </NavLink>
            );
          })}
          <NavLink to="/settings" className="flex shrink-0 items-center gap-3 rounded-md px-3 py-2 text-sm text-slate-300 hover:bg-white/10 hover:text-white">
            <Settings className="h-4 w-4" /> Settings
          </NavLink>
        </nav>
        <div className="mt-auto hidden space-y-3 px-5 py-5 text-xs text-slate-300/80 md:block">
          <p>
            Signed in as <span className="font-medium text-white">{roleLabel(me)}</span>
          </p>
          <Link to="/" className="inline-flex items-center gap-1 text-slate-200 hover:underline">
            <ArrowLeftRight className="h-3.5 w-3.5" /> Switch workspace
          </Link>
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-6 md:px-10 md:py-8">
        <RoleBanner />
        {children}
      </main>
    </div>
  );
}

/** Neutral frame for pages shared by all roles (start page, settings). */
export function SharedLayout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between bg-slate-900 px-6 py-4 text-slate-100">
        <Link to="/" className="flex items-center gap-2">
          <ShieldCheck className="h-6 w-6 text-teal-400" />
          <span className="text-sm font-semibold">Image Integrity</span>
          <span className="hidden text-xs text-slate-400 sm:inline">Offensive &amp; Defensive Security Lab</span>
        </Link>
        <Link to="/settings" className="inline-flex items-center gap-1 text-sm text-slate-300 hover:text-white">
          <Settings className="h-4 w-4" /> Settings
        </Link>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8 md:px-8">{children}</main>
    </div>
  );
}
