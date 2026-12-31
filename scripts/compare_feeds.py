#!/usr/bin/env python
"""Compare the two free L1 feeds on days both cover.

The feeds are the data.binance.vision ``bookTicker`` archive (Phases 3–15,
ends 2024-03-30) and Tardis.dev ``book_ticker`` free files (first day of
each month).

A later-regime test would have to use the Tardis.dev feed. Before that is
planned, this script measures how far the two feeds agree on the same day,
with the same pipeline (``qml.panel.build_day``) and the same trades.
No model is fitted. The output is descriptive.

For each symbol-day with a Tardis.dev file in ``data/raw/tardis/``, it writes
one row to ``reports/feeds/feed_comparison.csv``:

* rows, mid changes and the median publication delay of each feed;
* on the 100 ms grid both feeds share:
  * the share of grid points with the same mid;
  * the correlation of OBI and of OFI over 100 ms and 5 s;
  * the correlation of the 100 ms and 1 s forward returns, and the share
    where their sign agrees.

Each grid is sampled on its own observation clock: the archive's
``event_time`` and Tardis.dev's capture time, a few ms later, and seconds
later when the collector falls behind in bursts. Even identical updates
would therefore not give a same-mid share of 1. The ``exchange_clock_*``
columns repeat the comparison with the Tardis.dev file on its exchange
``timestamp``, which is the archive's ``event_time``; they isolate the
effect of the clock from the content of the two feeds.

Usage:

    python scripts/fetch_tardis_free.py --symbols BTCUSDT --start 2023-06 --end 2024-03 --data-types book_ticker
    python scripts/compare_feeds.py --symbols BTCUSDT --start 2023-06 --end 2024-03
"""
from __future__ import annotations

import argparse
import datetime as dt
import gc
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from qml import binance_archive, panel, tardis_feed  # noqa: E402

LAST_ARCHIVE_DAY = dt.date(2024, 3, 30)


def months(start: str, end: str) -> list[dt.date]:
    y, m = map(int, start.split("-"))
    ye, me = map(int, end.split("-"))
    out = []
    while (y, m) <= (ye, me):
        out.append(dt.date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def corr(a: np.ndarray, b: np.ndarray) -> float:
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 3 or np.std(a[ok]) == 0 or np.std(b[ok]) == 0:
        return float("nan")
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def compare(ga: pd.DataFrame, gt: pd.DataFrame) -> dict:
    """Join the two 100 ms grids on time and compare features and labels."""
    j = ga.merge(gt, on="t_us", suffixes=("_a", "_t"))
    out = {"n_grid_common": len(j), "same_mid_share": float(np.mean(j["mid_a"] == j["mid_t"]))}
    for c in ("obi", "ofi_100ms", "ofi_5000ms", "ret_100ms", "ret_1000ms"):
        if f"{c}_a" in j and f"{c}_t" in j:
            out[f"corr_{c}"] = corr(j[f"{c}_a"].to_numpy(), j[f"{c}_t"].to_numpy())
    for c in ("ret_100ms", "ret_1000ms"):
        a, t = j[f"{c}_a"].to_numpy(), j[f"{c}_t"].to_numpy()
        ok = np.isfinite(a) & np.isfinite(t)
        out[f"sign_agree_{c}"] = float(np.mean(np.sign(a[ok]) == np.sign(t[ok])))
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--symbols", nargs="+", default=["BTCUSDT"])
    p.add_argument("--start", default="2023-06")
    p.add_argument("--end", default="2024-03")
    p.add_argument("--data-root", default=str(ROOT / "data"))
    p.add_argument("--out", default=str(ROOT / "reports" / "feeds"))
    p.add_argument("--keep-raw", action="store_true",
                   help="keep archive zips this run downloaded (zips already cached are always kept)")
    a = p.parse_args(argv)
    root, out = Path(a.data_root), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for d in months(a.start, a.end):
        if d > LAST_ARCHIVE_DAY:
            continue
        for s in a.symbols:
            if not tardis_feed.book_ticker_path(root, s, d).exists():
                print(f"[skip] {s} {d}: no Tardis.dev file")
                continue
            print(f"[feeds] {s} {d}", flush=True)
            raw = [binance_archive.local_path(root, "futures/um", t, s, d) for t in ("bookTicker", "trades")]
            fetched_here = [p for p in raw if not p.exists()]  # only these are deleted afterwards
            da = panel.build_day(d, root, s, tick=None)
            sa = da.summary
            ga = da.grid
            del da
            gc.collect()
            dt_ = panel.build_day(d, root, s, tick=None, loader=tardis_feed.load_day)
            st = dt_.summary
            gt = dt_.grid
            del dt_
            gc.collect()
            row = {"symbol": s, "date": d.isoformat(),
                   "archive_rows": sa["n_book_updates"], "tardis_rows": st["n_book_updates"],
                   "archive_mid_changes": sa["n_mid_changes"], "tardis_mid_changes": st["n_mid_changes"],
                   "archive_delay_ms_median": sa["delta_pub_ms_median"],
                   "tardis_delay_ms_median": st["delta_pub_ms_median"],
                   "archive_sha256": sa["bookticker_sha256"], "tardis_sha256": st["book_ticker_sha256"]}
            row |= compare(ga, gt)
            # the same Tardis.dev file on its exchange clock (= the archive's event_time)
            dx = panel.build_day(d, root, s, tick=None,
                                 loader=lambda *x, **k: tardis_feed.load_day(*x, clock="exchange", **k))
            row |= {f"exchange_clock_{k}": v for k, v in compare(ga, dx.grid).items()}
            row |= {"tardis_delay_ms_p99": st["delta_pub_ms_p99"]}
            del dx, ga, gt
            gc.collect()
            rows.append(row)
            pd.DataFrame(rows).to_csv(out / "feed_comparison.csv", index=False)
            if not a.keep_raw:  # zips this run downloaded (0.3–0.6 GB each); cached ones are kept
                for p in fetched_here:
                    p.unlink(missing_ok=True)
    if not rows:
        print("No symbol-day has both feeds yet.")
        return 1
    print(pd.DataFrame(rows).drop(columns=["archive_sha256", "tardis_sha256"]).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
