/**
 * Role separation enforced by the server: attacker, defender and admin tokens (second server pair, ports
 * 8011/5181). Checks that each role reaches only its own workspace and that protected images and downloads
 * work with a bearer token.
 */
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";
import { ROLE_TOKENS, ROLES_WEB_PORT } from "../playwright.config";

test.use({ baseURL: `http://127.0.0.1:${ROLES_WEB_PORT}` });

const ORIGINAL = path.join(import.meta.dirname, "fixtures", "original.jpg");

async function signIn(page: Page, token: string | null) {
  await page.goto("/settings");
  await page.fill("#api-token", token ?? "");
  await page.getByRole("button", { name: token ? "Save" : "Clear" }).click();
  await page.goto("/");
}

async function imagesLoaded(page: Page) {
  await page.waitForFunction(() => [...document.images].length > 0 && [...document.images].every((i) => i.complete && i.naturalWidth > 0));
}

test("server-enforced separation of attacker and defender", async ({ page }) => {
  // Without a token nothing is available.
  await page.goto("/");
  await expect(page.getByTestId("role-label")).toHaveText("not signed in");
  for (const ws of ["attacker", "defender", "overview"]) await expect(page.getByTestId(`locked-${ws}`)).toBeVisible();

  // DEFENDER: only the defender workspace.
  await signIn(page, ROLE_TOKENS.defender);
  await expect(page.getByTestId("role-label")).toHaveText("Defender (blue team)");
  await expect(page.getByTestId("enter-defender")).toBeVisible();
  await expect(page.getByTestId("locked-attacker")).toBeVisible();
  await expect(page.getByTestId("locked-overview")).toBeVisible();
  await page.getByTestId("enter-defender").click();
  await page.getByRole("link", { name: "Register image" }).first().click();
  await page.setInputFiles("#file-input", ORIGINAL);
  await page.getByRole("button", { name: "Register as trusted reference" }).click();
  await expect(page.getByText("Trusted reference created and signed")).toBeVisible();
  await page.goto("/defender/images");
  await imagesLoaded(page); // thumbnails fetched with the bearer token
  await page.goto("/defender/verify");
  await expect(page.getByTestId("use-lab-records")).toHaveCount(0); // the defender never sees lab records
  await page.goto("/attacker/lab");
  await expect(page.getByTestId("not-permitted")).toContainText("Attacker workspace is not available");

  // ATTACKER: only the attacker workspace; can attack and download, cannot hand over into the defender UI.
  await signIn(page, ROLE_TOKENS.attacker);
  await expect(page.getByTestId("role-label")).toHaveText("Attacker (red team)");
  await expect(page.getByTestId("locked-defender")).toBeVisible();
  await page.getByTestId("enter-attacker").click();
  await page.getByRole("link", { name: "Targets" }).click();
  await imagesLoaded(page);
  await page.getByTestId("attack-target").first().click();
  await page.getByRole("tab", { name: "Pixel manipulation" }).click();
  await page.selectOption("#lab-operation", "adjust_brightness");
  await page.fill("#param-factor", "1.4");
  await page.getByRole("button", { name: "Run attack on a copy" }).click();
  const result = page.getByTestId("experiment-result");
  await expect(result.getByText("Success")).toBeVisible();
  await expect(result.getByRole("link", { name: /Hand over to defender/ })).toHaveCount(0);
  const [download] = await Promise.all([page.waitForEvent("download"), result.getByRole("button", { name: "Download tampered file" }).click()]);
  const tampered = await download.path();
  await page.goto("/defender/verify");
  await expect(page.getByTestId("not-permitted")).toContainText("Defender workspace is not available");

  // DEFENDER receives the file: without lab records it is UNKNOWN; with the expected image it is MODIFIED.
  await signIn(page, ROLE_TOKENS.defender);
  await page.goto("/defender/verify");
  await page.setInputFiles("#verify-file", tampered!);
  await page.getByRole("button", { name: "Verify integrity" }).click();
  const verdict = page.getByTestId("verification-result");
  await expect(verdict.locator('[data-classification="UNKNOWN"]')).toBeVisible();
  await verdict.getByRole("button", { name: "Verify against this image" }).click();
  await expect(page.getByTestId("verification-result").locator('[data-classification="MODIFIED"]')).toBeVisible();
  await page.goto("/overview");
  await expect(page.getByTestId("not-permitted")).toBeVisible();

  // ADMIN (instructor): all three workspaces.
  await signIn(page, ROLE_TOKENS.admin);
  for (const ws of ["attacker", "defender", "overview"]) await expect(page.getByTestId(`enter-${ws}`)).toBeVisible();
  await page.getByTestId("enter-overview").click();
  await expect(page.getByTestId("count-MODIFIED")).toHaveText("1");
  await expect(page.getByTestId("count-UNKNOWN")).toHaveText("1");
});
