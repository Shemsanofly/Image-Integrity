/**
 * Specification §17 acceptance demonstration, driven through the user interface.
 * Each numbered comment refers to the acceptance criterion it demonstrates.
 */
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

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

test("complete offensive and defensive demonstration", async ({ page, request }) => {
  const originalBytes = readFileSync(ORIGINAL);

  // 1-2. Upload an original; the system registers its SHA-256 and signs the trusted reference.
  await page.goto("/register");
  await page.setInputFiles("#file-input", ORIGINAL);
  await page.getByRole("button", { name: "Register as trusted reference" }).click();
  await expect(page.getByText("Trusted reference created and signed")).toBeVisible();
  await expect(page.getByText(sha256(originalBytes)).first()).toBeVisible();
  await expect(page.getByText(/Identical: the server received exactly/)).toBeVisible();

  // 3. Open the offensive laboratory for this image.
  await page.getByRole("link", { name: "Open in offensive lab" }).click();
  await expect(page.getByRole("heading", { name: "Offensive laboratory" })).toBeVisible();
  const imageId = new URL(page.url()).searchParams.get("image")!;
  expect(imageId).toMatch(/^[0-9a-f-]{36}$/);

  // 4-6. Controlled pixel modification -> separate modified image, experiment recorded.
  await page.getByRole("tab", { name: "Pixel manipulation" }).click();
  await page.selectOption("#lab-operation", "draw_rectangle");
  await page.fill("#param-x", "60");
  await page.fill("#param-y", "60");
  await page.fill("#param-width", "50");
  await page.fill("#param-height", "40");
  await page.getByRole("button", { name: "Run attack on a copy" }).click();
  const result = page.getByTestId("experiment-result");
  await expect(result.getByText("Success")).toBeVisible();
  await expect(result.getByText("Changed: the output is a different file")).toBeVisible();
  await expect(result.getByAltText("Attack output")).toBeVisible();
  await expect(page.getByRole("cell", { name: /pixel \/ draw_rectangle/ })).toBeVisible(); // history row

  // 7-10. Submit the modified image to the defensive module -> reference found, mismatch, MODIFIED + evidence.
  await result.getByRole("link", { name: /Verify this output/ }).click();
  await expect(page.getByText(/Output of experiment pixel \/ draw_rectangle/)).toBeVisible();
  await page.getByRole("button", { name: "Verify integrity" }).click();
  const verdict = page.getByTestId("verification-result");
  await expect(verdict.locator('[data-classification="MODIFIED"]')).toBeVisible();
  await expect(verdict.getByText("Valid signature").first()).toBeVisible();
  await expect(verdict.getByText("Different")).toBeVisible();
  await expect(verdict.getByText("Identified as the output of a recorded lab experiment")).toBeVisible();
  await expect(verdict.getByAltText("Differences (red)")).toBeVisible();

  // 11. The registered original remains unchanged.
  const stored = await request.get(`http://127.0.0.1:8010/api/images/${imageId}/content`);
  expect(sha256(Buffer.from(await stored.body()))).toBe(sha256(originalBytes));

  // 12. An unchanged copy of the registered original is AUTHENTIC.
  await page.goto("/verify");
  await page.setInputFiles("#verify-file", ORIGINAL);
  await page.getByRole("button", { name: "Verify integrity" }).click();
  await expect(page.getByTestId("verification-result").locator('[data-classification="AUTHENTIC"]')).toBeVisible();
  await expect(page.getByText(/does not mean safe/).first()).toBeVisible();

  // 13. An unregistered image is UNKNOWN.
  await page.goto("/verify");
  await page.setInputFiles("#verify-file", UNREGISTERED);
  await page.getByRole("button", { name: "Verify integrity" }).click();
  await expect(page.getByTestId("verification-result").locator('[data-classification="UNKNOWN"]')).toBeVisible();

  // 14. A tampered trusted reference fails signature verification.
  tamperReference(imageId);
  await page.goto(`/images/${imageId}`);
  await page.getByRole("button", { name: "Check reference signature" }).click();
  await expect(page.getByTestId("reference-check")).toContainText("Reference NOT trusted");
  await expect(page.getByTestId("reference-check")).toContainText("signature does not match");
  await page.goto("/verify");
  await page.setInputFiles("#verify-file", ORIGINAL);
  await page.getByRole("button", { name: "Verify integrity" }).click();
  await expect(page.getByTestId("verification-result").locator('[data-classification="REFERENCE_UNTRUSTED"]')).toBeVisible();

  // Dashboard reflects the session.
  await page.goto("/");
  await expect(page.getByTestId("count-MODIFIED")).toHaveText("1");
  await expect(page.getByTestId("count-AUTHENTIC")).toHaveText("1");
  await expect(page.getByTestId("count-UNKNOWN")).toHaveText("1");
  await expect(page.getByTestId("count-REFERENCE_UNTRUSTED")).toHaveText("1");
});
