// The only module that touches ThatOpen. Pages speak GlobalIds; localIds never leave this file.
import * as OBC from "@thatopen/components";
import * as FRAGS from "@thatopen/fragments";
import * as THREE from "three";
import { getCached, putCached } from "./cache";
import { renderOnDemand } from "./demand";
import { authFetch } from "../api/client";
import { wheelClassifier } from "./trackpad";
import { boxCorners, elementKey, fitBounds, MIN_ORBIT_DISTANCE, navBounds, sectionBounds, sectionPlanes, walkStride } from "./scene";
import type { ElementRef, Extent, RevisionFile } from "./scene";
import { measure, type Measurement } from "./measure";
import { isLargeModel, nextFrame, revealInChunks, setRevealFocus, storeyGroups, toChunks } from "./progressive";

export type FocusResult = "ok" | "no_geometry" | "not_found";
export type LoadStats = { ms: number; cached: boolean; bytes: number };
export type Viewer = {
  load(fileUrl: string, sha: string, onProgress?: (p: number) => void): Promise<LoadStats>;
  loadRevisions(files: readonly RevisionFile[], onProgress?: (p: number) => void): Promise<LoadStats>;
  focusElements(elements: readonly FocusRef[]): Promise<Map<string, FocusResult>>;
  sectionExtent(): Extent | null;
  setSection(section: Extent | null): void;
  /** Replace all highlights: one colour per group of GlobalIds. Empty map clears. */
  highlight(groups: Map<string, string[]>): Promise<void>;
  focus(globalId: string): Promise<FocusResult>;
  /** Show only these elements; null shows everything again. */
  isolate(globalIds: string[] | null): Promise<void>;
  setClassVisibility(ifcClass: string, visible: boolean): Promise<void>;
  onSelect(cb: (globalId: string | null) => void): () => void;
  /** While a callback is set, clicks pick surface points instead of elements; it gets each pair (null after one pick). */
  setMeasuring(cb: ((m: Measurement | null) => void) | null): void;
  /** Camera steps for button/keyboard navigation (trackpads make drag-orbit and pan awkward). */
  orbit(azimuthDeg: number, polarDeg: number): Promise<void>;
  /** factor > 1 moves closer, < 1 moves away; proportional to the current distance. */
  zoom(factor: number): Promise<void>;
  /** Steps in fractions of the current distance: x right, y up. */
  pan(x: number, y: number): Promise<void>;
  /** Walks in steps of a quarter stride: forward along the floor, right, up. Moves camera and pivot together. */
  walk(forward: number, right: number, up: number): Promise<void>;
  fitAll(): Promise<void>;
  /** Large models show a storey at a time; the callback gets elements shown and total until all are visible. */
  onReveal(cb: (shown: number, total: number) => void): () => void;
  /** A kept-alive page that is hidden stops rendering; ThatOpen otherwise draws every frame. */
  setPaused(paused: boolean): void;
  dispose(): void;
};

const FOCUS_COLOR = "#ffb300";
export const CLASH_COLORS = [FOCUS_COLOR, "#35c9ff"] as const;
/** Zones runs: the space is a see-through ghost so the element inside stays visible; inside-zone elements are muted. */
export const ZONE_LOOK = { color: "#94a3b8", opacity: 0.25 } as const;
export const SOFT_COLOR = "#94a3b8";
/** An element to highlight; colour and opacity default to the side's clash colour, opaque. */
export type FocusRef = ElementRef & { color?: string; opacity?: number };
const SINGLE_REVISION = -1;
const CONVERSION_LANES = 3;
const DEG = Math.PI / 180;
// camera-controls ACTION values; it is ThatOpen's dependency, not ours
const ACTION_TRUCK = 0b10;
const ACTION_DOLLY = 0b10000;
const PINCH_GAIN = 1.5;
const WALK_STEP = 0.25; // of the stride per key press; key repeat makes holding W a steady walk

const material = (color: string, opacity = 1): FRAGS.MaterialDefinition => ({
  color: new THREE.Color(color),
  renderedFaces: FRAGS.RenderedFaces.TWO,
  opacity,
  transparent: opacity < 1,
});

