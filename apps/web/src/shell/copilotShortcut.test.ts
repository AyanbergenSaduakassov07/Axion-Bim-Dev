import assert from "node:assert/strict";
import { test } from "node:test";
import { copilotShortcutLabel, isCopilotShortcut, isMacPlatform } from "./copilotShortcut.ts";

const keys = (over: Partial<Parameters<typeof isCopilotShortcut>[0]>) =>
  ({ code: "KeyJ", ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...over });

test("macOS uses Cmd+J; Ctrl+J is left to the browser", () => {
  assert.equal(isCopilotShortcut(keys({ metaKey: true }), true), true);
  assert.equal(isCopilotShortcut(keys({ ctrlKey: true }), true), false);
});

test("Windows and Linux use Alt+J; Ctrl+J (downloads) and Ctrl+Shift+J (devtools) pass through", () => {
  assert.equal(isCopilotShortcut(keys({ altKey: true }), false), true);
  assert.equal(isCopilotShortcut(keys({ ctrlKey: true }), false), false);
  assert.equal(isCopilotShortcut(keys({ ctrlKey: true, shiftKey: true }), false), false);
  assert.equal(isCopilotShortcut(keys({ code: "KeyK", altKey: true }), false), false);
});

test("platform detection and labels", () => {
  assert.equal(isMacPlatform("MacIntel"), true);
  assert.equal(isMacPlatform("Win32"), false);
  assert.equal(isMacPlatform("Linux x86_64"), false);
  assert.equal(copilotShortcutLabel(true), "⌘J");
  assert.equal(copilotShortcutLabel(false), "Alt+J");
});
