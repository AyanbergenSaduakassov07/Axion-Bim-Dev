import { Composition } from "remotion";
import { Launch } from "./Launch";
import { CUTS, FPS, toFrame } from "./timeline";

export const RemotionRoot = () => (
  <>
    {CUTS.map(({ id, seconds, width, height }) => (
      <Composition key={id} id={id} component={Launch} defaultProps={{ cutId: id }}
        durationInFrames={toFrame(seconds)} fps={FPS} width={width} height={height} />
    ))}
  </>
);
