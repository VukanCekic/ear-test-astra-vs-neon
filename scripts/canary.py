"""Un-guessable route canary c2: 5 short beeps at irregular times in 6 s. A model that gets no audio can't guess
the count and times (unlike 'silence' or 'A4 440 Hz'). Writes clips/c2.wav + c2.mp4 and adds c2 to key.json."""
import json, pathlib, subprocess
import numpy as np
import soundfile as sf

ROOT = pathlib.Path(__file__).resolve().parent.parent  # the repo root
SR = 44100
TIMES = [0.40, 1.15, 2.85, 3.30, 5.05]
x = np.zeros(int(6.0 * SR))
for t in TIMES:
    n = int(0.12 * SR); tt = np.arange(n) / SR
    beep = np.sin(2 * np.pi * 1000 * tt) * np.minimum(1, np.minimum(tt, 0.12 - tt) / 0.005)
    i = int(t * SR); x[i:i + n] += 0.5 * beep
sf.write(ROOT / "clips" / "c2.wav", np.stack([x, x], 1), SR, subtype="PCM_16")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=10", "-i",
                str(ROOT / "clips" / "c2.wav"), "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-b:a", "192k", str(ROOT / "clips" / "c2.mp4")], check=True)
kp = ROOT / "key" / "key.json"
k = json.loads(kp.read_text(encoding="utf-8"))
k["c2_beeps"] = {"dur": 6.0, "count": len(TIMES), "times": TIMES}
kp.write_text(json.dumps(k, indent=1), encoding="utf-8")
print("c2 written", TIMES)
