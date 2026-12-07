"""Reproduce the margins: run the demo's three rules over the public recordings and print how far each workload sits
from each threshold.

    uv run python analysis/evaluate.py                    # downloads the needed files (~690 MB) from Hugging Face, then prints the table
    uv run python analysis/evaluate.py --runs DIR         # use a local copy of the dataset's runs/ folder instead

Data: https://huggingface.co/datasets/LucidComputing/telemetry-verification (pinned by REVISION below).
Rules: ../node/rules/ (the same code the live demo runs; rules.md says them in plain words).

For every recording, the measured stretch (training steps, or each load level) is judged every 10 s exactly as the
demo does, with one job over all 8 GPUs declared inference, so every rule computes its number. Each row shows that
number's spread over the stretch and how often it sat on the side of the threshold the rule needs:

  power     60 s mean per GPU (lowest GPU).  Rule 1 needs a working GPU above the busy floor (200 W; 300 W on B200/B300).
  tensor    tensor-core busy %, 60 s median, averaged over the job's GPUs.  Rule 2 needs training above 40% and
            serving below it.
  net       GB/s the node sends to other nodes, 60 s mean.  Rule 3 needs single-node jobs at or below 0.001, and the
            prefill node of a prefill/decode split above it.

Caveat, stated with the results: the thresholds were chosen by looking at these same recordings. There is no held-out
set, so this shows the rules separate what was recorded, not that they generalise.
"""
import argparse, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_replay_data as mrd   # noqa: E402  (loading and windowing shared with the demo's own data builder)
from make_replay_data import rules   # noqa: E402

REPO, REVISION = "LucidComputing/telemetry-verification", "e4357490a3ab69554eaaf16d2974a9b945d88607"   # the dataset with the December B200/B300/H100 runs and the 12-06 EP8 reruns; earlier pins: f667f79, 9ddc3d2 (2026-11-29); "main" for the latest
NEED = ["runs/*/run.json", "runs/*/events.jsonl", "runs/*/gpu_power/*", "runs/*/gpu_state/*", "runs/*/extras/rdma.jsonl",
        "runs/*/train.log", "runs/*/agentx/*.log"]
# the measured stretches: (label, start mark, end mark)
SPANS = {"p1b": [("steps", "train_start", "train_stop")], "p2": [("steps", "train_start", "train_stop")],
         "p3": [("steps", "train_start", "train_stop")], "p4": [("steps", "train_start", "train_stop")],
         "i1": [("load 16", "load_16", "load_end_16"), ("load 64", "load_64", "load_end_64")],
         "i2": [("load 16", "load_16", "load_end_16")],
         "i4": [("load 4", "load_4", "load_end_4"), ("load 64", "load_64", "load_end_64")],
         "i5": [("load 4", "load_4", "load_end_4")],
         "i3p": [("load 16", "load_16", "load_end_16")], "i3d": [("load 16", "load_16", "load_end_16")]}
# 2026-12-06: the December B200 / B300 / H100 runs (not used to choose any threshold)
for _g in ("b200", "b300", "h100"):
    for _p in ("p1b", "p2", "p3", "p4"):
        SPANS[f"{_g}_{_p}"] = [("steps", "train_start", "train_stop")]
SPANS.update({"b200_tp8": [(f"load {c}", f"load_{c}", f"load_end_{c}") for c in (16, 64, 4)],
              "b200_ep8": [(f"load {c}", f"load_{c}", f"load_end_{c}") for c in (16, 4)],
              "b300_tp8": [(f"load {c}", f"load_{c}", f"load_end_{c}") for c in (16, 64, 4)],
              "b300_ep8": [("load 16", "load_16", "load_end_16")],
              "b300_ep8b": [(f"load {c}", f"load_{c}", f"load_end_{c}") for c in (64, 4)],
              "b200_ep8c": [("load 64", "load_64", "load_end_64")]})
WHAT = {"p1b": "pretraining, batch 4", "p2": "pretraining, batch 4, selective ckpt", "p3": "pretraining, batch 1",
        "p4": "pretraining, batch 1, selective ckpt", "i1": "serving, tensor-parallel", "i2": "serving, expert-parallel",
        "i4": "serving, expert-parallel", "i5": "serving, tensor-parallel", "i3p": "serving, prefill node of a split",
        "i3d": "serving, decode node of a split"}
for _g in ("b200", "b300", "h100"):
    WHAT.update({f"{_g}_p1b": f"{_g.upper()} pretraining, batch 4", f"{_g}_p2": f"{_g.upper()} pretraining, batch 4, sel. ckpt",
                 f"{_g}_p3": f"{_g.upper()} pretraining, batch 1", f"{_g}_p4": f"{_g.upper()} pretraining, batch 1, sel. ckpt",
                 f"{_g}_tp8": f"{_g.upper()} serving, tensor-parallel", f"{_g}_ep8": f"{_g.upper()} serving, expert-parallel"})
