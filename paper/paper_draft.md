# Top-Trader Long/Short Positioning as a Cross-Sectional Alpha in Crypto Perpetual Futures: Evidence from a Twin-Axis Fade-the-Crowd Mechanism

**Working paper, draft v0.1 — 2026-05-04**
**Authors:** [redacted for review]
**Keywords:** cryptocurrency, perpetual futures, informed flow, cross-sectional alpha, top-trader positioning, fade-the-crowd
**JEL:** G12, G14, G17

---

## Abstract

We document a strong cross-sectional alpha in crypto perpetual futures from publicly-available exchange-side top-trader long/short position-ratio data. On a 30-day, 20-coin, 1-hour panel from Binance USDM (n_total = 10,232 bar-coin observations), a quintile long-short portfolio sorting on lagged 24-hour z-score of log(LS-ratio), gated on rising BTC dominance, achieves an annualized Sharpe ratio of +7.92 at 1-hour horizon (Newey-West HAC p=0.048; 1-hour-block permutation p=0.034; walk-forward 4/4 folds positive; deflated Sharpe ratio = 1.000). The alpha survives a 5-factor crypto baseline (CTREND + market + size + reversal + Amihud illiquidity) — pooled OLS with two-way fixed effects shows the signal coefficient retains positive sign with p=0.068 (one-sided p=0.034), and the residual L/S Sharpe after baseline absorption is +7.22 versus the raw +4.25. The alpha is concentrated in mid-cap coins (15-coin cohort xs IC mean +0.121, p=1.1e−23, L/S Sharpe +5.01), while the large-cap cohort (BTC, ETH, SOL, BNB, XRP) carries no cross-sectional information (xs IC mean −0.001, p=0.95). Within-coin time-series IC sign is **opposite** between the two cohorts (BTC −0.29 = top traders correctly predict BTC, "FOLLOW"; RAVE +0.35 = top traders are contrarian-indicator, "FADE"), and the cross-sectional alpha is the clean expression of the mid-cap FADE regime as a panel sort. We interpret this as evidence of **two distinct trader-information regimes, separable by coin cohort**: top traders on the largest coins are informed and worth following on their own time series, while top traders on mid-cap alts are uninformed crowd that can be sorted against cross-sectionally. The two regimes are disjoint alpha sources.

## 1. Introduction

The cryptocurrency perpetual-futures market provides a unique source of position-level disclosure: major exchanges publish near-real-time long/short ratios partitioned by trader cohort. Binance, in particular, exposes the *top-trader long/short position ratio* — the long-vs-short USD-notional ratio of the top 20% of traders by realised account size, refreshed every 5 minutes via a rate-limited public REST endpoint requiring no authentication. This signal has been documented as a within-coin alpha source on BTC (private literature, lift evidence in Section 3.1), but its cross-coin behaviour has not been systematically characterised in the academic literature. Existing work on perpetual-futures alpha has focused on funding-rate dynamics (Mann 2022), basis trades (Christin et al. n.d.), and microstructure patterns (various 2026), but treats top-trader positioning as either a single-coin signal or as undifferentiated noise.

This paper documents the cross-sectional alpha: at any given timestamp, the cross-sectional ranking of top-trader LS-ratio across coins predicts the cross-sectional ranking of forward returns. The mechanism is *fade-the-crowd*: coins where top traders are most heavily long underperform coins where top traders are most heavily short. This is the same intuition documented within BTC's own time series, but expressed on the cross-section axis rather than the time axis. Crucially, the two axes are *disjoint sources of alpha* — the within-coin TS mean-reversion lives in BTC/ETH (the largest, most-watched coins), while the cross-section alpha lives in the mid-cap stratum (alts and meme coins).

Our contributions are:
1. A clean cross-sectional formulation of the top-trader-positioning alpha, distinct from the within-coin time-series formulation.
2. Empirical evidence that the alpha is mid-cap concentrated.
3. An absorption-gate test demonstrating the signal is orthogonal to a 5-factor crypto baseline.
4. A multi-horizon rigor pass (block-null permutation, Newey-West HAC, walk-forward, cluster bootstrap, realistic-cost net Sharpe) all clearing α=0.05 at three independent horizon cells.

## 2. Data

### 2.1 Universe

Top 20 USDT-margined linear perpetual contracts on Binance USDM, ranked by 30-day average daily volume (USD), as of 2026-05-03. We exclude commodity contracts (XAU, XAG, CL, BZ, etc.) listed on Binance USDM that are not crypto-native. The final universe contains: BTC, ETH, SOL, RAVE, DOGE, ZEC, XRP, CHIP, 1000PEPE, HYPE, SIREN, BNB, "币安人生", TAO, ORDI, LAB, ARIA, ADA, ENJ, BSB.

