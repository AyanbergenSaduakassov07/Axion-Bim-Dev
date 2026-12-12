import type { FragmentsModel, MaterialDefinition } from "@thatopen/fragments";

// Large models appear a storey (or a slice of one) at a time so the page never stalls on one huge update.
/** Geometry elements above which a model loads in parts. Measured: the 73 MB hospital has 11 124
 * elements and ~1.55 M triangles; the 57 MB school 4 766; every sample below ~3 500 elements is a single room-sized job. */
export const LARGE_MODEL_ELEMENTS = 4000;
/** Elements shown per step: about 140-400 k triangles on the measured models. */
const REVEAL_CHUNK_ELEMENTS = 1000;
/** A reveal step that takes longer than this counts as a long task (budget from the P5 acceptance: 1 s). */
export const LONG_TASK_MS = 1000;

export type SpatialNode = { category?: string | null; localId?: number | null; children?: SpatialNode[] | null };

export const isLargeModel = (geometryElements: number) => geometryElements > LARGE_MODEL_ELEMENTS;

function descendants(node: SpatialNode, geometry: ReadonlySet<number>, out: number[]): number[] {
  if (node.localId != null && geometry.has(node.localId)) out.push(node.localId);
  for (const child of node.children ?? []) descendants(child, geometry, out);
  return out;
}

/** One group of geometry ids per storey in tree order, then everything outside a storey. */
export function storeyGroups(tree: SpatialNode, geometry: ReadonlySet<number>): number[][] {
  const groups: number[][] = [];
  const seen = new Set<number>();
  const visit = (node: SpatialNode) => {
    if (/STOREY/i.test(node.category ?? "")) {
      for (const storey of node.children ?? []) {
        const ids = descendants(storey, geometry, []).filter((id) => !seen.has(id));
        ids.forEach((id) => seen.add(id));
        if (ids.length) groups.push(ids);
      }
    } else node.children?.forEach(visit);
  };
  visit(tree);
  const rest = [...geometry].filter((id) => !seen.has(id));
  return rest.length ? [...groups, rest] : groups;
}

/** Split groups so no step exceeds `max` elements; order is kept. */
export function toChunks(groups: readonly number[][], max = REVEAL_CHUNK_ELEMENTS): number[][] {
  return groups.flatMap((ids) => Array.from({ length: Math.ceil(ids.length / max) }, (_, i) => ids.slice(i * max, (i + 1) * max)));
}

/** Reveal the focus independently of the chunks. An empty list ghosts an entire model, null clears ghosting. */
export async function setRevealFocus(
  model: Pick<FragmentsModel, "setVisible" | "highlight" | "setGhostItems" | "clearGhost">,
  focused: readonly { id: number; style: MaterialDefinition }[] | null,
): Promise<void> {
  if (focused === null) {
    model.clearGhost();
    return;
  }
  const ids = focused.map(({ id }) => id);
  if (ids.length) await model.setVisible(ids, true);
  await model.setGhostItems(ids, true);
  for (const { id, style } of focused) await model.highlight([id], style);
}

/** Show chunks one by one, handing control back between steps. Resolves with the elements shown. */
export async function revealInChunks(
  chunks: readonly number[][],
  show: (ids: number[]) => Promise<void>,
  yieldToBrowser: () => Promise<void>,
  onProgress: (shown: number) => void,
  cancelled: () => boolean = () => false,
): Promise<number> {
  let shown = 0;
  for (const [i, ids] of chunks.entries()) {
    if (cancelled()) break;
    performance.mark(`reveal-start-${i}`);
    await show(ids);
    performance.measure(`reveal-${i}`, `reveal-start-${i}`);
    shown += ids.length;
    onProgress(shown);
    await yieldToBrowser();
  }
  return shown;
}

export const nextFrame = () => new Promise<void>((resolve) => setTimeout(resolve, 0));
