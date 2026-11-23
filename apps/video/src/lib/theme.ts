import { loadFont as loadGeist } from "@remotion/google-fonts/Geist";
import { loadFont as loadMono } from "@remotion/google-fonts/GeistMono";

// Brand kit, same values as apps/landing (graphite + high-vis). Orange is reserved for findings and the CTA.
export const C = {
  bg: "#0F1110",
  paper: "#ECEAE4",
  dim: "#8C8F8A",
  line: "#2A2E2B",
  hv: "#FF5B1F",
  ok: "#9BD15A",
} as const;

export const SANS = loadGeist("normal", { weights: ["400", "500", "600"], subsets: ["latin", "cyrillic"] }).fontFamily;
export const MONO = loadMono("normal", { weights: ["400", "500"], subsets: ["latin"] }).fontFamily;

// Expo-out: fast start, long settle. Used for almost every entrance so the film has one motion voice.
export const EASE_OUT = [0.16, 1, 0.3, 1] as const;
