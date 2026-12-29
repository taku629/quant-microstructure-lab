# Phase 16 results: why even a perfect 100 ms signal loses

Plan and pre-registered hypotheses: [phase16-plan.md](phase16-plan.md)
(committed in d8637ba before any new oracle cell was simulated). The tables
come from `reports/phase16/`. The figures are pooled over nine contracts and
the 8 test days (2023-08-01 … 2024-03-01, first of the month). Each interval
is a 95% interval, mean ± t(7) · se over days.

PnL is in bps of one unit's notional, before fees, in a simulator: the quoter
of Phase 7 at the touch, on L1 data.

## Summary

* **Phase 7's "even a perfect oracle loses" was mostly about how stale its
  signal was.** Phase 7's oracle saw the next 100 ms, but its signal was
  updated only every 100 ms.
  * Refreshed every 10 ms with a 1 ms round trip, the same 100 ms oracle
    loses 0.20 bps per fill (pessimistic queue model) and 0.07
    (proportional, interval includes 0).
  * Per day it breaks even under both models: −75 and −124 bps of notional,
    with intervals around ±6,000.
  * Phase 7's cell loses 0.67 and 0.47 bps per fill.
* **The quoter breaks even somewhere between 100 ms and 500 ms of
  foresight.** Every cell with h = 500 ms that cancels makes money, even with
  a 50 ms round trip, on all 8 test days.
  * We did not run horizons between 100 and 500 ms, so the break-even point
    is bracketed, not measured.
* **The gain comes from cancelling resting orders.** If the oracle only stops
  sending new orders and keeps resting ones (keep), it gives back most of
  its gain.
  * The best keep cell still does no better than zero: −0.17 [−0.36, +0.02]
    and +0.00 [−0.16, +0.17] bps per fill.
* **Latency matters most when the foresight is short.** 1 ms against 50 ms is
  worth 0.33 bps per fill at h = 100 ms (100 ms refresh), and 0.05–0.11 at
  h = 1 s.
* **Hypotheses.**
  * H73 (horizon), H74 (refresh) and H76 (latency) hold under both queue
    models.
  * H75 (keep beats cancel) does not hold: keep is worse.
  * H77 (the ceiling cell still loses) does not hold: it earns +1.17 and
    +0.99 bps per fill.
  * The plan expected both failures, and a Bonferroni correction changes
    none of the five verdicts.

## A. Checks

* **Code path against Phase 7** (before the plan): **936 of 936** items
  identical over all 72 symbol-days (`check_vs_phase7.csv`).
  * Grid times and Phase 7's signal were identical, as were the returns
    recomputed at 100 ms, 500 ms and 1 s.
  * S0 at 1, 5 and 50 ms and Phase 7's oracle cell matched under both queue
    models. Fill counts by cause matched exactly, and PnL to a relative
    10⁻⁵.
* **Refit check.** LTCUSDT 2024-03-01, rerun from scratch: **78 of 78** runs
  gave identical fills (SHA-256 of fill times, sides and prices) and PnL
  (`reproducibility.csv`).
* **Report rerun.** The report stage was run twice, and all 8 output files
  (CSVs, figure, metadata) were byte-identical (md5).
* **Code.** The runner did not change between the plan commit and the run.
* **Days dropped.** No symbol-day had fewer than 20 fills in any run, so
  none was dropped.

## B. Pre-registered hypotheses

Each comparison changes one factor of Phase 7's oracle cell: h = 100 ms,
g = 100 ms, L = 5 ms, cancel. Values are PnL per fill in bps.

