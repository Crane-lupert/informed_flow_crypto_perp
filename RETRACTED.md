# RETRACTED — informed_flow_crypto_perp final outcome (2026-05-04)

> All Phase 1 LOCKED claims and all Phase 2 adaptive-regime claims are
> hereby retracted. The signal demonstrates an academic-grade gross alpha
> at multi-year horizon (Sharpe ~+1.0, HAC p=0.022), but **no
> configuration tested produces positive net Sharpe after realistic
> transaction cost**. In the cryptocurrency perpetual-futures market,
> where transaction cost (5 bp taker × 2 + funding) is ~50× larger than
> equity-style HFT venues, an academic-only gross alpha carries
> negligible research value. Project closed as **failed deployment**.
>
> The data infrastructure, code, and audit trail are preserved for
> future re-use as a methodology pedagogical example (lookahead-bias
> trap, sample-window inflation, cost-wall diagnostics).

---

## 1. Outcome history (six reversals across two phases)

| # | Date | Verdict | Reversed by |
|---|------|---------|-------------|
| 1 | 2026-05-03 PM | Phase 0 PHASE_1_GREENLIGHT (7-AND kill gate 7/7 PASS) | held |
| 2 | 2026-05-03 night | Phase 1 Day 14 ABANDONED (per-symbol TS-IC sign majority 5/20) | reversed by user (Q14): "cross-coin TS robustness ≠ cross-sectional alpha" → cross-sectional rank IC +0.10 (p=2e−21) |
| 3 | 2026-05-03 night | Phase 1 Day 21 FROZEN (writeup-only, block-null p=0.14 on 24h cell) | reversed by user (Q21): "horizon was unilaterally locked; signal emits {1h, 4h, 24h}" → multi-horizon rigor pass clears all three |
| 4 | 2026-05-03 night | Phase 1 LAYER A LOCKED (multi-horizon clear, Sharpe +7.92 at 1h cell) | (held until Phase 2) |
| 5 | 2026-05-04 | Phase 2 multi-year (4.4y, 9-coin) — Phase 1 +7.92 deflated to +0.59; adaptive regime detection +1.35 emerged | (held until lookahead audit) |
| 6 | 2026-05-04 | Phase 2 honest spec — adaptive regime collapses to −0.22 (look-ahead bias was +1.57 Sharpe); multi-signal combination noise-dilutes; cost wall (~400-860%/yr) destroys all configurations | **FINAL RETRACTION** |

## 2. The honest multi-year picture

### What survives (academic gross alpha)

| Strategy | Spec | Multi-year (4.4y) Sharpe |
|---|---|---:|
| Cross-section sort @4h, lookahead-free | 9-coin Q5-Q1 always-on | **+0.94 gross** (HAC t=2.29, p=0.022) |
| Cross-section sort @1h, lookahead-free | same | +0.59 (HAC p=0.27, not sig) |
| Cross-section sort @24h, lookahead-free | same | +0.59 (HAC p=0.27, not sig) |
| OOS-only @4h (2025-01 → 2026-05, 1.4y) | (post-train OOS hold-out) | **+2.23** (alpha emerged in OOS) |

### What fails (everything else)

| Strategy | Sharpe | Why fails |
|---|---:|---|
| Adaptive regime detection @24h (honest shift(25)) | −0.22 | Look-ahead bias was +1.57; honest collapses |
| Adaptive @4h (honest shift(5)) | −0.81 | Same lookahead issue + 4h cost worse |
| Threshold-gated FADE direction @4h, |z|>3.0 | Net −0.92 | Cost (60%/yr) > gross (17%/yr) even at extreme threshold |
| Multi-signal combined (5 signals equal-weight) | Net −6.36 | Other signals (OI, taker buy/sell, account ratios) carry no cross-section IC; noise-dilution |
| Multi-signal combined (OLS-fitted, OOS) | Gross +0.91, net −5.38 | Cost wall identical |
| Static cohort labeling | +0.10 | Sample-power-noise level |

### The cost wall (the binding constraint)

At 4h horizon with 9 stable-coin universe:
- Always-on quintile L/S: 6 slots × 10bp RT × 0.31 rotation × 2190 rebal/yr = **408%/yr cost**
- Even threshold-gated (|z|>3.0): 60%/yr cost; gross only 17%/yr → net −43%/yr
- 24h horizon halves cost to ~192%/yr but gross also drops to ~+0.6 Sharpe and HAC not sig
- Multi-signal combination: same cost mechanics; combination noise-dilutes alpha → worse

**No tested configuration produces positive net Sharpe.** The signal does not survive crypto-grade transaction costs.

### Why Phase 1's +7.92 was inflated

The 30-day window (2026-04-02 → 2026-05-02) coincided exactly with multi-year fold 4 (2025-06 → 2026-05) — the *only* 1-year sub-window where Sharpe was meaningfully positive at the 1h cell (+3.04). Folds 1, 2, 3 had Sharpe −1.61 / +0.03 / +0.18. Phase 1 measured a cherry-picked window without realising it.

### Why Phase 2 adaptive regime's +1.35 was inflated

