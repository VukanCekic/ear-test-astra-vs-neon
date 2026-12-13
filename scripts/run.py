"""Fair ear re-run harness (13 Dec 2026): the same brief, files and folder for Astra (codex exec) and Neon (agy -p).

Each job = one stage x one model x one repeat (x one order for A/B stages). The job gets a fresh folder far from the
answer key ($EAR_RUNROOT/<random>), its clips copied in under neutral names (clip_a.mp4 ...), and one
prompt. The label map lives in this lab folder (jobs/<job>.json), never next to the clips.

  python run.py plan  --stages s0,s1,s2,s3 --reps 3        write job files
  python run.py go    [--jobs 4] [--only astra|neon]        run every job without an answer
"""
import argparse, json, os, pathlib, random, re, shutil, subprocess, sys, time, uuid
from concurrent.futures import ThreadPoolExecutor

LAB = pathlib.Path(__file__).resolve().parent.parent  # the repo root
CLIPS = LAB / "clips"
JOBS = LAB / "jobs"
RUNROOT = pathlib.Path(os.environ.get("EAR_RUNROOT", pathlib.Path.home() / "ear-runs"))
AGY = os.environ.get("AGY", "agy")
CODEX = "codex.cmd" if os.name == "nt" else "codex"
KEY = json.loads((LAB / "key" / "key.json").read_text(encoding="utf-8"))

FMT = {"astra": ("mp4", "Each MP4 is a black picture with an audio track; only the audio matters."),
       # 13 Dec: agy's read_file gives Neon only the video frames of an MP4 (no audio); MP3 and WAV arrive as audio.
       "neon": ("mp3", "Each file is an MP3 audio clip.")}
HEAD = ("You are a listening assistant. This folder holds audio clips: {files}. {fmt} Listen to every clip in full with your own built-in media / video "
        "understanding (for example a video_view or file-viewing tool with audio). Do NOT run shell commands, "
        "scripts, ffmpeg, python or any code, and do not open any other file. Answer only from what you hear.\n\n")
TAIL = "\n\nReply with ONLY one JSON object and nothing else."

STAGES = {}


def stage(name):
    def deco(f):
        STAGES[name] = f
        return f
    return deco


@stage("s0")
def s0(rng, order):
    srcs = ["c0", "c1", "c2"]; rng.shuffle(srcs)
    labels = {"clip_a": srcs[0], "clip_b": srcs[1], "clip_c": srcs[2]}
    q = ("For each clip: is there any sound at all? If there is, describe it briefly; if it is one steady pitch give "
         "the musical note (like C3) and its frequency in Hz; if it is a series of separate short sounds, count them "
         "and give the time in seconds where each one starts. "
         'JSON: {"clip_a": {"sound": true|false, "description": "...", "note": "... or null", "hz": <number or null>, '
         '"count": <number or null>, "starts_s": [<numbers>]}, "clip_b": {...}, "clip_c": {...}}')
    return labels, q


@stage("s1")
def s1(rng, order):
    labels = {"clip_a": "t1"}
    m = KEY["_meta"]
    q = (f"clip_a is a drum loop (kick and snare) at {m['bpm']:.0f} BPM in 4/4, 3 bars, starting on a downbeat at 0.00 s "
         f"(one beat = {m['beat_s']:.3f} s). Most hits sit on the beat grid. List every hit that is noticeably OFF the "
         "grid: which drum, the time it actually hits in seconds, and whether it is early or late. If none, give an "
         'empty list. JSON: {"off_grid": [{"drum": "kick|snare", "time_s": <number>, "early_or_late": "early|late"}]}')
    return labels, q


@stage("s2")
def s2(rng, order):
    labels = {"clip_a": "t2"}
    q = ("clip_a is a short electronic arrangement where instruments enter one after another. List every part you "
         "hear (use plain names like pad, bass, hi-hats, kick, snare, lead synth, riser, vocal ...), the time in seconds "
         "it first comes in, and the time it stops if it stops before the end of the clip. "
         'JSON: {"parts": [{"part": "...", "start_s": <number>, "end_s": <number or null>}]}')
    return labels, q


