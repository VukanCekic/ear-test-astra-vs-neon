"""Fact check of the clips against key.json before any model hears them (decoded from the MP4s, as the models get them)."""
import json, pathlib, subprocess
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parent.parent  # the repo root
key = json.loads((ROOT / "key" / "key.json").read_text(encoding="utf-8"))
SR = 44100
bar = key["_meta"]["bar_s"]


def load(name):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ROOT / "clips" / f"{name}.mp4"), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def rms_db(x):
    return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)


ok = True
# canaries
c0, c1 = load("c0"), load("c1")
print("c0 silence rms dB", round(rms_db(c0), 1)); ok &= rms_db(c0) < -90
f = np.fft.rfftfreq(len(c1), 1 / SR); pk = f[np.argmax(np.abs(np.fft.rfft(c1)))]
print("c1 peak Hz", round(pk, 1)); ok &= abs(pk - 440) < 2

# T1: low-band onsets (kick) and mid-band energy (snare) near each key time
t1 = load("t1")
def env_at(x, t, w=0.03):
    i = int(t * SR); return np.sqrt(np.mean(x[i:i + int(w * SR)] ** 2))
for kind, t in key["t1_timing"]["hits"]:
    e_on, e_before = env_at(t1, t), env_at(t1, t - 0.05)
    good = e_on > 3 * e_before
    ok &= good
    if not good:
        print("T1 hit not found", kind, t)
print("T1 hits checked", len(key["t1_timing"]["hits"]))

# T3: o vs m differ only inside the keyed bar; p4 identical
for p in ("p1", "p2", "p3", "p4"):
    o, m = load(f"{p}o"), load(f"{p}m"); n = min(len(o), len(m)); d = np.abs(o[:n] - m[:n])
    bars = [round(float(np.max(d[int(b * bar * SR):int((b + 1) * bar * SR)])), 4) for b in range(4)]
    want = key[f"t3_{p}"]["bar"]
    top = int(np.argmax(bars)) + 1
    rest = max(v for i, v in enumerate(bars) if i + 1 != top)
    print(p, "max diff per bar", bars, "-> largest in bar", top, f"({bars[top - 1] / max(rest, 1e-9):.1f}x the rest)", "key bar", want)
    if want is None:
        ok &= max(bars) == 0.0
    else:
        ok &= top == want and bars[top - 1] >= 3 * rest
print("ALL OK" if ok else "PROBLEM")
