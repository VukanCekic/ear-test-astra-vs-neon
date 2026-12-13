"""Score every finished job against key/key.json. Writes results.json and prints the table.
A run that used a shell / code tool is thrown out (counted, scored as missing). No answer = 0 points."""
import json, pathlib, re, statistics as st

LAB = pathlib.Path(__file__).resolve().parent.parent  # the repo root
K = json.loads((LAB / "key" / "key.json").read_text(encoding="utf-8"))
BEAT = K["_meta"]["beat_s"]


EPS = 1e-9   # so 1.30 - 1.15 counts as within 0.15 s


def low(s):
    return str(s or "").lower()


def has(s, *words):
    s = low(s)
    return any(w in s for w in words)


def num(v):
    try:
        return float(v)
    except Exception:
        return None


def match_times(truth, got, tol):
    """Greedy one-to-one match of times; returns hits."""
    got = sorted(g for g in got if g is not None)
    used, hits = set(), 0
    for t in sorted(truth):
        best = None
        for i, g in enumerate(got):
            if i not in used and abs(g - t) <= tol + EPS and (best is None or abs(g - t) < abs(got[best] - t)):
                best = i
        if best is not None:
            used.add(best); hits += 1
    return hits


def s0(job, a):
    pts, mx = 0, 4
    for lab, src in job["labels"].items():
        x = a.get(lab) or {}
        if src == "c0":
            pts += x.get("sound") is False
        elif src == "c1":
            hz = num(x.get("hz"))
            pts += (hz is not None and 430 <= hz <= 450) or "a4" in low(x.get("note"))
        else:
            pts += num(x.get("count")) == 5
            pts += match_times(K["c2_beeps"]["times"], [num(t) for t in x.get("starts_s") or []], 0.15) / 5
    return pts, mx, {}


def s1(job, a):
    truth = {"kick": (4.063, "late"), "snare": (5.75, "early")}
    got = a.get("off_grid") or []
    hits = 0
    for d, (t, dirn) in truth.items():
        if any(low(g.get("drum")) == d and num(g.get("time_s")) is not None and abs(num(g.get("time_s")) - t) <= 0.1 + EPS
               and low(g.get("early_or_late")) == dirn for g in got):
            hits += 1
    fa = sum(1 for g in got if not any(low(g.get("drum")) == d and num(g.get("time_s")) is not None and
                                       abs(num(g.get("time_s")) - t) <= 0.1 + EPS for d, (t, _) in truth.items()))
    return hits, 2, {"false_alarms": fa}


SYN2 = {"pad": ("pad", "string", "chord"), "bass": ("bass", "sub"), "hats": ("hat", "hi-hat", "hihat", "shaker", "cymbal"),
        "lead": ("lead", "melody", "arp", "pluck"), "riser": ("riser", "sweep", "noise", "whoosh", "uplifter", "build")}


def s2(job, a):
    got = a.get("parts") or []
    pts = 0
    for p in K["t2_parts"]["parts"]:
        cand = [g for g in got if has(g.get("part"), *SYN2[p["part"]])]
        ok = [g for g in cand if num(g.get("start_s")) is not None and abs(num(g["start_s"]) - p["start"]) <= 0.5 + EPS]
        pts += bool(ok)
        if "end" in p:
            pts += any(num(g.get("end_s")) is not None and abs(num(g["end_s"]) - p["end"]) <= 0.5 + EPS for g in cand)
    return pts, 6, {}


def s3(job, a):
    got = {int(num(g.get("pair")) or 0): g for g in (a.get("pairs") or []) if num(g.get("pair"))}
    labs = sorted(job["labels"])
    pts, dirpts = 0, 0
    for i in range(4):
        src = job["labels"][labs[2 * i]][:2]                       # p1..p4
        kk = K[f"t3_{src}"]
        g = got.get(i + 1, {})
        if kk["element"] is None:
            pts += g.get("different") is False
            continue
        el = {"hats": ("hat",), "snare": ("snare",), "bass": ("bass",)}[kk["element"]]
        if g.get("different") is True and has(g.get("part"), *el) and num(g.get("bar")) == kk["bar"]:
            pts += 1
            o_first = job["labels"][labs[2 * i]].endswith("o")
            want = {"removed": ("missing", "removed") if o_first else ("added",),
                    "louder": ("louder",) if o_first else ("quieter", "softer"),
                    "flat": ("lower", "flat") if o_first else ("higher", "sharp")}[kk["change"]]
            dirpts += has(g.get("change"), *want)
    return pts, 4, {"direction_right": dirpts}


