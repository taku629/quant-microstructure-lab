#!/usr/bin/env python
"""Phase 18: timing versus direction in the degraded oracle.

Phase 17's degraded oracle flipped the sign of the realised h-ms return, so it
still withdrew a side only when the mid was about to move: it kept knowing
*when*. Phase 18 separates *when* from *which way*. All cells use Phase 7's
quoter and test days, the 10 ms refresh and the cancel action of Phases 16–17.

Signals on the 10 ms grid, for horizon h in {100, 200, 300, 500} ms:

* **T (timing only).** Phase 17's oracle at p = 0.5: it acts exactly where the
  realised h-ms return is non-zero, on a side that is right half the time.
* **D(p) (direction without timing).** The act mask is the oracle's own
  non-zero mask, circularly shifted by a random 1–23 h of grid points, so its
  rate and clustering are the oracle's but it is not aligned with the moves.
  Where it acts, the side is the sign of the next change of the mid (whenever
  it comes), right with probability p in {1.0, 0.9, 0.8, 0.7, 0.5}.
* **N = D(0.5)**: withdrawing at the same rate with no information at all.
  T − N is the value of timing; D(p) − N the value of direction without timing.

Latency L in {1, 5, 50} ms; two seeds for every T and D cell. Plan and
pre-registered hypotheses: docs/phase18-plan.md.

Stages:
  check   on all 72 symbol-days (no new statistic):
          * S0 and the perfect oracle (h = 500 ms, L = 5 ms) reproduce Phase 17;
          * the new signals have their stated properties.
  run     all cells (294 simulations per symbol-day), cached per symbol-day
  report  pooled statistics, hypotheses, tables, figure
  repro   rerun one symbol-day from scratch and compare with the cache

    python scripts/run_phase18.py --stage check --jobs 3
    python scripts/run_phase18.py --stage run --jobs 3
    python scripts/run_phase18.py --stage report
    python scripts/run_phase18.py --stage repro
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib
import json
import os
import platform
import subprocess
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

p16 = importlib.import_module("run_phase16")
p17 = importlib.import_module("run_phase17")

SYMBOLS = p16.SYMBOLS
TEST_DAYS = p16.TEST_DAYS
QUEUE_MODELS = p16.QUEUE_MODELS
MIN_FILLS = p16.MIN_FILLS
pooled = p16.pooled

HORIZONS_MS = (100, 200, 300, 500)
D_ACCURACIES = (1.0, 0.9, 0.8, 0.7, 0.5)
LATENCIES_MS = (1, 5, 50)
SEEDS = (0, 1)
REFRESH_MS = p17.REFRESH_MS  # 10 ms
BLOCK_US = p17.BLOCK_US  # one flip draw per 100 ms block, as in Phase 17
SHIFT_MIN_H, SHIFT_MAX_H = 1, 23  # circular shift of the act mask, hours
CACHE = "phase18"

# (name, text, a, b or None for "a > 0", side). Cells are (kind, h, p) at L = 5 ms; kind S0, T, D, F
# (F = Phase 17's perfect oracle). "gt": lower end > 0; "lt": upper end < 0. Both queue models.
HYPOTHESES = [
    ("H82", "timing alone beats always quoting: T(h = 500) − S0 > 0", ("T", 500, 0.5), ("S0", None, None), "gt"),
    ("H83", "timing is information, not the act of withdrawing: T(h = 500) − N(h = 500) > 0",
     ("T", 500, 0.5), ("D", 500, 0.5), "gt"),
    ("H84", "direction without timing has value: D(h = 500, p = 1) − N(h = 500) > 0",
     ("D", 500, 1.0), ("D", 500, 0.5), "gt"),
    ("H85", "perfect direction without timing still loses: D(h = 500, p = 1) PnL per fill < 0",
     ("D", 500, 1.0), None, "lt"),
]


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--stage", choices=["check", "run", "report", "repro"], default="check")
    p.add_argument("--symbols", nargs="+", default=SYMBOLS)
    p.add_argument("--days", nargs="+", default=None)
    p.add_argument("--data-root", default=str(ROOT / "data"))
    p.add_argument("--out", default=str(ROOT / "reports" / "phase18"))
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--mem-gb", type=float, default=13.5)
    p.add_argument("--rebuild", action="store_true")
    return p.parse_args()


# ----------------------------------------------------------------------------- signals
def d_seed(symbol: str, day, h: int, p: float, seed: int) -> int:
    return zlib.crc32(f"D|{symbol}|{day}|{h}|{p:.1f}|{seed}".encode())


def next_move_sign(ev_t: np.ndarray, ev_mid: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Sign of the next change of the observation-clock mid strictly after the state at t
    (0 if the mid never changes again, or before the first event)."""
    i0 = np.searchsorted(ev_t, t, side="right") - 1
    ch = np.flatnonzero(np.diff(ev_mid) != 0) + 1  # indices where the mid differs from the previous event
    k = np.searchsorted(ch, np.maximum(i0, 0), side="right")
    ok = (i0 >= 0) & (k < len(ch))
    j = ch[np.minimum(k, len(ch) - 1)]
    s = np.sign(ev_mid[j] - ev_mid[np.maximum(i0, 0)])
    return np.where(ok, s, 0.0)


