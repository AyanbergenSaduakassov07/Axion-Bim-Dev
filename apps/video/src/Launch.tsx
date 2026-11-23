import { AbsoluteFill, Html5Audio, Sequence, staticFile } from "remotion";
import { Agent } from "./scenes/Agent";
import { EndCard, Montage } from "./scenes/Close";
import { Audit, Hook } from "./scenes/Drawing";
import { Proof } from "./scenes/Proof";
import { Twin } from "./scenes/Twin";
import { C } from "./lib/theme";
import VO from "./vo.json";

const VOICE = "Charon"; // public/vo/<voice>/, made by scripts/voice.py

// 60 s master (prompts/MARKETING_VIDEO.md draft script). Seconds → frames at 30 fps.
export const SCENES = [
  { from: 0, to: 3, C: Hook },
  { from: 3, to: 8, C: Audit },
  { from: 8, to: 18, C: Agent },
  { from: 18, to: 33, C: Proof },
  { from: 33, to: 45, C: Twin },
  { from: 45, to: 53, C: Montage },
  { from: 53, to: 60, C: EndCard },
];
export const FPS = 30;
export const DURATION = 60 * FPS;

export const Launch = () => (
  <AbsoluteFill style={{ backgroundColor: C.bg }}>
    {SCENES.map(({ from, to, C: Scene }) => (
      <Sequence key={from} from={from * FPS} durationInFrames={(to - from) * FPS} premountFor={FPS}>
        <Scene />
      </Sequence>
    ))}
    <Html5Audio src={staticFile("music.wav")} volume={0.45} />
    {VO.map(({ id, at }) => (
      <Sequence key={id} from={Math.round(at * FPS)} layout="none">
        <Html5Audio src={staticFile(`vo/${VOICE}/${id}.wav`)} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
