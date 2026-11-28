"""Objective-4 evaluation harness.

Runs a labelled folder of images through the SAME pipeline the app uses and
reports accuracy, per-class precision/recall/F1, a confusion matrix, how often
the app says "possible - verify" / "not identified", and how often it is
confidently wrong.

Folder layout (label = condition id from app/kb.json, or 'none' for photos that
should NOT be identified, e.g. other crops or non-plants):

    DATASET/
      maize/
        maize_fall_armyworm/ img1.jpg img2.jpg ...
        maize_common_rust/   ...
        none/                ...
      tomato/
        tomato_early_blight/ ...

Usage:
    python evaluate.py DATASET [--runs 1] [--out results.csv]

Without GEMINI_API_KEY the app is in DEMO mode and the numbers are meaningless;
the script warns you. Record the model name and date with your results.
"""
import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

from app import pipeline

EXT = {".jpg", ".jpeg", ".png", ".webp"}


def collect(root: Path):
    items = []
    for crop_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        for label_dir in sorted(p for p in crop_dir.iterdir() if p.is_dir()):
            for f in sorted(label_dir.iterdir()):
                if f.suffix.lower() in EXT:
                    items.append((f, crop_dir.name, label_dir.name))
    return items


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--runs", type=int, default=1, help="repeat the model call N times per image to test consistency")
    ap.add_argument("--out", default="results.csv")
    a = ap.parse_args()

    kb = pipeline.load_kb()
    if not pipeline.live_mode():
        print("WARNING: no GEMINI_API_KEY set -> DEMO mode. These results are NOT real.\n", file=sys.stderr)

    items = collect(Path(a.dataset))
    if not items:
        sys.exit("No images found. Expected DATASET/<crop>/<label_id>/<image>.")

    rows = []
    for path, crop, true in items:
        if crop not in kb["crops"]:
            print(f"skip {path}: unknown crop '{crop}'", file=sys.stderr); continue
        if true != "none" and true not in kb["by_id"]:
            print(f"skip {path}: unknown label '{true}'", file=sys.stderr); continue
        try:
            res = pipeline.identify(pipeline.prepare_image(path.read_bytes()), crop, kb, runs=a.runs)
        except (pipeline.ImageError, pipeline.ServiceError) as e:
            print(f"error {path}: {e}", file=sys.stderr); continue
        pred = res["condition"]["id"] if res["condition"] else "none"
        rows.append({"path": str(path), "crop": crop, "true": true, "pred": pred,
                     "outcome": res["outcome"], "confidence": res["confidence"],
                     "latency_ms": res["latency_ms"], "model": res["model"]})

    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    n = len(rows)
    correct = sum(r["true"] == r["pred"] for r in rows)
    ident = [r for r in rows if r["outcome"] == "identified"]
    ident_wrong = [r for r in ident if r["true"] != r["pred"]]
    outcomes = Counter(r["outcome"] for r in rows)

    print(f"Images evaluated: {n}   Model: {rows[0]['model']}   Runs/image: {a.runs}")
    print(f"Overall accuracy (all outcomes, 'not identified' counts as 'none'): {correct / n:.3f}")
    if ident:
        print(f"Accuracy when outcome = identified: {1 - len(ident_wrong) / len(ident):.3f}  ({len(ident)} images)")
    print(f"Confident-but-wrong rate (identified and wrong, of all images): {len(ident_wrong) / n:.3f}")
    print("Outcome distribution: " + ", ".join(f"{k}={v} ({v / n:.1%})" for k, v in sorted(outcomes.items())))
    print(f"Mean response time: {sum(r['latency_ms'] for r in rows) / n:.0f} ms\n")

    labels = sorted({r["true"] for r in rows} | {r["pred"] for r in rows})
    cm = defaultdict(int)
    for r in rows:
        cm[(r["true"], r["pred"])] += 1
    print(f"{'class':32s} {'prec':>6s} {'rec':>6s} {'f1':>6s} {'n':>4s}")
    f1s = []
    for lab in labels:
        tp = cm[(lab, lab)]
        fp = sum(cm[(o, lab)] for o in labels if o != lab)
        fn = sum(cm[(lab, o)] for o in labels if o != lab)
        p, r, f = prf(tp, fp, fn)
        support = tp + fn
        if support:
            f1s.append(f)
        print(f"{lab:32s} {p:6.3f} {r:6.3f} {f:6.3f} {support:4d}")
    print(f"\nMacro F1 (classes with examples): {sum(f1s) / len(f1s):.3f}\n")

    print("Confusion matrix (rows = true, columns = predicted):")
    short = {lab: lab[:10] for lab in labels}
    print(" " * 32 + " ".join(f"{short[l]:>10s}" for l in labels))
    for t in labels:
        print(f"{t:32s}" + " ".join(f"{cm[(t, p)]:10d}" for p in labels))
    print(f"\nPer-image results saved to {a.out}")


if __name__ == "__main__":
    main()
