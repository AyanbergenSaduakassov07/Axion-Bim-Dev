import assert from "node:assert/strict";
import { test } from "node:test";
import { resolveCommand } from "./commands.ts";

const ws = { projectId: 4, modelId: 7, revisionId: 12 };

test("known commands navigate within the current workspace", () => {
  assert.deepEqual(resolveCommand(" QTO ", ws), { go: "/revisions/12/quantities" });
  assert.deepEqual(resolveCommand("3d", ws), { go: "/revisions/12/explorer" });
  assert.deepEqual(resolveCommand("upload", ws), { go: "/models/7/upload" });
  assert.deepEqual(resolveCommand("members", ws), { go: "/projects/4/members" });
  assert.deepEqual(resolveCommand("help", ws), { help: true });
  assert.equal(resolveCommand("   ", ws), null);
});

test("commands that need missing context explain instead of navigating", () => {
  assert.deepEqual(resolveCommand("quality", { projectId: 4 }), { say: "Open a revision first." });
  assert.deepEqual(resolveCommand("upload", {}), { say: "Open a model first." });
  assert.deepEqual(resolveCommand("how many walls?", {}), { say: "Open a project first." });
});

test("free text goes to the project copilot, encoded", () => {
  assert.deepEqual(resolveCommand("beam volume & cost?", ws), { go: "/projects/4/copilot?q=beam%20volume%20%26%20cost%3F" });
});
