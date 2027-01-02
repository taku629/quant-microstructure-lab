# What Phases 1–15 established

This page sums up fifteen phases: what is established, what was overturned
or is fragile, and what has never been tested. Every number is taken from a
phase's results document and is linked there. Nothing here is new evidence.

It is written for a reader deciding how far to trust this repository. The
short version:

* **Established.** At 100 ms – 1 s, the top of a crypto-perpetual book
  predicts the next mid move a little: out-of-sample R² of a few percent.
  Gradient-boosted trees on a few hand-built features do this better than
  ridge, and the margin has held on untouched days.
* **Equally clear.** None of it pays.
  * Taker trading loses to fees by a factor of 20 or more.
  * Simulated passive quoting at the touch loses to adverse selection on
    every contract.
  * No forecast we built changes that.
* **Not known.** Whether any of it holds after March 2024. All of the
  tick-level data lie in 2023-05 … 2024-03, and no later free tick-level
  top-of-book source is reachable from our environment
  ([data-source.md](data-source.md)).

## How the evidence was produced

* **Data.** Free, key-less public archives:
  * [Tardis.dev](https://tardis.dev) free files (Phases 1–2);
  * [data.binance.vision](https://data.binance.vision) USD-M futures
    `bookTicker` and `trades` (Phases 2–15).

  Each file is checked against its published SHA-256. No raw data are in
  the repository.
* **Leakage.** Labels are built from the time each message was received.
  Splits are chronological and purged, and test samples do not overlap.
  Hyper-parameters are chosen on a validation day before the test day.
* **Hypotheses.**
  * From Phase 2 on, each phase's hypotheses and criteria were committed
    before its out-of-sample statistics were computed.
  * Phases 14 and 15 also ran their report stage once, on days no earlier
    phase had downloaded, and judged the result by a pooled, seed-aware
    interval.
  * Hypotheses that failed are reported as failed.
* **Determinism.** Every fit runs on one core with one XLA thread. Phase 9
  found that Phase 8's CNN had not, and was changed by it. Refit checks
  reproduce a job bit for bit.

## 1. Established

These hold across contracts and days, and where marked, on untouched
days.

| finding | evidence | tested on untouched days |
|---|---|---|
| Book imbalance (OBI) and order-flow imbalance (OFI) predict the next 100 ms – 5 s mid return | Phase 1 (1 day); Phase 3 (all 10 days of BTCUSDT); Phase 4 (9 contracts) | yes, as model inputs (Phases 14, 15) |
| Predictability is a few percent of R² and fades with the horizon | Phase 3: walk-forward R² 0.03–0.06. Phase 8: at 5 s the trees beat ridge on 1 of 9 contracts. Phase 15: mean R² 3.5–7.2% by model and horizon | yes |
| Trees beat ridge at 100 ms – 1 s | Phase 3 (BTCUSDT, every day); Phase 8 (9 of 9 contracts, +1.0 to +2.9 pp); Phase 14: +1.74 pp [+1.28, +2.19], 9 of 9 contracts | **yes** (Phase 14, and Phase 15 with 16 days: +2.38 pp) |
| A small CNN on the last 3.2 s of the book beats ridge on average, but only as an ensemble of seeds | Phase 13: one seed 1.78% mean R², ridge 1.90%, nine seeds 2.96%. Phase 14: +1.09 pp [+0.65, +1.52] | **yes** (Phase 14) |
| With 2 training days the trees beat the CNN at 100 ms | Phase 8 (7 of 9 contracts significantly); Phase 14: +0.65 pp [+0.32, +0.99]; Phase 15: +0.39 pp | **yes** (Phases 14, 15) |
| More training days help the non-linear models, most of all the CNN | Phase 9 (2 → 16 days); Phase 15: trees +0.62 pp, CNN +1.49 pp at 100 ms | **yes** (Phase 15) |
| Older training data are worse data for the non-linear models | Phase 10: days 13–16 before the test day cost the trees 0.3–1.2 pp and the CNN 1.0–1.4 pp | no (same block) |
| Nothing survives taker fees | Phase 2: gross edges 0.16–0.85 bps against ≈ 20 bps round-trip fees | n/a |
| Passive orders at the touch are adversely selected | Phase 3: −0.6 to −0.7 bps within 1 s. Phase 4: −0.6 (BTC) to −1.3 bps (ADA), on every contract, even with short queues | no (simulated, same panels) |
| A two-sided quoter at the touch loses, and the 100 ms forecast cannot rescue it | Phase 7: −0.58 to −1.09 bps per fill on every contract. Phases 7–8: withdrawing the side predicted to be picked off helps on no contract and is significantly worse on 4–6 of 9, with ridge, trees or CNN | no (simulated) |
| Perfect foresight pays a quoter at the touch only through fresh signals and cancels | Phase 16: the quoter breaks even between 100 ms and 500 ms of perfect foresight. A fresh (10 ms) perfect 100 ms signal with a 1 ms round trip roughly breaks even; keeping resting orders gives back most of any gain | no (simulated, Phase 7's days) |
| Break-even needs 200–300 ms of perfect foresight, or about 90% accuracy at 500 ms | Phase 17: a perfect oracle earns from h = 300 ms (1–5 ms round trip; 200 ms is marginal); no 100 ms oracle earns at any accuracy; at 500 ms a positive lower end needs p ≥ 0.9, and p = 0.7 loses. The error model keeps the timing of moves, so these are upper bounds, and Phase 7's real forecast (hit rate 0.83) did not beat S0 | no (simulated, Phase 7's days) |
| The oracle's value needs timing and direction together | Phase 18 (h = 500 ms, L = 5 ms): timing alone beats S0 by +0.13 / +0.17 bps per fill, direction alone (next-move sign, 100% right) by +0.05 / +0.08, against +1.68 / +1.37 for the full oracle; a direction signal 80% right is slightly worse than S0; withdrawing at random costs 0.05 / 0.09 | no (simulated, Phase 7's days) |
| Reacting to the public feed puts an order far back in the queue | Phase 5: at 1 ms already behind 2–9× the queue that created the level | no |

## 2. Overturned or fragile

The project corrected itself several times. These are the cases where a
result first reported was later weakened or reversed.

| first claim | what happened | where |
|---|---|---|
| Trade-flow imbalance strongly predicts at 100 ms (ρ = 0.43) | An artefact of the conflated quote feed. On tick-by-tick data it adds 0.014 R² at 100 ms and nothing beyond | Phase 2 → Phase 3 |
| Quoting on the side the imbalance favours makes fills worse | Partly a queue-length effect. With queue length fixed, it helps on large-tick contracts and hurts on BTC and ETH | Phase 3 → Phase 4 |
| The CNN beats ridge on ≥ 7 of 9 contracts (Phase 8 H36) | 6 of 9 on one core (Phase 10). 6 of 9 with nine seeds (Phase 13): the published "7 of 9" was a lucky seed draw. 6 of 9 again on untouched days (Phase 14), with a different set of misses | Phases 10, 13, 14 |
| Phase 8's CNN results were deterministic | They depended on the number of XLA threads. The Phase 8 document was corrected | Phase 9 |
| Weighting recent training days more (half-life 4 days) helps the trees and the CNN | It held on the block it was tuned on (Phases 11–12). On two untouched blocks it is −0.03 and −0.07 pp, and significantly smaller than before | Phase 11 → Phase 15 |
| The trees beat the CNN | True with 2 training days. With 16 days the CNN is ahead (+0.48 pp at 100 ms, mostly BTCUSDT; +1.01 pp at 500 ms on all 4 contracts) | Phases 8, 9, 13, 15 |
| Larger-tick contracts are more predictable and give better passive fills | Both reversed: BTC and ETH are the most predictable at 100 ms, and passive fills are worse on large-tick contracts | Phase 4 |
| Even a perfect 100 ms signal loses 0.24–0.65 bps per fill | Mostly the staleness of Phase 7's oracle: its signal was refreshed every 100 ms, so half its window had passed on average. Refreshed every 10 ms with a 1 ms round trip it loses 0.20 / 0.07 bps per fill and breaks even per day | Phase 7 → Phase 16 |
| Phase 17's plan: a real forecast's errors fall on small moves, so they cost less than an oracle's at the same hit rate | Phase 7's forecast has a sign hit rate of 0.83 and did not beat S0; an oracle at p = 0.8 beats S0 by +0.30 / +0.33. Post hoc and confounded (the oracle knows when the mid moves, refreshes every 10 ms), so a pointer, not a result | Phase 17 |
| Phase 17: every degraded oracle beats S0, so a noisy 500 ms signal (p = 0.6) is worth +0.27 / +0.30 | About half of that is timing the moves, which a flip never removes. At p = 0.5 (timing only) the gain is +0.13 / +0.17; direction without timing is worth +0.05 / +0.08 even when always right | Phase 17 → Phase 18 |

**Lesson.** Per-contract count rules ("significant on ≥ 7 of 9") with
8 test days mostly measure statistical power. Which contracts miss changes
from one set of days to the next, while the pooled effect stays the same
(Phase 14). From Phase 15 on, the primary criterion is a pooled interval
that includes seed noise, plus a block rule.

## 3. Not tested, or not testable here

* **Later periods.** All tick-level data lie in 2023-05 … 2024-03. The
  free `bookTicker` archive ends on 2024-03-30. Tardis.dev's free files
  are rate-limited from our environment, and Binance's later `bookDepth`
  files are 20–60 s depth snapshots with no best bid or ask
  ([data-source.md](data-source.md)). This is the largest gap.
* **Depth beyond level 1.** Every model sees only the best bid and ask and
  their sizes.
* **Real fills.** Phases 3–8's passive-order results come from a queue
  simulator with two queue models (pessimistic, proportional) on top-of-book
  data. Hidden liquidity, queue position, fees and rebates by account tier,
  and our own market impact are assumed, not observed.
* **Breadth.** Phases 9–15 use four contracts (BTC, SOL, LTC, ADA). In
  Phase 15, BTCUSDT carries much of the gain from longer training.
* **Other venues** and spot books: only Binance; no spot `bookTicker` exists
  in the archive (Phase 6 uses spot trades).
* **Larger models, longer histories.** The CNN's gain from 2 to 16 days had
  not levelled off at 100 ms (Phase 15). Training on more than 16 days is
  untested, and memory (3.9 GB per job) is the limit on this machine.

## 4. What a reader can use

* **A careful baseline.** For short-horizon L1 forecasting on Binance
  perpetuals, a gradient-boosted model on a handful of OBI/OFI features is
  hard to beat. A small CNN beats it only with ensembles and more training
  data.
* **A negative result with its mechanism.** Passive quoting at the touch is
  dominated by adverse selection. Cancelling on a forecast loses queue
  priority faster than it avoids bad fills (Phases 7–8).
* **Method.** Pre-registration, one-shot tests on untouched days, a pooled
  seed-aware statistic and bit-for-bit refit checks. The code is in
  `scripts/run_phase*.py` and `src/qml/`.

Open items are listed in [implementation-plan.md](implementation-plan.md).
