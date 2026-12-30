# Phase 17 results: how much foresight, and how accurate, to break even

Plan and pre-registered hypotheses: [phase17-plan.md](phase17-plan.md)
(committed in d959b53 before any new cell was simulated). The tables come
from `reports/phase17/`. The figures are pooled over nine contracts and the
8 test days (2023-08-01 … 2024-03-01, first of the month). Each interval is a
95% interval, mean ± t(7) · se over days. Seeds are averaged within each
symbol-day first.

PnL is in bps of one unit's notional, before fees, in a simulator: Phase 7's
quoter at the touch, on L1 data. Every oracle cell is refreshed every 10 ms
and cancels the side it withdraws. "pess." and "prop." are the pessimistic
and proportional queue models.

## Summary

* **A perfect oracle needs about 200–300 ms of foresight to earn per fill.**
  * At h = 200 ms and L = 5 ms it earns +0.14 (pess., interval includes 0)
    and +0.19 (prop.) bps per fill. H78 fails on the pessimistic model.
  * At h = 300 ms it earns at L = 1 and 5 ms under both models.
  * At h = 100 ms it loses at every accuracy and every latency.
* **Accuracy matters a great deal.** At h = 500 ms, going from p = 1.0 to
  p = 0.8 costs 0.97 (pess.) and 0.68 (prop.) bps per fill (H79 holds).
  * A 500 ms oracle that is right 70% of the time loses 0.44 and 0.25 bps
    per fill (H80 fails clearly).
  * A positive lower end needs p ≥ 0.9 at h = 500 ms and p = 1.0 at
    200–300 ms. At h = 500 ms the crossing lies between p = 0.8 and 0.9;
    the grid is too coarse to say where.
* **Every degraded oracle beats always quoting (S0)**, all 120 oracle cells
  under both models, even p = 0.6. H81 holds: a 90%-accurate 100 ms oracle
  beats S0 by +0.42 / +0.44, but still loses 0.48 / 0.29 per fill.
* **The degraded oracle still knows when the price will move.** Flips change
  the sign of the future return but never turn a zero into a move. This
  timing knowledge is part of every cell's gain over S0, and Phase 17 cannot
  separate it (no p = 0.5 cell). The plan did not flag this.
* **The accuracy axis is not a real forecast's hit rate.** Phase 7's
  forecast has a sign hit rate of 0.83 on the same target, yet it did not
  beat S0 per fill on any symbol (Phase 7, H31). The oracle at h = 100 ms,
  p = 0.8 beats S0 by +0.30 / +0.33.
* Reproducibility: the 222 runs of LTCUSDT 2024-03-01, rerun from scratch,
  gave identical fills. The report is byte-identical when rerun.

## A. Hypotheses (`hypotheses.csv`)

Criterion: pooled lower end > 0 under both queue models. All at L = 5 ms.

| | comparison | pessimistic | proportional | verdict |
|---|---|---|---|---|
| H78 | h = 200, p = 1: PnL per fill | +0.14 [−0.05, +0.34] | +0.19 [+0.05, +0.32] | **fails** (pess. includes 0) |
| H79 | h = 500: p = 1.0 − p = 0.8 | +0.97 [+0.78, +1.16] | +0.68 [+0.51, +0.85] | **holds** |
| H80 | h = 500, p = 0.7: PnL per fill | −0.44 [−0.52, −0.36] | −0.25 [−0.34, −0.16] | **fails** (negative) |
| H81 | h = 100, p = 0.9 − S0 | +0.42 [+0.32, +0.51] | +0.44 [+0.36, +0.52] | **holds** |

Against the expectations in the plan:
* H78 "about even": it came out even under the pessimistic model and
  positive under the proportional.
* H79 "likely": holds.
* H80 "about even": it was not close. It fails with both intervals below 0.
* H81 "likely": holds.

**Bonferroni** (t(7, 1 − 0.025/4)). Lower ends: H79 +0.71 / +0.44, H81
+0.28 / +0.32. H78's proportional lower end becomes −0.006. No verdict
changes.

## B. Every cell (`cells.csv`)

PnL per fill, pooled mean (pess. / prop.). S0: −0.87 / −0.70 at 1 ms,
−0.89 / −0.72 at 5 ms, −0.94 / −0.76 at 50 ms.

