#!/usr/bin/env python
"""Phase 17: how much foresight, and how accurate, a quoter at the touch needs to break even.

Phase 16 bracketed the break-even point of a perfect oracle between 100 ms and
500 ms of foresight. Phase 17 fills that bracket and degrades the oracle. Both
use Phase 7's quoter and test days, and the Phase 16 oracle with a 10 ms
refresh and the cancel action:

* **horizon** h: 100, 200, 300 or 500 ms;
* **accuracy** p: 1.0, 0.9, 0.8, 0.7 or 0.6. The oracle's sign is flipped with
  probability 1 − p. One flip draw covers each 100 ms block of absolute time,
  so the noise flickers no faster than a 100 ms signal at any refresh;
* **latency** L: 1, 5 or 50 ms.

Each degraded cell runs with 2 noise seeds. Plan and pre-registered
hypotheses: docs/phase17-plan.md.

Stages:
  check   on all 72 symbol-days (no new statistic):
          * S0 and the perfect oracle (h = 100 and 500 ms, L = 5 ms) reproduce
            Phase 16's fills exactly;
          * the flip draws have the stated properties.
  run     all cells (222 simulations per symbol-day), cached per symbol-day
  report  pooled statistics, hypotheses, tables, figure
  repro   rerun one symbol-day from scratch and compare with the cache

    python scripts/run_phase17.py --stage check --jobs 3
    python scripts/run_phase17.py --stage run --jobs 3
    python scripts/run_phase17.py --stage report
    python scripts/run_phase17.py --stage repro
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

SYMBOLS = p16.SYMBOLS
TEST_DAYS = p16.TEST_DAYS
QUEUE_MODELS = p16.QUEUE_MODELS
MIN_FILLS = p16.MIN_FILLS
pooled = p16.pooled

HORIZONS_MS = (100, 200, 300, 500)
ACCURACIES = (1.0, 0.9, 0.8, 0.7, 0.6)
LATENCIES_MS = (1, 5, 50)
SEEDS = (0, 1)
REFRESH_MS = 10
BLOCK_US = 100_000  # one flip draw per 100 ms block of absolute time
CACHE = "phase17"

# (name, text, cell a, cell b or None for "a > 0", criterion). Cells not named keep h = 500, p = 1, L = 5.
BASE = dict(h=500, p=1.0, L=5)
HYPOTHESES = [
    ("H78", "h = 200 ms, perfect, L = 5 ms: PnL per fill > 0", dict(h=200), None),
    ("H79", "accuracy at h = 500 ms: p = 1.0 − p = 0.8 > 0", dict(), dict(p=0.8)),
    ("H80", "h = 500 ms, p = 0.7, L = 5 ms: PnL per fill > 0", dict(p=0.7), None),
    ("H81", "h = 100 ms, p = 0.9, L = 5 ms − S0 at 5 ms > 0", dict(h=100, p=0.9), dict(s0=True)),
]


def cell(**kw) -> dict:
    return BASE | kw


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--stage", choices=["check", "run", "report", "repro"], default="check")
    p.add_argument("--symbols", nargs="+", default=SYMBOLS)
    p.add_argument("--days", nargs="+", default=None)
    p.add_argument("--data-root", default=str(ROOT / "data"))
    p.add_argument("--out", default=str(ROOT / "reports" / "phase17"))
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--mem-gb", type=float, default=13.5)
    p.add_argument("--rebuild", action="store_true")
    return p.parse_args()


def run_parallel(stage: str, a, jobs: list[tuple]) -> None:
    """One subprocess per symbol-day, each on its own core, within the memory budget (as Phase 16)."""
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


# ----------------------------------------------------------------------------- noise
def flip_seed(symbol: str, day, h: int, p: float, seed: int) -> int:
    return zlib.crc32(f"{symbol}|{day}|{h}|{p:.1f}|{seed}".encode())


def flips(t_us: np.ndarray, p: float, rng_seed: int) -> np.ndarray:
    """True where the sign is flipped: one Bernoulli(1 − p) draw per 100 ms block of absolute time."""
    blocks = np.asarray(t_us, np.int64) // BLOCK_US
    ub, inv = np.unique(blocks, return_inverse=True)
    draw = np.random.default_rng(rng_seed).random(len(ub)) >= p
    return draw[inv]


class Day(p16.DayInputs):
    """Phase 16's inputs with cached 10 ms signals and a degraded oracle."""

    def __init__(self, symbol: str, day: dt.date, root: Path):
        super().__init__(symbol, day, root)
        self.symbol, self.day = symbol, day
        self._sig: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        self.noise: tuple[float, int] | None = None

    def signal(self, h: int, g: int) -> tuple[np.ndarray, np.ndarray]:
        if (h, g) not in self._sig:
            self._sig[(h, g)] = super().signal(h, g)
        t, r = self._sig[(h, g)]
        if self.noise is None or self.noise[0] == 1.0:
            return t, r
        p, seed = self.noise
        return t, np.where(flips(t, p, flip_seed(self.symbol, self.day, h, p, seed)), -r, r)

    def run17(self, model: str, L: int, h: int | None = None, p: float = 1.0, seed: int = -1) -> dict:
        if h is None:
            self.noise = None
            r = self.run("S0", model, L)
        else:
            self.noise = (p, seed)
            r = self.run("oracle", model, L, h, REFRESH_MS, "cancel")
        self.noise = None
        return r | {"accuracy": p if h is not None else np.nan, "seed": seed}


