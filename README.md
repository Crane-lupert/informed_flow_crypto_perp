# informed_flow_crypto_perp

> **Status (2026-05-04): RETRACTED — failed deployment.**
> The Phase 1 LAYER A LOCKED headline of Sharpe +7.92 (1h cell) was a 30-day Binance fapi REST cap sample that deflated 13× on a Binance Vision 4.4-year multi-year panel: 1h +0.59 (HAC p=0.27, not significant), 4h +0.94 gross (HAC t=2.29 p=0.022, statistically clean), 24h +0.59 (not significant). An adaptive regime-detection follow-up (Sharpe +1.35) collapsed to **−0.22** after honest `shift(forward_horizon + 1) = shift(25)` lookahead correction (lookahead bias magnitude **+1.57 Sharpe units**). At the surviving 4h gross +0.94 cell, transaction costs (~408%/yr always-on quintile L/S) systematically exceed gross alpha (~+54%/yr) across all tested configurations (always-on, threshold-gated |z|>3, multi-signal combined, cohort-static), so net Sharpe is negative under any reasonable cost regime.
>
> **See [RETRACTED.md](./RETRACTED.md) for the full retraction document and 4-pitfall methodology lessons (sample-window inflation, adaptive lookahead bias, crypto cost regime, multi-signal IC dilution).** The narrative below is preserved as the at-lock historical record.

---

## English

### One-line claim

Top-trader long/short positioning on Binance USDM perp carries **two distinct alpha sources separable by cohort**: large-caps (BTC/ETH) — top traders are informed, **FOLLOW** them on time series; mid-caps (15 alts) — top traders are uninformed crowd, **FADE** them cross-sectionally. The cross-section sort over the 20-coin universe captures the mid-cap FADE alpha cleanly (Sharpe +7.92 at 1h horizon, all rigor-pass tests clearing α=0.05).

### Headline numbers (1h primary cell)

| Test | Statistic | Threshold | Result |
|---|---|---|---|
| L/S quintile Sharpe (annualized) | **+7.92** | > 1.0 | ✅ |
| Newey-West HAC t-stat | +1.98 | > 1.96 | p=0.048 ✅ |
| Block-null permutation p (1h block, 500 perm) | **0.034** | < 0.05 | ✅ |
| Walk-forward 4-fold | **4 / 4 positive** | ≥ 3/4 | ✅ |
| Deflated Sharpe Ratio (Bailey-LdP, N=3 trials) | **1.000** | > 0.95 | very strong ✅ |
| Cross-sectional Pearson rank IC mean (24h horizon) | +0.10 | t > 1.96 | t=9.94, p=1.9e−21 ✅ |
| Absorption gate (residual L/S Sharpe vs 5-factor baseline) | +7.22 vs raw +4.25 | Δ ≥ 0.3 | ✅ (baseline absorbs noise, signal becomes cleaner) |
| Realistic-cost net Sharpe (12 bp/24h) | +4.12 | > 1.0 | ✅ |

### Cohort decomposition

The cross-sectional alpha is **mid-cap concentrated**:

| Cohort | n coins | xs IC mean | xs IC p | L/S Sharpe |
|---|---:|---:|---:|---:|
| Large-cap (BTC/ETH/SOL/BNB/XRP) | 5 | −0.001 | 0.95 | +0.32 (terciles, ≈ noise) |
| Mid-cap (15 alts) | 15 | **+0.121** | 1.1e−23 | **+5.01** (quintiles) |
| All 20 | 20 | +0.101 | 1.9e−21 | +4.25 |

The within-coin time-series mean-reversion lives in BTC/ETH (TS IC = −0.29, −0.18). The cross-sectional fade-the-crowd alpha lives in mid-caps. The two are *disjoint sources of alpha* arising from the same crowd-following intuition expressed on different axes.

### Public ↔ Live bot separation

This repository is a **public research artifact** — academic-grade reproducibility, no live trading code. The private `personal_bot_crypto` (BTC-only live deployment) remains untouched. Cross-coin findings here may inform future bot upgrades; no live-trading code is in this repo.

| In-scope | Out-of-scope |
|---|---|
| Signal compute (lifted) | `paper_loop` / order placement |
| Cross-coin extension | `RiskLimits` / `OrderRateLimiter` |
| Backtest + walk-forward | `ExchangeOutageGuard` / killswitch |
| DSR / BH-FDR / bootstrap / HAC / block-null | `mainnet_cutover` / 20-intent parity |
| Streamlit dashboard + paper draft | live API credentials / mainnet API keys |

