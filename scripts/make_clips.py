"""Fair ear re-run, 13 Dec 2026: synthetic clips with a known answer key.

Every sound is synthesised here, so every answer is known to the sample. Writes clips/*.wav, clips/*.mp4
(black picture + AAC 192k) and key/key.json.
Run: python make_clips.py   (needs numpy, scipy, soundfile, ffmpeg on PATH)
"""
import json, pathlib, subprocess
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 44100
ROOT = pathlib.Path(__file__).resolve().parent.parent  # the repo root
CLIPS = ROOT / "clips"; KEY = ROOT / "key"
CLIPS.mkdir(exist_ok=True); KEY.mkdir(exist_ok=True)
rng = np.random.default_rng(1213)
BPM = 92.0
BEAT = 60.0 / BPM          # 0.6522 s
BAR = 4 * BEAT             # 2.6087 s


def buf(sec):
    return np.zeros(int(round(sec * SR)))


def place(dst, src, t, gain=1.0):
    i = int(round(t * SR)); j = min(len(dst), i + len(src))
    dst[i:j] += gain * src[: j - i]


def env(n, decay):
    return np.exp(-np.arange(n) / (decay * SR))


def bp(x, lo, hi):
    return sosfilt(butter(4, [lo, hi], btype="band", fs=SR, output="sos"), x)


def hp(x, f):
    return sosfilt(butter(4, f, btype="high", fs=SR, output="sos"), x)


def lp(x, f):
    return sosfilt(butter(4, f, btype="low", fs=SR, output="sos"), x)


import functools


@functools.lru_cache(None)
def kick():
    n = int(0.35 * SR); t = np.arange(n) / SR
    f = 50 + 110 * np.exp(-t / 0.04)
    return 0.9 * np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.09)


@functools.lru_cache(None)
def snare():
    n = int(0.25 * SR); t = np.arange(n) / SR
    noise = bp(rng.standard_normal(n), 1200, 7000) * env(n, 0.06)
    body = np.sin(2 * np.pi * 190 * t) * env(n, 0.04)
    return 0.55 * noise / np.max(np.abs(noise)) + 0.35 * body


@functools.lru_cache(None)
def hat():
    n = int(0.06 * SR)
    x = hp(rng.standard_normal(n), 7000) * env(n, 0.012)
    return 0.25 * x / np.max(np.abs(x))


def saw(freq, sec, cents=0.0):
    f = freq * 2 ** (cents / 1200); t = np.arange(int(sec * SR)) / SR
    return 2 * ((t * f) % 1.0) - 1


def note(freq, sec, cents=0.0, cutoff=600, gain=0.35):
    x = lp(saw(freq, sec, cents), cutoff)
    n = len(x); a = int(0.01 * SR); r = int(0.05 * SR)
    e = np.ones(n); e[:a] = np.linspace(0, 1, a); e[-r:] = np.linspace(1, 0, r)
    return gain * x * e


def pad(sec):
    x = sum(lp(saw(f, sec, d), 1800) for f, d in ((220, -8), (261.63, 6), (329.63, -4), (220, 9)))
    n = len(x); a = int(1.2 * SR)
    e = np.ones(n); e[:a] = np.linspace(0, 1, a); e[-int(0.3 * SR):] *= np.linspace(1, 0, int(0.3 * SR))
    return 0.12 * x * e


def lead_note(freq, sec):
    t = np.arange(int(sec * SR)) / SR
    x = np.sign(np.sin(2 * np.pi * freq * t)) * env(len(t), 0.25)
    return 0.12 * lp(x, 5000)


def riser(sec):
    n = int(sec * SR); x = rng.standard_normal(n); out = np.zeros(n); blk = 2048
    for i in range(0, n, blk):
        c = 300 + 6000 * (i / n) ** 2
        seg = bp(x[i:i + blk], c * 0.7, min(c * 1.4, 18000))
        out[i:i + len(seg)] = seg
    return 0.25 * out / np.max(np.abs(out)) * np.linspace(0.1, 1, n)


def drum_loop(bars, hats=True, hat_skip_bar=None, snare_gain_bar=None, kick_shift=None, snare_shift=None):
    """Kick on beats 1 and 3, snare on 2 and 4, hats on eighths. Returns (audio, hit list)."""
    x = buf(bars * BAR + 0.5); hits = []
    for b in range(bars):
        for beat in range(4):
            t = b * BAR + beat * BEAT
            if beat in (0, 2):
                tt = t + (kick_shift or {}).get((b, beat), 0.0)
                place(x, kick(), tt); hits.append(("kick", round(tt, 3)))
            else:
                tt = t + (snare_shift or {}).get((b, beat), 0.0)
                g = 2.0 if snare_gain_bar == b else 1.0       # +6 dB
                place(x, snare(), tt, g); hits.append(("snare", round(tt, 3)))
        if hats and hat_skip_bar != b:
            for e in range(8):
                place(x, hat(), b * BAR + e * BEAT / 2)
    return x, hits


