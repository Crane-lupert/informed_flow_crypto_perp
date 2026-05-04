# Phase 2 plan — multi-year sample via Binance Vision

**Discovered (2026-05-04)**: REST API's 30-day cap is a *retention* limit, not a *download size* limit. Binance Vision (https://data.binance.vision/) preserves daily ZIP dumps with the same `sum_toptrader_long_short_ratio` field going back to 2020-09-01 for BTC and 2021-12-01 for major alts.

PoC verified (`scripts/fetch_binance_vision.py`):
- 488 days of BTCUSDT fetched in 10s (parallel 8 threads)
- Hourly resampling: 11,689 obs (vs 720 from current 30d REST snapshot)
- Cross-check vs REST API on overlap window: **Pearson ρ = 0.9977**, median abs diff = 0.0016 → effectively same signal

This unlocks every sample-power-limited result from Phase 1.

---

## Per-symbol history availability (verified)

| Symbol | First date | History (years) |
|---|---|---:|
| BTCUSDT | 2020-09-01 | 5.7 |
| ETH/SOL/DOGE/XRP/ADA/BNB/ZEC/ENJ | 2021-12-01 | 4.4 |
| 1000PEPE | 2023-05-05 | 3.0 |
| ORDI | 2023-11-07 | 2.5 |
| TAO | 2024-04-11 | 2.1 |
| SIREN | 2025-03-22 | 1.1 |
| HYPE | 2025-05-30 | 1.0 |
| RAVE | 2025-12-14 | 0.4 |
| CHIP | 2026-04-16 | 0.05 (18 days only) |

---

## Survivorship-bias caveat (critical)

The current "top 20 by ADV as of 2026-05-03" universe contains coins that *exist today*. Backtesting this universe over 5 years means the historical panel implicitly assumes "RAVE/HYPE/CHIP exist in 2020" → cherry-picks survivors and misses delisted/failed coins (e.g. LUNA, FTT, ANT, etc.). Three honest mitigations:

1. **Restricted universe (cleanest)** — backtest only on coins listed at the analysis-period start. e.g. BTC + the 8 coins available since 2021-12-01 → 9-coin × 4.4-year panel, fully balanced.

2. **Dynamic universe (most academic)** — at each timestamp t, define the active top-N by ADV using only data available at t (no look-ahead). Add coins as they list, drop them if delisted. This is the proper academic-grade implementation; substantial engineering work (~1 day).

3. **Forward-looking from analysis date** — use the survivorship-biased universe but disclose it explicitly. Useful as a sanity check; not for headline claims.

**Recommendation**: Path 1 for Phase 2 headline (BTC + 8 coins × 4.4 years), Path 2 as an extension if time permits.

---

## Phase 2 work plan (estimated 4-8 hours wall-clock)

### Day 23 — Multi-year fetch + survivorship-bias-clean panel
- Fetch all 20 symbols × max-available history (~22,000 daily files × 11KB ≈ 240MB compressed download; parallel 8 threads ≈ 45 min)
- Build "stable universe": BTC + 8 coins from 2021-12-01 (= 9 coins × 4.4 years × 24h ≈ 350,000 bar-coin obs vs current 10,232 → **34× more data**)
- Verify against existing 30d REST snapshot (Pearson ρ ≥ 0.99 on overlap)

### Day 24 — Re-run Phase 1 rigor pass on multi-year sample
Every test from Day 19-20 + Day 22 SUPPLEMENT, on the 4.4-year sample:
- Cross-sectional rank IC over time (expect tighter mean & smaller SE)
- Quintile L/S Sharpe at 1h / 4h / 24h horizons
- Newey-West HAC (lag = 24)
- Block-null permutation (24h block, n=1000, vs ~22 effective blocks before — now ~1600 blocks)
- Cluster bootstrap on symbols (much tighter CI expected)
- Walk-forward 4-fold (each fold ≈ 1.1 year vs ~1 week before)
- Realistic-cost net Sharpe at all 3 horizons
- Absorption gate vs 5-factor baseline (with longer rolling factor history)
- Deflated Sharpe Ratio

### Day 25 — Genuine OOS validation
- In-sample window: 2021-12-01 → 2024-12-31 (3 years)
- Hold-out OOS window: 2025-01-01 → 2026-05-03 (1.4 years, never seen in training)
- Lock all hyperparameters (z-window 24h, dominance gate +0.5, threshold |z|>1.0) on in-sample only
- Compute OOS Sharpe; compare to Day 22 SUPPLEMENT's 14-day OOS reading
- Cohort decomposition OOS — does the mid-cap concentration replicate?
- Per-symbol IC sign assignment OOS — does the in-sample sign hold?

### Day 26 — Paper draft v0.2
- Replace 30-day-window numbers with multi-year numbers
- Promote TS multi-asset to primary, demote XS sort to illustration
- Headline horizon: 4h or 24h (cost-realistic)
- Add Phase 2 OOS section
- Acknowledge survivorship-bias mitigation explicitly

### Day 27 — Daily-snapshot accumulator (live mode)
- Cron job to run `scripts/fetch_binance_vision.py --incremental` daily
- Append each new day's data to the per-symbol parquet
- Trigger re-rigor every Sunday with the latest week appended

---

## Expected impact on Phase 1 findings

| Phase 1 finding | Phase 2 expected |
|---|---|
| Cross-section sort gross Sharpe +6.03 (24h) | Will measure on stable + dynamic universes; expect ±20% drift |
| Block-null p (24h, daily-resample) = 0.14 | Likely → p < 0.001 (1600 blocks vs 22) |
| Walk-forward 4-fold = 3/4 positive | Likely 4/4 with ~1y per fold |
| Cluster bootstrap 95% CI [-3.18, +8.08] (crosses 0) | Likely tightens to [+2, +6] |
| Cohort cap-split p = 0.047 (borderline) | Will redo random-split null with longer per-coin TS-IC; clearer result |
| TS multi-asset OOS Sharpe @ 4h = +3.85 (14d OOS) | Will redo with 1.4-year OOS; either confirms or refutes |
| Cross-section sort OOS Sharpe @ 24h = -0.77 (14d OOS) | Critical to retest — was it bad luck or real fragility? |
| 1h cell net Sharpe = -1.02 (cost-busted) | Cost analysis unchanged (depends on turnover, not sample); 1h still likely busted |

---

## What I would NOT change in Phase 2

- Live-bot separation (Q3 boundary unchanged)
- Cohort definition (cap-based as one of multiple stratifications, not the sole one)
- Sign convention (`-zscore` consistent throughout)
- LLM-free numeric stack ($0.00 spend continues)

---

## Why this is a clean Phase 2 boundary

Phase 1 was constrained to 30d REST data → all sample-power limitations followed from that single constraint. Phase 2 lifts that constraint, re-runs the same analyses, and **either ratifies Phase 1's headline or revises it cleanly**. No new hypothesis, no new code logic — just same code on bigger data.

The Phase 1 LOCKED outcome is preserved as **"Phase 1 LAYER A LOCKED on 30d sample"** with Phase 2 as the **"OOS extension to multi-year sample"** layer. If Phase 2 confirms, the result becomes very strong; if it refutes, we have a clear hypothesis-failure narrative with both samples documented.

---

*Phase 2 entry: `python -m informed_flow_crypto_perp.scripts.fetch_binance_vision` (extended to all symbols), then re-run Day 14-22 analyses on the resulting `data/parquet_history/` panel.*
