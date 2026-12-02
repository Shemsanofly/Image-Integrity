import type { WhoAmI } from "./types/api";

export type WorkspaceId = "attacker" | "defender" | "overview";

export interface Workspace {
  id: WorkspaceId;
  base: string;
  title: string;
  subtitle: string;
  description: string;
  /** Tailwind classes for the workspace's identity (sidebar, accents). */
  theme: { sidebar: string; accent: string; activeNav: string; badge: string };
  nav: { to: string; label: string; icon: string; end?: boolean }[];
}

export const WORKSPACES: Record<WorkspaceId, Workspace> = {
  attacker: {
    id: "attacker",
    base: "/attacker",
    title: "Attacker workspace",
    subtitle: "Red team · offensive laboratory",
    description:
      "Choose a registered target, run controlled tampering on a copy, and hand the tampered file over. No access to registration, verification or the defender's records.",
    theme: {
      sidebar: "bg-rose-950",
      accent: "text-rose-300",
      activeNav: "bg-rose-900 text-white",
      badge: "bg-rose-100 text-rose-800 ring-rose-200",
    },
    nav: [
      { to: "/attacker", label: "Attacker dashboard", icon: "dashboard", end: true },
      { to: "/attacker/targets", label: "Targets", icon: "targets" },
      { to: "/attacker/lab", label: "Attack lab", icon: "lab" },
      { to: "/attacker/experiments", label: "My experiments", icon: "history" },
    ],
  },
  defender: {
    id: "defender",
    base: "/defender",
    title: "Defender workspace",
    subtitle: "Blue team · integrity verification",
    description:
      "Register trusted references, verify received files, check reference signatures and report. No access to the attack lab or the attacker's records.",
    theme: {
      sidebar: "bg-slate-900",
      accent: "text-teal-300",
      activeNav: "bg-slate-800 text-white",
      badge: "bg-teal-100 text-teal-800 ring-teal-200",
    },
    nav: [
      { to: "/defender", label: "Defender dashboard", icon: "dashboard", end: true },
      { to: "/defender/register", label: "Register image", icon: "register" },
      { to: "/defender/images", label: "Trusted references", icon: "images" },
      { to: "/defender/verify", label: "Verify image", icon: "verify" },
      { to: "/defender/reports", label: "Verification reports", icon: "reports" },
    ],
  },
  overview: {
    id: "overview",
    base: "/overview",
    title: "Instructor overview",
    subtitle: "Both sides · read and report",
    description:
      "Combined statistics, experiment and verification histories, and exports for evaluating an exercise. Admin role only (or local-lab mode).",
    theme: {
      sidebar: "bg-indigo-950",
      accent: "text-indigo-300",
      activeNav: "bg-indigo-900 text-white",
      badge: "bg-indigo-100 text-indigo-800 ring-indigo-200",
    },
    nav: [
      { to: "/overview", label: "Overview dashboard", icon: "dashboard", end: true },
      { to: "/overview/reports", label: "All reports", icon: "reports" },
    ],
  },
};

/** Whether the current session may enter a workspace (the server enforces the same rule per endpoint). */
export function canEnter(me: WhoAmI | null, id: WorkspaceId): boolean {
  if (!me || !me.authenticated) return false;
  if (id === "attacker") return me.attacker_workspace;
  if (id === "defender") return me.defender_workspace;
  return me.overview;
}

export function roleLabel(me: WhoAmI | null): string {
  if (!me) return "unknown";
  if (!me.authenticated) return "not signed in";
  switch (me.role) {
    case "admin":
      return "Instructor (admin)";
    case "attacker":
      return "Attacker (red team)";
    case "defender":
      return "Defender (blue team)";
    default:
      return "Local lab (roles not enforced)";
  }
}
