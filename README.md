# informed_flow_crypto_perp

Public alpha-research artifact: **Top trader long/short position ratio as informed flow indicator in crypto perpetual futures, cross-coin cross-section evidence.**

## Mechanism (한 줄)

Binance/Bybit/OKX 의 Top Trader Long/Short Position Ratio (free public API) → informed flow proxy → top 20 perp universe forward 4h-24h cross-section returns. *Personal_bot_crypto* 의 promoted `ls_ratio_gated` (BTC IC=-0.26, Net Sharpe +8.6 in-sample n=29d) 의 cross-coin extension + academic-grade rigor pass.

## Public ↔ Live bot 분리 boundary

이 repo 는 **public research artifact** — academic publishability + scout-worthy methodology evidence 가 목적. **Live trading bot 코드 분리 (Q3)**:

- ✅ **포함**: signal compute + cross-coin extension + backtest + walk-forward + permutation + DSR/BH-FDR rigor + paper draft + Streamlit dashboard
- ❌ **제외**: order placement (`paper_loop` / `testnet_adapter`) / RiskLimits / OrderRateLimiter / mainnet cutover / ExchangeOutageGuard / killswitch drill — 이런 operational live-trading 코드는 *private personal_bot_crypto* 에 그대로 유지

상세는 [CLAUDE.md](./CLAUDE.md) §Live bot 분리 boundary + meta-harness audit `2026-05-03-project-informed-flow-crypto-perp-phase0-plan.md` §자산 lift 표.

## 산출물 목표

- SSRN 8-12p paper draft (academic-grade rigor)
- GitHub public + reproducible
- Streamlit 5-page dashboard
- Bilingual README (X 패턴)
- Phase 0+1 = 3 weeks, $20 cap (LLM optional, mostly numeric)

## 참조

- 사용자 origin: `D:/vscode/personal_bot_crypto/research/ls_ratio_gated_promotion.md`
- meta-harness audits: `d:/vscode/meta-harness/audits/2026-05-03-informed-flow-crypto-perp-*.md` (4 files)