### Reproducibility

```bash
pip install -e .
python -m informed_flow_crypto_perp.scripts.lift_parquet              # Day 1: lift 3 BTC parquets
python -m informed_flow_crypto_perp.scripts.first_fetch                # Day 1: 5-endpoint dry-run
python -m informed_flow_crypto_perp.scripts.btc_ic_reproduction        # Day 1: Q1 BTC IC reproduction
python -m informed_flow_crypto_perp.scripts.build_universe             # Day 2: top-20 perp by 30d ADV
python -m informed_flow_crypto_perp.scripts.fetch_ls_ratio             # Day 2-3: per-symbol LS ratio (29.5d)
python -m informed_flow_crypto_perp.scripts.fetch_perp_klines          # Day 3: per-symbol 1h klines
python -m informed_flow_crypto_perp.scripts.cross_coin_independence    # Day 4: Q2 independence test
python -m informed_flow_crypto_perp.scripts.baseline_dryrun            # Day 5: 5-factor baseline panel
python -m informed_flow_crypto_perp.scripts.sample_power_gate_h        # Day 6: Gate H sample power
python -m informed_flow_crypto_perp.scripts.phase0_kill_gate           # Day 7: Phase 0 7-AND eval
python -m informed_flow_crypto_perp.scripts.lt1_panel                  # Day 8: LT-1 panel join
python -m informed_flow_crypto_perp.scripts.xs_quintile_hedge          # Day 13: cross-section L/S
python -m informed_flow_crypto_perp.scripts.xs_alpha_proper            # Day 14: proper cross-sectional rank IC
python -m informed_flow_crypto_perp.scripts.cohort_heterogeneity       # Day 15-16: cohort decomposition
python -m informed_flow_crypto_perp.scripts.absorption_gate            # Day 17-18: F6 OLS absorption
python -m informed_flow_crypto_perp.scripts.rigor_pass_multi_horizon   # Day 19-20: multi-horizon rigor
python -m informed_flow_crypto_perp.scripts.dsr                        # Day 19-20: Deflated Sharpe Ratio
streamlit run src/informed_flow_crypto_perp/streamlit_app.py           # interactive dashboard (5 page MVP)
```

State + outcomes are in `data/manifest_*.json{l}`. Resume entry: `python -m informed_flow_crypto_perp.resume`.

### Spend at lock

**$0.00 of $20** OpenRouter cap. LLM-free numeric stack (CCXT + httpx + scipy + statsmodels + numpy + pandas) was sufficient end-to-end.

### Key methodological lessons (recorded for future projects)

Two transient negative decisions during Phase 1 were both reversed after user feedback caught **measurement-design errors**:

1. **Day 14 ABANDONED → revoked**: I called ABANDONED on per-symbol time-series IC sign majority. User pointed out this is a *cross-coin TS robustness test*, not a *cross-sectional alpha test*. Re-running proper cross-sectional rank IC gave +0.10, p=2e−21. See [REVOKED.md](./REVOKED.md).

2. **Day 21 FROZEN → revoked**: I called writeup-only freeze on 24h block-null p=0.14. User pointed out the source signal natively emits {1h, 4h, 24h} and 24h was an arbitrary choice. Multi-horizon rigor pass shows all three horizons clear block-null at α=0.05. See [FROZEN.md](./FROZEN.md) (now SUPERSEDED).

**Generalisable lesson**: when the spec is ambiguous, enumerate both readings and run both tests. The cost is small; the cost of a wrong abandon/freeze decision is the project's value.

---

## 한국어

### 한 줄

Top trader long/short position ratio (Binance 공개 API) 가 두 개의 **cohort-별로 분리된 알파**를 carry 함: large-cap (BTC/ETH) — top trader 가 informed → 시계열 상에서 **FOLLOW**; mid-cap (15 alts) — top trader 가 contrarian → cross-section 상에서 **FADE**. 20-coin universe cross-section sort 가 mid-cap FADE 알파를 깨끗하게 추출 (Sharpe +7.92 at 1h horizon, 모든 rigor-pass test α=0.05 통과).

### 핵심 숫자 (1h primary cell)