def bassline(bars, flat_bar=None):
    x = buf(bars * BAR + 0.5)
    roots = [55.0, 55.0, 73.42, 65.41]
    for b in range(bars):
        for half in range(2):
            c = -30.0 if flat_bar == b else 0.0
            place(x, note(roots[b % 4], BAR / 2 - 0.02, cents=c), b * BAR + half * BAR / 2)
    return x


def write(name, x, normalise=True):
    if normalise:
        x = x / max(1e-9, np.max(np.abs(x))) * 0.89        # peak -1 dBFS, dual mono
    wav = CLIPS / f"{name}.wav"; mp4 = CLIPS / f"{name}.mp4"
    sf.write(wav, np.stack([x, x], 1), SR, subtype="PCM_16")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=10", "-i", str(wav),
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(mp4)],
                   check=True)
    return round(len(x) / SR, 2)


key = {}
# step 0: route canaries
key["c0_silence"] = {"dur": write("c0", buf(4.0), normalise=False), "sound": False}
t = np.arange(int(3 * SR)) / SR
key["c1_tone"] = {"dur": write("c1", 0.5 * np.sin(2 * np.pi * 440 * t) * np.minimum(1, np.minimum(t, 3 - t) / 0.05)),
                  "note": "A4", "hz": 440}

# T1 timing: 3 bars; kick of bar 2 beat 3 is 0.15 s late, snare of bar 3 beat 2 is 0.12 s early
x, hits = drum_loop(3, kick_shift={(1, 2): 0.15}, snare_shift={(2, 1): -0.12})
key["t1_timing"] = {"dur": write("t1", x), "hits": hits, "off_grid": [["kick", round(BAR + 2 * BEAT + 0.15, 3)],
                                                                    ["snare", round(2 * BAR + BEAT - 0.12, 3)]]}

# T2 parts: 8 bars, five parts enter at known times
bars = 8; x = buf(bars * BAR + 0.5)
place(x, pad(bars * BAR), 0.0)
place(x, bassline(bars - 1), BAR)
hats_only = buf(len(x) / SR)
for b in range(2, bars):
    for e in range(8):
        place(hats_only, hat(), b * BAR + e * BEAT / 2)
x += hats_only
mel = [659.25, 587.33, 523.25, 587.33, 659.25, 783.99, 659.25, 587.33]
for b in range(4, bars):
    for i in range(4):
        place(x, lead_note(mel[(b * 4 + i) % 8], BEAT * 0.9), b * BAR + i * BEAT)
place(x, riser(2 * BAR), 5 * BAR)
key["t2_parts"] = {"dur": write("t2", x), "parts": [
    {"part": "pad", "start": 0.0}, {"part": "bass", "start": round(BAR, 3)}, {"part": "hats", "start": round(2 * BAR, 3)},
    {"part": "lead", "start": round(4 * BAR, 3)}, {"part": "riser", "start": round(5 * BAR, 3), "end": round(7 * BAR, 3)}]}

# T3 A/B: a 4-bar loop (drums + bass); B differs in one way per pair
def loop4(**kw):
    d, _ = drum_loop(4, hat_skip_bar=kw.get("hat_skip_bar"), snare_gain_bar=kw.get("snare_gain_bar"))
    return d + bassline(4, flat_bar=kw.get("flat_bar"))

base = loop4()
pairs = {"p1": ({"hat_skip_bar": 2}, {"element": "hats", "change": "removed", "bar": 3}),
         "p2": ({"snare_gain_bar": 1}, {"element": "snare", "change": "louder", "bar": 2}),
         "p3": ({"flat_bar": 3}, {"element": "bass", "change": "flat", "bar": 4}),
         "p4": ({}, {"element": None, "change": "same", "bar": None})}
peak = None
for p, (kw, ans) in pairs.items():
    alt = loop4(**kw)
    # level both with one common gain so the change is not hidden by normalising each file
    g = 0.89 / max(np.max(np.abs(base)), np.max(np.abs(alt)))
    for tag, sig in (("o", base), ("m", alt)):
        name = f"{p}{tag}"; wav = CLIPS / f"{name}.wav"; mp4 = CLIPS / f"{name}.mp4"
        sf.write(wav, np.stack([sig * g, sig * g], 1), SR, subtype="PCM_16")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=10", "-i", str(wav),
                        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(mp4)],
                       check=True)
    key[f"t3_{p}"] = {"dur": round(len(base) / SR, 2), "orig": f"{p}o", "mod": f"{p}m", **ans}

key["_meta"] = {"bpm": BPM, "beat_s": round(BEAT, 4), "bar_s": round(BAR, 4), "sr": SR}
old = json.loads((KEY / "key.json").read_text(encoding="utf-8")) if (KEY / "key.json").exists() else {}
old.update(key)  # keep the keys of tests 4-10, which this script does not make
(KEY / "key.json").write_text(json.dumps(old, indent=1), encoding="utf-8")
print(json.dumps({k: v.get("dur") for k, v in key.items() if k != "_meta"}))
