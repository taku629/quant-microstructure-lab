import gzip

import numpy as np

from qml import tardis_feed

ROWS = """exchange,symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount
binance-futures,BTCUSDT,1711929600007000,1711929600009940,3.14,71363,71362.9,3.176
binance-futures,BTCUSDT,1711929600008000,1711929600010801,3.14,71363,71362.9,3.186
binance-futures,BTCUSDT,1711929600008000,1711929600010801,3.10,71363,71362.9,3.186
"""


def test_load_book_ticker_columns_and_capture_order(tmp_path):
    p = tmp_path / "BTCUSDT_2024-04-01.csv.gz"
    with gzip.open(p, "wt") as f:
        f.write(ROWS)
    df = tardis_feed.load_book_ticker(p)
    assert list(df.columns) == tardis_feed.COLUMNS + ["seq"]
    assert df["seq"].tolist() == [0, 1, 2]
    assert df["timestamp"].dtype == np.int64 and df["local_timestamp"].dtype == np.int64
    assert df["ask_amount"].tolist() == [3.14, 3.14, 3.10]


def test_book_ticker_path_layout(tmp_path):
    import datetime as dt
    p = tardis_feed.book_ticker_path(tmp_path, "BTCUSDT", dt.date(2024, 4, 1))
    assert p == tmp_path / "raw" / "tardis" / "binance-futures" / "book_ticker" / "BTCUSDT_2024-04-01.csv.gz"


def test_compare_feeds_identical_grids():
    import importlib.util
    from pathlib import Path

    import pandas as pd
    spec = importlib.util.spec_from_file_location(
        "compare_feeds", Path(__file__).resolve().parents[1] / "scripts" / "compare_feeds.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    rng = np.random.default_rng(0)
    g = pd.DataFrame({"t_us": np.arange(50) * 100_000, "mid": rng.normal(size=50),
                      "obi": rng.normal(size=50), "ofi_100ms": rng.normal(size=50),
                      "ret_100ms": rng.normal(size=50), "ret_1000ms": rng.normal(size=50)})
    out = m.compare(g, g.copy())
    assert out["n_grid_common"] == 50 and out["same_mid_share"] == 1.0
    assert abs(out["corr_obi"] - 1) < 1e-12 and out["sign_agree_ret_100ms"] == 1.0


def test_apply_clock(tmp_path):
    import pytest
    p = tmp_path / "BTCUSDT_2024-04-01.csv.gz"
    with gzip.open(p, "wt") as f:
        f.write(ROWS)
    df = tardis_feed.load_book_ticker(p)
    assert tardis_feed.apply_clock(df, "local") is df
    ex = tardis_feed.apply_clock(df, "exchange")
    assert ex["local_timestamp"].tolist() == df["timestamp"].tolist()
    assert df["local_timestamp"].tolist()[0] == 1711929600009940  # input unchanged
    with pytest.raises(ValueError):
        tardis_feed.apply_clock(df, "event")
