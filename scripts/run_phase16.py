#!/usr/bin/env python
"""Phase 16: why even a perfect 100 ms signal loses (oracle decomposition).

Phase 7's oracle withdrew the quote on the side its signal said would be
picked off, and still lost 0.24–0.65 bps per fill. The signal was the sign
of the realised 100 ms mid return on the 100 ms grid. Phase 16 varies one
factor at a time, on the same quoter, data and simulator:

* the signal's **horizon** h: 100 ms, 500 ms or 1 s;
* its **refresh** g, the grid on which it is updated: 100 ms or 10 ms;
* the round-trip **latency** L: 1, 5 or 50 ms;
* the **action**, cancel or keep:
  * cancel: withdraw the quote, as in Phase 7;
  * keep: send no new order on that side, but keep a resting one (Phase 7's
    S1-keep rule).

Each cell runs under both queue models. Plan and pre-registered hypotheses:
docs/phase16-plan.md.

Stages:
  check   code-path checks against Phase 7, on all 72 symbol-days (no new statistic):
          * the recomputed 100 ms returns equal the Phase 7 signal;
          * S0 and the Phase 7 oracle cell equal runs_daily.csv.
  run     all cells (oracle 72 + S0 6 per symbol-day), cached per symbol-day
  report  pooled statistics, hypotheses, tables, figure
  repro   rerun one symbol-day from scratch and compare with the cache

    python scripts/run_phase16.py --stage check --jobs 3
    python scripts/run_phase16.py --stage run --jobs 3
    python scripts/run_phase16.py --stage report
    python scripts/run_phase16.py --stage repro
"""
from __future__ import annotations

import argparse
import datetime as dt
import gc
import hashlib
import importlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from qml import features, labels, lobsim, mm, panel  # noqa: E402

phase7 = importlib.import_module("run_phase7")

SYMBOLS = phase7.SYMBOLS
TEST_DAYS = phase7.TEST_DAYS
QUEUE_MODELS = phase7.QUEUE_MODELS
LIMIT = phase7.LIMIT  # 5 units, as Phase 7
MIN_FILLS = phase7.MIN_FILLS  # days with fewer fills leave a run's statistics, as Phase 7

HORIZONS_MS = (100, 500, 1000)
REFRESH_MS = (100, 10)
LATENCIES_MS = (1, 5, 50)
ACTIONS = ("cancel", "keep")
PHASE7_CELL = dict(h=100, g=100, L=5, action="cancel")  # Phase 7's oracle
CACHE = "phase16"

# (name, cell a, cell b): the statistic is a − b in PnL per fill. Cells not named keep PHASE7_CELL.
HYPOTHESES = [
    ("H73", "horizon: 1 s − 100 ms", dict(h=1000), dict()),
    ("H74", "refresh: 10 ms − 100 ms", dict(g=10), dict()),
    ("H75", "action: keep − cancel", dict(action="keep"), dict()),
    ("H76", "latency: 1 ms − 50 ms", dict(L=1), dict(L=50)),
]
CEILING = ("H77", "ceiling: h = 1 s, g = 10 ms, L = 1 ms, cancel", dict(h=1000, g=10, L=1))


def cell(**kw) -> dict:
    return PHASE7_CELL | kw


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--stage", choices=["check", "run", "report", "repro"], default="check")
    p.add_argument("--symbols", nargs="+", default=SYMBOLS)
    p.add_argument("--days", nargs="+", default=None)
    p.add_argument("--data-root", default=str(ROOT / "data"))
    p.add_argument("--out", default=str(ROOT / "reports" / "phase16"))
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--mem-gb", type=float, default=13.5)
    p.add_argument("--rebuild", action="store_true")
    return p.parse_args()


def job_gb(job: tuple) -> float:
    """Planning estimate of peak memory (GB) of one symbol-day; the heaviest books are BTC and ETH."""
    return 7.0 if job[0] in ("BTCUSDT", "ETHUSDT") else 4.0


def run_parallel(stage: str, a, jobs: list[tuple]) -> None:
    """One subprocess per symbol-day, each on its own core, within the memory budget."""
    todo, running = list(jobs), []
    cores = sorted(os.sched_getaffinity(0))
    while todo or running:
        while todo and len(running) < a.jobs:
            used = sum(job_gb(j) for j, _, _ in running)
            fits = [j for j in todo if not running or used + job_gb(j) <= a.mem_gb]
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


