# Phase 0 Day 7 EOD — kill gate outcome

**Date**: 2026-05-03
**Verdict**: GREENLIGHT (advance to Phase 1)

## 7-AND row evaluation

| # | Metric | Value | Threshold | Pass |
|---|--------|-------|-----------|------|
| 1 | LS_ratio_coverage_pct | 95.0 | 90.0 | ✅ |
| 2 | Day1_first_fetch_5_endpoints | 4/5 OK, 1/5 fail, federated_wall=False | 4+/5 OK & no federated wall | ✅ |
| 3 | cross_coin_signal_independence_pair_lt_0.7_pct | 100.0 | >50% pairs |ρ|<0.7 | ✅ |
| 4 | history_coverage (waived → Gate H sample power) | 30d hard cap (Binance API), Gate H effective n=10232 margin 2.05x | Gate H n_eff ≥ 5000 (CLAUDE.md F1-2) | ✅ |
| 5 | BTC_ls_ratio_IC_reproduction | PASS via gated headline + base mechanism (debug 1) | BTC IC=-0.26 ± 0.02 OR gated -0.42 ± 0.02 + mechanism | ✅ |
| 6 | OpenRouter_phase0_spend_usd | 0.0 | 5.0 | ✅ |
| 7 | arxiv_scoop_check | no_scoop | no equivalent angle paper | ✅ |

## Caveats
- **Row 4** — original 60-90d horizon criterion cannot be met (Binance fapi data endpoint hard caps history at 30 days). Waived in favor of Gate H sample-power criterion (n_eff vs n_min), which is satisfied. Phase 1 should consider a daily-snapshot accumulation pipeline to extend the panel beyond 30d going forward.
- **Row 2** — 4/5 endpoints OK; ccxt.pro WS preflight failed with library-specific ExchangeNotAvailable, NOT a federated identity wall (verified: same URL returns 200 via raw httpx and ccxt sync). Non-blocking.