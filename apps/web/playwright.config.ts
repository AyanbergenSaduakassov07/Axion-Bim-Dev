import { defineConfig } from "@playwright/test";

const API_PORT = 8766;
const WEB_PORT = 5174;
// second pair: a real auth-on server (P18b C2, L13)
const AUTH_API_PORT = 8767;
const AUTH_WEB_PORT = 5175;

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  use: { trace: "retain-on-failure", colorScheme: "dark" },
  projects: [
    { name: "auth-off", testIgnore: "auth-server.spec.ts", use: { baseURL: `http://127.0.0.1:${WEB_PORT}` } },
    { name: "auth-on", testMatch: "auth-server.spec.ts", use: { baseURL: `http://127.0.0.1:${AUTH_WEB_PORT}` } },
  ],
  webServer: [
    {
      // fresh data dir + generated fixtures on every run; IFC fixtures are never committed outside tests/
      command: `rm -rf apps/web/.e2e && uv run python scripts/e2e_fixtures.py apps/web/.e2e && uv run python scripts/e2e_seed_evidence.py apps/web/.e2e && AXIOM_DATA_DIR=apps/web/.e2e/data uv run axiom serve --port ${API_PORT}`,
      cwd: "../..",
      env: { ANTHROPIC_API_KEY: "", OPENROUTER_API_KEY: "" },
      url: `http://127.0.0.1:${API_PORT}/api/v1/projects`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${WEB_PORT} --strictPort`,
      env: { AXIOM_API: `http://127.0.0.1:${API_PORT}` },
      url: `http://127.0.0.1:${WEB_PORT}`,
      reuseExistingServer: false,
    },
    {
      command: `rm -rf apps/web/.e2e-auth && uv run python scripts/e2e_auth_seed.py apps/web/.e2e-auth/data && AXIOM_AUTH=on AXIOM_DATA_DIR=apps/web/.e2e-auth/data uv run axiom serve --port ${AUTH_API_PORT}`,
      cwd: "../..",
      env: { ANTHROPIC_API_KEY: "", OPENROUTER_API_KEY: "" },
      url: `http://127.0.0.1:${AUTH_API_PORT}/api/v1/projects`, // 401 counts as ready
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${AUTH_WEB_PORT} --strictPort`,
      env: { AXIOM_API: `http://127.0.0.1:${AUTH_API_PORT}` },
      url: `http://127.0.0.1:${AUTH_WEB_PORT}`,
      reuseExistingServer: false,
    },
  ],
});
