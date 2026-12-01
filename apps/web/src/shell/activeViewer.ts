import { useSyncExternalStore } from "react";
import type { Viewer } from "../viewer/viewer";

/** The 3D view the command line drives (the last one mounted) and the element last picked in it. */
let state: { viewer: Viewer | null; selected: string | null } = { viewer: null, selected: null };
const listeners = new Set<() => void>();
const pickers = new Set<(globalId: string) => void>();
const set = (next: typeof state) => {
  state = next;
  listeners.forEach((l) => l());
};

/** Called by Viewport when a viewer is ready; the returned cleanup runs on unmount. */
export function registerViewer(viewer: Viewer): () => void {
  set({ viewer, selected: state.selected }); // a tree pick made while the model loaded stays selected
  const off = viewer.onSelect((selected) => state.viewer === viewer && set({ viewer, selected }));
  return () => {
    off();
    if (state.viewer === viewer) set({ viewer: null, selected: null });
  };
}

/** Select an element from outside the 3D view (tree, inspector link). The page that owns the view flies to it,
 * or, when no page listens, the active viewer focuses it directly. */
export function selectElement(globalId: string | null) {
  set({ ...state, selected: globalId });
  if (!globalId) return;
  if (pickers.size) pickers.forEach((p) => p(globalId));
  else state.viewer?.focus(globalId).catch(() => undefined); // no geometry or disposed: the panel still shows it
}

/** Subscribe a page to outside selections; returns the cleanup. */
export function onPickElement(cb: (globalId: string) => void): () => void {
  pickers.add(cb);
  return () => pickers.delete(cb);
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};
export const useActiveViewer = () => useSyncExternalStore(subscribe, () => state);
