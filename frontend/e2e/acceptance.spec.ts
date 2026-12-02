/**
 * Specification §17 acceptance demonstration, driven through the user interface with the attacker and the
 * defender in separate workspaces (local-lab mode: separation in the UI; see roles.spec.ts for enforcement).
 * Each numbered comment refers to the acceptance criterion it demonstrates.
 */
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const fixtures = path.join(import.meta.dirname, "fixtures");
const ORIGINAL = path.join(fixtures, "original.jpg");
const UNREGISTERED = path.join(fixtures, "unregistered.png");
const sha256 = (data: Buffer) => createHash("sha256").update(data).digest("hex");

/** Simulates an attacker with database access but without the private signing key. */
function tamperReference(imageId: string) {
  const db = path.join(process.env.E2E_DATA_DIR ?? "/tmp/iis-e2e", "data", "e2e.db");
  const script =
    "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); " +
    "c.execute(\"UPDATE trusted_references SET canonical_record=replace(canonical_record,'\\\"width\\\":480','\\\"width\\\":481') WHERE image_id=?\", (sys.argv[2],)); " +
    "c.commit(); print(c.total_changes)";
  const changed = execFileSync("../backend/.venv/bin/python", ["-c", script, db, imageId]).toString().trim();
  expect(changed).toBe("1");
}

async function verifyAsDefender(page: Page, file: string, useLabRecords: boolean) {
  await page.goto("/defender/verify");
  await page.setInputFiles("#verify-file", file);
  await page.getByTestId("use-lab-records").setChecked(useLabRecords);
  await page.getByRole("button", { name: "Verify integrity" }).click();
  return page.getByTestId("verification-result");
}

test("complete demonstration with separate attacker and defender workspaces", async ({ page, request }) => {
  const originalBytes = readFileSync(ORIGINAL);

  // Start page: both workspaces are offered; local-lab mode says roles are not enforced by the server.
  await page.goto("/");
  await expect(page.getByTestId("role-label")).toHaveText(/not enforced/);

  // 1-2. DEFENDER registers the original; SHA-256 recorded and reference signed.
  await page.getByTestId("enter-defender").click();
  await expect(page.locator("[data-workspace=defender]")).toBeVisible();
  await page.getByRole("link", { name: "Register image" }).first().click();
  await page.setInputFiles("#file-input", ORIGINAL);
  await page.getByRole("button", { name: "Register as trusted reference" }).click();
  await expect(page.getByText("Trusted reference created and signed")).toBeVisible();
  await expect(page.getByText(sha256(originalBytes)).first()).toBeVisible();
  const recordLink = await page.getByRole("link", { name: "Open trusted reference" }).getAttribute("href");
  const imageId = recordLink!.split("/").pop()!;
  // The defender workspace offers no route into the attack lab.
  await expect(page.locator("[data-workspace=defender] nav").getByText(/Attack lab/)).toHaveCount(0);

  // 3. ATTACKER opens their own workspace and picks the registered image as a target.
  await page.goto("/");
  await page.getByTestId("enter-attacker").click();
  await expect(page.locator("[data-workspace=attacker]")).toBeVisible();
  await page.getByRole("link", { name: "Targets" }).click();
  await page.getByTestId("attack-target").first().click();
  expect(new URL(page.url()).searchParams.get("image")).toBe(imageId);

  // 4-6. Controlled pixel modification -> separate modified image, experiment recorded.
  await page.getByRole("tab", { name: "Pixel manipulation" }).click();
  await page.selectOption("#lab-operation", "draw_rectangle");
  for (const [field, value] of [["x", "60"], ["y", "60"], ["width", "50"], ["height", "40"]]) {
    await page.fill(`#param-${field}`, value);
  }
  await page.getByRole("button", { name: "Run attack on a copy" }).click();
  const result = page.getByTestId("experiment-result");
  await expect(result.getByText("Success")).toBeVisible();
  await expect(result.getByText("Changed: the output is a different file")).toBeVisible();
  await expect(result.getByAltText("Attack output")).toBeVisible();

  // The attacker hands the tampered file over by downloading it.
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    result.getByRole("button", { name: "Download tampered file" }).click(),
  ]);
  const tamperedPath = await download.path();
  expect(tamperedPath).toBeTruthy();

  // 7-10. DEFENDER submits the received file: reference identified, mismatch, MODIFIED with evidence.
  let verdict = await verifyAsDefender(page, tamperedPath!, true);
  await expect(verdict.locator('[data-classification="MODIFIED"]')).toBeVisible();
  await expect(verdict.getByText("Valid signature").first()).toBeVisible();
  await expect(verdict.getByText("Different")).toBeVisible();
  await expect(verdict.getByText("Identified as the output of a recorded lab experiment")).toBeVisible();
  await expect(verdict.getByAltText("Differences (red)")).toBeVisible();

  // The same file verified like a real recipient (no lab records): UNKNOWN, with a similarity hint;
  // choosing the hinted image as the expected original gives MODIFIED.
  verdict = await verifyAsDefender(page, tamperedPath!, false);
  await expect(verdict.locator('[data-classification="UNKNOWN"]')).toBeVisible();
  await verdict.getByRole("button", { name: "Verify against this image" }).click();
  await expect(page.getByTestId("verification-result").locator('[data-classification="MODIFIED"]')).toBeVisible();
  await expect(page.getByText("Selected by you as the expected image")).toBeVisible();

  // 11. The registered original remains unchanged.
  const stored = await request.get(`http://127.0.0.1:8010/api/images/${imageId}/content`);
  expect(sha256(Buffer.from(await stored.body()))).toBe(sha256(originalBytes));

  // 12. An unchanged copy is AUTHENTIC.
  verdict = await verifyAsDefender(page, ORIGINAL, true);
  await expect(verdict.locator('[data-classification="AUTHENTIC"]')).toBeVisible();
  await expect(page.getByText(/does not mean safe/).first()).toBeVisible();

  // 13. An unregistered image is UNKNOWN.
  verdict = await verifyAsDefender(page, UNREGISTERED, true);
  await expect(verdict.locator('[data-classification="UNKNOWN"]')).toBeVisible();

  // 14. A tampered trusted reference fails signature verification.
  tamperReference(imageId);
  await page.goto(`/defender/images/${imageId}`);
  await page.getByRole("button", { name: "Check reference signature" }).click();
  await expect(page.getByTestId("reference-check")).toContainText("Reference NOT trusted");
  await expect(page.getByTestId("reference-check")).toContainText("signature does not match");
  verdict = await verifyAsDefender(page, ORIGINAL, true);
  await expect(verdict.locator('[data-classification="REFERENCE_UNTRUSTED"]')).toBeVisible();

  // Instructor overview reflects both sides of the session.
  await page.goto("/overview");
  await expect(page.getByTestId("count-MODIFIED")).toHaveText("2");
  await expect(page.getByTestId("count-UNKNOWN")).toHaveText("2");
  await expect(page.getByTestId("count-AUTHENTIC")).toHaveText("1");
  await expect(page.getByTestId("count-REFERENCE_UNTRUSTED")).toHaveText("1");
});