# ----------------------------------------------------------------------------- one symbol-day
class DayInputs:
    """Everything the quoter needs for one symbol-day, built as in Phase 7's run_day."""

    def __init__(self, symbol: str, day: dt.date, root: Path):
        book, tr, info = panel.load_day(day, root, symbol, tick=None)
        self.tick = info["tick"]
        self.sha = {"bookticker": info["bookticker_sha256"], "trades": info["trades_sha256"]}
        self.mkt = lobsim.Market.from_frames(book, tr)
        cache4 = root / "processed" / "phase4" / symbol
        grid = pd.read_parquet(cache4 / f"grid_{day}.parquet", columns=["t_us", "ret_100ms", "ret_500ms",
                                                                          "ret_1000ms"])
        self.grid100 = grid
        g0, g1 = int(grid["t_us"].iloc[0]), int(grid["t_us"].iloc[-1])
        self.g0, self.g1 = g0, g1
        obs = book["local_timestamp"].to_numpy()
        sel = (obs >= g0) & (obs <= g1)
        self.dec_t = obs[sel]
        self.dec_bid = book["bid_price"].to_numpy()[sel]
        self.dec_ask = book["ask_price"].to_numpy()[sel]
        self.mid = (self.mkt.bid + self.mkt.ask) / 2
        self.p0 = float(self.mid[np.searchsorted(self.mkt.book_t, g0, side="right") - 1])
        # the observation-clock event mid, as the Phase 4 labels were built (panel.build_day)
        ev = pd.DataFrame({"local_timestamp": obs,
                           "mid": features.mid_price(book["bid_price"].to_numpy(), book["ask_price"].to_numpy())})
        self.data_end = int(obs[-1])
        self.ev = ev
        self.phase7_signal = pd.read_parquet(root / "processed" / "phase7" / symbol / f"signal_{day}.parquet")
        del book, tr
        gc.collect()

    def signal(self, h: int, g: int) -> tuple[np.ndarray, np.ndarray]:
        """Grid times and the realised h-ms forward mid return (bps) at each, on refresh grid g."""
        if g == 100:
            return self.grid100["t_us"].to_numpy(), self.grid100[f"ret_{h}ms"].to_numpy()
        t = labels.make_grid(self.ev["local_timestamp"].to_numpy(), g, start_us=self.g0, end_us=self.g1)
        r = labels.forward_returns(self.ev, t, (h,), self.data_end)[f"ret_{h}ms"].to_numpy()
        return t, r

    def recomputed_100(self, h: int) -> np.ndarray:
        """The h-ms return recomputed from events on the 100 ms grid (code-path check)."""
        t = self.grid100["t_us"].to_numpy()
        return labels.forward_returns(self.ev, t, (h,), self.data_end)[f"ret_{h}ms"].to_numpy()

    def run(self, strategy: str, model: str, L: int, h: int | None = None, g: int | None = None,
            action: str = "cancel") -> dict:
        kw = {}
        if strategy == "oracle":
            st, r = self.signal(h, g)
            kw = dict(sig_t=st, withdraw_bid=r < 0, withdraw_ask=r > 0, keep_on_withdraw=action == "keep")
        res = mm.simulate_quotes(self.mkt, self.dec_t, self.dec_bid, self.dec_ask, L * 1000, LIMIT,
                                 QUEUE_MODELS[model], self.tick, t_end=self.g1, **kw)
        f = res.fills
        d = mm.decompose(self.mkt.book_t, self.mid, f["fill_t_us"].to_numpy(), f["side"].to_numpy(),
                         f["price"].to_numpy(), self.p0, self.g1)
        reason = f["fill_reason"].to_numpy()
        digest = hashlib.sha256(np.ascontiguousarray(f[["fill_t_us", "side", "price"]].to_numpy(float)).tobytes())
        return {"strategy": strategy, "queue_model": model, "latency_ms": L,
                "horizon_ms": h if h is not None else np.nan, "refresh_ms": g if g is not None else np.nan,
                "action": action if strategy == "oracle" else "",
                "n_fills": len(f), "pnl_day": d["pnl"].sum(), "spread_day": d["spread"].sum(),
                "adverse_day": d["adverse"].sum(), "holding_day": d["holding"].sum(),
                "n_fill_queue": int((reason == lobsim.REASON_QUEUE).sum()),
                "n_fill_through": int((reason == lobsim.REASON_TRADE_THROUGH).sum()),
                "n_fill_opposite": int((reason == lobsim.REASON_OPPOSITE_TOUCH).sum()),
                "fills_sha256": digest.hexdigest()} | res.stats


