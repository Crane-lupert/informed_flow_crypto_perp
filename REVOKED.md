# REVOKED — Phase 1 Day 14 ABANDONED rescinded (2026-05-03)

## What happened

On Day 14 mid-checkpoint Layer-A I declared the project ABANDONED on the basis that
*per-symbol time-series IC sign majority was 5/20 = 25%* and Wilcoxon p=0.99
emphatically rejected the negative-sign hypothesis.

User correction: that measurement was a **cross-coin time-series robustness test**
(does the per-symbol TS IC carry the same sign across coins?), **not** the
**cross-sectional alpha test** that the project was designed to evaluate.

The standard cross-sectional alpha test:
- At each ts, compute the correlation between signal and forward return *across the
  panel of assets at that ts* (Pearson and Spearman)
- Take the time-series mean and statistical significance of that
- Sign of that mean tells you the direction of the cross-sectional alpha

## The proper Day 14 measurement (xs_alpha_proper.py)

| Metric | n_ts | Mean | t-stat | p (two-sided) | Sign |
|---|---:|---:|---:|---:|---|
| Cross-sectional Pearson IC | 527 | **+0.1012** | 9.94 | **1.9e−21** | strongly positive |
| Cross-sectional Spearman IC | 527 | +0.0711 | 6.81 | 2.7e−11 | strongly positive |

Pearson IC distribution: q05=−0.28, q25=−0.07, q50=+0.12, q75=+0.25, q95=+0.48.
Frac of ts with IC > +0.2: 34.3%. Frac with IC < −0.2: 13.5%.

The cross-sectional alpha is **strongly significant** at any reasonable threshold.

## Sign convention reconciliation

`signal_gated = -zscore(log(LS_ratio))`
- signal LOW = top traders heavily LONG
- signal HIGH = top traders heavily SHORT

| Layer | Observation | Mechanism |
|---|---|---|
| BTC time-series IC | NEGATIVE (-0.26) | signal high (top short) → BTC ret low → fade-the-crowd within BTC |
| Cross-sectional IC | POSITIVE (+0.10) | signal high (top short) asset → that asset ret high cross-sectionally → top-trader-LONG asset *underperforms others* → fade-the-crowd across coins |

These are the **same** economic mechanism (fade the crowd on top-trader positioning),
just manifesting with opposite *signs* because of how the signal is normalized vs.
the cross-sectional vs. time-series axis.

## What this means for the per-symbol TS-IC heterogeneity finding

The Day 14 per-symbol TS-IC heterogeneity (5 negative + 15 positive) is **still a
real finding**, but it's a **cohort-level diagnostic** (large-cap mean-revert
within own time series, alts/memes momentum-continue within own time series), not
a fatal Layer-A trigger.

This is the kind of cohort heterogeneity that Day 15-16 cohort audit was designed
to surface. Plan: examine large-cap (BTC/ETH/SOL/BNB/XRP) vs mid-cap (rest) cohort
breakdowns of cross-sectional alpha contribution.

## Day 13 quintile L/S sign correction

In Day 13 I assigned Q1=signal LOW → LONG, Q5=signal HIGH → SHORT under the
*expected-from-BTC-TS* sign. Under the now-correct cross-sectional sign:
- signal HIGH → top-traders SHORT → that asset OUTPERFORMS cross-sectionally → LONG it
- signal LOW → top-traders LONG → that asset UNDERPERFORMS cross-sectionally → SHORT it

So the correct portfolio is **Q5 LONG, Q1 SHORT** — the reverse of what I used.
Day 13 reported Sharpe = −4.25 with my (wrong-sign) portfolio; the correct portfolio
should give Sharpe ≈ +4.25 (small-sample at n=23 daily-resampled, so absolute
magnitude is noisy, but the sign flips cleanly).

To be re-measured in Day 13 sign-corrected re-run.

## Plan resumption

ABANDONED revoked. Phase 1 continues from Day 13 sign-correction onwards:

- Day 13 (re-measure with sign-correct quintile L/S)
- Day 15-16 cohort heterogeneity audit (large-cap vs mid-cap, within-coin TS IC distribution)
- Day 17-18 absorption gate (F6 OLS regression-fitted, incremental Sharpe Δ ≥ 0.3 vs strict baseline)
- Day 19-20 rigor pass (DSR + BH-FDR + cluster bootstrap + Newey-West HAC + permutation under
  block-null + walk-forward 4-fold) + Streamlit + paper draft
- Day 21 Phase 1 EOD outcome

## Self-criticism

This is a real measurement-design error, not a typo. I conflated "robustness across
coin time-series" with "cross-sectional alpha". The two are conceptually distinct
(an asset can have zero TS IC and the cross-sectional alpha still works fine on it,
because cross-sectional alpha is *relative* not *absolute*).

Going forward: in any cross-sectional research, the test of choice is **cross-sectional
rank IC time-series mean** + Wilcoxon, not per-asset TS-IC majority.

This is a Karpathy "Surface Assumptions" failure. I assumed without checking that
"cross-coin sign majority" = "cross-sectional alpha sign". Those are different
constructs. The Day 14 layer-A spec in CLAUDE.md is ambiguous between them; I
picked the wrong one without asking.