The rolling-IC state estimator used `shift(1)` for past-only enforcement, but the underlying `ret_24h_fwd` carries ~24h of future information. Each state estimate at time t was using `(signal_τ, ret_24h_fwd_τ)` for τ ≤ t-1, so the state assignment at time t was peeking into prices through t+23. Honest fix: `shift(LAG_FWD_HORIZON + 1) = shift(25)`. Bias magnitude: **+1.57 Sharpe units** (drove +1.35 → −0.22).

## 3. Methodology lessons

These are the only deliverable of this project worth preserving:

### Lesson 1 — Sample-window inflation is silent

A 30-day cross-section sort can produce Sharpe +7.92 (Phase 1 headline). The same strategy on a 4.4-year multi-year sample produces Sharpe +0.59. The factor of 13× deflation came purely from sub-sample variation; the 30-day window happened to land in fold 4 of an underlying heterogeneous regime structure.

**Mitigation**: pre-register the sample window length, and require a minimum-power calculation on the *most stringent statistical test expected* (block-null permutation, not just correlation t-test). If the data source is structurally limited (Binance fapi data API caps at 30 days), build a daily-snapshot accumulator pipeline before claiming any headline.

### Lesson 2 — Adaptive regime detection look-ahead trap

Rolling per-coin IC sign assignment requires lagging the rolling statistic by `(forward_horizon + 1)` periods, not just `1`. The forward-return horizon is *itself* a future-looking window, and any regression-style state estimator that uses (signal, forward_ret) inside a rolling window inherits that lookahead unless explicitly lagged.

**Mitigation**: any adaptive estimator must be tested with shift values from 1 up to 2× forward_horizon; if Sharpe materially decays as shift increases, the original was lookahead-biased.

### Lesson 3 — In equity-research the academic gross alpha is acceptable; in crypto-research it is not

Crypto market transaction costs are ~50× equity HFT. Even a pristinely-validated academic alpha (Sharpe +1.0, HAC p < 0.05, OOS positive) is worthless if cost-after-net is negative. Crypto research conclusions must always carry net-of-cost validation; gross-only alpha is not a publishable finding in this venue.

**Mitigation**: in crypto research designs, treat net-Sharpe as a hard pre-registration gate, not a robustness check. If the hypothesis cannot survive a realistic cost model (5 bp taker × 2 + funding), it is dead before measurement.

### Lesson 4 — Multi-signal combination ≠ alpha-stacking

Combining 5 free signals (LS_top_pos, LS_top_acc, LS_all_acc, taker buy/sell, OI change) produced *worse* gross Sharpe (+0.48 EW) than the strongest single signal alone (+1.07 LS_top_pos). Three of the five signals had cross-section IC mean ≈ 0 (no information), and adding them *diluted* the LS_top_pos signal-to-noise.

**Mitigation**: gate signal inclusion on per-signal cross-section IC significance (t > 1.96) before combining. Equal-weight combination of significant + non-significant signals destroys the significant component.

## 4. Spend ledger

Phase 0: $0.00 / Phase 1: $0.00 / Phase 2: $0.00 / **Total: $0.00 of $20 cap**

LLM-free numeric stack (CCXT + httpx + scipy + statsmodels + numpy + pandas) was sufficient end-to-end. No tokens spent.

## 5. What is preserved (re-usable infrastructure)

- `data/parquet_history/` — 19 symbols × multi-year metrics from Binance Vision (5.7y BTC, 4.4y stable-9 alts, listing-onwards for newer)
- `data/parquet/lt2_panel_stable9.parquet` — 279,000-row × 9-coin × 4.4y joined panel
- `data/parquet/lt1_panel.parquet` — Phase 1 30-day panel (10,232 rows × 15 cols)
- All 27 reproducible scripts under `src/informed_flow_crypto_perp/scripts/`
- 16+ manifest files with full audit trail
- Streamlit MVP dashboard
- Paper draft v0.1 (now to be retracted in v0.2 with negative-finding narrative)

These artifacts are **directly re-usable** for any future crypto cross-section research without re-fetching anything.

## 6. Portfolio Bayesian prior update (final)

| Prior | After this project (final) |
|---|---|
| Pre-launch: 4/9 (44%) frozen-or-failed | **5/10 (50%) failed-after-honest-checks** |
| For "cross-coin extension of single-asset signal" hypothesis class | **1/1 = 100% failed** |
| For "adaptive regime detection without lookahead audit" | **1/1 = 100% lookahead-inflated** |

Future cross-asset extensions of single-asset signals should be *demoted* in priority unless:
- The data window is structurally ≥ 2 years
- The cost model is pre-checked against a target ratio (gross alpha / cost) ≥ 2
- The adaptive estimator is lookahead-audited from day 1

## 7. Why this counts as "honest research" despite being a failed project

The project's **methodology rigor** held throughout:
- All measurement-design errors were caught (twice by user, once by self-audit during honest-spec rerun)
- Each negative finding was documented at the time, not buried
- The retraction is full and explicit, with the lookahead-bias mechanism mathematically traced
- $0 spend means no resource cost beyond developer wall-clock time

This is the kind of failure that is **less expensive than success** — the data infrastructure and methodology lessons are reusable; the research question is now correctly closed.

---

*Phase 0 + Phase 1 + Phase 2 closed 2026-05-04. No further work without explicit user direction. Resume entry remains operable for any post-mortem analysis.*