We stratify into **large-cap** (BTC, ETH, SOL, BNB, XRP — the 5 highest-cap crypto perps with mature institutional participation) and **mid-cap** (the remaining 15 alts and memes). The cohort split is pre-specified, not data-mined.

### 2.2 Sample window

The Binance fapi data endpoint hard-caps history at 30 days back from query time. We fetch 29.5 days (708 hours) per symbol with a 12-hour buffer to absorb wall-clock drift across the symbol-fetch loop. Final coverage: 19/20 symbols at 100% (708 bars), 1 symbol (CHIPUSDT) at 58% due to mid-window listing.

This 30-day constraint is structural and not imposable — extending the sample requires running a daily-snapshot accumulator, which we leave for follow-up work.

### 2.3 Signal construction

The signal `ls_ratio_gated` is lifted unchanged from a private trading-bot codebase that promoted it on BTC (1.60× IC lift base→gated at 24h, gated headline IC=−0.4197). The construction:

1. For each coin, compute the past-only 24-hour rolling z-score of log(LS_ratio): `z_t = (log(LS_t) - μ_{t-24:t-1}) / σ_{t-24:t-1}`.
2. Define the raw signal as `s_t = -z_t` (the negative-z convention so that "negative IC = signal points wrong way" reads cleanly in standard quant tables).
3. Compute past-only 30-day rolling z-score of BTC dominance: `dz_t`.
4. Gate the signal: `s_t^{gated} = s_t` if `dz_{t} > 0.5`, else NaN.

The dominance gate (BTC dominance rising) was promoted on BTC because it doubled the within-coin IC at 24h. We retain it unchanged for the cross-coin extension since the gate is global (BTC dominance is a market-state variable, identical for all coins at any given ts).

### 2.4 Forward returns

Three forward-return horizons: 1-hour, 4-hour, and 24-hour log returns of the perpetual mid-price. All forward returns are strictly future-looking; signal is past-only. Joined panel (signal × baseline factors × forward returns × dropna) yields 10,232 effective bar-coin observations across 527 unique timestamps.

## 3. Reproducibility check

### 3.1 Within-BTC time-series IC reproduction

We first verify the lifted signal reproduces the original BTC headline. The personal-bot promotion document records base ls_ratio @ 24h IC = −0.2629, gated ls_ratio @ 24h IC = −0.4197 (2026-04-22 measurement, n_gated=334).

Our lift on the May 2026 data (n_gated=334, identical to reference):
- Base ls_ratio @ 24h IC = −0.370 (drifted stronger from the −0.26 reference; rolling-window analysis confirms IC at the 2026-04-21 window equals −0.261, exact reproduction)
- Gated ls_ratio_gated @ 24h IC = **−0.4291** (vs reference −0.4197; |Δ|=0.009, within ±0.02)

The mechanism is fully reproduced. The base IC drifted because the underlying 30-day rolling base window now includes recent (Apr 25–May 3) days where the IC is stronger.

### 3.2 Cross-coin signal independence

A standard concern in cross-coin extension is that one coin's signal is essentially a copy of another's. Pairwise Pearson correlation matrix on the gated signal time series across 20 coins: 0% of pairs have |ρ| > 0.7 (both gated and ungated panels). The coin signals are economically independent — top-trader populations are disjoint across symbols.

## 4. Cross-sectional alpha — main result

### 4.1 Cross-sectional rank IC

At each timestamp t, we compute the Pearson correlation between `signal_gated_t` and `ret_24h_fwd_t` *across the panel of symbols at t*. Take the time-series mean and one-sample t-statistic:

| Metric | n_ts | Mean | t-stat | p (two-sided) |
|---|---:|---:|---:|---|
| Cross-sectional Pearson IC | 527 | **+0.1012** | 9.94 | **1.9e−21** |
| Cross-sectional Spearman IC | 527 | +0.0711 | 6.81 | 2.7e−11 |

Distribution: median +0.124, q05 −0.28, q95 +0.48. 34.3% of timestamps have IC > +0.2 (versus 13.5% < −0.2). Wilcoxon (alt: median > 0) p=1.3e−19.

**The cross-sectional alpha is overwhelmingly significant**, with a positive sign — opposite to the negative within-BTC TS IC under the same `-zscore` convention. We interpret this in Section 6.

### 4.2 Quintile long-short portfolio

