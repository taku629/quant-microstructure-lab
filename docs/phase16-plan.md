# Phase 16 plan

## Why this phase

Phase 7 simulated a quoter that always sits at the touch on both sides. It
lost 0.58–1.09 bps per fill before fees on every contract.

Its **oracle** knew the sign of the realised 100 ms mid return in advance.
It withdrew the quote on the side that move would pick off. It gained only
0.1–0.4 bps per fill over the always-quoting quoter (S0), and **still lost
0.24–0.65 bps per fill** ([results-phase7.md](results-phase7.md)).

So no 100 ms forecast can make this quoter profitable in this simulator.
Phases 8–15 only improved 100 ms forecasts, and Phase 8 showed that better
ones do not help the quoter.

This phase asks **why even perfect information loses**, and how much of the
loss each limitation explains. It varies one factor at a time:

| factor | levels | Phase 7's oracle |
|---|---|---|
| **horizon h**: how far ahead the oracle sees | 100 ms, 500 ms, 1 s | 100 ms |
| **refresh g**: the grid on which its signal is updated | 100 ms, 10 ms | 100 ms |
| **latency L**: round trip, decision to exchange | 1, 5, 50 ms | 5 ms |
| **action**: what a withdrawal does | cancel (Phase 7), keep | cancel |

The **keep** action sends no new order on the withdrawn side, but leaves a
resting order in place. It is Phase 7's exploratory S1-keep rule.

It tests no forecast and makes no profit claim. The answer is a map of how
far ahead, and how fast, a quoter at the touch would have to know the market
to stop losing.

## Data and simulator (unchanged from Phase 7; no new download)

* Nine Binance USD-M perpetuals. Test days are the first day of each month,
  2023-08-01 … 2024-03-01 (8 days). That is Phase 7's panel: Phase 4's raw
  `bookTicker` and `trades` and its 100 ms grid cache, all on disk.
* The `qml.mm` quoter, with Phase 7's rules:
  * one unit per side at the observed touch;
  * inventory limit 5;
  * two queue models (pessimistic, proportional);
  * own fills learnt one round trip late;
  * PnL per fill in bps of notional, before fees, split into spread,
    adverse selection within 1 s, and holding.
* **Oracle signal.** At grid time t, the sign of the realised mid return
  from t to t + h, on the observation clock. It is computed exactly as the
  Phase 4 labels: `labels.forward_returns` on the event mid.
  * The oracle withdraws the bid while that return is negative, and the ask
    while it is positive.
  * At a decision time it uses the latest grid point at or before it, as in
    Phase 7.
  * With g = 100 ms it uses the Phase 4 grid and its labels `ret_100ms`,
    `ret_500ms` and `ret_1000ms`. With g = 10 ms the same labels are
    computed on a 10 ms grid over the same window.
* **Runs.** Per symbol-day, under both queue models:
  * 36 oracle cells: 3 horizons × 2 refreshes × 3 latencies × 2 actions;
  * S0 at L = 1, 5 and 50 ms.

  That is 78 simulations per symbol-day, and 5,616 in all.

## Checks before this plan (no new statistic; `reports/phase16/check_vs_phase7.csv`)

On every one of the 72 symbol-days:

* the 100 ms grid times equal Phase 7's signal times;
* Phase 4's `ret_100ms` equals Phase 7's oracle signal;
* the returns recomputed from events by the Phase 16 code (h = 100, 500,
  1000 ms) equal Phase 4's grid labels, so the 10 ms grid uses the same
  code;
* S0 at L = 1, 5 and 50 ms and Phase 7's oracle cell (h = 100 ms,
  g = 100 ms, L = 5 ms, cancel), under both queue models, reproduce Phase 7's
  `runs_daily.csv`. Fill counts by cause must match exactly, and the day's
  PnL to a relative 10⁻⁵ (that file holds 6 significant digits).

The results are recorded in [section "Check results"](#check-results) below.

## Statistic

* **Daily value.** PnL per fill of a run on a symbol-day. A day with fewer
  than 20 fills leaves that run's statistics, as in Phase 7 (count
  reported).
* **Pooled.** For a comparison of two cells, take the paired difference on
  each symbol-day, the mean over the nine contracts on each test day, then
  the mean over the 8 days. The interval is mean ± t(7, 0.975) · sd/√8.
  Days are the unit because contracts on the same day are not independent.
* There is no seed and no fitted model, so there is no other noise term.

## Hypotheses (pre-registered)

Each comparison changes one factor of Phase 7's oracle cell (h = 100 ms,
g = 100 ms, L = 5 ms, cancel) and keeps the rest. A hypothesis holds if the
pooled interval is on the stated side **under both queue models**.

* **H73 (horizon).** h = 1 s − h = 100 ms > 0.
* **H74 (refresh).** g = 10 ms − g = 100 ms > 0.
* **H75 (action).** keep − cancel > 0.
* **H76 (latency).** L = 1 ms − L = 50 ms > 0.
* **H77 (ceiling).** The cell with the most information and the least delay
  (h = 1 s, g = 10 ms, L = 1 ms, cancel) still loses: the pooled upper end of
  PnL per fill is below 0.