| | comparison | pessimistic | proportional | holds |
|---|---|---|---|---|
| H73 | horizon: 1 s − 100 ms | +1.77 [+1.46, +2.07] | +1.39 [+1.10, +1.68] | **yes** |
| H74 | refresh: 10 ms − 100 ms | +0.38 [+0.29, +0.47] | +0.33 [+0.25, +0.41] | **yes** |
| H75 | action: keep − cancel | −0.20 [−0.25, −0.15] | −0.20 [−0.24, −0.17] | no (reversed) |
| H76 | latency: 1 ms − 50 ms (h = 100 ms, g = 100 ms) | +0.33 [+0.23, +0.42] | +0.32 [+0.24, +0.39] | **yes** |
| H77 | ceiling (h = 1 s, g = 10 ms, L = 1 ms, cancel) still < 0 | +1.17 [+0.88, +1.45] | +0.99 [+0.74, +1.24] | no |

**Bonferroni check.** With five hypotheses (t(7, 0.995) = 3.50), every
interval stays on the same side of zero, so no verdict changes:
* H74: [+0.24, +0.51] and [+0.21, +0.45];
* H76: [+0.18, +0.47] and [+0.20, +0.43];
* H75: [−0.28, −0.12] and [−0.26, −0.15];
* H77: [+0.74, +1.59] and [+0.61, +1.36].

**Against the plan's expectations.**
* H73 and H76 held, as expected.
* H74 was rated "about even" and held clearly. Refreshing more often did
  **not** lose more than it gained through cancels.
* H75 and H77 failed, as expected.

## C. All cells (PnL per fill, bps)

The cancel action. Each cell is the pooled mean and its 95% interval. The
last column, "days", counts the test days, out of 8, on which the day mean
is above 0.

**Pessimistic queue model**

| h | g | L = 1 ms | L = 5 ms | L = 50 ms | days > 0 |
|---|---|---|---|---|---|
| 100 ms | 100 ms | −0.59 [−0.70, −0.48] | −0.67 [−0.77, −0.57] | −0.92 [−1.01, −0.82] | 0 |
| 100 ms | 10 ms | −0.20 [−0.35, −0.05] | −0.29 [−0.42, −0.16] | −0.72 [−0.80, −0.64] | 2 at 1 ms, else 0 |
| 500 ms | 100 ms | +0.64 [+0.42, +0.86] | +0.63 [+0.39, +0.87] | +0.45 [+0.28, +0.63] | 8 |
| 500 ms | 10 ms | +0.80 [+0.55, +1.06] | +0.79 [+0.52, +1.05] | +0.58 [+0.37, +0.80] | 8 |
| 1 s | 100 ms | +1.07 [+0.79, +1.35] | +1.10 [+0.79, +1.41] | +1.02 [+0.75, +1.29] | 8 |
| 1 s | 10 ms | +1.17 [+0.88, +1.45] | +1.19 [+0.88, +1.50] | +1.08 [+0.80, +1.35] | 8 |
| S0 (no signal) | | −0.87 [−0.94, −0.80] | −0.89 [−0.97, −0.82] | −0.94 [−1.03, −0.86] | 0 |

**Proportional queue model**

| h | g | L = 1 ms | L = 5 ms | L = 50 ms | days > 0 |
|---|---|---|---|---|---|
| 100 ms | 100 ms | −0.40 [−0.51, −0.29] | −0.47 [−0.58, −0.37] | −0.72 [−0.83, −0.60] | 0 |
| 100 ms | 10 ms | −0.07 [−0.19, +0.05] | −0.14 [−0.24, −0.05] | −0.51 [−0.60, −0.42] | 3, 1, 0 |
| 500 ms | 100 ms | +0.55 [+0.37, +0.73] | +0.54 [+0.35, +0.72] | +0.39 [+0.25, +0.53] | 8 |
| 500 ms | 10 ms | +0.67 [+0.46, +0.87] | +0.65 [+0.44, +0.86] | +0.48 [+0.32, +0.64] | 8 |
| 1 s | 100 ms | +0.91 [+0.66, +1.15] | +0.91 [+0.66, +1.17] | +0.82 [+0.59, +1.05] | 8 |
| 1 s | 10 ms | +0.99 [+0.74, +1.24] | +0.99 [+0.73, +1.24] | +0.87 [+0.64, +1.11] | 8 |
| S0 (no signal) | | −0.70 [−0.79, −0.61] | −0.72 [−0.82, −0.63] | −0.76 [−0.87, −0.65] | 0 |

