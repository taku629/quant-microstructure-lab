# Phase 17 plan

## Why this phase

Phase 16 bracketed the break-even point of a perfect oracle. Phase 7's
quoter, refreshed every 10 ms and cancelling the quote its oracle says will
be picked off, breaks even somewhere between 100 ms and 500 ms of perfect
foresight ([results-phase16.md](results-phase16.md)).

Two questions are open:

1. **Where in that bracket** is the break-even point, at each latency?
2. **How accurate must the oracle be?** A real forecast gets the sign
   wrong much of the time. Phase 16's oracle never did.

This phase answers both on the same quoter and days. It places real
forecasts on that scale only descriptively (see "Where real forecasts
sit"). It fits no new forecast and makes no profit claim.

## Data and simulator (unchanged from Phase 16; no new download)

* Phase 7's nine Binance USD-M perpetuals and 8 test days (2023-08-01 …
  2024-03-01, first of the month), with Phase 7's quoter:
  * one unit at the touch;
  * inventory limit 5;
  * two queue models;
  * own fills learnt one round trip late;
  * PnL per fill in bps before fees, split into spread, adverse selection
    within 1 s and holding.
* **Oracle.** As in Phase 16, with refresh g = 10 ms and the cancel action.
  At grid time t it knows the sign of the realised mid return from t to
  t + h, and withdraws the side that move would pick off.
* **Factors:**

  | factor | levels |
  |---|---|
  | horizon h | 100, 200, 300, 500 ms (200 and 300 are new) |
  | accuracy p | 1.0, 0.9, 0.8, 0.7, 0.6 |
  | latency L | 1, 5, 50 ms |

* **Degraded oracle.** With probability 1 − p the oracle's sign is
  flipped: it withdraws the wrong side.
  * One flip draw covers each 100 ms block of absolute time. The noise
    therefore flickers no faster than a 100 ms signal, at any refresh. A
    flip per 10 ms grid point would add cancels that no real 100 ms
    forecast makes.
  * Draws are independent of the return's size. The same draws are used at
    every latency and under both queue models (common random numbers), so
    comparisons across those are paired.
  * The seed is a CRC-32 of symbol, day, h, p and the seed index.
  * Each degraded cell runs with 2 seeds.
* **Runs.** Per symbol-day and queue model:
  * S0 at the three latencies;
  * 4 horizons × 3 latencies × (1 perfect + 4 accuracies × 2 seeds).

  That is 222 simulations per symbol-day, and 15,984 in all.

## Checks before this plan (no new statistic; `reports/phase17/check_vs_phase16.csv`)

On every one of the 72 symbol-days:

* **Against Phase 16's cache.** S0 at L = 5 ms, and the perfect oracle at
  h = 100 and 500 ms (g = 10 ms, L = 5 ms, cancel), must give **identical
  fills** (SHA-256 of fill times, sides and prices) under both queue
  models.
* **The flip draws:**
  * constant within each 100 ms block;
  * a flip share within 4 s.e. of 1 − p;
  * identical for the same seed;
  * different between seeds 0 and 1.

