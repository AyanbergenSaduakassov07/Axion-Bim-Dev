import assert from "node:assert/strict";
import { test } from "node:test";
import { auth, authFetch } from "./client.ts";
import { loadChats, saveChats } from "../copilot/chats.ts";
import { authorName, saveAuthorIfEdited, setAuthorName } from "./author.ts";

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
  const store = memStorage();
  try {
    await expireSessionOf("dana");
    store.set("axiom.chats.n:dana.1", '[{"messages":[{"role":"user","text":"secret"}]}]');
    store.set("axiom.author.n:dana", "Dana");
    auth.setToken("other", "eli");
    assert.equal(store.has("axiom.chats.n:dana.1"), false);
    assert.equal(store.get("axiom.author.n:dana"), "Dana"); // only chat history is session data
    await expireSessionOf("dana");
    store.set("axiom.chats.n:dana.1", "[]");
    auth.setToken("again", "dana"); // same user keeps theirs
    assert.equal(store.has("axiom.chats.n:dana.1"), true);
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

test("another tab's account keeps its chats and author name while this tab uses a different account", () => {
  const store = memStorage();
  Object.defineProperty(globalThis, "window", { value: { dispatchEvent: () => true }, configurable: true });
  try {
    auth.setToken("t2", "eli");
    // written by another tab signed in as dana
    store.set("axiom.chats.n:dana.1", '[{"id":"d","title":"t","updated":0,"messages":[]}]');
    store.set("axiom.author.n:dana", "Dana");
    assert.deepEqual(loadChats(1), []);
    assert.equal(authorName(), "");
    saveChats(1, [{ id: "e", title: "t", updated: 0, messages: [] }]);
    setAuthorName("Eli");
    assert.equal(loadChats(1)[0].id, "e");
    assert.equal(authorName(), "Eli");
    assert.equal(JSON.parse(store.get("axiom.chats.n:dana.1")!)[0].id, "d");
    assert.equal(store.get("axiom.author.n:dana"), "Dana");
  } finally {
    Reflect.deleteProperty(globalThis, "window");
    Reflect.deleteProperty(globalThis, "localStorage");
  }
});

test("every API-token or invite sign-in gets its own scope, and the raw token is never stored", () => {
  auth.setToken("axm_one");
  const one = auth.scope();
  auth.setToken("axm_two");
  const two = auth.scope();
  assert.notEqual(one, two);
  assert.notEqual(one, "-");
  assert.ok(!one.includes("axm_one") && !two.includes("axm_two"));
  auth.setToken("axm_one");
  assert.equal(auth.scope(), one); // stable per token
});

test("switching accounts clears only the scope being left", () => {
  const store = memStorage();
  try {
    auth.setToken("t1", "dana");
    for (const who of ["n:dana", "n:fay", "n:dana.x"]) {
      store.set(`axiom.chats.${who}.1`, "[]");
      store.set(`axiom.workspace-tabs.${who}`, "[]");
    }
    auth.setToken("t2", "eli");
    assert.equal(store.has("axiom.chats.n:dana.1"), false);
    assert.equal(store.has("axiom.workspace-tabs.n:dana"), false);
    for (const k of ["axiom.chats.n:fay.1", "axiom.workspace-tabs.n:fay", "axiom.chats.n:dana.x.1", "axiom.workspace-tabs.n:dana.x"])
      assert.equal(store.has(k), true, k);
  } finally {
    Reflect.deleteProperty(globalThis, "localStorage");
  }
});

test("sign-out removes the departing account's tabs, not the shared ones", async () => {
  const store = memStorage();
  globalThis.fetch = reply(200) as never;
  try {
    auth.setToken("t", "dana");
    store.set("axiom.workspace-tabs.n:dana", "[]");
    store.set("axiom.workspace-tabs.-", "[]");
    await auth.signOut();
    assert.equal(store.has("axiom.workspace-tabs.n:dana"), false);
    assert.equal(store.has("axiom.workspace-tabs.-"), true);
  } finally {
    Reflect.deleteProperty(globalThis, "localStorage");
  }
});

test("a late 401 from the old token does not reopen sign-in after the same user re-logs in", async () => {
  auth.setToken("tok-old", "dana");
  let release!: () => void;
  globalThis.fetch = ((url: string) =>
    url === "/slow"
      ? new Promise<Response>((r) => (release = () => r(new Response("{}", { status: 401 }))))
      : Promise.resolve(new Response("{}"))) as never;
  await authFetch("/x");
  const late = authFetch("/slow");
  globalThis.fetch = reply(401) as never;
  await authFetch("/x");
  assert.ok(auth.expired());
  const before = auth.epoch();
  auth.setToken("tok-new", "dana");
  assert.equal(auth.epoch(), before); // same-user recovery keeps the page
  release();
  await late;
  assert.equal(auth.signInNeeded(), false);
});

test("an author input left unedited does not overwrite a newer name on blur", () => {
  const store = memStorage();
  Object.defineProperty(globalThis, "window", { value: { dispatchEvent: () => true }, configurable: true });
  try {
    auth.setToken("t", "gus");
    setAuthorName("Old");
    setAuthorName("New"); // typed elsewhere after this input was shown with "Old"
    saveAuthorIfEdited(" Old ", "Old");
    assert.equal(authorName(), "New");
    saveAuthorIfEdited(" Mine ", "Old");
    assert.equal(authorName(), "Mine");
    assert.equal(store.get("axiom.author.n:gus"), "Mine");
  } finally {
    Reflect.deleteProperty(globalThis, "window");
    Reflect.deleteProperty(globalThis, "localStorage");
  }
});

test("a user named \"-\" does not share storage keys with the signed-out state", async () => {
  globalThis.fetch = reply(200) as never;
  await auth.signOut();
  const signedOut = auth.scope();
  auth.setToken("t", "-");
  assert.notEqual(auth.scope(), signedOut);
  assert.equal(auth.scope(), "n:-");
});

function memStorage() {
  const store = new Map<string, string>();
  const ls = {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
    removeItem: (k: string) => void store.delete(k),
    key: (i: number) => [...store.keys()][i] ?? null,
    get length() { return store.size; },
  };
  Object.defineProperty(globalThis, "localStorage", { value: ls, configurable: true });
  return store;
}