**Keep action.**
* Every keep cell is below its cancel cell, under both models.
* Its mean is at most zero in every cell. The interval includes 0 only at
  h = 1 s with L ≤ 5 ms: in 1 cell under the pessimistic model and 4 under
  the proportional model.
* The best keep cell (h = 1 s, g = 10 ms, L = 1 ms) gives −0.17 [−0.36,
  +0.02] and +0.00 [−0.16, +0.17].
* At Phase 7's cell, keep (−0.87, −0.68) is no better than S0 (−0.89,
  −0.72). This replicates Phase 7's exploratory finding for S1-keep.
* All values are in `cells.csv`.

## D. Where the change comes from

The split of PnL per fill (pessimistic model, L = 5 ms unless stated;
`cells.csv`):

| cell | PnL | spread | adverse (1 s) | holding | fills per day |
|---|---|---|---|---|---|
| S0 | −0.89 | +0.46 | −1.24 | −0.11 | 62,201 |
| oracle h = 100 ms, g = 100 ms | −0.67 | +0.48 | −1.03 | −0.12 | 27,794 |
| oracle h = 100 ms, g = 10 ms, L = 1 ms | −0.20 | +0.50 | −0.57 | −0.12 | 20,534 |
| oracle h = 500 ms, g = 100 ms | +0.63 | +0.49 | +0.23 | −0.09 | 16,088 |
| oracle h = 1 s, g = 10 ms, L = 1 ms | +1.17 | +0.48 | +0.76 | −0.07 | 20,011 |
| oracle h = 1 s, g = 10 ms, L = 1 ms, keep | −0.17 | +0.47 | −0.54 | −0.09 | 33,596 |

* **The spread captured barely moves** (+0.46 to +0.50 in every cell). The
  whole effect is in adverse selection.
* **With h ≥ 500 ms the adverse term turns positive.** The fills are on the
  side the price then moves towards.
  * This is close to mechanical. Adverse selection is measured over 1 s, and
    an oracle of 500 ms or 1 s sees most or all of that window. **These
    cells measure the value of knowing the outcome, not of a signal anyone
    could have.**
* **The oracle fills far less often:** 16,000–28,000 fills per day against
  S0's 62,000.
  * Per day the picture is the same as per fill.
  * Pooled PnL per day, in bps of one unit's notional summed over fills:
    * S0: −51,796;
    * Phase 7's oracle: −16,772;
    * h = 100 ms, g = 10 ms, L = 1 ms: −75 [−6,132, +5,982];
    * h = 1 s, g = 10 ms, L = 1 ms: +31,398.
  * The proportional model gives the same signs.

## E. One factor at a time

These are pooled differences in PnL per fill, in bps
(`one_factor_effects.csv`).

**Refresh, 10 ms − 100 ms (cancel).** The 10 ms grid helps in every cell.
It helps most at the shortest horizon:

| h | L = 1 ms | L = 5 ms | L = 50 ms |
|---|---|---|---|
| 100 ms | +0.39 / +0.33 | +0.38 / +0.33 | +0.20 / +0.21 |
| 500 ms | +0.16 / +0.12 | +0.16 / +0.11 | +0.13 / +0.09 |
| 1 s | +0.10 / +0.08 | +0.09 / +0.07 | +0.06 / +0.05 |

(Pessimistic / proportional. Every interval excludes 0.)

**Why the refresh matters.** Phase 7's oracle signal at grid time t
describes the move from t to t + 100 ms.
* A decision made at t + 90 ms uses that signal, but only 10 ms of its
  window is still ahead.