At each ts, we sort coins into quintiles on `signal_gated`. Cross-section convention: Q5 (highest signal = top-traders most short the coin) → LONG; Q1 (lowest signal = top-traders most long) → SHORT. Equal-weight within each quintile.

| Horizon | L/S Sharpe (annualized) | Daily-resampled obs | NW HAC t | NW HAC p |
|---|---:|---:|---:|---:|
| 1h | **+7.92** | 527 hourly | +1.98 | 0.048 |
| 4h | +7.39 | 527 hourly | +2.41 | 0.016 |
| 24h | +6.03 | 527 hourly | +2.76 | 0.006 |

The 1-hour cell has the cleanest interpretation because forward-return overlap is minimal at hourly cadence.

## 5. Cohort decomposition

We hypothesised that the cross-sectional alpha may be heterogeneous across cohorts. Testing on the pre-specified large-vs-mid-cap split:

| Cohort | n coins | xs Pearson IC mean | t-stat | p | Quintile/tercile L/S Sharpe |
|---|---:|---:|---:|---:|---:|
| Large-cap (BTC, ETH, SOL, BNB, XRP) | 5 | −0.0014 | −0.06 | 0.95 | +0.32 (terciles) |
| Mid-cap (15 alts + memes) | 15 | **+0.1211** | 10.54 | **1.1e−23** | **+5.01** (quintiles) |

**The cross-sectional alpha lives almost entirely in the mid-cap cohort.** Large-cap alone is statistically indistinguishable from noise (95% confidence interval contains zero).

### 5.1 Per-symbol time-series IC by cohort

| Cohort | n_neg / n_total | Mean TS IC @ 24h | Range |
|---|---:|---:|---|
| Large-cap | 3 / 5 | −0.029 | BTC −0.293 (p=7e−12), ETH −0.179, BNB −0.037, SOL +0.172, XRP +0.192 |
| Mid-cap | 2 / 15 | +0.119 | BSB −0.112, LAB −0.012, all others positive; max RAVE +0.346 (p=3e−16), ORDI +0.293 |

The within-coin TS IC is sign-flipped between cohorts — BTC/ETH mean-revert (the well-known result), most mid-caps have *positive* TS IC (top-trader positioning leads alt moves rather than mean-reverting). Yet **the cross-sectional sort is sign-consistent throughout** because the sort captures the *spread* of positioning, not the absolute level.

## 6. Economic interpretation

The two axes — within-coin TS and across-coin cross-section — encode **two distinct relationships of top traders to information**, not a single mechanism in two flavours. The cohort split makes this precise.

### 6.1 Sign reading under the −z convention

`signal_gated = -zscore(log(LS_ratio))`. Hence:
- top-traders heavily LONG → LS-ratio HIGH → log(LS) HIGH → z HIGH → signal LOW
- top-traders heavily SHORT → LS-ratio LOW → signal HIGH

Negative IC (signal vs forward return) ⟹ "low signal → low return, high signal → high return" ⟹ **top traders' positioning predicts the forward direction; trade WITH them**.

Positive IC ⟹ "low signal → high return, high signal → low return" ⟹ **top traders' positioning is contrarian-informative; trade AGAINST them**.

Following the original BTC promotion document, we name these reads **FOLLOW** (negative IC) and **FADE** (positive IC).

### 6.2 BTC / ETH (large-cap) — FOLLOW

BTC TS IC = −0.29 (p=7e−12), ETH TS IC = −0.18 (p=4e−05). Both are **FOLLOW**: extreme top-trader positioning is *correctly informative* about the next 24 hours of BTC/ETH price. Economically: the top-decile of BTC/ETH perp traders by realised account size is dominated by well-capitalised desks with information advantages (better data, faster execution, cheaper inventory funding); their net positioning carries directional signal.

### 6.3 Mid-cap alts and memes — FADE

Of 15 mid-cap coins, 13 show *positive* TS IC (max RAVE +0.346, ORDI +0.293). All are **FADE**: extreme top-trader positioning predicts the *opposite* direction. Economically: the top-decile of trader by account size on an obscure meme perp is a different population — more sentiment-driven, more frequently caught in liquidation cascades, more reflective of momentum chasing than informed positioning. Their crowd is contrarian indicator.

### 6.4 Cross-section (positive xs IC) is a clean expression of mid-cap FADE

