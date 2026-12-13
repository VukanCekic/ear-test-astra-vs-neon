"""Re-score every published answer from docs/data.json with score.py's own rules, without the run folders.
Prints the per-test table and fails if any run's score differs from the one published.

  python scripts/rescore.py
"""
import json, pathlib, statistics, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import score

ROOT = pathlib.Path(__file__).resolve().parent.parent
data = json.loads((ROOT / "docs" / "data.json").read_text(encoding="utf-8"))
bad = 0
print("| Test | Astra | Neon |\n|---|---|---|")
for s in data["stages"]:
    cells = []
    for m in ("astra", "neon"):
        reps = {}
        for r in s["runs"][m]:
            job = {"stage": s["id"], "model": m, "rep": r["rep"], "order": r["order"], "labels": r["labels"]}
            p, mx, _ = score.SCORERS[s["id"]](job, r["answer"] or {})
            if abs(float(p) - r["points"]) > 1e-9 or mx != r["max"]:
                bad += 1
                print(f"MISMATCH {s['id']} {m} rep {r['rep']} order {r['order']}: {p}/{mx} vs published {r['points']}/{r['max']}")
            t = reps.setdefault(r["rep"], [0.0, 0])
            t[0] += float(p); t[1] += mx
        pc = [100 * p / mx for p, mx in reps.values() if mx]
        cells.append(f"{statistics.mean(pc):.0f} % ({min(pc):.0f}-{max(pc):.0f})")
    print(f"| {s['name']} | {cells[0]} | {cells[1]} |")
print("all runs match the published scores" if not bad else f"{bad} runs differ")
sys.exit(1 if bad else 0)