def all_runs(x: Day) -> list[dict]:
    rows = []
    for model in QUEUE_MODELS:
        for L in LATENCIES_MS:
            rows.append(x.run17(model, L))
            for h in HORIZONS_MS:
                for p in ACCURACIES:
                    for seed in (SEEDS if p < 1 else (-1,)):
                        rows.append(x.run17(model, L, h, p, seed))
    return rows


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
    """Against Phase 16's cache, and properties of the flip draws (no new statistic)."""
    x = Day(symbol, day, root)
    ref = pd.read_csv(p16.cache_file(root, symbol, day)).fillna({"action": ""})
    rows = []
    for model in QUEUE_MODELS:
        for h in (None, 100, 500):
            r = x.run17(model, 5, h)
            if h is None:
                m = ref[(ref.strategy == "S0") & (ref.latency_ms == 5) & (ref.queue_model == model)]
            else:
                m = ref[(ref.strategy == "oracle") & (ref.latency_ms == 5) & (ref.queue_model == model)
                        & (ref.horizon_ms == h) & (ref.refresh_ms == REFRESH_MS) & (ref.action == "cancel")]
            ok = len(m) == 1 and m["fills_sha256"].iloc[0] == r["fills_sha256"]
            rows.append({"item": f"{'S0' if h is None else f'oracle h={h} g=10'} L=5 {model}: fills = Phase 16",
                         "identical": bool(ok)})
    t, r = x.signal(500, REFRESH_MS)
    for p in ACCURACIES[1:]:
        f0 = flips(t, p, flip_seed(symbol, day, 500, p, 0))
        f0b = flips(t, p, flip_seed(symbol, day, 500, p, 0))
        f1 = flips(t, p, flip_seed(symbol, day, 500, p, 1))
        blocks = t // BLOCK_US
        constant = bool((pd.Series(f0).groupby(blocks).nunique() == 1).all())
        nb = len(np.unique(blocks))
        share = float(pd.Series(f0).groupby(blocks).first().mean())
        within = abs(share - (1 - p)) <= 4 * np.sqrt(p * (1 - p) / nb)  # 4 s.e. of a Bernoulli share
        rows += [{"item": f"p={p}: flips constant within each 100 ms block", "identical": constant},
                 {"item": f"p={p}: flip share within 4 s.e. of 1 - p ({share:.4f})", "identical": bool(within)},
                 {"item": f"p={p}: same seed gives the same flips", "identical": bool(np.array_equal(f0, f0b))},
                 {"item": f"p={p}: seeds 0 and 1 differ", "identical": bool(not np.array_equal(f0, f1))}]
    df = pd.DataFrame(rows).assign(symbol=symbol, date=day.isoformat())
    f = out / "check" / f"check_{symbol}_{day}.csv"
    f.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(f, index=False)
    print(f"[check] {symbol} {day}: {int(df.identical.sum())} of {len(df)} identical", flush=True)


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


def select(df: pd.DataFrame, model: str, c: dict, value: str = "pnl_pf") -> pd.Series:
    """Daily values of one cell, averaged over noise seeds within each symbol-day."""
    m = (df["queue_model"] == model) & (df["latency_ms"] == c["L"])
    if c.get("s0"):
        m &= df["strategy"] == "S0"
    else:
        m &= (df["strategy"] == "oracle") & (df["horizon_ms"] == c["h"]) & np.isclose(df["accuracy"], c["p"])
    s = df[m].groupby(["symbol", "date"])[value].mean()
    if len(s) != len(SYMBOLS) * len(TEST_DAYS):
        raise ValueError(f"cell {c} {model}: {len(s)} symbol-days")
    return s