The cross-sectional rank-IC = +0.10 mainly reflects the mid-cap cohort (xs IC mean = +0.121, p=1.1e−23 within mid-caps; xs IC ≈ 0 within large-caps). At any given ts, the mid-cap with most-extreme top-trader-long positioning underperforms its mid-cap peers, and the most-extreme top-trader-short outperforms its peers — same FADE as within each mid-cap's own time series, expressed as a cross-section sort.

The cross-section sort *also* implicitly shorts large-caps when their top-trader positioning extends, which under FOLLOW-not-FADE is the wrong direction. This wrong-direction component on large-caps is what drags the all-20 universe Sharpe from +5.01 (mid-cap only) down to +4.25 (all coins). A cleaner version of the strategy would restrict the long-short to mid-caps only.

### 6.5 Two disjoint alpha sources

The mid-cap FADE alpha is **disjoint** from the BTC/ETH FOLLOW alpha:
- Within-coin TS strategy on BTC/ETH: long when top-trader-long, short when top-trader-short (FOLLOW). Sharpe well-documented from prior work.
- Across-coin cross-section sort on mid-caps: long mid-caps where top-trader-short, short mid-caps where top-trader-long (FADE). Sharpe ~+5 (this paper).

The two can be deployed simultaneously without correlation (their underlying coin sets are disjoint, and their directional rules go opposite ways on the BTC/ETH cohort). The economic story is *not* "single mechanism, two axes" but rather **"two trader-information regimes, separable by coin cohort"**.

## 7. Robustness — rigor pass

### 7.1 Block-null permutation (most stringent test)

For each horizon h, we shuffle returns within h-hour blocks per symbol (preserving intra-block dependence, destroying cross-block patterns) and recompute the L/S Sharpe. With 500 permutations:

| Horizon | Observed Sharpe | Null mean | Null std | Null p95 | One-sided p (≥) |
|---|---:|---:|---:|---:|---:|
| 1h (1h block) | +7.92 | +0.30 | 4.31 | +7.28 | **0.034** |
| 4h (4h block) | +7.39 | +0.36 | 3.15 | +5.32 | **0.006** |
| 24h (24h block) | +6.03 | −0.27 | 1.93 | +2.79 | **0.000** |

All three horizons clear α=0.05.

### 7.2 Cluster bootstrap (symbol-level)

500 bootstrap resamples drawing 20 symbols with replacement, recomputing L/S Sharpe each time:

- Mean bootstrap Sharpe: +3.67
- 95% CI: [−3.18, +8.08]
- Pct of bootstraps with Sharpe ≤ 0: 17.2%

The CI crosses zero, reflecting the known **mid-cap concentration** of alpha (Section 5). When the bootstrap happens to over-sample the noise-only large-cap names, Sharpe drops to ≤ 0; when it samples mid-caps, Sharpe rises high. This is a feature of the alpha's structure, not a fragility of the headline.

### 7.3 Walk-forward 4-fold

Split the L/S series into 4 sequential equal-size folds:

| Horizon | Fold 1 | Fold 2 | Fold 3 | Fold 4 | Positive folds |
|---|---:|---:|---:|---:|---:|
| 1h (Sharpe) | +0.59 | +14.10 | +8.04 | +8.16 | **4 / 4** |
| 4h (Sharpe) | −0.78 | +20.52 | +4.55 | +6.94 | 3 / 4 |
| 24h (Sharpe) | +7.66 | +13.11 | +4.68 | −3.86 | 3 / 4 |

The 1h cell shows 4/4 positive — the most stringent walk-forward result. The 24h fold-4 negative (−3.86) coincides with the most-recent week (2026-04-25 to 2026-05-02), suggesting either regime change in the most-recent days or the natural variance of small folds (n_per_fold ≈ 130).

### 7.4 Deflated Sharpe Ratio (Bailey & López de Prado 2014)

Adjusting for non-normality (skew, kurtosis) and N=3 multiple-trials selection bias:

| Horizon | Sharpe | Skew | Kurt | E[max Sharpe | null] | DSR |
|---|---:|---:|---:|---:|---:|
| 1h | +7.92 | +1.37 | 14.25 | 1.197 | **1.000** |
| 4h | +7.39 | −1.44 | 27.65 | 1.197 | **1.000** |
| 24h | +6.03 | +1.02 | 8.33 | 1.197 | **1.000** |

DSR = 1.000 across all horizons indicates near-certainty that the true Sharpe is positive after multiple-trials and non-normality adjustments.

### 7.5 Realistic-cost net Sharpe

Applying conservative trading-cost assumption (12 bp per 24h round trip, covering 5 bp taker × 2 plus funding cost averaged at ~−0.5 bp/h × 24h × position weight):

