import { createContext, useContext, useLayoutEffect, useSyncExternalStore } from "react";
import type { Viewer } from "../viewer/viewer";

/** The 3D view the command line drives and the element last picked in it. */
let state: { viewer: Viewer | null; selected: string | null } = { viewer: null, selected: null };
const listeners = new Set<() => void>();
const pickers = new Map<(globalId: string) => void, string | null>();
let activePickerPage: string | null = null;
const set = (next: typeof state) => {
  state = next;
  listeners.forEach((l) => l());
};

/** Register a ready viewer until its page hides or unmounts. */
export function registerViewer(viewer: Viewer): () => void {
  set({ viewer, selected: state.selected }); // a tree pick made while the model loaded stays selected
  const off = viewer.onSelect((selected) => state.viewer === viewer && set({ viewer, selected }));
  return () => {
    off();
    if (state.viewer === viewer) set({ viewer: null, selected: null });
  };
}

export const IsActivePageContext = createContext(true);

export function useRegisterViewer(viewer: Viewer | null): void {
  const isActive = useContext(IsActivePageContext);
  useLayoutEffect(() => (isActive && viewer ? registerViewer(viewer) : undefined), [isActive, viewer]);
}

export function setActivePickerPage(key: string | null): void {
  activePickerPage = key;
}

/** Select an element from outside the 3D view (tree, inspector link). The page that owns the view flies to it,
 * or, when the visible page has no listener, the active viewer focuses it directly. */
export function selectElement(globalId: string | null) {
  set({ ...state, selected: globalId });
  if (!globalId) return;
  const activePickers = [...pickers].filter(([, key]) => key === activePickerPage);
  if (activePickers.length) activePickers.forEach(([pick]) => pick(globalId));
  else state.viewer?.focus(globalId).catch(() => undefined); // no geometry or disposed: the panel still shows it
}

/** Subscribe the page mounting at the current location to outside selections. */
export function onPickElement(cb: (globalId: string) => void): () => void {
  pickers.set(cb, activePickerPage);
  return () => pickers.delete(cb);
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};
export const useActiveViewer = () => useSyncExternalStore(subscribe, () => state);
