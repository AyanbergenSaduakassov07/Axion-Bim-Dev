// Render on demand: a frame of a 70 MB model costs hundreds of ms of main-thread time in software GL and a full
// GPU pass otherwise, so the scene is drawn only for a short tail after something changed, never while idle.
export const RENDER_TAIL_MS = 500; // covers camera damping and fragments tiles that stream in after an update

type Target = { needsUpdate: boolean };
type Clock = { now: () => number; frame: (cb: () => void) => number; cancel: (id: number) => void };

const browser: Clock = {
  now: () => performance.now(),
  frame: (cb) => requestAnimationFrame(cb),
  cancel: (id) => cancelAnimationFrame(id),
};

/** Returns `wake` (keep drawing for the tail) and `stop`. */
export function renderOnDemand(target: Target, clock: Clock = browser): { wake: () => void; stop: () => void } {
  let until = 0;
  let raf = 0;
  const tick = () => {
    target.needsUpdate = true;
    raf = clock.now() < until ? clock.frame(tick) : 0;
  };
  return {
    wake() {
      until = clock.now() + RENDER_TAIL_MS;
      if (!raf) tick();
    },
    stop() {
      if (raf) clock.cancel(raf);
      raf = 0;
      until = 0;
    },
  };
}