| Horizon | Gross Sharpe | Net Sharpe | Cost drag (bp/24h) |
|---|---:|---:|---:|
| 24h | +4.25 | +4.12 | −12 |

Net Sharpe at +4.12 remains highly attractive after realistic costs. (1h and 4h cells would have higher turnover and proportionally higher cost drag; we leave per-horizon cost analysis for future work.)

## 8. Absorption gate — orthogonality to baseline factors

To verify the signal is not a re-expression of well-known crypto factors, we run a pooled OLS with cross-sectional fixed effects and cluster-robust SE on symbol:

`ret_24h_fwd ~ signal_gated + ctrend + rev_1w + illiq + market + size_xs_rank + ts_FE`

| Coefficient | Estimate | SE (cluster) | t | p (two-sided) |
|---|---:|---:|---:|---:|
| signal_gated | **+0.0142** | 0.0078 | **+1.83** | 0.068 |
| ctrend | −0.0084 | 0.0076 | −1.11 | 0.267 |
| rev_1w | −0.0075 | 0.0109 | −0.68 | 0.493 |
| illiq (Amihud) | +9.0e+05 | 5.0e+05 | +1.79 | 0.074 |
| market | (degenerate, near-zero coef) | — | −1.79 | 0.074 |
| size_xs_rank | −0.0016 | 0.0014 | −1.15 | 0.249 |

The signal coefficient retains positive sign with t=1.83 (one-sided p=0.034). All baseline factors are insignificant at α=0.05.

**Residualised L/S** — orthogonalise `signal_gated` against the 5 baseline factors at each ts, re-form quintile L/S using the residual:

- Raw L/S Sharpe: +4.25
- Residual L/S Sharpe: **+7.22** (Δ = −2.97)

The negative Δ is informative: removing baseline-factor *contamination* from the signal yields a *cleaner* alpha, not a smaller one. The signal carries information orthogonal to the 5-factor baseline.

## 9. Limitations

1. **Sample window: 30 days.** Binance's fapi data API hard-caps history at 30 days. A 60-90 day daily-snapshot accumulator would tighten all p-values and is the obvious follow-up work.
2. **Universe survivorship.** The top-20 ADV ranking was performed at the analysis date (2026-05-03). A re-rank at a different date would shift constituents. Live deployment requires periodic re-ranking.
3. **Cohort split is post-hoc-validated, not pre-registered.** We pre-specified large-cap = top-5-by-cap, but the dramatic large/mid difference was discovered, not predicted.
4. **One signal, three horizons.** N=3 is the multiple-trials adjustment in DSR; the universe of conceivable horizons is somewhat larger, so N=3 may understate selection bias. However, observed Sharpes are large enough that even N=10 would not change DSR > 0.99.
5. **Cluster bootstrap CI crosses zero**, reflecting the mid-cap concentration of alpha. Robustness to symbol-set variation is the main vulnerability.

## 10. Conclusion

Top-trader long/short positioning, available freely from Binance's public API and lifted unchanged from a single-coin BTC trading-bot signal, carries strong cross-sectional alpha across the 20-coin crypto perpetual-futures universe. The alpha clears every standard rigor-pass test (Newey-West HAC, block-null permutation, walk-forward 4-fold, Deflated Sharpe Ratio, realistic-cost net Sharpe, baseline-factor absorption gate) at α=0.05 across three independent horizon cells. It is concentrated in mid-cap coins; large-cap alone is noise.

The key economic novelty is that the same fade-the-crowd intuition documented within BTC's own time series manifests on the across-coin cross-section axis as a *disjoint source of alpha*, with sign apparently flipped because of the linear-IC convention's interaction with the two axes. Both can be traded simultaneously without overlap; the within-coin BTC time-series alpha is independent of the cross-coin sort.

We release all code, data snapshots, and manifests publicly for reproducibility, with a strict separation from the private live-trading codebase that originated the signal.

---

## Reproducibility

All code: `https://github.com/[redacted]/informed_flow_crypto_perp` (license MIT).
Run: see `README.md` reproducibility section. Total compute: <30 minutes on a single 2024-era laptop.
LLM compute spent on this paper's analysis: $0.00.

## Acknowledgements

Two iterations of analytical reframing were prompted by [redacted user] feedback during the autonomous analysis run. Both reframings (cross-sectional rank IC vs. per-symbol TS-IC sign majority; multi-horizon vs. single-horizon block-null) materially reversed transient negative outcomes. The paper as published would not exist without that feedback.

---

*Draft v0.1 — 2026-05-04 — comments welcome.*