The results are in [section "Check results"](#check-results) below.

## Statistic

As in Phase 16:
* The daily value is PnL per fill of a run on a symbol-day. A run with
  fewer than 20 fills leaves the statistics.
* For degraded cells, the daily value is first averaged over the 2 seeds.
* Then take the mean over the nine contracts on each day, then over the 8
  days. The interval is mean ± t(7, 0.975) · sd/√8.

Seeds differ from day to day, so the day-to-day spread already contains the
seed noise. The mean absolute gap between the two seeds is reported
separately (`seed_gap.csv`).

## Hypotheses (pre-registered)

Each hypothesis holds if the pooled lower end is above 0 **under both queue
models**. All cells have g = 10 ms and cancel.

* **H78 (break-even horizon).** A perfect oracle with h = 200 ms at
  L = 5 ms earns: PnL per fill > 0.
* **H79 (accuracy matters).** At h = 500 ms, L = 5 ms: p = 1.0 − p = 0.8 > 0.
* **H80 (a 70%-accurate 500 ms signal still earns).** h = 500 ms, p = 0.7,
  L = 5 ms: PnL per fill > 0.
* **H81 (a 90%-accurate 100 ms signal beats always quoting).** h = 100 ms,
  p = 0.9, L = 5 ms, minus S0 at 5 ms, > 0.

**Expectations.**
* **H78 is about even.** Phase 16 gave −0.29 / −0.14 at h = 100 ms and
  +0.79 / +0.65 at h = 500 ms. A straight line through those would cross
  zero below 200 ms, but nothing says the curve is straight.
* **H79 is likely.** A flipped sign withdraws the safe side and leaves the
  side that will be picked off.
* **H80 is about even.** At p = 0.7, 30% of blocks quote the wrong side.
  * The gain from 70% of blocks must outweigh both the loss from the wrong
    ones and the cancels the flips cause. The always-wrong level is not
    known, so there is no prior anchor.
* **H81 is likely.** Phase 16's perfect h = 100 ms oracle beat S0 by
  +0.60 / +0.58 at g = 10 ms, L = 5 ms. A 10% flip rate should keep part of
  that.

**Multiple testing.** Four hypotheses, no correction. A Bonferroni check
(t(7, 1 − 0.025/4)) will be reported.

## Secondary (descriptive; no hypothesis)

* **Every cell** (`cells.csv`):
  * pooled PnL per fill and its components;
  * fills per day;
  * each cell minus S0 at the same latency (`oracle_vs_s0.csv`).
* **Break-even map** (`break_even_map.csv`). For each queue model, latency
  and horizon: the lowest accuracy whose pooled lower end is above 0, and
  the lowest whose mean is above 0.
* **Figure.** Pooled PnL per fill against accuracy, by horizon, at
  L = 5 ms, for each queue model.
* **Where real forecasts sit** (`forecast_hit_rates.csv`). The sign hit
  rate of Phase 7's walk-forward ridge forecast (h = 100 ms), on grid points
  with a non-zero realised 100 ms return. It is reported overall and in the
  top 10% and 1% of |forecast|, by symbol-day.
  * This is a new descriptive number about an existing forecast. It is not
    compared with any oracle cell by a test.
  * **It is not on quite the same scale.** A real forecast's errors are
    concentrated on small moves, which cost little. The degraded oracle's
    errors are independent of the move's size. At the same hit rate, a real
    forecast's wrong signs may cost less, and its right ones gain less,
    than the oracle's.
  * The forecast is also refreshed every 100 ms, not every 10 ms.

Not in scope:
* fitting new forecasts;
* refresh grids other than 10 ms;
* the keep action (Phase 16: it gives back most of the gain);
* fees, message limits, depth beyond L1;
* the Tardis.dev feed.

## The one-shot rule

As in Phases 14–16:
* The run and report stages compute the hypotheses once.
* If a bug is found after that run, we fix it, rerun, and report both
  outputs.
* Nothing in the code, cells or statistic changes after this plan is
  committed.

**These days are not untouched.** They are Phase 7's and Phase 16's test
days. The perfect cells at h = 100 and 500 ms reproduce Phase 16. Every
other cell is new.

## Reproducibility

* **Determinism.** The quoter and the flip draws are deterministic given
  the seeds. Each symbol-day runs in its own process on one core.
* **Refit check.** LTCUSDT 2024-03-01 is rerun from scratch after the run.
  All 222 runs must give identical fills and PnL.
* **Report rerun.** The report must be byte-identical when rerun.

## Compute budget

* Phase 16 took 7,251 CPU-seconds for 78 simulations per symbol-day.
* Phase 17 has 222 simulations per symbol-day: about 6 CPU-hours, or about
  2–3 hours with three jobs at a time.
* Memory is as Phase 16.
* All runs are reported.

## Caveats known in advance

* **A simulator, not a market** (Phase 7's assumptions).
* **The degraded oracle is a model of error, not a forecast.** Its errors
  are independent of the move's size and come in 100 ms blocks. Real errors
  are neither.
* **No fees.** PnL per fill is the break-even maker fee.
* **Message limits are not modelled.** The cancelling oracle sends far more
  cancels than S0.
* **The same eight days** as Phases 7 and 16.

## Work items and GitHub issue candidates (Phase 17)

| # | Work item | Labels |
|---|---|---|
| P17-1 | Runner (horizons, degraded oracle, break-even map), tests, check against Phase 16 | `sim`, `eval` |
| P17-2 | Run, report (hypotheses, tables, figure, forecast hit rates), refit check | `sim`, `eval` |
| P17-3 | Results write-up | `docs` |

## Check results

**Passed: 1,584 of 1,584 items identical over all 72 symbol-days**
(`reports/phase17/check_vs_phase16.csv`; one file per symbol-day in
`reports/phase17/check/`). Every symbol-day passed all 22 items:
* S0 and the perfect oracle at h = 100 and 500 ms reproduce Phase 16's
  fills under both queue models;
* the flip draws are constant within blocks, have the stated share, repeat
  with the same seed and differ between seeds.

No cell with h = 200 or 300 ms, and no degraded cell, has been simulated.