**What we expect, and why.**
* **H73 and H76 likely hold.**
  * Adverse selection is measured over 1 s, so a 1 s oracle sees the move
    that is charged to the fill.
  * At L = 50 ms the oracle acts after part of that move. Phase 7 found
    that S0 loses more at 50 ms than at 1 ms on 9 of 9 contracts
    (pessimistic model).
* **H74 is about even.** A 10 ms refresh knows the move sooner. But it
  withdraws and re-sends more often, and each cancel loses queue priority.
  That is the channel that made Phase 7's forecast filter worse than S0.
* **H75 is less likely than not to hold.**
  * Keeping resting orders removed the cancel damage of Phase 7's forecast
    filter, but S1-keep was no better than S0.
  * The oracle's gain over S0 comes from cancelling the orders it knows will
    be picked off. Keeping them should give most of that gain back.
* **H77 is less likely than not to hold.** A 1 s oracle that refreshes
  every 10 ms comes close to knowing the 1 s adverse term itself. A quoter
  with that knowledge should stop losing.
  * This is close to mechanical. It measures the ceiling of any signal, not
    one that could be traded.
  * **The informative cells lie between h = 100 ms and h = 1 s:** how far
    ahead the quoter must see for the loss per fill to reach zero, at each
    latency.

**Multiple testing.** Five hypotheses, no correction. A Bonferroni check will
be reported, as in Phases 14–15.

## Secondary (descriptive; no hypothesis)

* **Every cell's pooled PnL per fill** and its split into spread, adverse
  selection and holding, plus fills per day (`cells.csv`).
* **Each oracle cell − S0 at the same latency** (`oracle_vs_s0.csv`).
* **Every one-factor effect** around every cell (`one_factor_effects.csv`):
  * h against 100 ms;
  * g = 10 ms against 100 ms;
  * L against 1 ms;
  * keep against cancel.
* **Per contract** (`per_contract.csv`), for these cells: Phase 7's oracle,
  each single-factor change, the ceiling, and S0 at 5 ms. Each is the mean
  ± 1.96 s.e. over 8 days.
* **Figure.** Pooled PnL per fill against h, by latency and refresh (cancel
  action), for each queue model.

Not in scope:
* signals other than the realised return (no forecast is fitted);
* quoting behind the touch (needs depth beyond L1);
* fees and rebates (PnL per fill is the break-even fee);
* other inventory limits;
* the Tardis.dev feed.

## The one-shot rule

* The run and report stages compute the hypotheses once.
* **If a bug is found after that run:**
  * we fix it, rerun, and report both outputs, with the fix's commit;
  * the hypotheses are judged on the fixed run only if the bug made the
    first run wrong.
* Nothing in the code, cells or statistic changes after this plan is
  committed.

**These days are not untouched.** They are Phase 7's test days. Phase 7's
own S0 and oracle results on them are known and are reproduced, not tested.
Every other cell is new.

## Reproducibility

* **Determinism.** The quoter is deterministic, and no seed or fitted model
  is involved. Each symbol-day runs in its own process, on one core.
* **Refit check.** After the run, LTCUSDT 2024-03-01 is rerun from scratch.
  All 78 runs must give identical fills (a SHA-256 of fill times, sides and
  prices) and the same PnL (`reproducibility.csv`).
* **Report rerun.** The report must be byte-identical when rerun.

## Compute budget

* **Measured in the check.** LTCUSDT 2024-03-01 loads in 15 s, and one
  simulation takes 6 s.
* **Estimate.** BTCUSDT and ETHUSDT have larger books. With the 10 ms grids
  added, we estimate about 10 minutes per symbol-day, so 72 symbol-days take
  about 12 CPU-hours: about 4 h with three jobs at a time.
* **Memory.** We plan for at most 7 GB per BTC or ETH job, and 4 GB for the
  others.
* All runs are reported. None is dropped for its result.

## Caveats known in advance

* **A simulator, not a market.** Queue models, unit size, no market impact,
  and own fills learnt one round trip late are assumptions (Phase 7).
* **L1 only.** The quoter can only join the touch.
* **An oracle is not a strategy.** It measures what perfect information of a
  given horizon and freshness is worth, not what can be achieved.
* **Eight days, same ten months.** These are the test days of Phase 7, from
  2023-08 … 2024-03.

## Work items and GitHub issue candidates (Phase 16)

| # | Work item | Labels |
|---|---|---|
| P16-1 | Runner (cells, oracle signals on 10 ms grids, pooled statistic), tests, check against Phase 7 | `sim`, `eval` |
| P16-2 | Run, report (hypotheses, tables, figure), refit check | `sim`, `eval` |
| P16-3 | Results write-up | `docs` |

## Check results

**Passed: 936 of 936 items identical over all 72 symbol-days**
(`reports/phase16/check_vs_phase7.csv`; one file per symbol-day in
`reports/phase16/check/`). Every symbol-day passed all 13 items:
* grid times and the Phase 7 signal;
* returns recomputed at 100 ms, 500 ms and 1 s;
* S0 at 1, 5 and 50 ms and the Phase 7 oracle cell, under both queue
  models.

The check ran three symbol-days at a time and took about an hour. No
oracle cell other than Phase 7's has been simulated.
