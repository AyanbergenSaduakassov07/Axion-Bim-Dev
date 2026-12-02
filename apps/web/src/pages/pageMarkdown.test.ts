import assert from "node:assert/strict";
import { test } from "node:test";
import { applySlash, matchingCommands, mentionHref, pageBlocks, pieces, SLASH_COMMANDS, slashQuery } from "./pageMarkdown.ts";

test("headings, checklist, table, divider, callout and lists", () => {
  const md = "# Log\n- [x] Pour\n- [ ] Strip\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n---\n> Note\n> more\n- a\n1. one";
  assert.deepEqual(pageBlocks(md), [
    { kind: "h", level: 1, text: "Log" },
    { kind: "check", items: [{ done: true, text: "Pour" }, { done: false, text: "Strip" }] },
    { kind: "table", rows: [["A", "B"], ["1", "2"]] },
    { kind: "hr" },
    { kind: "callout", lines: ["Note", "more"] },
    { kind: "ul", items: ["a"] },
    { kind: "ol", items: ["one"] },
  ]);
});

test("a blank line splits paragraphs", () => {
  assert.deepEqual(pageBlocks("a\nb\n\nc"), [{ kind: "p", lines: ["a", "b"] }, { kind: "p", lines: ["c"] }]);
});

test("mentions become typed pieces next to bold and code", () => {
  assert.deepEqual(pieces("see @calc:12 and **@element:2O2Fr$t4X7Zf8NOew3FLOH**"), [
    { kind: "text", text: "see " },
    { kind: "mention", type: "calc", id: "12" },
    { kind: "text", text: " and **" },
    { kind: "mention", type: "element", id: "2O2Fr$t4X7Zf8NOew3FLOH" },
    { kind: "text", text: "**" },
  ]);
  assert.equal(mentionHref("calc", "12", { projectId: 3 }), "/projects/3/calculations?calc=12");
  assert.equal(mentionHref("clash", "9", { projectId: 3 }), "/projects/3");
  assert.equal(mentionHref("finding", "f-1", { projectId: 3 }), null);
  assert.equal(mentionHref("element", "a$b", { projectId: 3, revisionId: 5 }), "/revisions/5/explorer?focus=a%24b");
  assert.equal(mentionHref("finding", "f-1", { projectId: 3, revisionId: 5 }), "/revisions/5/quality?finding=f-1");
});

test("XSS: markup stays text and a mention id cannot carry it", () => {
  const evil = '<script>alert(1)</script> <img src=x onerror=alert(1)> @finding:1"><svg onload=alert(1)>';
  const all = pageBlocks(evil).flatMap((b) => ("lines" in b ? b.lines : []).flatMap(pieces));
  assert.deepEqual(all, [
    { kind: "text", text: "<script>alert(1)</script> <img src=x onerror=alert(1)> " },
    { kind: "mention", type: "finding", id: "1" },
    { kind: "text", text: '"><svg onload=alert(1)>' },
  ]);
  assert.ok(all.every((p) => ["text", "mention"].includes(p.kind))); // nothing parses to an HTML node
  assert.equal(mentionHref("element", "x", { projectId: 1, revisionId: 2 })?.includes("<"), false);
});

test("slash commands replace the typed /word", () => {
  assert.equal(slashQuery("abc\n/che", 8), "che");
  assert.equal(slashQuery("a /x", 4), null); // only at line start
  assert.deepEqual(matchingCommands("che").map((c) => c.id), ["checklist"]);
  assert.equal(matchingCommands("").length, SLASH_COMMANDS.length);
  const checklist = SLASH_COMMANDS.find((c) => c.id === "checklist")!;
  assert.deepEqual(applySlash("x\n/che", 6, checklist), { text: "x\n- [ ] ", caret: 8 });
});