| h (ms) | p | L = 1 ms | L = 5 ms | L = 50 ms |
|---|---|---|---|---|
| 100 | 1.0 | −0.20 / −0.07 | −0.29 / −0.15 | −0.72 / −0.51 |
| 100 | 0.9 | −0.41 / −0.23 | −0.48 / −0.29 | −0.77 / −0.56 |
| 100 | 0.6 | −0.72 / −0.52 | −0.75 / −0.55 | −0.86 / −0.66 |
| 200 | 1.0 | +0.21 / +0.24 | +0.14 / +0.19 | −0.23 / −0.09 |
| 200 | 0.9 | −0.16 / −0.02 | −0.22 / −0.06 | −0.45 / −0.26 |
| 300 | 1.0 | +0.49 / +0.44 | +0.44 / +0.40 | +0.13 / +0.17 |
| 300 | 0.9 | +0.00 / +0.11 | −0.04 / +0.07 | −0.24 / −0.10 |
| 500 | 1.0 | +0.80 / +0.67 | +0.79 / +0.65 | +0.58 / +0.48 |
| 500 | 0.9 | +0.20 / +0.28 | +0.17 / +0.25 | +0.01 / +0.12 |
| 500 | 0.8 | −0.15 / −0.00 | −0.18 / −0.03 | −0.31 / −0.14 |
| 500 | 0.7 | −0.41 / −0.23 | −0.44 / −0.25 | −0.53 / −0.33 |
| 500 | 0.6 | −0.60 / −0.40 | −0.63 / −0.42 | −0.69 / −0.48 |

The other cells are in `cells.csv`
([fig1](../reports/phase17/fig1_pnl_per_fill_by_accuracy.png) plots L = 5 ms).
PnL per fill rises with p in every horizon, latency and model; it rises
with h at every p and latency.

**Where the gain comes from.** The spread component is +0.45–0.50 in the
cells below and in S0. The adverse-selection component moves: at L = 5 ms,
pess., it is −1.24 for S0, −0.83 at h = 100 / p = 0.9, −0.77 at h = 500 /
p = 0.7, −0.24 at h = 200 / p = 1, and +0.39 at h = 500 / p = 1. The holding
component stays between −0.09 and −0.15.

**Fills.** At L = 5 ms the oracle cells fill 16,000–43,000 times a day per
contract on average (pooled; 11,000–47,000 over all latencies), against 62,000 (pess.) and 70,000 (prop.) for S0 at 5 ms.
Lower accuracy means more fills. PnL per fill is the primary statistic
because it is the break-even maker fee; PnL per day was not pre-registered
and is not reported.

## C. Break-even map (`break_even_map.csv`)

The lowest accuracy on the grid {0.6, 0.7, 0.8, 0.9, 1.0} whose pooled lower
end is above 0 (pess. / prop.). "—": none.

| h (ms) | L = 1 ms | L = 5 ms | L = 50 ms |
|---|---|---|---|
| 100 | — / — | — / — | — / — |
| 200 | 1.0 / 1.0 | — / 1.0 | — / — |
| 300 | 1.0 / 1.0 | 1.0 / 1.0 | — / 1.0 |
| 500 | 0.9 / 0.9 | 0.9 / 0.9 | 1.0 / 0.9 |

* No 100 ms oracle earns, perfect or not, at any latency.
* At 500 ms a 90%-accurate oracle earns at 1 and 5 ms under both models.
* The map is on a grid of 0.1 in p. The pooled mean at h = 300 ms, p = 0.9
  sits at about 0 (−0.04 to +0.11 across L ≤ 5 ms and models), so p = 0.9
  is close to break-even there.

## D. Every oracle cell beats S0 (`oracle_vs_s0.csv`)

All 120 oracle cells (4 horizons × 5 accuracies × 3 latencies × 2 models)
minus S0 at the same latency have a pooled lower end above 0. The smallest
is h = 100 ms, p = 0.6, L = 50 ms, pess.: +0.08 [+0.06, +0.10].

**Why even p = 0.6 beats S0.** Flips change the sign of the realised
return, so a block where the mid will not move stays a block where the
oracle quotes both sides. In every cell the oracle withdraws a side only
when the mid is about to move. That is information no real forecast has.
* The plan did not flag this. It is a limit of the error model, not a bug.
  The code does what the plan says.
* A p = 0.5 cell would measure the value of knowing *when* without *which
  way*. It was not run.
* So "every degraded oracle beats S0" should be read as "knowing when the
  mid moves, plus a sign that is right p of the time, beats S0". It says
  nothing about a forecast that is right 60% of the time on direction alone.

## E. Where real forecasts sit (`forecast_hit_rates.csv`; descriptive)

