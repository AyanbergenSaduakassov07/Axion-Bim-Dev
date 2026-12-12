import assert from "node:assert/strict";
import { test } from "node:test";
import { onPickElement, selectElement, setActivePickerPage } from "./activeViewer.ts";

test("tree picks reach only the visible page's subscription", () => {
  const picks: string[] = [];
  const first = "/revisions/1/explorer";
  const second = "/revisions/2/explorer";
  setActivePickerPage(first);
  const offFirst = onPickElement((id) => picks.push(`first ${id}`));
  setActivePickerPage(second);
  const offSecond = onPickElement((id) => picks.push(`second ${id}`));

  try {
    selectElement("wall");
    setActivePickerPage(null);
    selectElement("door");
    setActivePickerPage(first);
    selectElement("slab");
    assert.deepEqual(picks, ["second wall", "first slab"]);
  } finally {
    offFirst();
    offSecond();
    setActivePickerPage(null);
    selectElement(null);
  }
});
