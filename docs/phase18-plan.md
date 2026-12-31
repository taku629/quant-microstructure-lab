# Phase 18 plan

## Why this phase

Phase 17's degraded oracle flipped the sign of the realised h-ms mid return
with probability 1 − p ([results-phase17.md](results-phase17.md)). A flip
never turns a zero into a move, so at every accuracy the oracle still
withdrew a side **only when the mid was about to move**. It kept knowing
*when*, and only *which way* was degraded.

* Every one of Phase 17's 120 degraded cells beat always quoting (S0), even
  at p = 0.6.
* Phase 7's real forecast has a sign hit rate of 0.83 on the same target,
  yet it did not beat S0.

So the question is how much of the oracle's gain is timing and how much is
direction. This phase separates the two on the same quoter and days. It
fits no forecast and makes no profit claim.

## Data and simulator (unchanged from Phase 17; no new download)

* Phase 7's nine Binance USD-M perpetuals, 8 test days (2023-08-01 …
  2024-03-01, first of the month) and quoter:
  * one unit at the touch;
  * inventory limit 5;
  * two queue models;
  * own fills learnt one round trip late;
  * PnL per fill in bps before fees, split into spread, adverse selection
    within 1 s and holding.
* Every signal is refreshed on the 10 ms grid; the quoter cancels the side
  the signal withdraws (Phases 16–17).

## Signals

For a horizon h in {100, 200, 300, 500} ms, let r(t) be the realised mid
return from t to t + h on the observation clock (Phase 17's oracle).

| signal | acts where | side withdrawn | what it knows |
|---|---|---|---|
| **F** (Phase 17, p = 1) | r(t) ≠ 0 | the side r(t) would pick off | when and which way |
| **T** (timing only) | r(t) ≠ 0 | right with probability 0.5 | when |
| **D(p)** (direction without timing) | the mask r ≠ 0, circularly shifted | the side the **next** mid change would pick off, right with probability p | which way the next move goes, not when |
| **N** = D(0.5) | the shifted mask | right with probability 0.5 | nothing |

* **T** is Phase 17's degraded oracle at p = 0.5 (same code; one flip draw
  per 100 ms block).
* **The shifted mask.** D's act mask is the oracle's own mask {r ≠ 0} on
  that symbol-day, rotated by a random 1–23 hours of grid points (wrapping
  around the day). It keeps the oracle's rate and the length of its
  episodes, so D withdraws as often and in runs as long as T. But it is not
  aligned with the moves. Intraday seasonality survives a rotation only
  partly; that residual is part of D.
* **The next-move sign** is the sign of the first change of the
  observation-clock mid after t, however far ahead. Where it acts, D(1)
  therefore knows the direction of the next move but not whether it comes
  within h.
* Flips for D(p < 1) are drawn per 100 ms block, as in Phase 17. The seed
  is a CRC-32 of "D", symbol, day, h, p and the seed index. One draw from
  the same generator sets the rotation.
* T − N is the value of timing at a matched withdrawal rate. D(p) − N is the
  value of direction without timing. N − S0 is the mechanical effect of
  withdrawing (fewer fills, cancels) with no information.

**Factors and runs.** h ∈ {100, 200, 300, 500} ms; D's p ∈ {1.0, 0.9, 0.8,
0.7, 0.5}; L ∈ {1, 5, 50} ms; 2 seeds for every T and D cell (D(1) needs
seeds too, for the rotation). Per symbol-day and queue model: S0 at three
latencies, and 4 horizons × 3 latencies × 2 seeds × (1 T + 5 D). That is
294 simulations per symbol-day, and 21,168 in all.

## Checks before this plan (no new statistic; `reports/phase18/check_vs_phase17.csv`)

On every one of the 72 symbol-days:

* **Against Phase 17's cache.** S0 and the perfect oracle F at h = 500 ms
  (L = 5 ms) must give identical fills under both queue models.
* **The next-move sign** equals a direct loop on 200 random grid points.
* **D's signal** at h = 500 ms, p ∈ {1.0, 0.5}:
  * the same seed gives the same signal, and seeds 0 and 1 differ;
  * the act rate is within 0.01 of the oracle's;
  * at p = 1 the side is the next-move sign wherever it acts;
  * at p = 0.5 the side is right on a share within 0.02 of 0.5.
* Reported without a pass mark: the share of D's act points where the mid
  really moves within h (it should be near the base rate, not 1), and the
  agreement of the next-move sign with the sign of r where r ≠ 0.