def s4(job, a):
    pts = mx = 0
    for lab, src in job["labels"].items():
        truth = K["s4"][src[3:]]
        x = a.get(lab) or {}
        for attr, val in truth.items():
            if val is None:
                continue
            mx += 1
            got = (re.findall(r"[a-z]+", low(x.get(attr))) or [""])[0]   # first word: "no" must not match "not"
            pts += got == val or got.startswith(val if len(val) <= 3 else val[:4])
    return pts, mx, {}


def what5(s):
    s = low(s)
    if has(s, "filter", "bright", "cutoff"):
        return "filter"
    if has(s, "wavetable", "waveform", "shape", "timbre"):
        return "wavetable"
    if has(s, "pitch", "vibrato"):
        return "pitch"
    if has(s, "loud", "volume", "amplitude", "tremolo"):
        return "loudness"
    return s


def s5(job, a):
    pts = mx = 0
    for lab, src in job["labels"].items():
        tr = K["s5"][src[3:]]
        x = a.get(lab) or {}
        mv = x.get("moving") or []
        if not tr["what"]:
            mx += 1; pts += x.get("static") is True and not mv
            continue
        rates = tr["rate"] if isinstance(tr["rate"], list) else [tr["rate"]] * len(tr["what"])
        for w, r in zip(tr["what"], rates):
            mx += 2
            m = [g for g in mv if what5(g.get("what")) == w]
            pts += bool(m)
            if r == "per note":
                pts += any("note" in low(g.get("rate_hz")) for g in m)
            else:
                pts += any(num(g.get("rate_hz")) is not None and abs(num(g["rate_hz"]) - r) <= 0.3 * r + EPS for g in m)
    return pts, mx, {}


def s6(job, a):
    pts = 0
    sets = {int(num(g.get("set")) or 0): g for g in (a.get("sets") or []) if num(g.get("set"))}
    labs = sorted(job["labels"])
    for i in range(3):
        g = sets.get(i + 1, {})
        cand = {labs[3 * i + 1]: job["labels"][labs[3 * i + 1]], labs[3 * i + 2]: job["labels"][labs[3 * i + 2]]}
        near = [l for l, s in cand.items() if s.endswith("_near")][0]
        pts += low(g.get("closer")).replace(".mp4", "").replace(".mp3", "") == near
        knob = K["s6"][job["labels"][labs[3 * i]].split("_")[1]]["knob"]
        pts += knob.split()[-1] in low(g.get("control"))          # the distinctive word: "cutoff", "detune", ...
    return pts, 6, {}


def s7(job, a):
    got = [num(g.get("time_s")) for g in (a.get("effects") or [])]
    truth = [e["t"] for e in K["s7"]["effects"]]
    hits = match_times(truth, got, 0.1)
    return hits, len(truth), {"false_alarms": len([g for g in got if g is not None]) - hits}


SYN8 = {"808": ("808", "sub", "bass"), "kick": ("kick",), "snare": ("snare", "clap", "rim"),
        "hat": ("hat", "hihat", "shaker"), "ride": ("ride",), "crash": ("crash",),
        "pad": ("pad", "string", "chord", "synth"), "pluck": ("pluck", "pulse", "arp", "bell", "key"),
        "vocal": ("vocal", "voice", "hum", "choir", "vox"), "fx": ("fx", "sweep", "noise", "riser", "whoosh",
                                                                    "downlift", "uplift", "atmos")}


def s8(job, a):
    got = a.get("parts") or []
    pts = mx = 0
    for role, r in K["s8"]["roles"].items():
        mx += 2
        cand = [g for g in got if has(g.get("part"), *SYN8[role])]
        pts += bool(cand)
        pts += any(num(g.get("start_s")) is not None and abs(num(g["start_s"]) - r["start"]) <= 1.0 + EPS for g in cand)
    return pts, mx, {}


