import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("run_phase16", ROOT / "scripts" / "run_phase16.py")
p16 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p16)


def test_cells_and_hypotheses_change_one_factor():
    cells = p16.all_cells()
    assert len(cells) == 3 + 3 * 2 * 3 * 2  # S0 at 3 latencies + 36 oracle cells
    assert p16.cell() == {"h": 100, "g": 100, "L": 5, "action": "cancel"}
    for _, _, a, b in p16.HYPOTHESES:
        ca, cb = p16.cell(**a), p16.cell(**b)
        changed = [k for k in ca if ca[k] != cb[k]]
        assert len(changed) == 1
    assert p16.cell(**p16.CEILING[2]) == {"h": 1000, "g": 10, "L": 1, "action": "cancel"}


def test_pooled_averages_contracts_within_day_then_days():
    idx = pd.MultiIndex.from_product([["A", "B"], ["d1", "d2", "d3"]], names=["symbol", "date"])
    per = pd.Series([1.0, 2.0, 3.0, 3.0, 4.0, np.nan], index=idx)
    p = p16.pooled(per)
    daily = np.array([2.0, 3.0, 3.0])  # d3 has only A
    assert p["mean"] == pytest.approx(daily.mean())
    assert p["se"] == pytest.approx(daily.std(ddof=1) / np.sqrt(3))
    assert p["n_days"] == 3 and p["n_symbol_days_dropped"] == 1


def test_select_requires_every_symbol_day():
    rows = [{"symbol": s, "date": d.isoformat(), "strategy": "S0", "queue_model": "pessimistic",
             "latency_ms": 5, "horizon_ms": np.nan, "refresh_ms": np.nan, "action": ""}
            for s in p16.SYMBOLS for d in p16.TEST_DAYS]
    df = pd.DataFrame(rows)
    assert len(p16.select(df, "pessimistic", {"L": 5})) == 72
    with pytest.raises(ValueError):
        p16.select(df.iloc[1:], "pessimistic", {"L": 5})
