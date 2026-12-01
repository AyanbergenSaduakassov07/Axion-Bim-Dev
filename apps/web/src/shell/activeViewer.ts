import { useSyncExternalStore } from "react";
import type { Viewer } from "../viewer/viewer";

/** The 3D view the command line drives (the last one mounted) and the element last picked in it. */
let state: { viewer: Viewer | null; selected: string | null } = { viewer: null, selected: null };
const listeners = new Set<() => void>();
const set = (next: typeof state) => {
  state = next;
  listeners.forEach((l) => l());
};

/** Called by Viewport when a viewer is ready; the returned cleanup runs on unmount. */
export function registerViewer(viewer: Viewer): () => void {
  set({ viewer, selected: null });
  const off = viewer.onSelect((selected) => state.viewer === viewer && set({ viewer, selected }));
  return () => {
    off();
    if (state.viewer === viewer) set({ viewer: null, selected: null });
  };
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};
export const useActiveViewer = () => useSyncExternalStore(subscribe, () => state);
