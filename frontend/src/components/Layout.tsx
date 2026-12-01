import { FileBarChart, FlaskConical, Images, LayoutDashboard, Settings, ShieldCheck, ShieldQuestion, Upload } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/register", label: "Register Image", icon: Upload },
  { to: "/images", label: "Registered Images", icon: Images },
  { to: "/lab", label: "Offensive Lab", icon: FlaskConical },
  { to: "/verify", label: "Verify Image", icon: ShieldQuestion },
  { to: "/reports", label: "Reports", icon: FileBarChart },
  { to: "/settings", label: "Settings", icon: Settings },
];

function BackendStatus() {
  const { data, error, loading } = useAsync(() => api.health(), []);
  let dot = "bg-slate-400";
  let text = "Checking backend…";
  if (!loading && error) {
    dot = "bg-red-500";
    text = "Backend unreachable";
  } else if (data) {
    dot = "bg-teal-500";
    text = data.auth_enabled ? "Backend online · token auth" : "Backend online · local lab mode";
  }
  return (
    <div className="space-y-1 text-xs text-slate-400">
      <p className="flex items-center gap-2">
        <span className={`h-2 w-2 rounded-full ${dot}`} />
        {text}
      </p>
      {data && (
        <p>
          Signing key <code className="font-mono text-slate-300">{data.signing_key_id}</code>
        </p>
      )}
    </div>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col md:flex-row">
      <aside className="flex shrink-0 flex-col bg-slate-900 text-slate-100 md:w-64">
        <div className="flex items-center gap-2 px-5 py-5">
          <ShieldCheck className="h-6 w-6 text-teal-400" />
          <div>
            <p className="text-sm font-semibold leading-tight">Image Integrity</p>
            <p className="text-xs text-slate-400">Offensive &amp; Defensive Lab</p>
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-2 md:flex-col md:overflow-visible md:pb-0" aria-label="Main">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex shrink-0 items-center gap-3 rounded-md px-3 py-2 text-sm ${
                  isActive ? "bg-slate-800 text-white" : "text-slate-300 hover:bg-slate-800/60 hover:text-white"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto hidden px-5 py-5 md:block">
          <BackendStatus />
        </div>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-6 md:px-10 md:py-8">{children}</main>
    </div>
  );
}