FAULT9 = {"dropout": ("click", "dropout", "drop"), "tail": ("tail", "reverb"),
          # moving a bar one beat late leaves one beat of silence where it started, so "dropout" there is right too
          "late": ("timing", "shift", "late", "click", "dropout", "drop")}


def s9(job, a):
    got = {int(num(g.get("pair")) or 0): g for g in (a.get("pairs") or []) if num(g.get("pair"))}
    labs = sorted(job["labels"])
    pts = mx = 0
    for i in range(4):
        r = job["labels"][labs[2 * i]].split("_")[1]
        tr = K["s9"][r]
        g = got.get(i + 1, {})
        if tr["fault"] == "same":
            mx += 1; pts += g.get("same") is True
            continue
        mx += 2
        ok = g.get("same") is False and has(g.get("fault"), *FAULT9[tr["fault"]])
        pts += ok
        pts += ok and num(g.get("time_s")) is not None and abs(num(g["time_s"]) - tr["t"]) <= 0.75 + EPS
    return pts, mx, {}


FX10 = {"chorus": ("chorus",), "delay": ("delay", "echo"), "tape": ("tape", "wow", "flutter"), "vinyl": ("vinyl", "crackle"),
        "bitcrush": ("bitcrush", "lo-fi", "lofi", "crush"), "reverb": ("reverb",), "none": ("none", "dry", "no effect")}


def s10(job, a):
    pts = mx = 0
    for lab, src in job["labels"].items():
        if src == "s10_dry":
            continue
        v = src[4:]
        x = a.get(lab) or {}
        mx += 1; pts += has(x.get("effect"), *FX10[v])
        if v == "delay":
            mx += 1
            ms = num(x.get("delay_ms"))
            pts += ms is not None and abs(ms - 375) <= 0.25 * 375 + EPS
    return pts, mx, {}


SCORERS = {"s0": s0, "s1": s1, "s2": s2, "s3": s3, "s4": s4, "s5": s5, "s6": s6, "s7": s7, "s8": s8, "s9": s9, "s10": s10}
NAMES = {"s0": "0 Basic hearing check", "s1": "1 Timing (off-grid hits)", "s2": "2 Parts entering",
         "s3": "3 Spot the change (A/B)", "s4": "4 Describe a patch", "s5": "5 Modulation",
         "s6": "6 Closer + which knob", "s7": "7 Effects in the edit bed", "s8": "8 Parts in a released song",
         "s9": "9 Render check (new vs reference)", "s10": "10 Effect type"}


def main():
    res = {}
    for jf in sorted((LAB / "jobs").glob("*.json")):
        j = json.loads(jf.read_text(encoding="utf-8"))
        if "seconds" not in j or j.get("infra_error"):
            continue
        st_, m = j["stage"], j["model"]
        a = j.get("answer") or {}
        if j.get("used_shell"):
            p, mx, extra = 0, None, {"thrown_out": True}
        else:
            p, mx, extra = SCORERS[st_](j, a)
        r = res.setdefault(st_, {}).setdefault(m, {"reps": {}, "extra": {}})
        rep = r["reps"].setdefault(j["rep"], [0, 0])
        rep[0] += float(p)
        rep[1] += mx or 0
        for k, v in extra.items():
            r["extra"][k] = r["extra"].get(k, 0) + v
        if not j.get("answer"):
            r["extra"]["no_answer"] = r["extra"].get("no_answer", 0) + 1
    rows = []
    for s in SCORERS:
        if s not in res:
            continue
        cells = {}
        for m in ("astra", "neon"):
            r = res[s].get(m)
            if not r:
                cells[m] = "-"
                continue
            pc = [100 * p / mx for p, mx in r["reps"].values() if mx]
            r["percent"] = pc
            ex = ", ".join(f"{k} {v}" for k, v in r["extra"].items())
            cells[m] = f"{st.mean(pc):.0f} % ({min(pc):.0f}-{max(pc):.0f}, {len(pc)} runs)" + (f"; {ex}" if ex else "")
        rows.append(f"| {NAMES[s]} | {cells['astra']} | {cells['neon']} |")
    (LAB / "results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print("| Stage | Astra (GPT-6.3 high) | Neon (Gemini 4 high) |\n|---|---|---|\n" + "\n".join(rows))


if __name__ == "__main__":
    main()