def shift_points(n: int, g_ms: int, rng: np.random.Generator) -> int:
    per_h = 3_600_000 // g_ms
    lo, hi = SHIFT_MIN_H * per_h, min(SHIFT_MAX_H * per_h, n - SHIFT_MIN_H * per_h)
    return int(rng.integers(lo, hi + 1))


def direction_signal(t: np.ndarray, r: np.ndarray, nxt: np.ndarray, p: float, rng_seed: int) -> np.ndarray:
    """D(p): act where the circularly shifted non-zero mask of r is set; side = next-move sign,
    flipped with probability 1 − p per 100 ms block. Returns a signed indicator in {−1, 0, +1}."""
    rng = np.random.default_rng(rng_seed)
    act = np.roll(np.isfinite(r) & (r != 0), shift_points(len(r), REFRESH_MS, rng))
    blocks = np.asarray(t, np.int64) // BLOCK_US
    _, inv = np.unique(blocks, return_inverse=True)
    flip = (rng.random(inv.max() + 1) >= p)[inv]
    side = np.where(flip, -nxt, nxt)
    return np.where(act, side, 0.0)


class Day(p17.Day):
    """Phase 17's inputs, plus the direction-without-timing signal."""

    def __init__(self, symbol: str, day: dt.date, root: Path):
        super().__init__(symbol, day, root)
        self.dmode = None
        self._nxt = None

    def signal(self, h: int, g: int) -> tuple[np.ndarray, np.ndarray]:
        if self.dmode is None:
            return super().signal(h, g)
        p, seed = self.dmode
        t, r = p17.Day.signal(self, h, g)  # self.noise is None here: the realised return
        if self._nxt is None:
            self._nxt = next_move_sign(self.ev["local_timestamp"].to_numpy(), self.ev["mid"].to_numpy(), t)
        return t, direction_signal(t, r, self._nxt, p, d_seed(self.symbol, self.day, h, p, seed))

    def run18(self, kind: str, model: str, L: int, h: int | None = None, p: float = 1.0, seed: int = -1) -> dict:
        if kind == "S0":
            r = self.run17(model, L)
        elif kind in ("T", "F"):
            r = self.run17(model, L, h, p, seed)
        else:
            self.dmode = (p, seed)
            try:
                r = self.run("oracle", model, L, h, REFRESH_MS, "cancel") | {"accuracy": p, "seed": seed}
            finally:
                self.dmode = None
        return r | {"kind": kind}


def all_runs(x: Day) -> list[dict]:
    rows = []
    for model in QUEUE_MODELS:
        for L in LATENCIES_MS:
            rows.append(x.run18("S0", model, L))
            for h in HORIZONS_MS:
                for seed in SEEDS:
                    rows.append(x.run18("T", model, L, h, 0.5, seed))
                    for p in D_ACCURACIES:
                        rows.append(x.run18("D", model, L, h, p, seed))
    return rows


