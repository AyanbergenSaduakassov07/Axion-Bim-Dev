// One-command demo: `bun run dev` starts the API and the web UI, then opens the browser.
// Uses the real-model demo DB (demo/real, gitignored) when present, otherwise the default local data.
import { existsSync } from "node:fs";

const root = `${import.meta.dir}/..`;
const web = `${root}/apps/web`;
const demo = `${root}/demo/real/data`;
const API = "http://127.0.0.1:8000";

const env: Record<string, string | undefined> = { ...process.env };
if (existsSync(`${demo}/axiom.db`)) {
  Object.assign(env, { AXIOM_AUTH: "off", AXIOM_DATA_DIR: demo, AXIOM_DB_URL: `sqlite:///${demo}/axiom.db` });
  // public sample models only, so Copilot may call an external model unless the shell says otherwise
  env.AXIOM_COPILOT_EGRESS ??= "on";
  console.log("axiom: real-model demo database (demo/real)");
} else {
  console.log("axiom: demo/real not found, using default data dir");
}

if (await fetch(`${API}/openapi.json`).then((r) => r.ok, () => false)) {
  console.error("axiom: port 8000 already serves an API. Stop it first.");
  process.exit(1);
}

if (!existsSync(`${web}/node_modules`)) {
  await Bun.spawn(["npm", "ci"], { cwd: web, stdout: "inherit", stderr: "inherit" }).exited;
}

const procs = [Bun.spawn(["uv", "run", "axiom", "serve", "--port", "8000"], { cwd: root, env, stdout: "inherit", stderr: "inherit" })];
const stop = () => { for (const p of procs) p.kill(); process.exit(0); };
process.on("SIGINT", stop);
process.on("SIGTERM", stop);

const READY_TIMEOUT_S = 60;
for (let i = 0; ; i++) {
  if (await fetch(`${API}/openapi.json`).then((r) => r.ok, () => false)) break;
  if (i >= READY_TIMEOUT_S || procs[0].exitCode !== null) { console.error("axiom: API did not start"); stop(); }
  await Bun.sleep(1000);
}

procs.push(Bun.spawn(["npx", "vite", "--open"], { cwd: web, stdout: "inherit", stderr: "inherit" }));
// If either server dies, take the other down too.
await Promise.race(procs.map((p) => p.exited));
stop();
