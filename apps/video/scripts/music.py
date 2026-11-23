"""Synthesised score bed -> public/music.wav (no licence needed).

Usage: uv run --with numpy python scripts/music.py

Shape follows the cut: warm pad under the hook, full drop-out under "most drawings are wrong",
return with a pulse when the agent starts, swell into the end card, resolve.
"""

import wave
from pathlib import Path

import numpy as np

SR = 48000
LEN = 60.0
BPM = 96
CHORD_HZ = [73.42, 146.83, 220.0, 277.18, 329.63, 369.99]  # D2 D3 A3 C#4 E4 F#4: Dmaj9, open and hopeful
OUT = Path(__file__).resolve().parent.parent / "public/music.wav"

t = np.arange(int(SR * LEN)) / SR


def env(points: list[tuple[float, float]]) -> np.ndarray:
    xs, ys = zip(*points, strict=True)
    return np.interp(t, xs, ys)


def pad(detune: float) -> np.ndarray:
    out = np.zeros_like(t)
    for i, f in enumerate(CHORD_HZ):
        drift = 1 + detune * np.sin(2 * np.pi * (0.07 + 0.013 * i) * t)  # slow chorus, differs per channel
        phase = 2 * np.pi * f * np.cumsum(drift) / SR
        out += (np.sin(phase) + 0.25 * np.sin(2 * phase) + 0.08 * np.sin(3 * phase)) / (1 + 0.4 * i)
    return out


def hit(at: float, hz: float = 48.0) -> np.ndarray:
    d = np.clip(t - at, 0, None)
    return np.where(t >= at, np.sin(2 * np.pi * hz * d) * np.exp(-d * 2.2), 0.0)


level = env(
    [
        (0, 0),
        (2.5, 0.55),
        (3.45, 0.6),
        (3.55, 0),
        (8.35, 0),
        (9.5, 0.45),
        (33, 0.55),
        (45, 0.7),
        (53, 0.8),
        (57, 0.6),
        (60, 0),
    ]
)
beat = 0.5 + 0.5 * np.cos(2 * np.pi * t * BPM / 60 * 2) ** 8  # eighth-note breathing pulse
pulse_mix = env([(0, 0), (8.4, 0), (12, 0.35), (45, 0.55), (53, 0.2), (60, 0)])
shape = level * (1 - pulse_mix + pulse_mix * beat)
hits = 0.5 * (hit(8.4) + hit(53.0))

left, right = pad(0.0018) * shape + hits, pad(-0.0018) * shape + hits
stereo = np.stack([left, right], axis=1)
stereo *= 0.5 / np.abs(stereo).max()  # peak -6 dBFS leaves room for the voice

assert stereo.shape == (int(SR * LEN), 2) and np.abs(stereo[int(5 * SR)]).max() == 0  # drop-out holds

pcm = (stereo * 32767).astype("<i2")
OUT.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(OUT), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print(f"wrote {OUT} {LEN:.0f}s")  # noqa: T201