def design_counts() -> dict:
    per = len(QUEUE_MODELS) * len(LATENCIES_MS) * (1 + len(HORIZONS_MS) * len(SEEDS) * (1 + len(D_ACCURACIES)))
    return {"per_symbol_day": per, "total": per * len(SYMBOLS) * len(TEST_DAYS)}


# ----------------------------------------------------------------------------- jobs
def cache_file(root: Path, symbol: str, day) -> Path:
    return root / "processed" / CACHE / symbol / f"runs_{day}.csv"


def job_run(symbol: str, day: dt.date, root: Path, rebuild: bool) -> None:
    f = cache_file(root, symbol, day)
    if f.exists() and not rebuild:
        return
    t0 = time.time()
    x = Day(symbol, day, root)
    rows = all_runs(x)
    df = pd.DataFrame(rows).assign(symbol=symbol, date=day.isoformat(), seconds=round(time.time() - t0, 1),
                                   bookticker_sha256=x.sha["bookticker"], trades_sha256=x.sha["trades"])
    f.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(f.with_suffix(".tmp"), index=False)
    f.with_suffix(".tmp").rename(f)
    print(f"[run] {symbol} {day}: {len(rows)} runs, {time.time() - t0:.0f} s", flush=True)


def job_check(symbol: str, day: dt.date, root: Path, out: Path) -> None:
    """Against Phase 17's cache, and properties of the new signals (no new statistic)."""
    x = Day(symbol, day, root)
    ref = pd.read_csv(p17.cache_file(root, symbol, day))
    rows = []
    for model in QUEUE_MODELS:
        for kind, h in (("S0", None), ("F", 500)):
            r = x.run18(kind, model, 5, h, 1.0)
            if h is None:
                m = ref[(ref.strategy == "S0") & (ref.latency_ms == 5) & (ref.queue_model == model)]
            else:
                m = ref[(ref.strategy == "oracle") & (ref.latency_ms == 5) & (ref.queue_model == model)
                        & (ref.horizon_ms == h) & np.isclose(ref.accuracy, 1.0)]
            ok = len(m) == 1 and m["fills_sha256"].iloc[0] == r["fills_sha256"]
            rows.append({"item": f"{kind} h={h} L=5 {model}: fills = Phase 17", "identical": bool(ok)})
    t, r = p17.Day.signal(x, 500, REFRESH_MS)
    ev_t, ev_mid = x.ev["local_timestamp"].to_numpy(), x.ev["mid"].to_numpy()
    nxt = next_move_sign(ev_t, ev_mid, t)
    # next-move sign against a direct loop on a sample of grid points
    idx = np.random.default_rng(0).choice(len(t), 200, replace=False)
    direct = []
    for i in idx:
        i0 = np.searchsorted(ev_t, t[i], side="right") - 1
        j = i0 + 1
        while j < len(ev_mid) and ev_mid[j] == ev_mid[i0]:
            j += 1
        direct.append(0.0 if i0 < 0 or j >= len(ev_mid) else np.sign(ev_mid[j] - ev_mid[i0]))
    rows.append({"item": "next-move sign = direct loop on 200 grid points",
                 "identical": bool(np.array_equal(nxt[idx], np.array(direct)))})
    real = np.isfinite(r) & (r != 0)
    agree = (np.sign(r[real]) == nxt[real])
    rows.append({"item": f"next-move sign agrees with the realised 500 ms sign where non-zero ({agree.mean():.3f})",
                 "identical": True})
    for p in (1.0, 0.5):
        s = direction_signal(t, r, nxt, p, d_seed(symbol, day, 500, p, 0))
        s_b = direction_signal(t, r, nxt, p, d_seed(symbol, day, 500, p, 0))
        s1 = direction_signal(t, r, nxt, p, d_seed(symbol, day, 500, p, 1))
        act = s != 0
        rate_ok = abs(act.mean() - real.mean()) <= 0.01  # a circular shift keeps the count, bar end-of-day zeros
        overlap = float((act & real).sum() / max(act.sum(), 1))
        rows += [{"item": f"D p={p}: same seed gives the same signal", "identical": bool(np.array_equal(s, s_b))},
                 {"item": f"D p={p}: seeds 0 and 1 differ", "identical": bool(not np.array_equal(s, s1))},
                 {"item": f"D p={p}: act rate within 0.01 of the oracle's ({act.mean():.4f} vs {real.mean():.4f})",
                  "identical": bool(rate_ok)},
                 {"item": f"D p={p}: share of act points where the mid really moves within h ({overlap:.3f}; "
                          f"oracle base rate {real.mean():.3f})", "identical": True}]
        if p == 1.0:
            rows.append({"item": "D p=1: side = next-move sign wherever it acts",
                         "identical": bool(np.array_equal(s[act], nxt[act]))})
        else:
            hit = float((s[act] == nxt[act]).mean())
            rows.append({"item": f"D p=0.5: side right within 0.02 of 0.5 ({hit:.4f})",
                         "identical": bool(abs(hit - 0.5) <= 0.02)})
    df = pd.DataFrame(rows).assign(symbol=symbol, date=day.isoformat())
    f = out / "check" / f"check_{symbol}_{day}.csv"
    f.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(f, index=False)
    print(f"[check] {symbol} {day}: {int(df.identical.sum())} of {len(df)} identical", flush=True)


