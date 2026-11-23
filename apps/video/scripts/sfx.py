"""Synthesize the five launch-film cues from tones and seeded noise."""

import logging
import wave
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

SAMPLE_RATE = 48_000
OUT = Path(__file__).resolve().parent.parent / "public/sfx"


def synthesize() -> dict[str, NDArray[np.float64]]:
    rng = np.random.default_rng(114)

    def time(seconds: float) -> NDArray[np.float64]:
        return np.arange(round(SAMPLE_RATE * seconds)) / SAMPLE_RATE

    def texture(t: NDArray[np.float64], smoothing: int) -> NDArray[np.float64]:
        return np.convolve(rng.standard_normal(t.size), np.ones(smoothing) / smoothing, mode="same")

    key = time(0.052)
    tick = time(0.14)
    whoosh = time(0.42)
    logo = time(0.52)
    rise = time(1.18)
    return {
        "key": texture(key, 6) * np.exp(-key * 110),
        "tick": (np.sin(2 * np.pi * 940 * tick) + 0.32 * np.sin(2 * np.pi * 1510 * tick))
        * (1 - np.exp(-tick * 950))
        * np.exp(-tick * 33),
        "whoosh": texture(whoosh, 25) * np.sin(np.pi * whoosh / 0.42) ** 2,
        "logo": (np.sin(2 * np.pi * (61 * logo - 14 * logo**2)) + 0.24 * np.sin(2 * np.pi * 102 * logo))
        * (1 - np.exp(-logo * 350))
        * np.exp(-logo * 10),
        "rise": (0.65 * texture(rise, 30) + 0.18 * np.sin(2 * np.pi * (115 * rise + 52 * rise**2)))
        * np.sin(np.pi * rise / 1.18) ** 2
        * (rise / 1.18) ** 0.7,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, signal in synthesize().items():
        shaped = signal / np.abs(signal).max() * 0.26
        shaped[:64] *= np.linspace(0, 1, 64)
        shaped[-128:] *= np.linspace(1, 0, 128)
        assert np.isfinite(shaped).all() and np.abs(shaped).max() <= 0.26
        with wave.open(str(OUT / f"{name}.wav"), "wb") as cue:
            cue.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            cue.writeframes((shaped * 32767).astype("<i2").tobytes())
    logging.getLogger(__name__).info("Wrote five original sound cues")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    main()
