import assert from "node:assert/strict";
import { test } from "node:test";
import { closeTab, readTabs, tabKey, visitTab } from "./tabs.ts";

const tab = (href: string, name?: string) => ({ href, name });

test("opens routes in visit order and updates a tab without duplicating it", () => {
  const tabs = [tab("/"), tab("/projects/1")];
  const visited = visitTab(tabs, tab("/projects/1?model=2", "Station"));
  assert.deepEqual(visited, [tab("/"), tab("/projects/1?model=2", "Station")]);
  assert.equal(visitTab(visited, tab("/projects/1?model=2", "Station")), visited);
  assert.equal(tabKey("/revisions/1/explorer?focus=abc#model"), "/revisions/1/explorer");
  assert.notEqual(tabKey("/projects/1/pages?page=2"), tabKey("/projects/1/pages?page=3"));
});

test("closing the active tab selects its next neighbour, then its previous neighbour", () => {
  const tabs = [tab("/"), tab("/projects/1"), tab("/account")];
  const closed = closeTab(tabs, "/projects/1", "/projects/1");
  assert.deepEqual(closed, { tabs: [tab("/"), tab("/account")], active: "/account" });
  assert.equal(closeTab(closed.tabs, "/account", "/account").active, "/");
  assert.equal(closeTab(tabs, "/account", "/projects/1").active, "/projects/1");
  assert.equal(closeTab([tab("/")], "/", "/").active, null);
});

test("keeps the newest eight openings and rejects unsafe persisted routes", () => {
  let tabs: ReturnType<typeof visitTab> = [];
  for (let i = 1; i <= 9; i++) tabs = visitTab(tabs, tab(`/projects/${i}`));
  assert.equal(tabs.length, 8);
  assert.equal(tabs[0].href, "/projects/2");
  assert.deepEqual(readTabs(JSON.stringify([tab("//example.com"), tab("/\\example.com"), ...tabs])), tabs);
  assert.deepEqual(readTabs("invalid JSON"), []);
});
