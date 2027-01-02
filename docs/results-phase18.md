# Phase 18 results: timing versus direction

Plan and pre-registered hypotheses: [phase18-plan.md](phase18-plan.md)
(committed in 58678a6 before any T, D or N cell was simulated). The tables
come from `reports/phase18/`. The figures are pooled over nine contracts and
the 8 test days (2023-08-01 … 2024-03-01, first of the month). Each interval
is a 95% interval, mean ± t(7) · se over days. Seeds are averaged within each
symbol-day first.

PnL is in bps of one unit's notional, before fees, in a simulator: Phase 7's
quoter at the touch, on L1 data. Every signal is refreshed every 10 ms and
cancels the side it withdraws. "pess." and "prop." are the pessimistic and
proportional queue models. The signals:

* **F**: Phase 17's perfect oracle. It knows when the mid moves within h and
  which way.
* **T**: timing only. It acts where F acts, but picks the side by a coin
  flip.
* **D(p)**: direction without timing. It acts on F's act mask shifted by
  1–23 hours, and picks the side of the next mid change, right with
  probability p.
* **N** = D(0.5): no information. It withdraws as often as T and D, at the
  wrong times, on a random side.

## Summary

* **All four hypotheses hold under both queue models**, also with a
  Bonferroni correction.
* **Timing alone is worth little.** T beats always quoting (S0) by +0.13
  (pess.) and +0.17 (prop.) bps per fill at h = 500 ms, L = 5 ms (H82). That
  is 8% and 12% of the perfect oracle's gain over S0 in Phase 17 (+1.68 and
  +1.37).
* **Withdrawing without information costs money.** N loses 0.05 / 0.09
  bps per fill against S0 at h = 500 ms. So T − N, the value of timing at a
  matched withdrawal rate, is a little larger: +0.18 / +0.25 (H83).
* **Direction without timing is worth even less.** D(1) − N is +0.10 /
  +0.16 (H84 holds; the plan expected "about even"). Against S0 that is only
  +0.05 / +0.08 (post hoc). D(p) − N falls steadily with p; D(0.8) is
  already 0.01 / 0.03 bps per fill worse than S0.
* **Perfect direction without timing still loses** 0.85 / 0.65 bps per fill
  (H85).
* **The oracle's value is in the combination.** Each part alone recovers
  under an eighth of what F gains over S0 (T: 8% / 12%, D(1): 3% / 6%).
  Together they are under a fifth. Almost all of F's +1.4 to +1.7 bps
  comes from knowing *when* and *which way* at once.
* All these gaps are tiny next to the quoter's loss of about 0.6–0.9 bps per
  fill. They are significant because the paired differences are very stable:
  every one of the 8 days has the same sign in every contrast.
* Reproducibility: the 294 runs of LTCUSDT 2024-03-01, rerun from scratch,
  gave identical fills. The report is byte-identical when rerun.

## A. Hypotheses (`hypotheses.csv`)

All at L = 5 ms. Each must hold under both queue models.

| | comparison | criterion | pessimistic | proportional | verdict |
|---|---|---|---|---|---|
| H82 | T(500) − S0 | lower end > 0 | +0.13 [+0.11, +0.14] | +0.17 [+0.14, +0.19] | **holds** |
| H83 | T(500) − N(500) | lower end > 0 | +0.18 [+0.16, +0.19] | +0.25 [+0.23, +0.28] | **holds** |
| H84 | D(500, p = 1) − N(500) | lower end > 0 | +0.10 [+0.08, +0.11] | +0.16 [+0.14, +0.18] | **holds** |
| H85 | D(500, p = 1): PnL per fill | upper end < 0 | −0.85 [−0.91, −0.78] | −0.65 [−0.72, −0.57] | **holds** |

**Bonferroni** (t(7, 1 − 0.025/4) = 3.34) changes no verdict:

| | pessimistic | proportional |
|---|---|---|
| H82 | [+0.11, +0.15] | [+0.14, +0.20] |
| H83 | [+0.15, +0.20] | [+0.22, +0.29] |
| H84 | [+0.07, +0.12] | [+0.13, +0.19] |
| H85 | [−0.94, −0.75] | [−0.76, −0.54] |

Against the expectations in the plan:
* H82 "likely": holds.
* H83 "likely, but less so": holds. T − N is larger than T − S0, not
  smaller, because N is worse than S0.
* H84 "about even": holds clearly. The gain is small, but it is positive on
  every day.
* H85 "likely": holds.

## B. Every cell at L = 5 ms (`cells.csv`)

PnL per fill, pooled:

