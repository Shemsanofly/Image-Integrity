import { describe, expect, it } from "vitest";
import type { WhoAmI } from "./types/api";
import { canEnter, roleLabel, WORKSPACES } from "./workspaces";

const me = (over: Partial<WhoAmI>): WhoAmI => ({
  auth_enabled: true, authenticated: true, role: "attacker", attacker_workspace: true, defender_workspace: false,
  overview: false, roles_enforced: true, ...over,
});

describe("workspace access", () => {
  it("follows the server's permissions", () => {
    const attacker = me({});
    expect(canEnter(attacker, "attacker")).toBe(true);
    expect(canEnter(attacker, "defender")).toBe(false);
    expect(canEnter(attacker, "overview")).toBe(false);
    const defender = me({ role: "defender", attacker_workspace: false, defender_workspace: true });
    expect(canEnter(defender, "defender")).toBe(true);
    expect(canEnter(defender, "attacker")).toBe(false);
  });

  it("denies everything when not signed in", () => {
    const anon = me({ authenticated: false, role: null, attacker_workspace: false });
    expect(canEnter(anon, "attacker")).toBe(false);
    expect(canEnter(null, "defender")).toBe(false);
    expect(roleLabel(anon)).toBe("not signed in");
  });

  it("lab mode can enter all workspaces but is labelled as not enforced", () => {
    const lab = me({ auth_enabled: false, role: "lab", attacker_workspace: true, defender_workspace: true, overview: true, roles_enforced: false });
    expect((["attacker", "defender", "overview"] as const).every((w) => canEnter(lab, w))).toBe(true);
    expect(roleLabel(lab)).toMatch(/not enforced/);
  });

  it("keeps the two workspaces' navigation disjoint", () => {
    const red = WORKSPACES.attacker.nav.map((n) => n.to);
    const blue = WORKSPACES.defender.nav.map((n) => n.to);
    expect(red.every((p) => p.startsWith("/attacker"))).toBe(true);
    expect(blue.every((p) => p.startsWith("/defender"))).toBe(true);
  });
});