def run_parallel(stage: str, a, jobs: list[tuple]) -> None:
    """One subprocess per symbol-day, each on its own core, within the memory budget (as Phase 17)."""
    todo, running = list(jobs), []
    cores = sorted(os.sched_getaffinity(0))
    while todo or running:
        while todo and len(running) < a.jobs:
            used = sum(p16.job_gb(j) for j, _, _ in running)
            fits = [j for j in todo if not running or used + p16.job_gb(j) <= a.mem_gb]
            if not fits:
                break
            job = fits[0]
            todo.remove(job)
            busy = {c for _, _, c in running}
            core = next((c for c in cores if c not in busy), cores[0])
            cmd = [sys.executable, __file__, "--stage", stage, "--symbols", job[0], "--days", job[1].isoformat(),
                   "--data-root", a.data_root, "--out", a.out] + (["--rebuild"] if a.rebuild else [])
            print(f"[{stage}] start {job[0]} {job[1]} ({len(todo)} pending)", flush=True)
            running.append((job, subprocess.Popen(cmd, preexec_fn=lambda c=core: os.sched_setaffinity(0, {c})), core))
        time.sleep(2)
        for item in list(running):
            if item[1].poll() is not None:
                running.remove(item)
                if item[1].returncode != 0:
                    for _, p, _ in running:
                        p.terminate()
                    raise RuntimeError(f"{stage} failed for {item[0]}")


# ----------------------------------------------------------------------------- report
def load_runs(root: Path) -> pd.DataFrame:
    files = [cache_file(root, s, d) for s in SYMBOLS for d in TEST_DAYS]
    missing = [f for f in files if not f.exists()]
    if missing:
        raise FileNotFoundError(f"{len(missing)} symbol-days not run, e.g. {missing[0]}")
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    ok = df["n_fills"] >= MIN_FILLS
    for c in ("pnl", "spread", "adverse", "holding"):
        df[f"{c}_pf"] = np.where(ok, df[f"{c}_day"] / df["n_fills"].clip(lower=1), np.nan)
    return df


def select(df: pd.DataFrame, model: str, c: tuple, L: int = 5, value: str = "pnl_pf") -> pd.Series:
    """Daily values of one cell (kind, h, p), averaged over seeds within each symbol-day."""
    kind, h, p = c
    m = (df["queue_model"] == model) & (df["latency_ms"] == L) & (df["kind"] == kind)
    if kind != "S0":
        m &= (df["horizon_ms"] == h) & np.isclose(df["accuracy"], p)
    s = df[m].groupby(["symbol", "date"])[value].mean()
    if len(s) != len(SYMBOLS) * len(TEST_DAYS):
        raise ValueError(f"cell {c} L={L} {model}: {len(s)} symbol-days")
    return s