function createWorld(el: HTMLElement) {
  const components = new OBC.Components();
  const world = components.get(OBC.Worlds).create<OBC.SimpleScene, OBC.OrthoPerspectiveCamera, OBC.SimpleRenderer>();
  world.scene = new OBC.SimpleScene(components);
  world.scene.setup();
  world.scene.three.background = null; // let the panel colour show through
  world.renderer = new OBC.SimpleRenderer(components, el);
  world.camera = new OBC.OrthoPerspectiveCamera(components);
  components.init();
  components.get(OBC.Grids).create(world);
  const fragments = new FRAGS.FragmentsModels("/fragments-worker.mjs");
  fragments.settings.autoCoordinate = false; // apply the full IFC coordination matrices in revision order
  world.renderer.mode = OBC.RendererMode.MANUAL;
  const demand = renderOnDemand(world.renderer);
  const onCameraUpdate = () => {
    demand.wake();
    fragments.update().catch(() => {}).finally(demand.wake);
  };
  world.camera.controls.addEventListener("update", onCameraUpdate);
  world.camera.controls.dollyToCursor = true; // wheel and pinch move toward what is under the pointer
  const offWheel = trackpadNavigation(world.renderer.three.domElement, world.camera.controls);
  const inputs = ["pointerdown", "pointerup", "wheel", "keydown"] as const;
  inputs.forEach((type) => el.addEventListener(type, demand.wake, { passive: true }));
  const resized = new ResizeObserver(demand.wake);
  resized.observe(el);
  const offDemand = () => {
    inputs.forEach((type) => el.removeEventListener(type, demand.wake));
    resized.disconnect();
    demand.stop();
  };
  return { components, world, fragments, onCameraUpdate, offWheel, wake: demand.wake, offDemand };
}

type Controls = OBC.OrthoPerspectiveCamera["controls"];
type Camera = OBC.OrthoPerspectiveCamera["three"];

/** Pinch walks toward the cursor, two-finger scroll pans, a mouse wheel dollies. Returns a remover. */
function trackpadNavigation(dom: HTMLElement, controls: Controls): () => void {
  controls.infinityDolly = true;
  controls.minDistance = MIN_ORBIT_DISTANCE;
  const relayed = new WeakSet<Event>();
  const classify = wheelClassifier();
  const onWheel = (e: WheelEvent) => {
    if (relayed.has(e)) return;
    const intent = classify(e as WheelEvent & { wheelDeltaY?: number }, e.timeStamp);
    controls.mouseButtons.wheel = intent === "pan" ? ACTION_TRUCK : ACTION_DOLLY;
    if (intent !== "pinch") return;
    // camera-controls turns ctrl+wheel into a lens zoom that never moves the camera; relay it as a dolly
    e.preventDefault();
    e.stopImmediatePropagation();
    const walk = new WheelEvent("wheel", {
      deltaY: e.deltaY * PINCH_GAIN,
      clientX: e.clientX,
      clientY: e.clientY,
      bubbles: true,
      cancelable: true,
    });
    relayed.add(walk);
    dom.dispatchEvent(walk);
  };
  dom.addEventListener("wheel", onWheel, { capture: true, passive: false });
  return () => dom.removeEventListener("wheel", onWheel, { capture: true });
}

function convert(bytes: ArrayBuffer, signal: AbortSignal, onProgress?: (p: number) => void): Promise<Uint8Array> {
  signal.throwIfAborted();
  const worker = new Worker(new URL("./convert.worker.ts", import.meta.url), { type: "module" });
  let abort: () => void;
  return new Promise<Uint8Array>((resolve, reject) => {
    abort = () => reject(signal.reason);
    signal.addEventListener("abort", abort, { once: true });
    worker.onmessage = (e) => {
      if (e.data.progress != null) onProgress?.(e.data.progress);
      else if (e.data.done) resolve(e.data.done);
      else reject(new Error(`IFC conversion failed: ${e.data.error}`));
    };
    worker.onerror = (e) => reject(new Error(`IFC conversion worker crashed: ${e.message}`));
    worker.postMessage(bytes, [bytes]);
  }).finally(() => {
    signal.removeEventListener("abort", abort);
    worker.terminate();
  });
}