The results are in [section "Check results"](#check-results) below.

## Statistic

As in Phase 17:
* The daily value is PnL per fill of a run on a symbol-day. A run with
  fewer than 20 fills leaves the statistics.
* For T and D cells, the daily value is first averaged over the 2 seeds.
* Take the mean over the nine contracts on each day, then over the 8 days.
  The interval is mean ± t(7, 0.975) · sd/√8.
* The mean absolute gap between the two seeds is reported (`seed_gap.csv`).

## Hypotheses (pre-registered)

All at L = 5 ms. Each must hold **under both queue models**.

* **H82 (timing alone beats always quoting).** T(h = 500) − S0: pooled lower
  end > 0.
* **H83 (timing is information, not the act of withdrawing).**
  T(h = 500) − N(h = 500): pooled lower end > 0.
* **H84 (direction without timing has value).** D(h = 500, p = 1) −
  N(h = 500): pooled lower end > 0.
* **H85 (perfect direction without timing still loses).** D(h = 500,
  p = 1), PnL per fill: pooled **upper** end < 0.

**Expectations.**
* **H82 is likely.** In Phase 17 at h = 500 ms and L = 5 ms the gain over
  S0 fell from +1.68 / +1.37 (p = 1) to +0.27 / +0.30 (p = 0.6), and was
  still clearly positive there. p = 0.5 lies just beyond that.
* **H83 is likely, but less so.** N may itself differ from S0: it fills
  less, and cancels cost queue position. If withdrawing at random is
  already worth something, T − N is smaller than T − S0.
* **H84 is about even.** Where D acts, the mid moves within h only at the
  base rate (median 13% of points at h = 500 ms; see "Check results").
  Elsewhere the next move may come long after the quote's risk has passed.
* **H85 is likely.** Phase 17's oracle needed both timing and about 90%
  direction accuracy at 500 ms to earn per fill.

**Multiple testing.** Four hypotheses, no correction. A Bonferroni check
(t(7, 1 − 0.025/4)) will be reported.

## Secondary (descriptive; no hypothesis)

* **Every cell** (`cells.csv`): PnL per fill and its components, fills per
  day, at each latency and horizon.
* **Decomposition** (`decomposition.csv`), for each model, latency and
  horizon: T − N, T − S0, N − S0, and D(p) − N for p = 1.0 … 0.7.
* **Figure.** PnL per fill of T, D(1) and N against h at L = 5 ms, with S0,
  for each queue model.

Not in scope:
* fitting forecasts;
* error models other than these two (for example, timing noise of a given
  size);
* the keep action, fees, message limits, depth beyond L1;
* the Tardis.dev feed.

## The one-shot rule

As in Phases 14–17:
* The run and report stages compute the hypotheses once.
* If a bug is found after that run, we fix it, rerun, and report both
  outputs.
* Nothing in the code, cells or statistic changes after this plan is
  committed.

**These days are not untouched.** They are the test days of Phases 7, 16
and 17. S0 and F reproduce Phase 17. Every T, D and N cell is new.

## Reproducibility

* **Determinism.** The quoter, the flips and the rotations are
  deterministic given the seeds. Each symbol-day runs in its own process
  on one core.
* **Refit check.** LTCUSDT 2024-03-01 is rerun from scratch after the run.
  All 294 runs must give identical fills and PnL.
* **Report rerun.** The report must be byte-identical when rerun.

## Compute budget

* Phase 17 took 14,025 CPU-seconds for 222 simulations per symbol-day.
* Phase 18 has 294: about 19,000 CPU-seconds (5 CPU-hours), or about 2–2.5
  hours with three jobs at a time. Memory is as Phase 17.
* All runs are reported.

## Caveats known in advance

* **A simulator, not a market** (Phase 7's assumptions).
* **Both signals are models of information, not forecasts.** T knows the
  timing exactly; D knows the next move's direction exactly (at p = 1) but
  its timing not at all. A real forecast sits somewhere between, with
  errors that depend on the state.
* **The rotation keeps the rate and episode lengths, not the exact intraday
  pattern.** D's residual timing information from seasonality is small but
  not zero.
* **No fees, no message limits.** N and D cancel as often as T.
* **The same eight days** as Phases 7, 16 and 17.

## Work items and GitHub issue candidates (Phase 18)

| # | Work item | Labels |
|---|---|---|
| P18-1 | Runner (timing-only and direction-only signals, decomposition), tests, check against Phase 17 | `sim`, `eval` |
| P18-2 | Run, report (hypotheses, decomposition, figure), refit check | `sim`, `eval` |
| P18-3 | Results write-up | `docs` |

## Check results

**Passed: 1,152 of 1,152 items identical over all 72 symbol-days**
(`reports/phase18/check_vs_phase17.csv`; one file per symbol-day in
`reports/phase18/check/`). Every symbol-day passed all 16 items:
* S0 and the perfect oracle at h = 500 ms reproduce Phase 17's fills under
  both queue models;
* the next-move sign equals the direct loop;
* D's signal repeats with the same seed, differs between seeds, keeps the
  oracle's act rate, uses the next-move sign at p = 1 and is right half the
  time at p = 0.5.

Reported without a pass mark (h = 500 ms, over 72 symbol-days, min /
median / max):
* where D(1) acts, the mid moves within h on 0.025 / 0.127 / 0.77 of the
  points, against the oracle's base rate of 0.024 / 0.134 / 0.749. The
  rotation removes the alignment with the moves.
* the next-move sign agrees with the sign of the 500 ms return on
  0.769 / 0.983 / 0.999 of the points where that return is non-zero.

The base rate varies widely across contracts, from about 2% to 75% of grid
points. On large-tick contracts the mid rarely moves within 500 ms.

No T, D or N cell has been simulated.
