import assert from "node:assert/strict";
import { test } from "node:test";
import { auth, authFetch } from "./client.ts";

const store = new Map<string, string>();
Object.assign(globalThis, {
  localStorage: { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => store.set(k, v), removeItem: (k: string) => store.delete(k) },
});
const seed = () => {
  for (const k of ["axiom.chats.1", "axiom.workspace-tabs", "axiom.author"]) store.set(k, "x");
};
// endSession enumerates Object.keys(localStorage); a real Storage lists its keys, the stub needs help
const realKeys = Object.keys;
Object.keys = (o: object) => (o === globalThis.localStorage ? [...store.keys()] : realKeys(o));

test("a 401 for a request sent under an old token does not reopen sign-in", async () => {
  auth.setToken("axm_old");
  let release!: () => void;
  Object.assign(globalThis, { fetch: () => new Promise<Response>((r) => (release = () => r(new Response(null, { status: 401 })))) });
  const late = authFetch("/x");
  auth.setToken("axm_new");
  release();
  await late;
  assert.equal(auth.signInNeeded(), false);
});

test("a current-token 401 still opens sign-in", async () => {
  auth.setToken("axm_a");
  Object.assign(globalThis, { fetch: async () => new Response(null, { status: 401 }) });
  await authFetch("/x");
  assert.equal(auth.signInNeeded(), true);
});

test("changing the session bumps the epoch and clears per-user storage", () => {
  auth.setToken("axm_u1");
  seed();
  const before = auth.epoch();
  auth.setToken("axm_u2");
  assert.equal(auth.epoch(), before + 1);
  assert.deepEqual([...store.keys()], []);
  auth.setToken("axm_u2"); // same token: no change
  assert.equal(auth.epoch(), before + 1);
});