* On average, half the window had passed before the signal was used. The
  oracle was partly describing the past.
* A 10 ms grid removes most of that. The longer the horizon, the less it
  matters.

**Latency, 50 ms − 1 ms (cancel).**

| h | g = 100 ms | g = 10 ms |
|---|---|---|
| 100 ms | −0.33 / −0.32 | −0.52 / −0.44 |
| 500 ms | −0.18 / −0.16 | −0.22 / −0.19 |
| 1 s | −0.05 [−0.10, +0.00] / −0.09 | −0.09 / −0.11 |

* Latency costs the most when the foresight is short and fresh.
* With a 1 s view, a 50 ms delay costs less than 0.1 bps per fill.
* 1 ms against 5 ms makes little difference: at most 0.10 bps per fill in any cell (section C).

**Action, keep − cancel.**
* At h = 100 ms: −0.20 (g = 100 ms, L = 5 ms) and −0.57 / −0.51 (g = 10 ms,
  L = 1 ms).
* At h = 500 ms and 1 s: −0.91 to −1.38.
* The more the oracle knows, the more it loses by not acting on resting
  orders.

## F. Per contract (`per_contract.csv`)

Per-contract values are the mean ± 1.96 s.e. over 8 days.
* **Phase 7's oracle cell** loses on 9 of 9 contracts under both models
  (upper end below 0). This replicates Phase 7.
* **The ceiling cell** earns on 9 of 9 under both models (lower end above
  0).
  * It earns the least on BNBUSDT (+0.61 / +0.47) and BTCUSDT (+0.67 /
    +0.47).
  * It earns the most on ADAUSDT (+1.62 / +1.43) and SOLUSDT (+1.59 /
    +1.50).

## G. Data and compute

* **Data.** No new data. Phase 4's raw `bookTicker` and `trades` (SHA-256 in
  the per-symbol-day cache files) and Phase 4's 100 ms grid labels.
* **Compute.** 5,616 simulations on 72 symbol-days:
  * 7,251 CPU-seconds in all (about 2 CPU-hours);
  * about 1 hour of wall clock with three jobs at a time;
  * 51–341 s per symbol-day: about 1 minute for the smaller contracts, and up
    to 6 minutes for BTCUSDT and ETHUSDT.

  The plan estimated 12 CPU-hours. The simulator is faster than that
  estimate assumed.

## H. Deviations from the plan

None. The runner, cells, statistic and hypotheses were used as committed.

## Interpretation

* **What changes.** Phase 7 concluded that "even a perfect 100 ms signal
  loses 0.24–0.65 bps per fill", and the synthesis repeated it as a property
  of the quoter. **That needs a qualification.**
  * Most of the oracle's loss came from using a 100 ms grid signal whose
    window had partly passed.
  * A fresh perfect 100 ms signal with a fast round trip roughly breaks even
    in this simulator.
  * Short-horizon foresight is worth a lot to a quoter at the touch, **if**
    it is fresh, fast and used to cancel.
* **What does not change.** Phase 7's forecast filter and Phase 8's better
  forecasts still made the quoter worse.
  * A real 100 ms forecast explains only 3–7% of the variance of the return
    (synthesis, §1). This oracle knows its sign exactly.
  * The gap between the two is large and is not measured here. This phase
    measures the ceiling, not the path to it.
* **What a reader can use.**
  * The break-even point lies between 100 ms and 500 ms of perfect
    foresight. At 500 ms even a slow (50 ms) quoter would profit, before
    fees.
  * Any real signal must be measured against that, and against how much of
    its accuracy is lost when it is used late.
  * The value runs through cancelling: a quoter that cannot cancel quickly
    gains little from information.
* **Limits.** All of this is in a simulator:
  * L1 queue models, unit size, no market impact;
  * own fills learnt one round trip late.

  A real quoter that cancels this often would also face message limits and
  cancel-to-fill ratios, which are not modelled.