| Test | Statistic | Threshold | Result |
|---|---|---|---|
| L/S quintile Sharpe (annualized) | **+7.92** | > 1.0 | ✅ |
| Newey-West HAC t-stat | +1.98 | > 1.96 | p=0.048 ✅ |
| Block-null permutation p (1h block) | **0.034** | < 0.05 | ✅ |
| Walk-forward 4-fold | **4 / 4 positive** | ≥ 3/4 | ✅ |
| Deflated Sharpe Ratio (Bailey-LdP, N=3 trials) | **1.000** | > 0.95 | very strong ✅ |
| Cross-sectional rank IC mean (24h horizon) | +0.10 | t > 1.96 | t=9.94, p=1.9e−21 ✅ |
| Absorption gate residual Sharpe | +7.22 (raw +4.25) | Δ ≥ 0.3 | ✅ |
| Realistic-cost net Sharpe (12 bp/24h) | +4.12 | > 1.0 | ✅ |

### Cohort 분해

Cross-section 알파는 **mid-cap 코인들 사이에서 집중**:

| Cohort | n coins | xs IC mean | p | L/S Sharpe |
|---|---:|---:|---:|---:|
| Large-cap (BTC/ETH/SOL/BNB/XRP) | 5 | −0.001 | 0.95 | +0.32 (≈ noise) |
| Mid-cap (15 alts) | 15 | **+0.121** | 1.1e−23 | **+5.01** |
| All 20 | 20 | +0.101 | 1.9e−21 | +4.25 |

BTC/ETH 의 within-coin time-series mean-reversion (TS IC = −0.29, −0.18) 와 mid-cap 들 사이의 cross-section fade-the-crowd 가 *서로 disjoint한 알파 소스*. 둘 다 같은 fade-the-crowd intuition 이 다른 axis 로 발현.

### Public ↔ Live bot 분리 boundary

이 repo 는 **public research artifact** — academic-grade 재현성, live trading 코드 없음. private `personal_bot_crypto` (BTC 단일 라이브) 는 그대로. 본 cross-coin 발견은 향후 봇 upgrade 의 informational input 일 수 있으나, live trading 코드는 *이 repo 에 없음*.

| 포함 | 제외 |
|---|---|
| Signal compute (lift) | `paper_loop` / order placement |
| Cross-coin extension | `RiskLimits` / `OrderRateLimiter` |
| Backtest + walk-forward | `ExchangeOutageGuard` / killswitch |
| DSR / BH-FDR / bootstrap / HAC / block-null | `mainnet_cutover` / 20-intent parity |
| Streamlit dashboard + 논문 draft | live API credentials / mainnet API keys |

### 재현 방법

위 영문 섹션의 명령어 시퀀스 동일.

### Spend at lock

**$0.00 of $20** OpenRouter cap. LLM-free numeric stack 으로 end-to-end 진행.

### 방법론적 교훈 (향후 프로젝트 위해 기록)

Phase 1 동안 두 번의 transient negative 결정이 사용자 피드백으로 reverse 됨 — 둘 다 **measurement-design error**:

1. **Day 14 ABANDONED → revoked**: per-symbol time-series IC sign majority 로 ABANDONED 선언. 사용자 지적 — "이건 cross-coin TS robustness test 이지 cross-sectional alpha test 가 아니다". 진짜 cross-sectional rank IC = +0.10, p=2e−21. [REVOKED.md](./REVOKED.md).

2. **Day 21 FROZEN → revoked**: 24h block-null p=0.14 로 freeze 선언. 사용자 지적 — "원래 signal 은 {1h, 4h, 24h} emit 하는데 24h 만 본 거 임의 결정". Multi-horizon 결과 모두 α=0.05 통과. [FROZEN.md](./FROZEN.md) (SUPERSEDED).

**일반화 가능 교훈**: spec 모호할 때 *두 해석 모두 측정*. 측정 비용 작고 잘못된 abandon/freeze 비용 매우 큼.

---

## Reference

- Mann, A. (2022). Fundamentals of Perpetual Futures. arXiv:2212.06888.
- Bailey, D. & López de Prado, M. (2014). The Deflated Sharpe Ratio. Journal of Portfolio Management 40(5).
- Source signal `personal_bot_crypto/research/signals/ls_ratio_gated.py` (private).
- Promotion document: `personal_bot_crypto/research/ls_ratio_gated_promotion.md` — 1.60× IC lift base→gated at 24h.

## License

MIT.