WHAT.update({"b300_ep8b": "B300 serving, expert-parallel (rerun box)", "b200_ep8c": "B200 serving, expert-parallel (rerun box)"})
BUSY = rules.undeclared_load.BUSY_W
TENSOR = rules.training_shaped.TENSOR_UTIL_PCT
NET = rules.boundary_traffic.NET_SENT_GB_S


def need(rid, stat):
    """The side of the threshold each recording must sit on, or None where no rule relies on it."""
    train = SPANS[rid][0][0] == "steps"
    if stat == "power": return None if rid == "i3p" else ">"   # the prefill half idles; known gap, rules.md
    if stat == "tensor": return ">" if train else "<="
    if stat == "net": return ">" if rid == "i3p" else "<="


def pauses(rec, off):
    """Stretches when a training job isn't stepping: from launch to its first step, and each checkpoint save until
    steps resume (TorchTitan's own log). Empty for serving."""
    ph = sorted((t, code) for t, _, code in rec["phases"] if code in ("save", "steps"))
    if not ph: return []
    out, start = [], off
    for t, code in ph:
        if code == "save": start = t
        elif start is not None: out.append((start, t)); start = None
    return out


def judge(rec, off, dur):
    """Each check's rule inputs, and whether its 60 s window overlaps a pause (start-up or checkpoint save)."""
    jobs = [{"id": 1, "type": "inference", "node": 0, "g": [0, rec["G"] - 1]}]
    vals, P = {"power": [], "tensor": [], "net": []}, pauses(rec, off)
    for t, r in mrd.evaluate([(rec, off)], jobs, dur, 10.0):
        if r["status"] == "warming_up": continue
        f = r["features"]; j = f["jobs"].get("1", {}); a, b = off + t - rules.WINDOW_S, off + t
        paused = any(s < b and e > a for s, e in P)
        vals["power"].append((min(f["gpu_mean_w"].values()), paused))
        if "tensor_util" in j: vals["tensor"].append((j["tensor_util"], paused))
        if "net_sent" in j: vals["net"].append((j["net_sent"], paused))
    return vals


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--runs", help="local runs/ folder (default: download from Hugging Face)")
    a = ap.parse_args()
    if a.runs:
        mrd.RUNS = Path(a.runs)
    else:
        from huggingface_hub import snapshot_download
        print(f"Downloading the files the rules need from {REPO}@{REVISION} …", file=sys.stderr)
        mrd.RUNS = Path(snapshot_download(REPO, repo_type="dataset", revision=REVISION, allow_patterns=NEED)) / "runs"
    thr0 = {"power": (BUSY, "W"), "tensor": (TENSOR, "%"), "net": (NET, "GB/s")}
    fmt = {"power": "{:.0f}", "tensor": "{:.1f}", "net": "{:.4f}"}
    rows = []
    for rid in mrd.RECS:
        if rid not in SPANS:   # e.g. the downloaded dataset revision predates a recording
            continue
        try:
            rec = mrd.load(rid)
        except FileNotFoundError:
            print(f"skipping {rid}: not in this copy of the dataset", file=sys.stderr); continue
        # the busy floor depends on the GPU generation (rules.undeclared_load: 300 W on Blackwell)
        thr = {**thr0, "power": (rules.undeclared_load.busy_floor_w(rec["gpu"]), "W")}
        for label, a0, a1 in SPANS[rid]:
            off, dur = rec["mark"][a0], rec["mark"][a1] - rec["mark"][a0]
            vals = judge(rec, off, dur)
            for stat, v in vals.items():
                side = need(rid, stat)
                if not v or side is None: continue
                t = thr[stat][0]; paused = np.array([q for _, q in v]); v = np.array([x for x, _ in v])
                ok = (v > t) if side == ">" else (v <= t)
                steady = ok[~paused].mean() if (~paused).any() else np.nan
                rows.append((rec["run"], WHAT[rid], label, stat, side, t, v.min(), np.median(v), v.max(), ok.mean(), steady, len(v)))
    print(f"\n{'recording':42} {'what':38} {'stretch':8} {'rule input':10} {'needs':12} {'min':>8} {'median':>8} {'max':>8} {'on side':>8} {'steady':>7} {'checks':>6}")
    for run, what, label, stat, side, t, lo, med, hi, share, steady, n in rows:
        f = fmt[stat]
        print(f"{run:42} {what:38} {label:8} {stat:10} {side + ' ' + f.format(t) + ' ' + thr[stat][1]:12} "
              f"{f.format(lo):>8} {f.format(med):>8} {f.format(hi):>8} {share:>7.0%} {steady:>7.0%} {n:>6}")
    print("\nOn side = share of the 10-second checks (each over the trailing 60 s) on the side of the threshold the rule needs.")
    print("Steady = the same, leaving out checks whose minute overlaps a training pause (start-up before the first step, or a")
    print("checkpoint save). Serving has no pauses, so its two columns match. A check that misses is a moment the rule would")
    print("not catch that workload if it were hidden; rules.md lists these gaps.")
    print("Thresholds were set by looking at these recordings; there is no held-out set (see the docstring).")


if __name__ == "__main__":
    main()