| cell | h = 100 | 200 | 300 | 500 |
|---|---|---|---|---|
| S0, pess. | −0.89 | | | |
| T, pess. | −0.81 | −0.78 | −0.77 | −0.77 |
| D(1.0), pess. | −0.88 | −0.87 | −0.86 | −0.85 |
| D(0.9), pess. | −0.89 | −0.89 | −0.89 | −0.89 |
| D(0.8), pess. | −0.90 | −0.90 | −0.91 | −0.91 |
| D(0.7), pess. | −0.91 | −0.91 | −0.92 | −0.92 |
| N, pess. | −0.92 | −0.93 | −0.94 | −0.94 |
| S0, prop. | −0.72 | | | |
| T, prop. | −0.61 | −0.57 | −0.57 | −0.56 |
| D(1.0), prop. | −0.69 | −0.68 | −0.67 | −0.65 |
| D(0.9), prop. | −0.71 | −0.71 | −0.71 | −0.71 |
| D(0.8), prop. | −0.73 | −0.74 | −0.75 | −0.75 |
| D(0.7), prop. | −0.75 | −0.76 | −0.77 | −0.78 |
| N, prop. | −0.77 | −0.79 | −0.80 | −0.81 |

S0 reproduces Phase 17 exactly (−0.894 and −0.722 at L = 5 ms). For T and
D, h sets the act mask, and a longer h gives more act points. For D, h is
therefore a withdrawal rate, not a foresight horizon.

No cell earns. No symbol-day was dropped for having fewer than 20 fills.

**Components at h = 500 ms, L = 5 ms** (bps per fill):

| | | fills per day | spread | adverse (1 s) | holding | PnL |
|---|---|---|---|---|---|---|
| pess. | S0 | 62,201 | +0.46 | −1.24 | −0.11 | −0.89 |
| | T | 35,438 | +0.44 | −1.08 | −0.13 | −0.77 |
| | D(1) | 42,161 | +0.45 | −1.23 | −0.07 | −0.85 |
| | N | 49,648 | +0.45 | −1.28 | −0.11 | −0.94 |
| | F (Phase 17) | 16,758 | | +0.39 | −0.09 | +0.79 |
| prop. | S0 | 69,756 | +0.48 | −1.09 | −0.12 | −0.72 |
| | T | 41,329 | +0.46 | −0.88 | −0.15 | −0.56 |
| | D(1) | 48,121 | +0.48 | −1.09 | −0.04 | −0.65 |
| | N | 54,382 | +0.48 | −1.17 | −0.12 | −0.81 |
| | F (Phase 17) | 23,050 | | +0.29 | −0.13 | +0.65 |

* **T gains through adverse selection.** When the mid is about to move, T
  withdraws the side that would be picked off half the time. That takes
  0.17 / 0.21 bps off the adverse component against S0.
* **N loses through adverse selection.** Its adverse component is 0.04 /
  0.08 worse than S0. A likely reason is that every cancel and re-entry
  sends the order to the back of the queue, and orders at the back fill
  mostly when the level is swept. This was not tested separately.
* **D(1) gains about half through holding.** Against N, it gains +0.05 /
  +0.08 on adverse selection and +0.04 / +0.08 on holding. D knows the
  direction of the next move, whenever it comes. So it avoids building
  inventory on the side that later loses, beyond the 1 s adverse window.
* **F's adverse component is positive** (+0.39 / +0.29): it is filled mostly
  on the side the move favours. Neither T nor D comes close.

## C. Decomposition (`decomposition.csv`)

At h = 500 ms (pess. / prop.; 95% intervals in the CSV; every contrast has
the same sign on all 8 days):

| contrast | L = 1 | L = 5 | L = 50 |
|---|---|---|---|
| T − N (timing) | +0.18 / +0.25 | +0.18 / +0.25 | +0.18 / +0.26 |
| T − S0 | +0.13 / +0.17 | +0.13 / +0.17 | +0.13 / +0.17 |
| N − S0 (withdrawing, no information) | −0.05 / −0.08 | −0.05 / −0.09 | −0.05 / −0.09 |
| D(1.0) − N | +0.10 / +0.16 | +0.10 / +0.16 | +0.10 / +0.17 |
| D(0.9) − N | +0.06 / +0.09 | +0.05 / +0.10 | +0.06 / +0.10 |
| D(0.8) − N | +0.04 / +0.06 | +0.04 / +0.06 | +0.04 / +0.06 |
| D(0.7) − N | +0.02 / +0.03 | +0.02 / +0.03 | +0.02 / +0.03 |

* **Latency hardly matters** for these contrasts. The values at 1, 5 and
  50 ms differ by at most 0.013 bps. The perfect oracle, by contrast, lost
  about 0.2 bps per fill from 5 to 50 ms in Phase 17.
* **Every contrast grows with h** at L = 5 ms:
  * T − N rises from +0.11 / +0.17 at 100 ms to +0.18 / +0.25 at 500 ms;
  * D(1) − N from +0.05 / +0.08 to +0.10 / +0.16;
  * N − S0 from −0.03 / −0.05 to −0.05 / −0.09.

  A longer h means more act points, so each signal acts more often.
* **D(p) is monotone in p** at every h and latency.