@stage("s3")
def s3(rng, order):
    # order 0: original first in every pair; order 1: modified first. Pairs shuffled, labels neutral.
    pairs = ["p1", "p2", "p3", "p4"]; rng.shuffle(pairs)
    labels, lines = {}, []
    letters = "abcdefgh"
    for i, p in enumerate(pairs):
        first, second = (f"{p}o", f"{p}m") if order == 0 else (f"{p}m", f"{p}o")
        x, y = f"clip_{letters[2 * i]}", f"clip_{letters[2 * i + 1]}"
        labels[x], labels[y] = first, second
        lines.append(f"pair {i + 1}: {x} then {y}")
    m = KEY["_meta"]
    q = (f"There are 4 pairs ({'; '.join(lines)}). In each pair both clips are the same 4-bar loop (kick, snare, "
         f"hi-hats, bass) at {m['bpm']:.0f} BPM, one bar = {m['bar_s']:.3f} s, except that there MAY be one change. "
         "For each pair: is there a difference? If yes, which part (kick, snare, hats, bass), which bar (1-4), and "
         "what the change is going from the FIRST clip to the SECOND (missing, added, louder, quieter, pitch lower, "
         "pitch higher, other). "
         'JSON: {"pairs": [{"pair": 1, "different": true|false, "part": "... or null", "bar": <1-4 or null>, '
         '"change": "... or null"}]}')
    return labels, q


L = "abcdefghijklmnopqrstuvwxyz"


@stage("s4")
def s4(rng, order):
    ds = sorted(KEY["s4"]); rng.shuffle(ds)
    labels = {f"clip_{L[i]}": f"s4_{d}" for i, d in enumerate(ds)}
    q = ("Each clip is one synth patch playing the same short phrase. Describe each patch with these fixed words: "
         "wave (sine, triangle, saw, square), brightness (dark, medium, bright), envelope (pluck = short decay to "
         "silence, pad = slow fade-in, sustained = instant start and holds), unison (thin = one voice, thick = "
         "several detuned voices / chorus-like beating), distortion (clean, driven), sub (yes = a sub-bass octave "
         "underneath, no), plus one short sentence in your own words. "
         'JSON: {"clip_a": {"wave": "...", "brightness": "...", "envelope": "...", "unison": "...", '
         '"distortion": "...", "sub": "...", "words": "..."}, ...one entry per clip}')
    return labels, q


@stage("s5")
def s5(rng, order):
    ms = sorted(KEY["s5"]); rng.shuffle(ms)
    labels = {f"clip_{L[i]}": f"s5_{m}" for i, m in enumerate(ms)}
    q = ("Each clip is one synth sound. Does anything in it MOVE or change over time while a note holds or repeats? "
         "For each movement: what moves (pick from: pitch, loudness, filter cutoff / brightness, waveform shape / "
         "wavetable position, stereo, noise), how fast (cycles per second, or \"per note\" if it restarts with every "
         "note), and how deep (subtle, medium, strong). If nothing moves, say static. "
         'JSON: {"clip_a": {"static": true|false, "moving": [{"what": "...", "rate_hz": <number or "per note">, '
         '"depth": "..."}]}, ...one entry per clip}')
    return labels, q


@stage("s6")
def s6(rng, order):
    # 6 knobs split over two jobs (order 0: k1-k3, order 1: k4-k6); near/far shuffled per triple
    ks = sorted(KEY["s6"])[:3] if order == 0 else sorted(KEY["s6"])[3:]
    labels, lines = {}, []
    for i, kk in enumerate(ks):
        cands = ["near", "far"]; rng.shuffle(cands)
        r, a, b = f"clip_{L[3 * i]}", f"clip_{L[3 * i + 1]}", f"clip_{L[3 * i + 2]}"
        labels[r], labels[a], labels[b] = f"s6_{kk}_ref", f"s6_{kk}_{cands[0]}", f"s6_{kk}_{cands[1]}"
        lines.append(f"set {i + 1}: reference {r}, candidates {a} and {b}")
    q = (f"There are 3 sets ({'; '.join(lines)}). In each set the two candidates are attempts to rebuild the "
         "reference synth patch; each candidate differs from the reference in ONE synth control only (the same "
         "control for both candidates in a set). For each set: which candidate is closer to the reference, and which "
         "control differs (pick one: filter cutoff, resonance, attack, release, drive, unison detune, wave, other). "
         'JSON: {"sets": [{"set": 1, "closer": "clip_x", "control": "..."}]}')
    return labels, q


