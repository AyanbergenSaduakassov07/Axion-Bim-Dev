// Ctrl+J opens downloads in Chrome and Firefox on Windows and Linux, and Ctrl+K is the command line, so only macOS keeps J.
type Keys = { code: string; ctrlKey: boolean; metaKey: boolean; altKey: boolean; shiftKey: boolean };

export const isMacPlatform = (platform: string) => /mac|iphone|ipad/i.test(platform);

/** Shown in the tooltip and the dock header. */
export const copilotShortcutLabel = (mac: boolean) => (mac ? "⌘J" : "Alt+J");

export function isCopilotShortcut(e: Keys, mac: boolean): boolean {
  if (e.code !== "KeyJ" || e.shiftKey) return false;
  return mac ? e.metaKey && !e.ctrlKey && !e.altKey : e.altKey && !e.ctrlKey && !e.metaKey;
}

export const onMac = () => isMacPlatform(navigator.platform);