def all_cells() -> list[dict]:
    return ([dict(s0=True, L=L) for L in LATENCIES_MS]
            + [dict(h=h, p=p, L=L) for L in LATENCIES_MS for h in HORIZONS_MS for p in ACCURACIES])


def label(c: dict) -> str:
    return f"S0 L={c['L']}" if c.get("s0") else f"oracle h={c['h']} p={c['p']:.1f} L={c['L']}"


def forecast_hit_rates(root: Path) -> pd.DataFrame:
    """Where real forecasts sit on the accuracy axis (descriptive): the sign hit rate of Phase 7's
    100 ms forecast on grid points with a non-zero realised 100 ms return, overall and in the
    top 10% and 1% of |forecast| (Phase 7's S1 withdrew only in such tails)."""
    rows = []
    for s in SYMBOLS:
        for d in TEST_DAYS:
            g = pd.read_parquet(root / "processed" / "phase7" / s / f"signal_{d}.parquet")
            g = g[(g["ret"] != 0) & g["ret"].notna() & g["pred"].notna()]
            hit = np.sign(g["pred"]) == np.sign(g["ret"])
            a = g["pred"].abs()
            row = {"symbol": s, "date": d.isoformat(), "n": len(g), "hit_all": float(hit.mean())}
            for q in (0.9, 0.99):
                sel = a >= a.quantile(q)
                row[f"hit_top{round((1 - q) * 100)}pct"] = float(hit[sel].mean())
            rows.append(row)
    return pd.DataFrame(rows)


def stage_report(root: Path, out: Path) -> None:
    df = load_runs(root)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for model in QUEUE_MODELS:
        for c in all_cells():
            for v in ("pnl_pf", "spread_pf", "adverse_pf", "holding_pf", "n_fills"):
                rows.append({"queue_model": model, "cell": label(c), "value": v} | pooled(select(df, model, c, v)))
    cells = pd.DataFrame(rows)
    cells.to_csv(out / "cells.csv", index=False)

    rows = []
    for model in QUEUE_MODELS:
        for c in all_cells():
            if c.get("s0"):
                continue
            d = select(df, model, c) - select(df, model, dict(s0=True, L=c["L"]))
            rows.append({"queue_model": model, "cell": label(c), "vs": f"S0 L={c['L']}"} | pooled(d))
    pd.DataFrame(rows).to_csv(out / "oracle_vs_s0.csv", index=False)

    # seed noise: per symbol-day, the difference between the two seeds
    sd = df[df["seed"] >= 0].pivot_table(index=["queue_model", "latency_ms", "horizon_ms", "accuracy", "symbol",
                                                "date"], columns="seed", values="pnl_pf")
    seedgap = (sd[0] - sd[1]).abs().groupby(level=["queue_model", "horizon_ms", "accuracy"]).mean()
    seedgap.rename("mean_abs_seed_gap_pnl_pf").reset_index().to_csv(out / "seed_gap.csv", index=False)

    # break-even map: for each model, L and h, the lowest accuracy whose pooled lower end is > 0
    p = cells[cells["value"] == "pnl_pf"].copy()
    p = p[p["cell"].str.startswith("oracle")]
    p[["h", "acc", "L"]] = p["cell"].str.extract(r"h=(\d+) p=([\d.]+) L=(\d+)").astype(float)
    rows = []
    for (model, L, h), g in p.groupby(["queue_model", "L", "h"]):
        ok = g[g["lo"] > 0]
        rows.append({"queue_model": model, "latency_ms": int(L), "horizon_ms": int(h),
                     "lowest_accuracy_lo_above_0": float(ok["acc"].min()) if len(ok) else np.nan,
                     "lowest_accuracy_mean_above_0": float(g[g["mean"] > 0]["acc"].min())
                     if (g["mean"] > 0).any() else np.nan})
    pd.DataFrame(rows).to_csv(out / "break_even_map.csv", index=False)

    hyp = []
    for name, text, ka, kb in HYPOTHESES:
        r = {"hypothesis": name, "comparison": text, "criterion": "pooled lower end > 0 under both queue models"}
        holds = True
        for model in QUEUE_MODELS:
            a = select(df, model, cell(**ka))
            d = a if kb is None else a - select(df, model, kb if kb.get("s0") else cell(**kb))
            q = pooled(d)
            r |= {f"{model} mean": q["mean"], f"{model} lo": q["lo"], f"{model} hi": q["hi"]}
            holds &= q["lo"] > 0
        hyp.append(r | {"holds": bool(holds)})
    pd.DataFrame(hyp).to_csv(out / "hypotheses.csv", index=False)

    hr = forecast_hit_rates(root)
    hr.to_csv(out / "forecast_hit_rates.csv", index=False)

    figure(out / "cells.csv", out / "fig1_pnl_per_fill_by_accuracy.png")
    meta = {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
            "symbols": SYMBOLS, "test_days": [d.isoformat() for d in TEST_DAYS], "horizons_ms": HORIZONS_MS,
            "accuracies": ACCURACIES, "latencies_ms": LATENCIES_MS, "seeds": SEEDS, "refresh_ms": REFRESH_MS,
            "flip_block_us": BLOCK_US, "min_fills": MIN_FILLS,
            "compute_seconds_total": float(df.groupby(["symbol", "date"])["seconds"].first().sum())}
    (out / "run_metadata.json").write_text(json.dumps(meta, indent=1, default=str))
    print(pd.DataFrame(hyp).to_string())