def all_cells() -> list[tuple]:
    return [("S0", None, None)] + [(k, h, p) for h in HORIZONS_MS
                                   for k, p in [("T", 0.5)] + [("D", q) for q in D_ACCURACIES]]


def label(c: tuple) -> str:
    kind, h, p = c
    return "S0" if kind == "S0" else f"{kind} h={h} p={p:.1f}"


def figure(cells_csv: Path, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    c = pd.read_csv(cells_csv)
    c = c[(c["value"] == "pnl_pf") & (c["latency_ms"] == 5)]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
    series = [("T", 0.5, "timing only (T)", "#2a6fdb"), ("D", 1.0, "direction only, p = 1 (D)", "#e07b1a"),
              ("D", 0.5, "no information (N)", "#7a7a7a")]
    for ax, model in zip(axes, QUEUE_MODELS):
        g = c[c["queue_model"] == model]
        s0 = g[g["cell"] == "S0"].iloc[0]
        ax.axhline(s0["mean"], color="#444", lw=1, ls="--", label="S0 (always quote)")
        for kind, p, name, col in series:
            rows = g[g["cell"].isin([label((kind, h, p)) for h in HORIZONS_MS])].copy()
            rows["h"] = rows["cell"].str.extract(r"h=(\d+)").astype(int)
            rows = rows.sort_values("h")
            ax.errorbar(rows["h"], rows["mean"], yerr=[rows["mean"] - rows["lo"], rows["hi"] - rows["mean"]],
                        marker="o", lw=2, capsize=3, color=col, label=name)
        ax.axhline(0, color="#222", lw=0.8)
        ax.set_title(f"{model} queue model, L = 5 ms")
        ax.set_xlabel("horizon h of the oracle it is built from (ms)")
        ax.set_xticks(HORIZONS_MS)
        ax.grid(alpha=0.2)
    axes[0].set_ylabel("PnL per fill, bps (pooled, 9 contracts × 8 days)")
    axes[1].legend(frameon=False, fontsize=8)
    fig.text(0.01, 0.01, "Refresh 10 ms, cancel. Simulated quoter at the touch; Binance USD-M, 2023-08 … 2024-03. "
             "Bars: pooled 95% interval.", fontsize=7, color="#555")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def stage_report(root: Path, out: Path) -> None:
    df = load_runs(root)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for model in QUEUE_MODELS:
        for L in LATENCIES_MS:
            for c in all_cells():
                for v in ("pnl_pf", "spread_pf", "adverse_pf", "holding_pf", "n_fills"):
                    rows.append({"queue_model": model, "latency_ms": L, "cell": label(c), "value": v}
                                | pooled(select(df, model, c, L, v)))
    cells = pd.DataFrame(rows)
    cells.to_csv(out / "cells.csv", index=False)

    # decomposition: T − N (timing), D(p) − N (direction without timing), T − S0, N − S0
    rows = []
    for model in QUEUE_MODELS:
        for L in LATENCIES_MS:
            s0 = select(df, model, ("S0", None, None), L)
            for h in HORIZONS_MS:
                n = select(df, model, ("D", h, 0.5), L)
                t = select(df, model, ("T", h, 0.5), L)
                comps = {"T - N (timing)": t - n, "T - S0": t - s0, "N - S0 (withdrawing, no information)": n - s0}
                for p in D_ACCURACIES[:-1]:
                    comps[f"D(p={p:.1f}) - N (direction without timing)"] = select(df, model, ("D", h, p), L) - n
                for name, d in comps.items():
                    rows.append({"queue_model": model, "latency_ms": L, "horizon_ms": h, "contrast": name}
                                | pooled(d))
    pd.DataFrame(rows).to_csv(out / "decomposition.csv", index=False)

    sd = df[df["kind"].isin(["T", "D"])].pivot_table(
        index=["queue_model", "latency_ms", "kind", "horizon_ms", "accuracy", "symbol", "date"],
        columns="seed", values="pnl_pf")
    gap = (sd[0] - sd[1]).abs().groupby(level=["queue_model", "kind", "horizon_ms", "accuracy"]).mean()
    gap.rename("mean_abs_seed_gap_pnl_pf").reset_index().to_csv(out / "seed_gap.csv", index=False)

    hyp = []
    for name, text, ca, cb, side in HYPOTHESES:
        r = {"hypothesis": name, "comparison": text,
             "criterion": ("pooled lower end > 0" if side == "gt" else "pooled upper end < 0")
             + " under both queue models"}
        holds = True
        for model in QUEUE_MODELS:
            d = select(df, model, ca) if cb is None else select(df, model, ca) - select(df, model, cb)
            q = pooled(d)
            r |= {f"{model} mean": q["mean"], f"{model} lo": q["lo"], f"{model} hi": q["hi"]}
            holds &= (q["lo"] > 0) if side == "gt" else (q["hi"] < 0)
        hyp.append(r | {"holds": bool(holds)})
    pd.DataFrame(hyp).to_csv(out / "hypotheses.csv", index=False)

    figure(out / "cells.csv", out / "fig1_timing_vs_direction.png")
    meta = {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
            "symbols": SYMBOLS, "test_days": [d.isoformat() for d in TEST_DAYS], "horizons_ms": HORIZONS_MS,
            "d_accuracies": D_ACCURACIES, "latencies_ms": LATENCIES_MS, "seeds": SEEDS, "refresh_ms": REFRESH_MS,
            "block_us": BLOCK_US, "shift_hours": [SHIFT_MIN_H, SHIFT_MAX_H], "design": design_counts(),
            "cpu_seconds_total": float(df.drop_duplicates(["symbol", "date"])["seconds"].sum()),
            "input_sha256": df.drop_duplicates(["symbol", "date"])[["symbol", "date", "bookticker_sha256",
                                                                     "trades_sha256"]].to_dict("records")}
    (out / "run_metadata.json").write_text(json.dumps(meta, indent=1, sort_keys=True))
    print(pd.DataFrame(hyp).to_string())


def stage_repro(root: Path, out: Path) -> None:
    symbol, day = "LTCUSDT", dt.date(2024, 3, 1)
    ref = pd.read_csv(cache_file(root, symbol, day))
    rows = pd.DataFrame(all_runs(Day(symbol, day, root)))
    keys = ["kind", "queue_model", "latency_ms", "horizon_ms", "accuracy", "seed"]
    m = ref.merge(rows, on=keys, suffixes=("_ref", "_new"), how="outer", indicator=True)
    same = (m["_merge"] == "both") & (m["fills_sha256_ref"] == m["fills_sha256_new"]) \
        & np.isclose(m["pnl_day_ref"], m["pnl_day_new"])
    res = pd.DataFrame([{"symbol": symbol, "date": day.isoformat(), "n_runs": len(rows),
                         "n_fill_digests_identical": int(same.sum()), "identical": bool(same.all())}])
    res.to_csv(out / "reproducibility.csv", index=False)
    print(res.to_string())


def main() -> None:
    a = parse_args()
    root, out = Path(a.data_root), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    days = [dt.date.fromisoformat(d) for d in a.days] if a.days else TEST_DAYS
    jobs = [(s, d) for s in a.symbols for d in days]
    if a.stage in ("check", "run") and a.jobs > 1 and len(jobs) > 1:
        run_parallel(a.stage, a, jobs)
    elif a.stage == "check":
        for s, d in jobs:
            job_check(s, d, root, out)
    elif a.stage == "run":
        for s, d in jobs:
            job_run(s, d, root, a.rebuild)
    elif a.stage == "report":
        stage_report(root, out)
    else:
        stage_repro(root, out)
    if a.stage == "check" and len(jobs) == len(SYMBOLS) * len(TEST_DAYS):
        c = pd.concat([pd.read_csv(f) for f in sorted((out / "check").glob("check_*.csv"))])
        c.to_csv(out / "check_vs_phase17.csv", index=False)
        print(f"[check] {int(c.identical.sum())} of {len(c)} items identical over "
              f"{c[['symbol', 'date']].drop_duplicates().shape[0]} symbol-days")


if __name__ == "__main__":
    main()