async function fetchBytes(url: string, signal: AbortSignal): Promise<ArrayBuffer> {
  const r = await authFetch(url, { signal });
  if (!r.ok) throw new Error(`Could not download the model file (HTTP ${r.status}).`);
  return r.arrayBuffer();
}

type LoadedModel = {
  model: FRAGS.FragmentsModel;
  geometry: Set<number>;
  spaces: Set<number>;
};

const EYE_HEIGHT = 1.6; // m (fragments geometry is in metres)
const FIT_CLASSES = [/^IFC(WALL|WALLSTANDARDCASE|CURTAINWALL|SLAB|ROOF|COLUMN|BEAM|DOOR|WINDOW|STAIR|STAIRFLIGHT)$/i];

async function hideSpaces(model: FRAGS.FragmentsModel) {
  // IfcSpace volumes hide the elements inside them.
  const byCat = await model.getItemsOfCategories([/^IFCSPACE$/i]);
  const ids = Object.values(byCat).flat();
  if (ids.length) await model.setVisible(ids, false);
  return new Set(ids);
}

async function loadRevision(
  core: FRAGS.FragmentsModels, file: RevisionFile, camera: Camera, signal: AbortSignal, onProgress: (p: number) => void,
) {
  let buf = await getCached(file.sha);
  const cached = buf != null;
  if (!buf) {
    buf = await convert(await fetchBytes(file.fileUrl, signal), signal, onProgress);
    signal.throwIfAborted();
    await putCached(file.sha, buf);
  }
  signal.throwIfAborted();
  const bytes = buf.byteLength;
  const model = await core.load(buf, { modelId: String(file.revisionId), camera });
  signal.throwIfAborted();
  onProgress(1);
  return { file, model, cached, bytes };
}

async function loadFiles(
  core: FRAGS.FragmentsModels, files: readonly RevisionFile[], camera: Camera, signal: AbortSignal, onProgress?: (p: number) => void,
) {
  const progress = files.map(() => 0);
  const results: Awaited<ReturnType<typeof loadRevision>>[] = [];
  const lanes = Math.min(files.length, CONVERSION_LANES);
  let next = 0;
  await Promise.all(Array.from({ length: lanes }, async () => {
    while (next < files.length) {
      const index = next++;
      results[index] = await loadRevision(core, files[index], camera, signal, (p) => {
        progress[index] = p;
        onProgress?.(progress.reduce((sum, value) => sum + value, 0) / files.length);
      });
    }
  }));
  return results;
}

