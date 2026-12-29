"""Tardis.dev ``binance-futures`` ``book_ticker`` files as an alternative L1 feed.

The free files (first day of each month, no API key) are fetched by
``scripts/fetch_tardis_free.py`` into ``data/raw/tardis/``. Columns:
``exchange, symbol, timestamp, local_timestamp, ask_amount, ask_price,
bid_price, bid_amount``.

* ``timestamp`` is the exchange time (µs; ms precision). Its offset to
  ``local_timestamp`` (median ≈ 5 ms on BTCUSDT 2024-04-01) matches the
  archive's ``event_time − transaction_time``, so it plays the role of the
  archive's ``transaction_time``.
* ``local_timestamp`` is when Tardis.dev's collector received the message
  (µs). It is the observation clock here, in place of the archive's
  ``event_time``. The two clocks differ by network latency, so features on
  the two feeds are not expected to be identical.
* The feed is thinner than the archive (about a third of the rows on the
  days measured; docs/data-source.md), so event sums such as OFI may differ.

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


def load_day(date: dt.date, root: Path, symbol: str = "BTCUSDT",
             tick: float | None = panel.TICK) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Like :func:`qml.panel.load_day`, with the book from a local Tardis.dev file.

    The book file is never downloaded here (the free quota is scarce): it
    must already be in ``root/raw/tardis/``.
    """
    bpath = book_ticker_path(root, symbol, date)
    if not bpath.exists():
        raise FileNotFoundError(f"{bpath} not found; fetch it with scripts/fetch_tardis_free.py")
    tpath = binance_archive.download("futures/um", "trades", symbol, date, root)
    df = load_book_ticker(bpath)
    inferred = {}
    if tick is None:
        tick, share = ticks.infer_tick(np.concatenate([df["bid_price"].to_numpy(), df["ask_price"].to_numpy()]))
        inferred = {"tick": tick, "tick_on_grid_share": share}
    off = panel.off_tick(df["bid_price"].to_numpy(), tick) | panel.off_tick(df["ask_price"].to_numpy(), tick)
    df = df[~off]
    book, brep = validate_and_clean(df)
    del df
    tr, trep = trades.validate_trades(binance_archive.load_futures_trades(tpath))
    return book, tr, inferred | {"book_source": "tardis book_ticker",
                                 "n_off_tick_quotes_dropped": int(off.sum()),
                                 "book_cleaning": brep.to_dict(), "trade_validation": trep.to_dict(),
                                 "book_ticker_sha256": data.sha256(bpath),
                                 "trades_sha256": binance_archive.sha256(tpath)}
