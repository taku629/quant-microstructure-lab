"""Tardis.dev ``binance-futures`` ``book_ticker`` files as an alternative L1 feed.

The free files (first day of each month, no API key) are fetched by
``scripts/fetch_tardis_free.py`` into ``data/raw/tardis/``. Columns:
``exchange, symbol, timestamp, local_timestamp, ask_amount, ask_price,
bid_price, bid_amount``.

* ``timestamp`` is the exchange time (µs; ms precision). On the one day
  both feeds cover (BTCUSDT 2023-06-01) it is the archive's ``event_time``
  (median offset 0 ms, within ±2 ms for 98% of rows), **not** its
  ``transaction_time`` (median offset 4 ms). An earlier version of this
  docstring said the opposite.
* ``local_timestamp`` is when Tardis.dev's collector received the message
  (µs). ``local_timestamp − timestamp`` is network and collector delay: a
  median of 3 ms on 2023-06-01, but seconds during bursts (up to 4.7 s; above
  500 ms in 227 seconds of the day), when the collector falls behind.
* ``clock`` in :func:`load_day` chooses the observation clock:
  ``"local"`` (default) uses ``local_timestamp``, a real receiver's clock
  with its backlogs; ``"exchange"`` uses ``timestamp``, the same clock as the
  archive pipeline. With ``"exchange"`` the publication delay is 0, so trades
  are aligned on their own time without the archive's ~4 ms offset.
* On 2023-06-01 the two files have the same number of raw rows
  (11,395,780). The earlier estimate of "about a third of the rows" compared
  different days (docs/data-source.md).

:func:`load_day` returns the same ``(book, trades, info)`` triple as
:func:`qml.panel.load_day`, with trades from data.binance.vision, so
:func:`qml.panel.build_day` can build a grid from either feed.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

from . import binance_archive, data, panel, ticks, trades
from .clean import validate_and_clean

EXCHANGE = "binance-futures"
COLUMNS = ["timestamp", "local_timestamp", "ask_amount", "ask_price", "bid_price", "bid_amount"]


def book_ticker_path(root: Path, symbol: str, date: dt.date) -> Path:
    return data.raw_path(Path(root), EXCHANGE, "book_ticker", date, symbol)


def load_book_ticker(path: Path) -> pd.DataFrame:
    dtypes = {"timestamp": "int64", "local_timestamp": "int64", "ask_amount": "float64",
              "ask_price": "float64", "bid_price": "float64", "bid_amount": "float64"}
    df = pd.read_csv(path, usecols=COLUMNS, dtype=dtypes)
    df["seq"] = np.arange(len(df), dtype=np.int64)  # capture order is the tie breaker
    return df


def apply_clock(df: pd.DataFrame, clock: str) -> pd.DataFrame:
    """Set the observation clock: ``local`` keeps ``local_timestamp``; ``exchange`` copies
    ``timestamp`` into it (capture order ``seq`` stays the tie breaker)."""
    if clock == "local":
        return df
    if clock != "exchange":
        raise ValueError(f"clock must be 'local' or 'exchange', not {clock!r}")
    df = df.copy()
    df["local_timestamp"] = df["timestamp"]
    return df


def load_day(date: dt.date, root: Path, symbol: str = "BTCUSDT",
             tick: float | None = panel.TICK, clock: str = "local") -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Like :func:`qml.panel.load_day`, with the book from a local Tardis.dev file.

    ``clock`` is ``"local"`` or ``"exchange"`` (see the module docstring).

    The book file is never downloaded here (the free quota is scarce): it
    must already be in ``root/raw/tardis/``.
    """
    bpath = book_ticker_path(root, symbol, date)
    if not bpath.exists():
        raise FileNotFoundError(f"{bpath} not found; fetch it with scripts/fetch_tardis_free.py")
    tpath = binance_archive.download("futures/um", "trades", symbol, date, root)
    df = apply_clock(load_book_ticker(bpath), clock)
    inferred = {}
    if tick is None:
        tick, share = ticks.infer_tick(np.concatenate([df["bid_price"].to_numpy(), df["ask_price"].to_numpy()]))
        inferred = {"tick": tick, "tick_on_grid_share": share}
    off = panel.off_tick(df["bid_price"].to_numpy(), tick) | panel.off_tick(df["ask_price"].to_numpy(), tick)
    df = df[~off]
    book, brep = validate_and_clean(df)
    del df
    tr, trep = trades.validate_trades(binance_archive.load_futures_trades(tpath))
    return book, tr, inferred | {"book_source": "tardis book_ticker", "clock": clock,
                                 "n_off_tick_quotes_dropped": int(off.sum()),
                                 "book_cleaning": brep.to_dict(), "trade_validation": trep.to_dict(),
                                 "book_ticker_sha256": data.sha256(bpath),
                                 "trades_sha256": binance_archive.sha256(tpath)}
