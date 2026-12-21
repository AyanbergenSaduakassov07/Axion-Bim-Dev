import { useLayoutEffect, useRef, useState } from "react";
import { useDelayRender } from "remotion";

// Mounts one of the landing's imperative three.js scenes on a canvas, once, and redraws it whenever
// `draw` changes. The landing scenes are pure functions of their inputs (progress, angle), so a frame
// always renders the same picture: no requestAnimationFrame, no clocks.
export function useScene<T>(mount: (canvas: HTMLCanvasElement) => T, draw: (scene: T) => void, deps: unknown[]) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [scene, setScene] = useState<T | null>(null);
  const { delayRender, continueRender, cancelRender } = useDelayRender();
  const [handle] = useState(() => delayRender("mount three.js scene"));

  useLayoutEffect(() => {
    try {
      setScene(mount(ref.current!));
    } catch (e) {
      cancelRender(e);
    }
    // mount once per canvas; the scene owns its renderer for the component's lifetime
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useLayoutEffect(() => {
    if (!scene) return;
    draw(scene);
    continueRender(handle);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scene, ...deps]);

  return ref;
}