def all_runs(x: DayInputs) -> list[dict]:
    rows = []
    for model in QUEUE_MODELS:
        for L in LATENCIES_MS:
            rows.append(x.run("S0", model, L))
        for h in HORIZONS_MS:
            for g in REFRESH_MS:
                for L in LATENCIES_MS:
                    for action in ACTIONS:
                        rows.append(x.run("oracle", model, L, h, g, action))
    return rows


def cache_file(root: Path, symbol: str, day) -> Path:
    return root / "processed" / CACHE / symbol / f"runs_{day}.csv"


def job_run(symbol: str, day: dt.date, root: Path, rebuild: bool) -> None:
    f = cache_file(root, symbol, day)
    if f.exists() and not rebuild:
        return
    t0 = time.time()
    x = DayInputs(symbol, day, root)
    rows = all_runs(x)
    df = pd.DataFrame(rows).assign(symbol=symbol, date=day.isoformat(), seconds=round(time.time() - t0, 1),
                                   bookticker_sha256=x.sha["bookticker"], trades_sha256=x.sha["trades"])
    f.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(f.with_suffix(".tmp"), index=False)
    f.with_suffix(".tmp").rename(f)  # written last: marks a complete symbol-day
    print(f"[run] {symbol} {day}: {len(rows)} runs, {time.time() - t0:.0f} s", flush=True)


def job_check(symbol: str, day: dt.date, root: Path, out: Path) -> None:
    """Code-path checks against Phase 7 (no new statistic)."""
    x = DayInputs(symbol, day, root)
    sig = x.phase7_signal
    rd = pd.read_csv(ROOT / "reports" / "phase7" / "runs_daily.csv")
    rd = rd[(rd.symbol == symbol) & (rd.date == day.isoformat()) & (rd.limit == LIMIT)]
    rows = [{"item": "grid times = Phase 7 signal times",
             "identical": bool(np.array_equal(x.grid100["t_us"].to_numpy(), sig["t_us"].to_numpy()))},
            {"item": "Phase 4 ret_100ms = Phase 7 signal ret",
             "identical": bool(np.array_equal(x.grid100["ret_100ms"].to_numpy(), sig["ret"].to_numpy(),
                                              equal_nan=True))}]
    for h in HORIZONS_MS:
        rows.append({"item": f"recomputed ret_{h}ms = Phase 4 grid",
                     "identical": bool(np.array_equal(x.recomputed_100(h), x.grid100[f"ret_{h}ms"].to_numpy(),
                                                      equal_nan=True))})
    for model in QUEUE_MODELS:
        for strategy, L in [("S0", 1), ("S0", 5), ("S0", 50), ("oracle", 5)]:
            r = x.run(strategy, model, L, 100 if strategy == "oracle" else None,
                      100 if strategy == "oracle" else None)
            ref = rd[(rd.strategy == strategy) & (rd.latency_ms == L) & (rd.queue_model == model)]
            # runs_daily.csv holds 6 significant digits: counts exactly, PnL to a relative 1e-5
            ok = (len(ref) == 1
                  and all(int(ref[k].iloc[0]) == r[k] for k in ("n_fills", "n_fill_queue", "n_fill_through",
                                                                "n_fill_opposite"))
                  and np.isclose(float(ref["pnl_day"].iloc[0]), r["pnl_day"], rtol=1e-5, atol=0.01))
            rows.append({"item": f"{strategy} L={L} {model}: fills and PnL = Phase 7", "identical": bool(ok)})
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
    df["pnl_pf"] = np.where(df["n_fills"] >= MIN_FILLS, df["pnl_day"] / df["n_fills"].clip(lower=1), np.nan)
    for c in ("spread", "adverse", "holding"):
        df[f"{c}_pf"] = np.where(df["n_fills"] >= MIN_FILLS, df[f"{c}_day"] / df["n_fills"].clip(lower=1), np.nan)
    return df


def select(df: pd.DataFrame, model: str, c: dict | None) -> pd.DataFrame:
    """Daily rows of one oracle cell (``c``) or of S0 at latency ``c['L']`` (strategy S0 when c has no h)."""
    m = df["queue_model"] == model
    if c.get("h") is None:
        m &= (df["strategy"] == "S0") & (df["latency_ms"] == c["L"])
    else:
        m &= ((df["strategy"] == "oracle") & (df["horizon_ms"] == c["h"]) & (df["refresh_ms"] == c["g"])
              & (df["latency_ms"] == c["L"]) & (df["action"] == c["action"]))
    out = df[m].set_index(["symbol", "date"])
    if len(out) != len(SYMBOLS) * len(TEST_DAYS):
        raise ValueError(f"cell {c} {model}: {len(out)} rows")
    return out


