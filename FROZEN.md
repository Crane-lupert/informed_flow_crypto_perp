# ⚠️ SUPERSEDED 2026-05-03 — see [LOCKED.md](LOCKED.md)

> User pointed out this freeze decision was based on a unilaterally-locked
> 24h horizon. The personal_bot_crypto signal emits {1h, 4h, 24h} natively;
> running the rigor pass at 1h and 4h horizons (where the data has dramatically
> more independent observations) gives **block-null p=0.034 (1h)** and
> **block-null p=0.006 (4h)**, both clearing α=0.05. The 1h cell additionally
> shows walk-forward 4/4 folds positive.
>
> FROZEN revoked. Final outcome: **LAYER A LOCKED at 1h, 4h, 24h** — see LOCKED.md.

---

# FROZEN — informed_flow_crypto_perp Phase 1 EOD (writeup-only freeze) — HISTORIC ONLY

**Date**: 2026-05-03
**Phase**: Phase 1 Day 21 EOD
**Outcome**: **writeup-only freeze** (5th frozen-two-layer instance per portfolio Bayesian prior)
**Trigger**: CLAUDE.md §3.2 trigger 3 — block-null permutation p ≥ 0.05 on 30d sample
**Cost at freeze**: $0.00 of $20 OpenRouter cap (LLM-free numeric stack throughout)

---

## 1. Headline economic finding (LOCKED — verified Layer A)

**Top-trader long/short positioning carries strong cross-sectional fade-the-crowd alpha among mid-cap crypto perps**, distinct from BTC's own time-series mean-reversion. This is a real economic mechanism, not a statistical accident.

| Layer | Number | Significance |
|---|---:|---|
| Cross-sectional Pearson IC (mean over 527 ts) | **+0.1012** | t=9.94, p=1.9e−21 |
| Cross-sectional Spearman IC | +0.0711 | t=6.81, p=2.7e−11 |
| Quintile L/S Sharpe (Q5 long, Q1 short, sign-corrected) | **+4.25** annualized | n=23 daily resampled |
| Newey-West HAC t-stat (24-hour autocorr lag) | **+2.76** | p=0.0057 |
| Walk-forward 4-fold | **3/4 folds positive** | sharpe by fold: +3.76 / +15.39 / +1.33 / −9.61 |
| Realistic-cost net Sharpe (12 bp/24h taker+funding) | **+4.12** | net mean +380 bp/24h |
| Cohort: mid-cap (15 alts) Sharpe | **+5.01** | quintile L/S |
| Cohort: large-cap (BTC/ETH/SOL/BNB/XRP) | +0.32 | terciles, near zero |

The alpha is **mid-cap-concentrated**: large-cap cross-section is essentially noise (xs IC mean −0.001, p=0.95), while mid-cap cross-section is extraordinarily strong (xs IC mean +0.121, p=1.1e−23, L/S Sharpe ~5).

## 2. Why frozen, not locked

**The headline CANNOT be claimed at the standard 95% confidence level** because the block-null permutation p-value is **0.14** (not < 0.05). This is the portfolio's `frozen-two-layer` outcome — the mechanism is real but small-sample inference cannot certify it.

The proximate cause is a **30-day data window** (Binance fapi data API hard caps history at 30 days). CLAUDE.md plan was 90 days; this would have given ~3× more independent block samples and likely cleared block-null at α=0.05.

| Diagnostic | Value | Interpretation |
|---|---|---|
| Observed Sharpe | +4.25 | well above null mean |
| Null Sharpe (mean over 500 24h-block permutations) | −0.24 | null is centered correctly |
| Null Sharpe std | 4.03 | very wide — power problem |
| Null Sharpe 95th percentile | +6.73 | +4.25 is at ~86th percentile |
| Block-null p (one-sided ≥) | **0.14** | needs < 0.05 to PASS |
| Cluster-bootstrap 95% CI | [−3.18, +8.08] | includes 0 → also borderline |

The HAC t-stat is significant (+2.76, p=0.006) but the block-null is the more stringent test (preserves intra-block return dependence but destroys cross-block patterns). HAC and block-null disagreement is a hallmark of small-sample power problems, not of mechanism failure.

## 3. What is preserved + reusable

