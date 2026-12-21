import { AbsoluteFill, Freeze, Html5Audio, Sequence, staticFile, useCurrentFrame } from "remotion";
import { FilmTexture, ScanEdge, useFilmLayout } from "./lib/film";
import { C, SANS } from "./lib/theme";
import { Agent } from "./scenes/Agent";
import { EndCard, Montage } from "./scenes/Close";
import { Audit, Hook } from "./scenes/Drawing";
import { Proof } from "./scenes/Proof";
import { Twin } from "./scenes/Twin";
import { CUTS, FPS, getCues, getSfx, getShots, musicVolume, sceneFrames, VOICE, type CutId, type SceneName } from "./timeline";

const SCENES = { hook: Hook, audit: Audit, agent: Agent, proof: Proof, twin: Twin, montage: Montage, end: EndCard };

function Shot({ scene, duration, wipe, previous }: {
  readonly scene: SceneName;
  readonly duration: number;
  readonly wipe?: "line" | "scan";
  readonly previous?: SceneName;
}) {
  const frame = useCurrentFrame();
  const Scene = SCENES[scene];
  const Prior = previous ? SCENES[previous] : null;
  const sourceFrames = scene === "proof" && duration < 2 * FPS ? 3 * FPS : sceneFrames[scene];
  const source = Math.min(sourceFrames - 1, Math.floor(frame * sourceFrames / duration));
  const progress = wipe ? Math.min(1, (frame + 1) / 11) : 1;
  return (
    <>
      {Prior && previous && progress < 1 && (
        <AbsoluteFill style={{ isolation: "isolate" }}>
          <Freeze frame={sceneFrames[previous] - 1}><Prior /></Freeze>
        </AbsoluteFill>
      )}
      <AbsoluteFill style={{ clipPath: progress < 1 ? `inset(0 ${(1 - progress) * 100}% 0 0)` : undefined }}>
        <Freeze frame={source}><Scene /></Freeze>
      </AbsoluteFill>
      {progress < 1 && <ScanEdge progress={progress} scan={wipe === "scan"} />}
    </>
  );
}

function Captions({ cues }: { readonly cues: ReturnType<typeof getCues> }) {
  const frame = useCurrentFrame();
  const { portrait } = useFilmLayout();
  const active = cues.find(({ at, frames }) => frame >= at && frame < at + frames);
  if (!active) return null;
  return (
    <div style={{
      position: "absolute", left: portrait ? 95 : 380, right: portrait ? 95 : 380,
      bottom: portrait ? 245 : 52, display: "flex", justifyContent: "center", textAlign: "center",
      fontFamily: SANS, fontSize: portrait ? 42 : 38, lineHeight: 1.23, fontWeight: 500, color: C.paper,
    }}>
      <div style={{ background: "#0F1110EB", padding: "14px 23px", borderRadius: 10 }}>{active.text}</div>
    </div>
  );
}

export type LaunchProps = { readonly cutId: CutId };

export const Launch = ({ cutId }: LaunchProps) => {
  const frame = useCurrentFrame();
  const cut = CUTS.find(({ id }) => id === cutId);
  if (!cut) throw new Error(`Unknown cut ${cutId}`);
  const shots = getShots(cut);
  const cues = getCues(cut);
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg }}>
      {shots.map(({ scene, from, duration, wipe }, index) => (
        <Sequence key={scene} from={from} durationInFrames={duration} premountFor={8}>
          <Shot scene={scene} duration={duration} wipe={wipe} previous={shots[index - 1]?.scene} />
        </Sequence>
      ))}
      <FilmTexture />
      <Captions cues={cues} />
      <Html5Audio src={staticFile("music.wav")} trimBefore={(60 - cut.seconds) * FPS} volume={musicVolume(frame, cues)} />
      {cues.map(({ id, at, frames, rate }) => (
        <Sequence key={id} from={at} durationInFrames={frames} layout="none">
          <Html5Audio src={staticFile(`vo/${VOICE}/${id}.wav`)} playbackRate={rate} volume={0.76} />
        </Sequence>
      ))}
      {getSfx(cut).map(({ name, gain, at }) => (
        <Sequence key={`${name}-${at}`} from={at} layout="none">
          <Html5Audio src={staticFile(`sfx/${name}.wav`)} volume={gain} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