def figure(cells_csv: Path, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    c = pd.read_csv(cells_csv)
    c = c[(c["value"] == "pnl_pf") & c["cell"].str.startswith("oracle") & c["cell"].str.endswith(" L=5")]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    colors = {100: "#7a7a7a", 200: "#e07b28", 300: "#2a9d8f", 500: "#2a6fdb"}
    for ax, model in zip(axes, QUEUE_MODELS):
        for h in HORIZONS_MS:
            s = c[(c.queue_model == model) & c.cell.str.contains(f"h={h} ")]
            acc = s.cell.str.extract(r"p=([\d.]+)")[0].astype(float).to_numpy()
            o = np.argsort(acc)
            ax.errorbar(acc[o], s["mean"].to_numpy()[o],
                        yerr=[(s["mean"] - s["lo"]).to_numpy()[o], (s["hi"] - s["mean"]).to_numpy()[o]],
                        color=colors[h], marker="o", ms=4, capsize=2, lw=1.5, label=f"h = {h} ms")
        ax.axhline(0, color="#333", lw=0.8)
        ax.set_xlabel("oracle accuracy p (share of signs kept)")
        ax.set_title(f"{model} queue model, L = 5 ms")
        ax.grid(alpha=0.3, lw=0.5)
    axes[0].set_ylabel("PnL per fill, bps (pooled, 9 contracts × 8 days)")
    axes[1].legend(fontsize=8, frameon=False)
    fig.text(0.01, 0.01, "Oracle refreshed every 10 ms, cancel action; sign flipped with probability 1 − p per "
             "100 ms block. Simulated quoter at the touch; Binance USD-M, 2023-08 … 2024-03. Bars: pooled 95% "
             "interval.", fontsize=7)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def stage_repro(root: Path, out: Path, symbol: str = "LTCUSDT", day: dt.date = TEST_DAYS[-1]) -> None:
    cached = pd.read_csv(cache_file(root, symbol, day))
    new = pd.DataFrame(all_runs(Day(symbol, day, root)))
    keys = ["strategy", "queue_model", "latency_ms", "horizon_ms", "accuracy", "seed"]
    m = cached.merge(new, on=keys, suffixes=("_c", "_n"))
    same = m["fills_sha256_c"] == m["fills_sha256_n"]
    ok = len(m) == len(new) == len(cached) and bool(same.all()) \
        and bool(np.allclose(m["pnl_day_c"], m["pnl_day_n"], rtol=0, atol=1e-9))
    res = pd.DataFrame([{"symbol": symbol, "date": day.isoformat(), "n_runs": len(new),
                         "n_fill_digests_identical": int(same.sum()), "identical": ok}])
    out.mkdir(parents=True, exist_ok=True)
    res.to_csv(out / "reproducibility.csv", index=False)
    print(res.to_string())


def main():
    a = parse_args()
    root, out = Path(a.data_root), Path(a.out)
    days = [dt.date.fromisoformat(d) for d in a.days] if a.days else TEST_DAYS
    jobs = [(s, d) for s in a.symbols for d in days]
    if a.stage in ("check", "run"):
        if a.jobs > 1 and len(jobs) > 1:
            run_parallel(a.stage, a, jobs)
        else:
            for s, d in jobs:
                (job_check(s, d, root, out) if a.stage == "check" else job_run(s, d, root, a.rebuild))
        if a.stage == "check" and len(jobs) > 1:
            files = sorted((out / "check").glob("check_*.csv"))
            c = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
            c.to_csv(out / "check_vs_phase16.csv", index=False)
            print(f"[check] {int(c.identical.sum())} of {len(c)} identical over {len(files)} symbol-days")
    if a.stage == "report":
        stage_report(root, out)
    if a.stage == "repro":
        stage_repro(root, out)


if __name__ == "__main__":
    main()
