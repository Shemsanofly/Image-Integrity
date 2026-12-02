import { defineConfig, devices } from "@playwright/test";

// End-to-end acceptance test (specification §17). Starts an isolated backend and frontend on spare ports
// with a throwaway data directory (E2E_DATA_DIR, created by scripts/run_e2e.sh).
const dataDir = process.env.E2E_DATA_DIR ?? "/tmp/iis-e2e";
const API_PORT = 8010;
const WEB_PORT = 5180;
export const ROLES_API_PORT = 8011;
export const ROLES_WEB_PORT = 5181;
export const ROLE_TOKENS = { admin: "e2e-admin-token", attacker: "e2e-red-token", defender: "e2e-blue-token" };

export default defineConfig({
  testDir: "e2e",
  timeout: 120_000,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${WEB_PORT}`, trace: "off", ...devices["Desktop Chrome"], viewport: { width: 1400, height: 1000 } },
  webServer: [
    {
      command: `.venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port ${API_PORT}`,
      cwd: "../backend",
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      reuseExistingServer: false,
      env: {
        IIS_STORAGE_DIR: `${dataDir}/storage`,
        IIS_DATABASE_PATH: `${dataDir}/data/e2e.db`,
        IIS_SIGNING_KEY_PATH: `${dataDir}/keys/e2e.pem`,
      },
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      reuseExistingServer: false,
      env: { VITE_BACKEND_URL: `http://127.0.0.1:${API_PORT}` },
    },
    // Second pair with role tokens configured: the server enforces attacker / defender / admin separation.
    {
      command: `.venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port ${ROLES_API_PORT}`,
      cwd: "../backend",
      url: `http://127.0.0.1:${ROLES_API_PORT}/api/health`,
      reuseExistingServer: false,
      env: {
        IIS_STORAGE_DIR: `${dataDir}/roles/storage`,
        IIS_DATABASE_PATH: `${dataDir}/roles/data/e2e.db`,
        IIS_SIGNING_KEY_PATH: `${dataDir}/roles/keys/e2e.pem`,
        IIS_API_TOKEN: ROLE_TOKENS.admin,
        IIS_ATTACKER_TOKEN: ROLE_TOKENS.attacker,
        IIS_DEFENDER_TOKEN: ROLE_TOKENS.defender,
      },
    },
    {
      command: `npx vite --port ${ROLES_WEB_PORT} --strictPort --bypass-lock`,
      url: `http://127.0.0.1:${ROLES_WEB_PORT}`,
      reuseExistingServer: false,
      env: { VITE_BACKEND_URL: `http://127.0.0.1:${ROLES_API_PORT}` },
    },
  ],
});