export function createViewer(el: HTMLElement): Viewer {
  const { components, world, fragments, onCameraUpdate, offWheel, wake, offDemand } = createWorld(el);
  const abort = new AbortController();
  const models = new Map<number, LoadedModel>();
  const bounds = new THREE.Box3();
  const focus = new THREE.Box3();
  let clashHighlights: { m: LoadedModel; id: number }[] = [];
  // The target boundary alone let a pinch at the ground carry the camera below every model into a blank view:
  // keep it at eye height above the lowest building element.
  const camPos = new THREE.Vector3();
  world.camera.controls.addEventListener("update", () => {
    if (clashHighlights.length) return; // the floor guard can pan a close clash out of frame
    const c = world.camera.controls;
    const dy = focus.isEmpty() ? 0 : focus.min.y + EYE_HEIGHT - c.getPosition(camPos).y;
    if (dy > 0) c.elevate(dy, false);
  });
  const painted = new Map<number, string>();
  let focused: { id: number; guid: string } | null = null;
  const listeners = new Set<(g: string | null) => void>();
  const clipping: THREE.Plane[] = [];
  const renderer = world.renderer!.three;
  renderer.localClippingEnabled = true; // section planes go on model materials only, so the grid and box outline stay visible
  const sectionOutline = new THREE.Box3Helper(new THREE.Box3(), new THREE.Color(CLASH_COLORS[0]));
  sectionOutline.visible = false;
  world.scene.three.add(sectionOutline);

  const isModelNotFound = (err: unknown) =>
    String((err as Error)?.message ?? err).includes("Fragments: Model not found");

  const onUnhandledRejection = (event: PromiseRejectionEvent) => {
    if (abort.signal.aborted && isModelNotFound(event.reason)) event.preventDefault();
  };
  window.addEventListener("unhandledrejection", onUnhandledRejection);

  const need = () => {
    const m = models.get(SINGLE_REVISION);
    if (!m) throw new Error("No model loaded.");
    return m;
  };
  const ids = async (guids: string[]) =>
    (await need().model.getLocalIdsByGuids(guids)).filter((x): x is number => x != null);
  const render = () => {
    wake();
    return fragments.update(true).catch(() => {}).finally(wake);
  };

  async function mountModels(loaded: Awaited<ReturnType<typeof loadFiles>>) {
    const first = loaded.length > 1 ? await loaded[0].model.getCoordinationMatrix() : null;
    for (const { file, model } of loaded) {
      // Undo web-ifc's per-file recentering, then use one shared origin for GPU precision.
      // These are importer matrices, independent of IfcMapConversion/IfcSite checks.
      if (first && model !== loaded[0].model) {
        const own = await model.getCoordinationMatrix();
        model.object.applyMatrix4(first.clone().multiply(own.clone().invert()));
      }
      abort.signal.throwIfAborted();
      world.scene.three.add(model.object);
      model.onViewUpdated.add(wake); // tiles stream in after an update resolves
      model.object.updateMatrixWorld(true);
      model.useClippingPlanes(clipping);
      const spaces = await hideSpaces(model);
      const geometry = new Set(await model.getItemsIdsWithGeometry());
      const box = geometry.size ? await model.getMergedBox([...geometry]) : new THREE.Box3();
      models.set(file.revisionId, { model, geometry, spaces });
      bounds.union(box);
      // Fit frames the building, not the terrain: a site surface with trees made the house a speck in the middle.
      // MEP and infrastructure models have no envelope classes and fall back to the whole model.
      const envelope = Object.values(await model.getItemsOfCategories(FIT_CLASSES)).flat().filter((id) => geometry.has(id));
      focus.union(envelope.length ? await model.getMergedBox(envelope) : box);
      if (isLargeModel(geometry.size)) { // fit above used the whole model; only visibility is staged
        const shown = new Set([...geometry].filter((id) => !spaces.has(id)));
        const chunks = toChunks(storeyGroups(await model.getSpatialStructure(), shown));
        await model.setVisible([...shown], false);
        chunks.forEach((ids) => staged.set(ids, model));
      }
    }
    if (focus.isEmpty()) focus.copy(bounds);
    world.camera.controls.setBoundary(navBounds(bounds));
  }

  // Large models: chunks of element ids still hidden, each with its model. Isolate takes over visibility and stops the reveal.
  const staged = new Map<number[], FRAGS.FragmentsModel>();
  const revealListeners = new Set<(shown: number, total: number) => void>();
  let revealCancelled = false;
  const notifyReveal = (shown: number, total: number) => revealListeners.forEach((cb) => cb(shown, total));
  const showChunk = (ids: number[]) => staged.get(ids)!.setVisible(ids, true);

  /** First chunk before the first frame, the rest one per task so the page stays responsive. */
  async function startReveal() {
    const chunks = [...staged.keys()];
    if (!chunks.length) return;
    const total = chunks.reduce((n, c) => n + c.length, 0);
    await showChunk(chunks[0]);
    notifyReveal(chunks[0].length, total);
    const done = () => {
      revealCancelled = true;
      notifyReveal(total, total);
    };
    void revealInChunks(chunks.slice(1), showChunk, nextFrame, (n) => {
      notifyReveal(chunks[0].length + n, total);
      void render();
    }, () => revealCancelled || abort.signal.aborted).then(done, (err: unknown) => {
      if (!abort.signal.aborted) console.warn("[viewer] staged reveal failed", err);
    });
  }
  const takeOverVisibility = () => {
    if (!staged.size || revealCancelled) return;
    revealCancelled = true;
    const total = [...staged.keys()].reduce((n, c) => n + c.length, 0);
    notifyReveal(total, total);
  };

  async function restore(id: number) {
    const color = painted.get(id);
    if (color) await need().model.highlight([id], material(color));
    else await need().model.resetHighlight([id]);
  }

  async function fit(box: THREE.Box3, animate = true) {
    if (box.isEmpty() || abort.signal.aborted) return;
    const cam = world.camera.threePersp;
    world.camera.updateAspect();
    const { position, target, distance, near, far } = fitBounds(box, cam.quaternion, cam.getEffectiveFOV(), cam.aspect, bounds);
    cam.far = Math.max(cam.far, far);
    cam.near = near;
    cam.updateProjectionMatrix();
    const controls = world.camera.controls;
    controls.maxDistance = Math.max(controls.maxDistance, distance * 2);
    controls.minDistance = walkStride(bounds);
    const look = controls.setLookAt(position.x, position.y, position.z, target.x, target.y, target.z, animate);
    const recenter = controls.setFocalOffset(0, 0, 0, animate);
    if (!animate) controls.update(0);
    await Promise.all([look, recenter]);
  }

  async function select(guid: string | null, id: number | null) {
    if (focused) await restore(focused.id);
    focused = guid != null && id != null ? { id, guid } : null;
    if (focused) await need().model.highlight([focused.id], material(FOCUS_COLOR));
    await render();
  }

  const canvas = renderer.domElement;
  let measuring: ((m: Measurement | null) => void) | null = null;
  let picked: THREE.Vector3[] = [];
  const marks = new THREE.Group();
  world.scene.three.add(marks);
  const markMaterial = new THREE.MeshBasicMaterial({ color: FOCUS_COLOR, depthTest: false });
  const lineMaterial = new THREE.LineBasicMaterial({ color: FOCUS_COLOR, depthTest: false });
  const clearMarks = () => {
    marks.children.forEach((o) => (o as THREE.Mesh | THREE.Line).geometry.dispose());
    marks.clear();
    picked = [];
  };
  const addMark = (o: THREE.Object3D) => {
    o.renderOrder = 999; // drawn over the model so both ends stay visible
    marks.add(o);
  };

  async function pickPoint(mouse: THREE.Vector2) {
    let best: { point: THREE.Vector3; d: number } | null = null;
    for (const { model } of models.values()) {
      const hit = await model.raycast({ camera: world.camera.three, mouse, dom: canvas });
      const d = hit && (hit.rayDistance ?? hit.distance);
      if (hit && d != null && (!best || d < best.d)) best = { point: hit.point.clone(), d };
    }
    return best?.point ?? null;
  }

  async function addMeasurePoint(e: MouseEvent) {
    const p = await pickPoint(new THREE.Vector2(e.clientX, e.clientY));
    const cb = measuring;
    if (!p || !cb || abort.signal.aborted) return;
    if (picked.length === 2) clearMarks();
    picked.push(p);
    const radius = Math.max(bounds.getSize(new THREE.Vector3()).length() * 0.002, 0.01);
    const dot = new THREE.Mesh(new THREE.SphereGeometry(radius, 12, 8), markMaterial);
    dot.position.copy(p);
    addMark(dot);
    if (picked.length === 2) {
      addMark(new THREE.Line(new THREE.BufferGeometry().setFromPoints(picked), lineMaterial));
      cb(measure(picked[0].toArray(), picked[1].toArray()));
    } else cb(null);
    await render();
  }

  const onClick = async (e: MouseEvent) => {
    if (measuring) {
      await addMeasurePoint(e).catch((err: unknown) => {
        if (!abort.signal.aborted) console.warn("[viewer] measure pick failed", err);
      });
      return;
    }
    const m = models.get(SINGLE_REVISION);
    if (!m) return;
    try {
      const hit = await m.model.raycast({ camera: world.camera.three, mouse: new THREE.Vector2(e.clientX, e.clientY), dom: canvas });
      const guid = hit ? ((await m.model.getGuidsByLocalIds([hit.localId]))[0] ?? null) : null;
      if (abort.signal.aborted) return;
      await select(guid, hit?.localId ?? null);
      listeners.forEach((cb) => cb(guid));
    } catch (err) {
      if (!abort.signal.aborted) console.warn("[viewer] selection failed", err);
    }
  };
  canvas.addEventListener("click", onClick);
  // double-click a surface to orbit around it, so turning inside a room pivots on what you look at
  const onDoubleClick = async (e: MouseEvent) => {
    if (measuring) return;
    const p = await pickPoint(new THREE.Vector2(e.clientX, e.clientY)).catch(() => null);
    if (p && !abort.signal.aborted) world.camera.controls.setOrbitPoint(p.x, p.y, p.z);
  };
  canvas.addEventListener("dblclick", onDoubleClick);

  async function findElement(ref: ElementRef) {
    const m = models.get(ref.revisionId);
    if (!m) return null;
    const [id] = await m.model.getLocalIdsByGuids([ref.globalId]);
    return id == null ? null : { m, id };
  }

  async function load(files: readonly RevisionFile[], onProgress?: (p: number) => void): Promise<LoadStats> {
    const t0 = performance.now();
    const loaded = await loadFiles(fragments, files, world.camera.three, abort.signal, onProgress);
    await mountModels(loaded);
    await startReveal();
    await fit(focus, false);
    await render();
    abort.signal.throwIfAborted();
    const stats = {
      ms: Math.round(performance.now() - t0),
      cached: loaded.every((entry) => entry.cached),
      bytes: loaded.reduce((sum, entry) => sum + entry.bytes, 0),
    };
    exposeTestHook(viewer, () => focused?.guid ?? null, stats, () => world.camera.controls.distance, models, canvas, world.camera.three);
    return stats;
  }

  const viewer: Viewer = {
    load: (fileUrl, sha, onProgress) => load([{ revisionId: SINGLE_REVISION, fileUrl, sha }], onProgress),
    loadRevisions: load,
    async focusElements(elements) {
      const result = new Map<string, FocusResult>();
      const targets: { m: LoadedModel; id: number; style: FRAGS.MaterialDefinition }[] = [];
      for (const [i, ref] of elements.entries()) {
        const key = elementKey(ref);
        if (result.has(key)) continue;
        const item = await findElement(ref);
        if (!item || !item.m.geometry.has(item.id)) {
          result.set(key, item ? "no_geometry" : "not_found");
          continue;
        }
        targets.push({ ...item, style: material(ref.color ?? CLASH_COLORS[i % CLASH_COLORS.length], ref.opacity) });
        result.set(key, "ok");
      }

      for (const { m, id } of clashHighlights) {
        await m.model.resetHighlight([id]);
        if (m.spaces.has(id)) await m.model.setVisible([id], false);
      }
      clashHighlights = targets;
      await Promise.all([...models.values()].map((m) =>
        setRevealFocus(m.model, targets.length ? targets.filter((item) => item.m === m) : null),
      ));

      const box = new THREE.Box3();
      for (const { m, id } of targets) box.union(await m.model.getMergedBox([id]));
      await fit(box, false);
      await render();
      return result;
    },
    sectionExtent() {
      return bounds.isEmpty() ? null : { min: bounds.min.toArray(), max: bounds.max.toArray() };
    },
    setSection(section) {
      if (bounds.isEmpty()) return;
      clipping.splice(0, clipping.length, ...(section ? sectionPlanes(bounds, section) : []));
      sectionOutline.visible = section != null;
      if (section) sectionOutline.box.copy(sectionBounds(bounds, section));
      void render();
    },
    async highlight(groups) {
      const { model: m } = need();
      await m.resetHighlight();
      painted.clear();
      for (const [color, guids] of groups) {
        const local = await ids(guids);
        local.forEach((id) => painted.set(id, color));
        if (local.length) await m.highlight(local, material(color));
      }
      if (focused) await m.highlight([focused.id], material(FOCUS_COLOR));
      await render();
    },
    async focus(guid) {
      const [id] = await ids([guid]);
      if (id == null) return "not_found";
      const { model, geometry } = need();
      if (!geometry.has(id)) {
        await select(null, null);
        return "no_geometry";
      }
      await select(guid, id);
      await fit(await model.getMergedBox([id]));
      return "ok";
    },
    async isolate(guids) {
      takeOverVisibility();
      const { model: m } = need();
      if (guids == null) {
        await m.resetVisible();
        await hideSpaces(m);
      } else {
        await m.setVisible(undefined, false);
        await m.setVisible(await ids(guids), true);
      }
      await render();
    },
    async setClassVisibility(ifcClass, visible) {
      const { model: m } = need();
      const byCat = await m.getItemsOfCategories([new RegExp(`^${ifcClass}$`, "i")]);
      await m.setVisible(Object.values(byCat).flat(), visible);
      await render();
    },
    async orbit(azimuthDeg, polarDeg) {
      await world.camera.controls.rotate(azimuthDeg * DEG, polarDeg * DEG, true);
    },
    async zoom(factor) {
      const c = world.camera.controls;
      const step = c.distance * (1 - 1 / factor);
      // at the closest orbit distance keep moving along the view instead of stopping at the pivot
      await (c.distance - step < c.minDistance ? c.dollyInFixed(step, true) : c.dolly(step, true));
    },
    async walk(forward, right, up) {
      const c = world.camera.controls;
      const s = c.minDistance * WALK_STEP;
      await Promise.all([c.forward(forward * s, true), c.truck(right * s, 0, true), c.elevate(up * s, true)]);
    },
    async pan(x, y) {
      const c = world.camera.controls;
      await c.truck(x * c.distance, -y * c.distance, true);
    },
    async fitAll() {
      await fit(focus);
      await render();
    },
    onReveal(cb) {
      revealListeners.add(cb);
      return () => revealListeners.delete(cb);
    },
    onSelect(cb) {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    setMeasuring(cb) {
      measuring = cb;
      clearMarks();
      void render();
    },
    setPaused(paused) {
      world.renderer!.enabled = !paused;
      if (!paused) wake();
    },
    dispose() {
      if (abort.signal.aborted) return;
      abort.abort();
      canvas.removeEventListener("click", onClick);
      canvas.removeEventListener("dblclick", onDoubleClick);
      clearMarks();
      marks.removeFromParent();
      markMaterial.dispose();
      lineMaterial.dispose();
      offWheel();
      offDemand();
      world.camera.controls.removeEventListener("update", onCameraUpdate);
      listeners.clear();
      revealListeners.clear();
      sectionOutline.removeFromParent();
      sectionOutline.dispose();
      const hooks = window as unknown as Record<string, { owner: Viewer } | undefined>;
      if (import.meta.env.DEV && hooks.__axiomViewer?.owner === viewer) delete hooks.__axiomViewer;
      void fragments.dispose().catch((err: unknown) => {
        if (!isModelNotFound(err)) console.warn("[viewer] disposal failed", err);
      });
      components.dispose();
      setTimeout(() => {
        window.removeEventListener("unhandledrejection", onUnhandledRejection);
      }, 5000);
    },
  };
  return viewer;
}

/** Dev-only hook for Playwright and the load/memory measurement (P10 §6). */
function exposeTestHook(
  v: Viewer,
  lastFocused: () => string | null,
  stats: LoadStats,
  distance: () => number,
  models: Map<number, LoadedModel>,
  canvas: HTMLCanvasElement,
  camera: Camera,
) {
  if (!import.meta.env.DEV) return;
  const mem = (performance as { memory?: { usedJSHeapSize: number } }).memory;
  (window as unknown as Record<string, unknown>).__axiomViewer = {
    owner: v,
    focus: v.focus,
    focusElements: v.focusElements,
    revisionIds: () => [...models.keys()],
    async inspect({ revisionId, globalId }: ElementRef) {
      const m = models.get(revisionId);
      if (!m) return null;
      const [id] = await m.model.getLocalIdsByGuids([globalId]);
      if (id == null || !m.geometry.has(id)) return null;
      const box = await m.model.getMergedBox([id]);
      camera.updateMatrixWorld();
      const center = box.getCenter(new THREE.Vector3());
      const p = center.clone().project(camera);
      const { left, top, width, height } = canvas.getBoundingClientRect();
      const mouse = new THREE.Vector2(left + (p.x + 1) * width / 2, top + (1 - p.y) * height / 2);
      const inView = boxCorners(box).every((corner) => corner.project(camera).toArray().every((n) => Math.abs(n) < 1));
      const hit = inView && (await m.model.raycast({ camera, mouse, dom: canvas }))?.localId === id;
      const highlighted = (await m.model.getHighlightItemIds()).includes(id);
      return { center: center.toArray(), mouse: [mouse.x, mouse.y], inView, hit, highlighted };
    },
    lastFocused,
    distance,
    cameraPosition: () => camera.position.toArray(),
    stats,
    heapMB: mem ? Math.round(mem.usedJSHeapSize / 1e6) : null,
  };
}
