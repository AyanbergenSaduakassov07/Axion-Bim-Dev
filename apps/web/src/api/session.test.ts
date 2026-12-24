import assert from "node:assert/strict";
import { test } from "node:test";
import { auth, authFetch } from "./client.ts";
import { loadChats, saveChats } from "../copilot/chats.ts";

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

test("a different user cannot read the previous user's saved copilot chats", async () => {
  const store = new Map<string, string>();
  const ls = {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
    removeItem: (k: string) => void store.delete(k),
    key: (i: number) => [...store.keys()][i] ?? null,
    get length() { return store.size; },
  };
  Object.defineProperty(globalThis, "localStorage", { value: ls, configurable: true });
  try {
    await expireSessionOf("dana");
    store.set("axiom.chats.1", '[{"messages":[{"role":"user","text":"secret"}]}]');
    store.set("axiom.author", "Dana");
    auth.setToken("other", "eli");
    assert.equal(store.has("axiom.chats.1"), false);
    assert.equal(store.get("axiom.author"), "Dana"); // only chat history is session data
    await expireSessionOf("dana");
    store.set("axiom.chats.1", "[]");
    auth.setToken("again", "dana"); // same user keeps theirs
    assert.equal(store.has("axiom.chats.1"), true);
  } finally {
    Reflect.deleteProperty(globalThis, "localStorage");
  }
});

test("a late 401 from the previous session does not bounce the new one", async () => {
  auth.setToken("tok-a", "a");
  let release!: () => void;
  globalThis.fetch = ((url: string) =>
    url === "/slow"
      ? new Promise<Response>((r) => (release = () => r(new Response("{}", { status: 401 }))))
      : Promise.resolve(new Response("{}"))) as never; // logout revoke must not wait
  const late = authFetch("/slow");
  await auth.signOut();
  auth.setToken("tok-b", "b");
  release();
  await late;
  assert.equal(auth.signInNeeded(), false);
  assert.equal(auth.token(), "tok-b");
});

test("a late 401 from the first session does not bounce the same user returning as A -> B -> A", async () => {
  auth.setToken("tok-a", "a");
  let release!: () => void;
  globalThis.fetch = ((url: string) =>
    url === "/slow"
      ? new Promise<Response>((r) => (release = () => r(new Response("{}", { status: 401 }))))
      : Promise.resolve(new Response("{}"))) as never;
  const late = authFetch("/slow");
  auth.setToken("tok-b", "b");
  auth.setToken("tok-a", "a"); // the same token value is current again
  release();
  await late;
  assert.equal(auth.signInNeeded(), false);
});

test("chat and author storage keys differ per user, so another tab cannot cross-write", () => {
  const store = new Map<string, string>();
  Object.defineProperty(globalThis, "localStorage", {
    value: {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
      removeItem: (k: string) => void store.delete(k),
    },
    configurable: true,
  });
  Object.defineProperty(globalThis, "window", { value: { dispatchEvent: () => true }, configurable: true });
  try {
    auth.setToken("t1", "dana");
    saveChats(1, [{ id: "c", title: "t", updated: 0, messages: [] }]);
    auth.setToken("t2", "eli");
    assert.deepEqual(loadChats(1), []);
    saveChats(1, [{ id: "e", title: "t", updated: 0, messages: [] }]);
    assert.equal(loadChats(1)[0].id, "e");
  } finally {
    Reflect.deleteProperty(globalThis, "window");
    Reflect.deleteProperty(globalThis, "localStorage");
  }
});