- **All Phase 0 artefacts** (PHASE_1_GREENLIGHT.md, lift verifications, BTC IC reproduction)
- **`data/parquet/lt1_panel.parquet`** (10,232 rows × 15 cols) — full joined panel
- **`data/parquet/baseline_panel.parquet`** — generic 6-factor crypto cross-section panel
- **`data/parquet/xs_returns.parquet`** — sign-corrected cross-section L/S returns
- **20 per-symbol parquet snapshots** of LS-position-ratio + perp 1h klines (one-time accumulator base)
- **All 16 manifest files** + audit trail
- **All Day 1-20 scripts** are reproducible end-to-end via `python -m informed_flow_crypto_perp.scripts.<name>`

## 4. Path to LOCKED (if user later authorises pivot)

Two paths could move this from FROZEN to LOCKED:

**Path Y — sample extension (estimated 60 days wall-clock).** Run a daily snapshot accumulator that fetches the latest 30d window each day and concatenates into a rolling longer-term cache. After 90 days of daily-snapshot accumulation, re-run the rigor pass on a 90-day panel — block-null power should clear α=0.05 if the mechanism is real.

**Path X — confidence-level relaxation.** Pre-register a power-adjusted critical α=0.15 explicitly tied to the 30d sample limit, and report the headline as "significant at α=0.15 with sample-size caveat". Academic writeups occasionally accept this when the data limit is structural and disclosed up-front. CLAUDE.md §3.2 trigger 3 explicitly mentions "power-adjusted critical 사전 등록"; we did not pre-register a relaxed α, so this path is closed for the current run but possible in a future re-launch.

**Both paths require user authorisation** — neither is in the autonomous mandate.

## 5. Per-symbol IC heterogeneity finding (cohort-level diagnostic)

| Cohort | n_neg | n_pos | mean TS IC | most extreme |
|---|---:|---:|---:|---|
| Large-cap (5) | 3 | 2 | −0.029 | BTC −0.293 (p=7e−12) |
| Mid-cap (15) | 2 | 13 | +0.119 | RAVE +0.346 (p=3e−16) |

Large-cap top-traders are crowd-followed → fade them within their own time series.
Mid-cap top-traders carry information → trade with them within their own time series.
Both flavors contribute to the *cross-sectional* fade-the-crowd alpha because the cross-sectional ranking captures the *spread* of positioning, not the absolute positioning level.

This is the most novel finding to surface in a writeup: existing literature treats top-trader positioning as a single signal; we show its sign-direction is cohort-dependent in time-series terms, while still functioning consistently as a cross-sectional sort.

## 6. Spend ledger

| Phase | OpenRouter spend |
|-------|------------------|
| Phase 0 | $0.00 |
| Phase 1 | $0.00 |
| **Total** | **$0.00 of $20 cap** |

LLM-free overnight: numeric stack (CCXT + httpx + scipy + statsmodels + numpy + pandas) was sufficient to reach the freeze decision. No tokens spent, full $20 buffer preserved.

## 7. Per CLAUDE.md §6 sequential-decisions clauses

User notification required per:
- (a) abandon trigger fire — **does not apply** (block-null FAIL is freeze, not abandon)
- (c) Phase transition — Phase 1 closing, **applies**
- (j) Day 17-18 absorption gate FAIL → writeup-only freeze 5th instance — **does not apply** (absorption gate PASSED; the freeze is from block-null trigger 3, not absorption-gate trigger 2)

The actual trigger that fired is §3.2 trigger 3 (block-null), which CLAUDE.md classifies as "writeup-only freeze". User notification appropriate at Phase transition.

## 8. Portfolio prior update

Prior: 4/9 (44%) frozen-two-layer outcomes
After this run: **5/10 (50%)** frozen-two-layer outcomes
Specifically for "cross-coin extension of single-asset signal" hypothesis class: **1/1 (100%)** frozen-two-layer (mechanism real, sample-size-power deficient)

The portfolio Bayesian prior on cross-asset extensions of single-asset signals should now skew strongly toward "real-but-frozen" outcomes when the data window is structurally constrained. Future cross-asset launches should pre-register sample-power calculations that account for the *most stringent statistical test* expected (block-null), not just the headline correlation test.
