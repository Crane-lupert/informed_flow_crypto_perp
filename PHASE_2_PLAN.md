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

### Day 28-30 — Adaptive regime-switching detection (NEW per user 2026-05-04)

Phase 1 used a *static* per-coin TS-IC sign (BTC=FOLLOW always, RAVE=FADE always). With multi-year data we can detect *regime-switching* — a coin may be FOLLOW in one period (informed top-traders) and FADE in another (sentiment-driven top-traders). GARCH-family analogy: GARCH treats *vol state* as latent and time-varying; we treat *IC-sign state* as latent and time-varying.

#### Day 28 — Three regime-detection implementations (per coin)

**(a) Rolling-window IC sign (PoC, simplest)**
```python
for each coin:
    rolling 60d (or 90d) Pearson corr(signal, ret_24h_fwd)
    if rolling IC > +0.10 with t-stat > 1.5: regime = FADE
    if rolling IC < -0.10 with t-stat > 1.5: regime = FOLLOW
    else: regime = NEUTRAL (no trade)
```
Trade-off: simple + transparent + lag of ~half window. Output: per-coin per-day state label.

**(b) Markov-switching regression (Hamilton 1989, headline method)**
```python
# statsmodels.tsa.regime_switching.MarkovRegression
# y_t = β1·signal_t + ε_t  if state=FOLLOW
# y_t = β2·signal_t + ε_t  if state=FADE
# state ~ Markov chain with transition matrix P(state_{t+1} | state_t)
mod = MarkovRegression(ret_fwd, k_regimes=2, exog=signal)
res = mod.fit()
state_path = res.smoothed_marginal_probabilities[0]  # P(FOLLOW | full data, time t)
```
Output: per-coin posterior state probability + transition matrix + steady-state distribution.

**(c) HMM with continuous emission (robustness check, hmmlearn)**
```python
# Observe joint (signal_z, ret_z) at each ts
# Infer latent state and emission Gaussian per state
# State 1: high (signal·ret) correlation = FADE
# State 2: low/negative (signal·ret) correlation = FOLLOW
```
Output: same as (b) plus emission distributions. More flexible but less interpretable.

#### Day 29 — State-conditional trading strategy

```
For each ts t and each coin i:
  state_i_t ∈ {FOLLOW, FADE, NEUTRAL}
  if |signal_i_t| > 1.0 AND state_i_t != NEUTRAL:
    if state_i_t == FOLLOW: trade direction = -sign(signal_i_t)
    if state_i_t == FADE:   trade direction = +sign(signal_i_t)
  active positions equal-weight, market-neutral if both legs active
```

Backtest specs:
- Use only state estimates from data *strictly before t* (no look-ahead)
- For Markov-switching: filtered (forward) probabilities, not smoothed
- Compare against static-cohort baseline (Phase 1 implementation) for the same period

#### Day 30 — Static vs adaptive head-to-head

Three versions of the strategy on the same 4.4-year panel:
1. Phase 1 *static cohort* (BTC/ETH/etc = FOLLOW; rest = FADE), no time-variation
2. Phase 1 *full-sample IC sign* (per-coin sign assigned from full-history IC)
3. Phase 2 *adaptive regime* (Markov-switching state at each t)

Report:
- Sharpe by version
- Frequency of regime changes per coin (does any coin actually switch?)
- State persistence (mean dwell time per state)
- Coins that switch most often (= candidates for "regime-driven" trading thesis)
- Whether market-vol regime (BTC realized vol bin) predicts state changes

#### Hypotheses to test

- H1: most coins do NOT switch state — adaptive ≈ static (regime is a stable coin attribute)
- H2: most coins DO switch — adaptive substantially outperforms static (regime is dynamic)
- H3: switching is *correlated with market vol* — high-vol regime → more FADE coins; low-vol → more FOLLOW (testable via market-vol-state-conditional analysis)

If H1: paper headline simplifies to static cohort.
If H2: paper has a major novelty — *time-varying regime structure* in top-trader information content.
If H3: even bigger — connects to existing literature on retail vs institutional behavior across market regimes.

Implementation packages:
- `statsmodels.tsa.regime_switching.markov_regression.MarkovRegression`
- `hmmlearn` (`pip install hmmlearn`)
- numpy/pandas for rolling-window baseline

Estimated wall-clock: 4-6 hours (3 methods × 9-coin panel × backtest + analysis).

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