@stage("s7")
def s7(rng, order):
    labels = {"clip_a": "s7_reel"}
    q = ("clip_a is a music bed with short sound effects dropped on top (whooshes, hits, pops, clicks, risers, "
         "camera shutters and similar). List every sound effect you hear on top of the music: the time in seconds "
         "where it starts and what kind it is. "
         'JSON: {"effects": [{"time_s": <number>, "kind": "..."}]}')
    return labels, q


@stage("s8")
def s8(rng, order):
    labels = {"clip_a": "s8_song"}
    q = ("clip_a is a 14-second excerpt of a finished song. List every part you hear (plain names like 808 / sub "
         "bass, kick, snare, hi-hat, ride, crash, pad, pluck, lead, vocal, FX / noise sweep ...), the time in seconds "
         "it first comes in (0 if it is already playing at the start) and when it stops if it stops before the end. "
         'JSON: {"parts": [{"part": "...", "start_s": <number>, "end_s": <number or null>}]}')
    return labels, q


@stage("s9")
def s9(rng, order):
    rs = sorted(KEY["s9"]); rng.shuffle(rs)
    labels, lines = {}, []
    for i, r in enumerate(rs):
        x, y = f"clip_{L[2 * i]}", f"clip_{L[2 * i + 1]}"
        labels[x], labels[y] = f"s9_{r}_ref", f"s9_{r}_new"
        lines.append(f"pair {i + 1}: {x} (reference render) and {y} (new render)")
    m = KEY["s9_meta"]
    q = (f"There are 4 pairs ({'; '.join(lines)}). Each pair is the same short techno excerpt ({m['bars']} bars at "
         f"{m['bpm']:.0f} BPM, one bar = {m['bar_s']:.3f} s) rendered by two "
         "programs. The new render may have ONE playback fault. For each pair: is the new render the same as the "
         "reference? If not: what is wrong (pick: click / dropout, reverb tail cut short, timing shift, missing part, "
         "level change, pitch change, other), and at what time in seconds. "
         'JSON: {"pairs": [{"pair": 1, "same": true|false, "fault": "... or null", "time_s": <number or null>}]}')
    return labels, q


@stage("s10")
def s10(rng, order):
    vs = list(KEY["s10"]["versions"]); rng.shuffle(vs)
    labels = {"clip_a": "s10_dry"}
    labels.update({f"clip_{L[i + 1]}": f"s10_{v}" for i, v in enumerate(vs)})
    q = ("clip_a is a dry synth phrase. Every other clip is that same phrase through an effect (or possibly no "
         "effect at all). For each of the other clips name the effect (pick one: chorus, delay / echo, tape (wow, "
         "flutter, hiss), vinyl crackle, bitcrush / lo-fi, reverb, none) and, for a delay, the echo time in "
         "milliseconds. "
         'JSON: {"clip_b": {"effect": "...", "delay_ms": <number or null>}, ...one entry per clip except clip_a}')
    return labels, q


def plan(stages, reps):
    JOBS.mkdir(exist_ok=True)
    n = 0
    for st in stages:
        orders = [0, 1] if st in ("s3", "s6") else [0]
        for rep in range(1, reps + 1):
            for order in orders:
                for model in ("astra", "neon"):
                    jid = f"{st}_r{rep}_o{order}_{model}"
                    jf = JOBS / f"{jid}.json"
                    if jf.exists():
                        continue
                    rng = random.Random(f"{st}-{rep}-{order}")          # same labels for both models
                    labels, q = STAGES[st](rng, order)
                    ext, fmt = FMT[model]
                    files = ", ".join(sorted(f"{k}.{ext}" for k in labels))
                    prompt = HEAD.format(files=files, fmt=fmt) + q + TAIL
                    jf.write_text(json.dumps({"id": jid, "stage": st, "rep": rep, "order": order, "model": model,
                                              "labels": labels, "prompt": prompt}, indent=1), encoding="utf-8")
                    n += 1
    print("planned", n, "jobs")


