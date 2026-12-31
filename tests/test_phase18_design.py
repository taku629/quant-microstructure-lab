import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("run_phase18", ROOT / "scripts" / "run_phase18.py")
p18 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p18)


def test_next_move_sign():
    ev_t = np.array([0, 10, 20, 30, 40, 50])
    ev_mid = np.array([1.0, 1.0, 1.5, 1.5, 1.2, 1.2])
    t = np.array([-5, 0, 5, 10, 20, 25, 40, 60])
    # before the first event: 0; then up (1.0 -> 1.5); from 1.5 down to 1.2; after the last change: 0
    assert p18.next_move_sign(ev_t, ev_mid, t).tolist() == [0, 1, 1, 1, -1, -1, 0, 0]


def test_direction_signal_keeps_the_rate_and_breaks_the_alignment():
    n = 3 * 360_000  # 3 h on the 10 ms grid
    t = np.arange(n, dtype=np.int64) * 10_000
    rng = np.random.default_rng(1)
    r = np.where(rng.random(n) < 0.3, rng.normal(size=n), 0.0)
    nxt = np.where(rng.random(n) < 0.5, 1.0, -1.0)
    s = p18.direction_signal(t, r, nxt, 1.0, 7)
    act = s != 0
    assert act.sum() == (r != 0).sum()  # a circular shift keeps the count
    assert abs(np.mean(act & (r != 0)) - 0.3 * 0.3) < 0.01  # no alignment with the real moves
    assert np.array_equal(s[act], nxt[act])  # p = 1: the next-move sign
    s5 = p18.direction_signal(t, r, nxt, 0.5, 7)
    assert abs(np.mean(s5[s5 != 0] == nxt[s5 != 0]) - 0.5) < 0.01
    assert np.array_equal(s, p18.direction_signal(t, r, nxt, 1.0, 7))
    assert not np.array_equal(s, p18.direction_signal(t, r, nxt, 1.0, 8))
    shift = p18.shift_points(n, 10, np.random.default_rng(0))
    assert 360_000 <= shift <= n - 360_000


def test_design_counts_and_hypotheses():
    assert p18.design_counts() == {"per_symbol_day": 294, "total": 294 * 72}
    assert len(p18.all_cells()) == 1 + 4 * 6
    labels = {p18.label(c) for c in p18.all_cells()}
    for _name, _, a, b, side in p18.HYPOTHESES:
        assert p18.label(a) in labels and (b is None or p18.label(b) in labels or b[0] == "S0")
        assert side in ("gt", "lt")
    assert p18.d_seed("BTCUSDT", "2024-03-01", 500, 0.5, 0) != p18.p17.flip_seed("BTCUSDT", "2024-03-01", 500, 0.5, 0)