**Share of F's gain (post hoc, h = 500 ms, L = 5 ms).**
* F − S0 (Phase 17) is +1.68 / +1.37.
* T − S0 is 7.6% / 12.2% of that.
* D(1) − S0 is +0.047 [+0.029, +0.065] / +0.076 [+0.053, +0.100] (post
  hoc, pooled, 8 of 8 days positive). That is 2.8% / 5.5% of it.
* The two parts add up to about 10% / 18%. The rest is an interaction: the
  oracle's value comes from knowing when and which way together.

This is not a formal decomposition:
* T and D(1) fill on different sets of quotes;
* F's cell comes from Phase 17's run (the same code and seeds; S0
  reproduces exactly).

**By contract** (h = 500 ms, L = 5 ms, mean over days):
* T − N: +0.08 (SOL, ETH) to +0.31 (XRP) pess., +0.10 (SOL) to +0.48
  (ADA) prop.
* D(1) − N: +0.07 (BNB) to +0.14 (SOL) pess., +0.10 (BNB) to +0.23 (XRP)
  prop.

Both are positive on every contract. Timing is worth most on the
large-tick contracts (ADA, XRP, LTC, DOGE), where the mid moves rarely.

## D. Figure (`fig1_timing_vs_direction.png`)

![timing versus direction](../reports/phase18/fig1_timing_vs_direction.png)

The bars are 95% intervals of each cell's **level**. They overlap because
the level varies a lot from day to day. The paired differences in A and C
are much tighter.

## E. Seeds (`seed_gap.csv`)

Mean absolute gap between the two seeds on one symbol-day, PnL per fill:
* over all cells: T 0.018–0.043, D 0.007–0.020;
* at h = 500 ms: T 0.042 / 0.026, D(1) 0.020 / 0.017, N 0.014 / 0.013.

These are gaps on single symbol-days. Each pooled cell averages two seeds
over 72 symbol-days, so the seed noise left in it is much smaller than the
effects in A.

## F. Reproducibility and the run

* **Refit check** (`reproducibility.csv`): 294 of 294 runs of LTCUSDT
  2024-03-01 identical when rerun from scratch.
* **Report rerun**: every output file is md5-identical.
* **Code**: no change to `scripts/` or `src/` since the plan commit
  (58678a6). No bug was found after the run.
* **Compute**: 17,990 CPU-seconds, about 2 h of wall clock with three jobs.
* **Check before the plan**: 1,152 of 1,152 items passed
  (`check_vs_phase17.csv`).

## Interpretation

Phase 17 found that every degraded oracle beat S0, even at p = 0.6, and
asked whether that was timing. It was, but only partly. At p = 0.5 the
oracle keeps only its timing, and its gain over S0 falls to +0.13 / +0.17.
That is well below Phase 17's p = 0.6 cell (+0.27 / +0.30). So the small
step from p = 0.5 to 0.6 is worth about as much again as timing alone.

The main result is that the two kinds of knowledge are strongly
complementary. A quoter at the touch is hurt when its quote is filled just
before the mid moves against it. To avoid that, it has to withdraw the right
side at the right moment.
* Knowing only the moment (T) gets the side right half the time.
* Knowing only the side (D) spreads withdrawals over moments when nothing
  happens within the adverse window.

Neither comes close to the oracle.

**What this means for real forecasts.** Phase 7's forecast had a sign hit
rate of 0.83 on non-zero 100 ms returns, and it did not beat S0.
* D(0.8) is 0.01 / 0.03 bps per fill worse than S0 here, and D(0.9) is
  about even.
* T, with perfect timing and no direction, beats S0 by only 0.13–0.17.

A forecast must therefore be good at both at once to pay. This is
consistent with Phase 7, but it is a pointer, not a test: Phase 7's forecast
acted on a threshold, not on these masks.

## Caveats

* **A simulator, not a market**: Phase 7's assumptions (L1, FIFO queue
  models, no fees, no message limits).
* **Significant but tiny.** The gains are 0.05–0.25 bps per fill on a
  quoter that loses 0.6–0.9 bps per fill.
* **D's h is a withdrawal rate.** D(p) at a longer h simply withdraws more
  often. The comparison with N is at a matched rate, not at a matched
  horizon of foresight.
* **The rotation differs between D(p) cells.** The seed includes p, so
  D(1) and N use different rotations on the same symbol-day. This adds
  noise, not bias. Both are drawn from the same 1–23 h range, and each cell
  is averaged over two seeds and 72 symbol-days.
* **The rotation keeps the rate and the episode lengths, not the exact
  intraday pattern.** Some seasonal timing information remains in D and N
  alike; D − N removes it to first order.
* **The explanations in B are not tested.** The queue-position account of
  N's extra adverse selection is a reading of the components, not a test.
* **The same eight days** as Phases 7, 16 and 17. S0 and F reproduce Phase
  17; every T, D and N cell is new.