def pooled(per: pd.Series) -> dict:
    """``per``: a value per (symbol, date). Mean over contracts on each day, then over days, with
    a t(n_days − 1) interval. NaN entries (days with too few fills) are left out of the day mean."""
    daily = per.groupby(level="date").mean().dropna()
    n = len(daily)
    se = float(daily.std(ddof=1) / np.sqrt(n)) if n > 1 else float("nan")
    t = float(stats.t.ppf(0.975, n - 1)) if n > 1 else float("nan")
    m = float(daily.mean())
    return {"mean": m, "se": se, "t_crit": t, "lo": m - t * se, "hi": m + t * se, "n_days": n,
            "n_days_positive": int((daily > 0).sum()), "n_symbol_days_dropped": int(per.isna().sum())}


def all_cells() -> list[dict]:
    out = [dict(L=L) for L in LATENCIES_MS]
    out += [dict(h=h, g=g, L=L, action=a) for h in HORIZONS_MS for g in REFRESH_MS for L in LATENCIES_MS
            for a in ACTIONS]
    return out


def label(c: dict) -> str:
    if c.get("h") is None:
        return f"S0 L={c['L']}"
    return f"oracle h={c['h']} g={c['g']} L={c['L']} {c['action']}"


def stage_report(root: Path, out: Path) -> None:
    df = load_runs(root)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for model in QUEUE_MODELS:
        for c in all_cells():
            s = select(df, model, c)
            for v in ("pnl_pf", "spread_pf", "adverse_pf", "holding_pf"):
                rows.append({"queue_model": model, "cell": label(c), "value": v} | pooled(s[v]))
            rows.append({"queue_model": model, "cell": label(c), "value": "fills_per_day",
                         "mean": float(s["n_fills"].mean())})
    pd.DataFrame(rows).to_csv(out / "cells.csv", index=False)

    # each oracle cell against S0 at the same latency
    rows = []
    for model in QUEUE_MODELS:
        for c in all_cells():
            if c.get("h") is None:
                continue
            a, b = select(df, model, c), select(df, model, dict(L=c["L"]))
            rows.append({"queue_model": model, "cell": label(c), "vs": label(dict(L=c["L"]))}
                        | pooled(a["pnl_pf"] - b["pnl_pf"]))
    pd.DataFrame(rows).to_csv(out / "oracle_vs_s0.csv", index=False)

    # one factor at a time, around every base cell (descriptive)
    rows = []
    factors = {"h": HORIZONS_MS, "g": REFRESH_MS, "L": LATENCIES_MS, "action": ACTIONS}
    for model in QUEUE_MODELS:
        for c in all_cells():
            if c.get("h") is None:
                continue
            for f, levels in factors.items():
                base = levels[0] if f != "g" else 100
                if c[f] == base:
                    continue
                other = c | {f: base}
                d = select(df, model, c)["pnl_pf"] - select(df, model, other)["pnl_pf"]
                rows.append({"queue_model": model, "factor": f, "cell": label(c), "minus": label(other)} | pooled(d))
    pd.DataFrame(rows).to_csv(out / "one_factor_effects.csv", index=False)

    # pre-registered hypotheses
    hyp = []
    for name, text, ka, kb in HYPOTHESES:
        r = {"hypothesis": name, "comparison": text, "criterion": "pooled lower end > 0 under both queue models"}
        holds = True
        for model in QUEUE_MODELS:
            d = select(df, model, cell(**ka))["pnl_pf"] - select(df, model, cell(**kb))["pnl_pf"]
            p = pooled(d)
            r |= {f"{model} mean": p["mean"], f"{model} lo": p["lo"], f"{model} hi": p["hi"]}
            holds &= p["lo"] > 0
        hyp.append(r | {"holds": bool(holds)})
    name, text, kc = CEILING
    r = {"hypothesis": name, "comparison": text, "criterion": "pooled PnL per fill: upper end < 0 under both queue models"}
    holds = True
    for model in QUEUE_MODELS:
        p = pooled(select(df, model, cell(**kc))["pnl_pf"])
        r |= {f"{model} mean": p["mean"], f"{model} lo": p["lo"], f"{model} hi": p["hi"]}
        holds &= p["hi"] < 0
    hyp.append(r | {"holds": bool(holds)})
    pd.DataFrame(hyp).to_csv(out / "hypotheses.csv", index=False)

    # per contract, Phase 7 cell and the ceiling cell (mean ± 1.96 s.e. over 8 days)
    rows = []
    for model in QUEUE_MODELS:
        for c in (dict(L=5), cell(), cell(h=1000), cell(g=10), cell(action="keep"), cell(**kc)):
            s = select(df, model, c)["pnl_pf"]
            for sym, v in s.groupby(level="symbol"):
                v = v.dropna()
                se = float(v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 1 else float("nan")
                rows.append({"queue_model": model, "cell": label(c), "symbol": sym, "mean": float(v.mean()),
                             "lo": float(v.mean() - 1.96 * se), "hi": float(v.mean() + 1.96 * se), "n_days": len(v)})
    pd.DataFrame(rows).to_csv(out / "per_contract.csv", index=False)

    figure(out / "cells.csv", out / "fig1_pnl_per_fill_by_cell.png")
    meta = {"python": platform.python_version(), "numpy": np.__version__, "pandas": pd.__version__,
            "symbols": SYMBOLS, "test_days": [d.isoformat() for d in TEST_DAYS], "limit": LIMIT,
            "min_fills": MIN_FILLS, "horizons_ms": HORIZONS_MS, "refresh_ms": REFRESH_MS,
            "latencies_ms": LATENCIES_MS, "actions": ACTIONS, "phase7_cell": PHASE7_CELL,
            "compute_seconds_total": float(df.groupby(["symbol", "date"])["seconds"].first().sum())}
    (out / "run_metadata.json").write_text(json.dumps(meta, indent=1, default=str))
    print(pd.DataFrame(hyp).to_string())


def figure(cells_csv: Path, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    c = pd.read_csv(cells_csv)
    c = c[(c["value"] == "pnl_pf") & c["cell"].str.startswith("oracle") & c["cell"].str.contains("cancel")]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    colors = {1: "#2a6fdb", 5: "#e07b28", 50: "#7a7a7a"}
    for ax, model in zip(axes, QUEUE_MODELS):
        for L in LATENCIES_MS:
            for g, ls in ((100, "-"), (10, "--")):
                s = c[(c.queue_model == model) & c.cell.str.contains(f" g={g} L={L} ")]
                hs = [int(x.split("h=")[1].split()[0]) for x in s.cell]
                o = np.argsort(hs)
                ax.errorbar(np.array(hs)[o], s["mean"].to_numpy()[o],
                            yerr=[(s["mean"] - s["lo"]).to_numpy()[o], (s["hi"] - s["mean"]).to_numpy()[o]],
                            color=colors[L], ls=ls, marker="o", ms=4, capsize=2, lw=1.5,
                            label=f"L = {L} ms, refresh {g} ms")
        ax.axhline(0, color="#333", lw=0.8)
        ax.set_xscale("log")
        ax.set_xticks(HORIZONS_MS, [f"{h} ms" if h < 1000 else "1 s" for h in HORIZONS_MS])
        ax.set_xlabel("oracle horizon h")
        ax.set_title(f"{model} queue model")
        ax.grid(alpha=0.3, lw=0.5)
    axes[0].set_ylabel("PnL per fill, bps (pooled, 9 contracts × 8 days)")
    axes[1].legend(fontsize=7, frameon=False)
    fig.text(0.01, 0.01, "Oracle (cancel), simulated quoter at the touch, inventory limit 5; Binance USD-M "
             "bookTicker 2023-08 … 2024-03, first day of each month. Bars: pooled 95% interval.", fontsize=7)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def stage_repro(root: Path, out: Path, symbol: str = "LTCUSDT", day: dt.date = TEST_DAYS[-1]) -> None:
    cached = pd.read_csv(cache_file(root, symbol, day)).fillna({"action": ""})
    x = DayInputs(symbol, day, root)
    new = pd.DataFrame(all_runs(x))
    keys = ["strategy", "queue_model", "latency_ms", "horizon_ms", "refresh_ms", "action"]
    m = cached.merge(new, on=keys, suffixes=("_c", "_n"))
    ok = (len(m) == len(new) == len(cached)) and bool((m["fills_sha256_c"] == m["fills_sha256_n"]).all()) \
        and bool(np.allclose(m["pnl_day_c"], m["pnl_day_n"], rtol=0, atol=1e-9))
    res = pd.DataFrame([{"symbol": symbol, "date": day.isoformat(), "n_runs": len(new),
                         "n_fill_digests_identical": int((m["fills_sha256_c"] == m["fills_sha256_n"]).sum()),
                         "identical": ok}])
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
            c.to_csv(out / "check_vs_phase7.csv", index=False)
            print(f"[check] {int(c.identical.sum())} of {len(c)} identical over {len(files)} symbol-days")
    if a.stage == "report":
        stage_report(root, out)
    if a.stage == "repro":
        stage_repro(root, out)


if __name__ == "__main__":
    main()