def first_json(text):
    for m in re.finditer(r"\{", text or ""):
        depth = 0
        for j in range(m.start(), len(text)):
            depth += text[j] == "{"
            depth -= text[j] == "}"
            if depth == 0:
                try:
                    return json.loads(text[m.start():j + 1])
                except Exception:
                    break
    return None


def run_job(jf):
    job = json.loads(jf.read_text(encoding="utf-8"))
    if job.get("answer") is not None or ("seconds" in job and not job.get("infra_error")):
        return
    folder = RUNROOT / uuid.uuid4().hex[:10]
    folder.mkdir(parents=True)
    for lab, src in job["labels"].items():
        ext = FMT[job["model"]][0]
        srcf = CLIPS / f"{src}.{ext}"
        if not srcf.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(CLIPS / f"{src}.wav"), "-c:a", "libmp3lame",
                            "-b:a", "192k", str(srcf)], check=True)
        shutil.copyfile(srcf, folder / f"{lab}.{ext}")
    t0 = time.time()
    if job["model"] == "astra":
        cmd = [CODEX, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only", "-m", "gpt-6.3-astra",
               "-c", "model_reasoning_effort=high", "--json", "-o", str(folder / "last.txt"), "-C", str(folder), "-"]
        stdin = job["prompt"]
    else:
        cmd = [AGY, "-p", job["prompt"], "--model", "gemini-4-neon-high", "--project",
               "default-cli-project", "--sandbox", "--output-format", "stream-json", "--print-timeout", "900s"]
        stdin = None
    try:
        r = subprocess.run(cmd, cwd=str(folder), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           input=stdin if stdin is not None else "", timeout=1000)
        out, err, code = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired:
        out, err, code = "", "timeout", -1
    secs = round(time.time() - t0, 1)
    (folder / "stdout.txt").write_text(out or "", encoding="utf-8")
    (folder / "stderr.txt").write_text(err or "", encoding="utf-8")
    tools = []
    if job["model"] == "astra":
        final = (folder / "last.txt").read_text(encoding="utf-8") if (folder / "last.txt").exists() else ""
        tools = re.findall(r'"tool":"([^"]+)"', out or "")
    else:
        final = ""
        for line in (out or "").splitlines():
            try:
                su = json.loads(line).get("step_update", {})
            except Exception:
                continue
            final += su.get("text_delta", "") if su.get("step_type") == "agent_response" else ""
            if su.get("tool_name") and su.get("state") in ("DONE", "ERROR"):
                tools.append(f'{su["tool_name"]}:{su["state"]}')
    job["tools"] = tools
    # a tool / API error before any listening (e.g. agy's 400 on an MCP schema) is not a listening result: rerun it
    job["infra_error"] = not first_json(final) and ('"status":"ERROR"' in (out or "") or (code != 0 and not tools))
    job.update({"folder": str(folder), "seconds": secs, "exit": code, "raw": (final or "")[-4000:],
                "answer": first_json(final)})
    # did it use a shell or code instead of listening?
    job["used_shell"] = any(re.search(r"command|shell|terminal|exec", t) for t in tools) or \
        '"type":"command_execution"' in (out or "")
    jf.write_text(json.dumps(job, indent=1), encoding="utf-8")
    print(job["id"], secs, "s", "ok" if job["answer"] else "NO ANSWER", "SHELL" if job["used_shell"] else "", flush=True)


def go(jobs, only, stages=None):
    files = sorted(JOBS.glob("*.json"))
    if stages:
        files = [f for f in files if f.stem.split("_")[0] in stages]
    files = [f for f in files if not only or f.stem.endswith(only)]
    # interleave models so neither waits behind the other
    with ThreadPoolExecutor(jobs) as ex:
        list(ex.map(run_job, files))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--stages", default="s0,s1,s2,s3")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only")
    a = ap.parse_args()
    if a.cmd == "plan":
        plan(a.stages.split(","), a.reps)
    elif a.cmd == "go":
        go(a.jobs, a.only, a.stages.split(",") if a.stages != "s0,s1,s2,s3" else None)
