import importlib.util
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("run_phase17", ROOT / "scripts" / "run_phase17.py")
p17 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p17)


def test_flips_are_blockwise_seeded_and_have_the_right_share():
    t = np.arange(0, 2_000_000_000, 10_000, dtype=np.int64)  # 2,000 s on a 10 ms grid
    f = p17.flips(t, 0.7, 123)
    blocks = t // p17.BLOCK_US
    first = {}
    for b, v in zip(blocks, f):
        assert first.setdefault(b, v) == v  # constant within a 100 ms block
    share = np.mean(list(first.values()))
    assert abs(share - 0.3) < 4 * np.sqrt(0.21 / len(first))
    assert np.array_equal(f, p17.flips(t, 0.7, 123))
    assert not np.array_equal(f, p17.flips(t, 0.7, 124))
    assert not p17.flips(t, 1.0, 5).any()


def test_flip_seed_depends_on_every_key():
    base = p17.flip_seed("BTCUSDT", "2024-03-01", 500, 0.8, 0)
    assert base == p17.flip_seed("BTCUSDT", "2024-03-01", 500, 0.8, 0)
    others = [p17.flip_seed("ETHUSDT", "2024-03-01", 500, 0.8, 0), p17.flip_seed("BTCUSDT", "2024-02-01", 500, 0.8, 0),
              p17.flip_seed("BTCUSDT", "2024-03-01", 300, 0.8, 0), p17.flip_seed("BTCUSDT", "2024-03-01", 500, 0.7, 0),
              p17.flip_seed("BTCUSDT", "2024-03-01", 500, 0.8, 1)]
    assert base not in others


def test_design_counts_and_hypotheses():
    cells = p17.all_cells()
    assert len(cells) == 3 + 3 * 4 * 5
    runs_per_model = 3 * (1 + 4 * (1 + 4 * 2))
    assert 2 * runs_per_model == 222
    for _name, _, a, b in p17.HYPOTHESES:
        c = p17.cell(**a)
        assert c["L"] == 5 and set(c) == {"h", "p", "L"}
        if b is not None and not b.get("s0"):
            other = p17.cell(**b)
            assert sum(c[k] != other[k] for k in c) == 1