Sign hit rate of Phase 7's walk-forward ridge forecast (h = 100 ms) on grid
points with a non-zero realised 100 ms return, over 72 symbol-days:

| | mean | min–max over symbol-days |
|---|---|---|
| all points | 0.83 | 0.62–0.92 |
| top 10% of \|forecast\| | 0.87 | 0.56–0.98 |
| top 1% of \|forecast\| | 0.73 | 0.42–0.92 |

By symbol, the overall rate ranges from 0.72 (SOL) to 0.90 (BTC). The
top 1% is less accurate than the top 10% on average.

**This is not the oracle's p.** On the accuracy axis, 0.83 sits between
p = 0.8 and 0.9. At h = 100 ms those oracle cells beat S0 by +0.30 to +0.44
(L = 5 ms). Phase 7's filter (S1) with this forecast did not beat S0 per fill on any
symbol: S1 − S0 ranged from −0.25 to +0.02 by symbol, and was significantly
negative on 6 (pess.) and 4 (prop.) of 9 (Phase 7, H31). Differences between the
two:
* the oracle knows when the mid will move (section D);
* the oracle is refreshed every 10 ms, S1 every 100 ms (Phase 16 found that
  refresh alone is worth +0.38 / +0.33 for a perfect 100 ms oracle at
  L = 5 ms, H74);
* the oracle acts on every non-zero sign; S1 acted only beyond the previous
  day's 20/80 forecast quantiles;
* the oracle's errors are independent of the state; the forecast's are not.

The plan guessed that a real forecast's errors would cost less than the
oracle's at the same hit rate, because they fall on small moves. This
comparison points the other way, though it is post hoc, confounded by the
four differences above, and not a test.

## F. Seed noise (`seed_gap.csv`)

The mean absolute difference in PnL per fill between the two flip seeds, per
symbol-day, is 0.03–0.07 (pess.) and 0.02–0.04 (prop.). Most gaps between adjacent accuracy
levels are larger (0.03–0.61; 19 of 96 are below 0.1, all at h = 100 ms
or L = 50 ms), and the pooled intervals are wider still.

## G. Checks, reproducibility and compute

* **Check against Phase 16** (before the plan was final;
  `check_vs_phase16.csv`): 1,584 of 1,584 items over 72 symbol-days. S0 and
  the perfect oracle at h = 100 and 500 ms reproduce Phase 16's fills
  exactly.
* **Rerun from scratch**: LTCUSDT 2024-03-01, 222 of 222 runs with identical
  fills (`reproducibility.csv`).
* **Report rerun**: every CSV, the figure and the metadata were
  byte-identical (md5).
* **Compute**: 15,984 simulations, 14,025 CPU-seconds (101–682 s per
  symbol-day), about 1 h 46 min of wall clock with three jobs.

**A bug in the report stage, fixed after the run.** The first report run
stopped with an error before any hypothesis was computed. H81's comparator
(S0) was looked up without the plan's base cell, so it had no latency. The
fix (one line in `scripts/run_phase17.py`) builds it from the base cell like
every other comparator, which gives S0 at 5 ms, as the plan states. The
simulation runs were not touched. The tables written before the error come
from code the fix does not change. Under the one-shot rule both outputs are
reported. The first output is a traceback and no hypothesis table.

## Interpretation

* Phase 16 bracketed the break-even foresight between 100 and 500 ms. Phase
  17 places it at 200–300 ms for a perfect oracle at a 1–5 ms round trip,
  and at 300–500 ms with a 50 ms round trip.
* Short-horizon foresight is not enough on its own. A 100 ms oracle loses
  even when perfect. At 500 ms it needs to be right about 90% of the time
  with a fast round trip.
* These numbers are an upper bound for a direction forecast. The oracle
  knows when the mid will move, it is refreshed every 10 ms, and it pays no
  fees.
* Phase 7's real 100 ms forecast already has a sign hit rate of 0.83, yet it
  did not beat S0. That gap is the clearest sign that the accuracy axis here
  is not the right scale for a real forecast.
* The next useful number would come from separating timing from direction
  (a p = 0.5 cell), or from an error model in which zeros can become moves.
  Neither is planned.

## Caveats

* A simulator, not a market (Phase 7's assumptions).
* The error model: independent sign flips in 100 ms blocks, with the timing
  of moves known (section D).
* No fees, and no message limits. The cancelling oracle sends far more
  cancels than S0.
* The same eight days as Phases 7 and 16; they are not untouched.
* Accuracy is on a grid of 0.1. Two seeds per cell.
