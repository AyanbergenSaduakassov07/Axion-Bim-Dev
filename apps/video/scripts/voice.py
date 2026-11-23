"""Voice-over as ONE continuous Gemini TTS take, split at its pauses -> public/vo/<voice>/<id>.wav.

One take keeps tone, pitch and breath consistent across lines (per-line requests drift and sound assembled).
Usage: GEMINI_API_KEY=... python3 scripts/voice.py [voice]   (TTS_MODEL overrides the model)
Lines and start times live in src/vo.json, shared with the composition.
"""

import array
import base64
import json
import logging
import os
import sys
import urllib.error
import urllib.request
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = os.environ.get("TTS_MODEL", "gemini-2.5-flash-preview-tts")
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
RATE = 24000  # Gemini TTS returns 16-bit mono PCM at 24 kHz
WIN = RATE // 50  # 20 ms analysis window
SILENT_RMS = 300  # below this a window counts as silence (16-bit scale)
PAD = int(0.06 * RATE)  # keep a little air around each line
MERGE = 12  # dips under 240 ms are breaths inside a phrase, not pauses

# Written as a director's note, not a tag list: the model follows a scene better than adjectives.
DIRECTION = """Perform the lines below as one English voice-over for Axiom, a short film following a drawing
through a real engineering workflow.  Talk to one colleague. Sound warm, present, and genuinely
pleased to explain what happens. Keep the diction clear and the cadence human.

Give each thought a distinct pitch contour. Start with light curiosity and a little lift on
“drawing.” In the audit, land each finding cleanly and let “two hundred and ninety kilometres”
register with a brief, restrained note of surprise. When the agent starts building, pick up the
energy with a smile in the voice. Slow very slightly on “signed record” and “verify.” Open up
again on “digital twin.” Finish with a warm, confident lift on “Your agent builds it” and a
grounded, memorable landing on “Axiom proves it.” Let the pitch and timing vary naturally within
sentences. Keep the positive energy conversational and specific.

Read only the quoted lines, in order, exactly as written, at around 165–175 words per minute
between lines. Leave a clear two-second pause between quotes. Say CAD as “cad,” IFC as the letters
I-F-C, and Axiom as “AK-see-um.”

"""

log = logging.getLogger("voice")


def synth(text: str, voice: str, key: str) -> bytes:
    body = json.dumps(
        {
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}},
            },
        }
    ).encode()
    req = urllib.request.Request(URL, body, {"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.load(r)
    return base64.b64decode(data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])


def runs(pcm: bytes) -> list[tuple[int, int]]:
    """Speech runs as (first, end) window indices; dips shorter than MERGE windows are joined."""
    s = array.array("h", pcm)
    loud = [
        (sum(x * x for x in s[i : i + WIN]) / WIN) ** 0.5 > SILENT_RMS for i in range(0, len(s) - WIN, WIN)
    ]
    out: list[tuple[int, int]] = []
    start = None
    for i, on in enumerate([*loud, False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            if out and start - out[-1][1] < MERGE:
                out[-1] = (out[-1][0], i)
            else:
                out.append((start, i))
            start = None
    return out


def group(durs: list[float], gaps: list[float], words: list[int]) -> list[int]:
    """Index of each line's first run: cut at long silences (gaps[k] precedes run k) while keeping
    each line's speech rate near the take's average, so a comma pause never steals a line break.
    """
    n, m = len(words), len(durs)
    if m < n:
        raise ValueError(f"found {m} speech runs, need at least {n}")
    rate = sum(durs) / sum(words)
    pre = [0.0]
    for d in durs:
        pre.append(pre[-1] + d)
    cost = [[float("inf")] * (m + 1) for _ in range(n + 1)]
    back = [[0] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(1, n + 1):
        for j in range(i, m - (n - i) + 1):
            for k in range(i - 1, j):
                dev = (pre[j] - pre[k]) / words[i - 1] / rate - 1
                c = cost[i - 1][k] + dev * dev - (gaps[k] if k else 0.0)
                if c < cost[i][j]:
                    cost[i][j], back[i][j] = c, k
    starts, j = [], m
    for i in range(n, 0, -1):
        j = back[i][j]
        starts.append(j)
    return starts[::-1]


def split(pcm: bytes, words: list[int]) -> list[tuple[int, int]]:
    """Sample ranges of each spoken line."""
    r = runs(pcm)
    durs = [(b - a) * WIN / RATE for a, b in r]
    gaps = [0.0] + [(r[k][0] - r[k - 1][1]) * WIN / RATE for k in range(1, len(r))]
    starts = [*group(durs, gaps, words), len(r)]
    total = len(pcm) // 2
    pairs = zip(starts, starts[1:], strict=False)
    return [(max(0, r[a][0] * WIN - PAD), min(total, r[b - 1][1] * WIN + PAD)) for a, b in pairs]


def write_wav(path: Path, samples: array.array) -> float:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(samples.tobytes())
    return len(samples) / RATE


def finish_take(pcm: bytes, lines_path: Path, out: Path) -> None:
    lines = json.loads(lines_path.read_text())
    samples = array.array("h", pcm)
    ranges = split(pcm, [len(line["text"].split()) for line in lines])
    updated = []
    for line, (start, end) in zip(lines, ranges, strict=True):
        duration = write_wav(out / f"{line['id']}.wav", samples[start:end])
        log.info("%s %.2fs  %s", line["id"], duration, line["text"])
        updated.append({**line, "dur": round(duration, 3)})
    lines_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    voice = next((a for a in sys.argv[1:] if not a.startswith("-")), "Aoede")
    lines_path = ROOT / "src/vo.json"
    out = ROOT / "public/vo" / voice
    if "--resplit" in sys.argv:  # re-cut the saved take without spending TTS quota
        with wave.open(str(out / "take.wav")) as w:
            pcm = w.readframes(w.getnframes())
    else:
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            sys.exit("GEMINI_API_KEY is not set")
        lines = json.loads(lines_path.read_text())
        script = DIRECTION + "\n".join(json.dumps(line["text"], ensure_ascii=False) for line in lines)
        try:
            pcm = synth(script, voice, key)
        except (urllib.error.URLError, KeyError) as e:
            sys.exit(f"tts: {e}")
        write_wav(out / "take.wav", array.array("h", pcm))
    try:
        finish_take(pcm, lines_path, out)
    except ValueError as e:
        sys.exit(f"{e}; full take kept at {out / 'take.wav'}")


if __name__ == "__main__":
    main()
