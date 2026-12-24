import assert from "node:assert/strict";
import { test } from "node:test";
import { auth, authFetch } from "./client.ts";

const reply = (status: number) => async () => new Response("{}", { status });

/** Sign in as `who`, get one accepted request, then a 401: the session has expired. */
async function expireSessionOf(who: string) {
  auth.setToken("tok-" + who, who);
  globalThis.fetch = reply(200) as never;
  await authFetch("/x");
  globalThis.fetch = reply(401) as never;
  await authFetch("/x");
  assert.ok(auth.expired() && auth.signInNeeded());
}

test("the same user signing in after expiry keeps the page", async () => {
  await expireSessionOf("dana");
  const before = auth.epoch();
  auth.setToken("again", "dana");
  assert.equal(auth.epoch(), before);
});

test("a different user after expiry gets a rebuilt page, so unsent drafts are gone", async () => {
  await expireSessionOf("dana");
  const before = auth.epoch();
  auth.setToken("other", "eli");
  assert.notEqual(auth.epoch(), before);
});

test("an unknown identity (API token) rebuilds the page", async () => {
  await expireSessionOf("dana");
  const before = auth.epoch();
  auth.setToken("axm_x");
  assert.notEqual(auth.epoch(), before);
});

test("sign-out rebuilds the page", async () => {
  auth.setToken("t", "dana");
  const before = auth.epoch();
  await auth.signOut();
  assert.notEqual(auth.epoch(), before);
});
