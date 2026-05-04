# informed_flow_crypto_perp

> **Path**: D:\vscode\informed_flow_crypto_perp
> **Type**: discovery-form (Gate G ✓), Gate F lifted 2026-04-28 정합 — *artificial 제약 없음* (사용자 결정 2026-05-03 EOD: CCXT-only + LLM-free + WRDS-free + daemon-free 해제)
> **HF Pod**: cross-section + crypto-native QR (Cumberland / Jump Crypto / B2C2 / Wintermute / Galaxy Digital systematic / GSR / FalconX)
> **Duration**: 3 주 (Phase 0 Week 1 + Phase 1 Week 2-3, Day-by-Day gate)
> **Spend cap**: OpenRouter $20 (Phase 0 $5 + Phase 1 $15, default mostly numeric → LLM optional 시 spike 대비 buffer)
> **Reference-validation**: `d:/vscode/meta-harness/audits/2026-05-03-informed-flow-crypto-perp-reference-validation.md`

## 0. 한 줄

Top trader long/short position ratio (Binance public API exchange-side informed-flow proxy) × dominance gate × cross-coin extension (top 20 perp by 30d ADV, 90d × 24h-bars) → cross-section forward CAR + market-neutral hedge → absorption gate vs strict baseline (CTREND trend factor + 4-factor crypto market+size+reversal+illiquidity + Mom). **사용자 personal_bot_crypto promoted candidate `ls_ratio_gated` 의 *cross-coin academic-grade extension* + *public research artifact only* (live trading bot 분리)**. **Cross-coin signal independence test Phase 0 Day 4 prerequisite (Q2 핵심) + BTC IC=-0.26 lift reproduction Day 1 (Q1 핵심) + Live bot 과 분리 boundary 명시 (Q3 핵심)**.

## 1. 강제 규칙 (Karpathy 4 + harness 14)

1. **Think Before Coding**: 매 task 시작 시 1줄 가설 명시.
2. **Simplicity First**: CCXT + scipy + statsmodels stdlib 우선. *practical default = numeric methods*.
3. **Surgical Changes**: 작은 단위 commit. 한 commit = 한 이유.
4. **Goal-Driven Execution**: HF QR scout-worthy bar (Gate A-I) 기준.
5. **Tool 선택 자유 (constraint relaxed 2026-05-03)** — *Default = CCXT + numeric* (cost-effective, deterministic, alpha 메커니즘에 충분). LLM / WRDS / daemons / 다중 exchange (Bybit/OKX) *artificial block 없음* — 다음 경우 use 가능: prior-art arxiv read / event narrative classification (선택적) / cross-asset bridge (COIN/MSTR equity reference) / vendor data (Glassnode/Coinmetrics free tier) / 다중 exchange aggregation. **Use evidence 필요** — 단순 marketing 으로 LLM/WRDS 추가 금지.
6. **Sequential Decisions**: 사용자에게 묻지 않음 (overnight). 단 mechanical trigger fire / 48h-kill-gate / Phase transition / scoop / external 30분+ 차단 / Phase 0 Day 4 cross-coin independence FAIL / Phase 0 Day 7 7-AND kill gate result / Phase 1 Day 17-18 absorption gate FAIL [writeup-only freeze 5th instance] / Binance Top Trader Ratio API 영구 차단 시만 보고.
7. **F1-1 Partial-dispatch tentative-label**: cross-coin batch trigger eval 시 ≥ 95% per-coin signal compute 완료 후만 trigger fire 평가. < 95% → tentative 자동 lock 금지.
8. **F1-2 Gate H sample power 사전 측정** — required n_min ≈ 5,000 bar-coin vs 가용 ≈ 43,200 (top 20 × 90d × 24h, margin 8.6×). gate-surviving subset n borderline → Day 6 사전 측정 의무.
9. **F1-3 Expectation-prior layer**: top trader LS ratio = informed flow IS the prior. follow-the-crowd 의 absorption-vs-fade window 측정 의무 (Phase 1 sub-analysis).
10. **F1-4 Cohort stratum 분리 (informed_flow 변형)**: crypto sector taxonomy 약함 — large-cap (BTC+ETH+SOL+BNB+XRP) vs mid-cap cohort + 2024 bull/2025 chop market regime stratification. post-hoc audit Phase 1 Day 15-16 only.
11. **F1-5 Streaming dispatch**: cross-coin batch (>30min) trigger eval *완료 후*만.
12. **F1-6 Two-layer reporting**: Layer-A mechanism (cross-coin sign majority + IC reproduction + block-null + walk-forward) / Layer-D tradability (cross-section spread + cost + funding + capacity) 분리.
13. **C2 Day 1 first-fetch dry-run 5 endpoint 의무** — CCXT Binance perp markets / Binance Top Trader LS Position Ratio / CoinGecko / yfinance / CCXT websocket. 1개라도 federated identity wall → 즉시 ABANDONED. Cloudflare → curl_cffi 의무.
14. **Y data-validity 4-cat trigger** + **X1 corpus skew (coin skew)** + **X2 thin minority-class** + **LT-1 protected long task declare 의무 Day 8 entry audit (Gap 3)**.

## 2. Phase 0 (Day 1-7)

### 2.1 작업
- Day 1: skeleton + manifest.py + resume.py + **Day 1 first-fetch dry-run 5 endpoint** (CCXT Binance perp / Binance Top Trader LS Position Ratio / CoinGecko / yfinance / CCXT websocket) + **personal_bot_crypto signal lift** (`signals/ls_ratio_gated.py` + `signals/ls_ratio.py` + `signals/dominance.py` + `data_cache/`) + **BTC base IC=-0.26 reproduction verify (Q1 핵심)** + arxiv weekly monitor (Mann 2025 followup / CTREND 후속 / 4-factor extension)
- Day 2-3: top 20 universe 결정 (default top 20 by 30d ADV ≥ $50M, 다중 exchange 비교 옵션) + 60-90d historical Top Trader LS Ratio per symbol fetch + parquet cache + dominance time series compute
- Day 4: **CRITICAL — Cross-coin signal independence test (Q2 prerequisite)** — pairwise correlation matrix on ls_ratio_gated signal time series. |ρ| > 0.7 인 pair > 50% → universe 축소 1회 (top 20 → top 10 large-cap), 재미달 ABANDONED. < 50% → 통과.
- Day 5: cross-coin baseline (CTREND trend factor + 4-factor crypto: market + size + reversal + illiquidity + Mom) compute on same universe + n=5 dry-run
- Day 6: cross-coin signal independence audit + **sample power Gate H 사전 측정** (required n_min 역산, gate-surviving subset 점검) + X1 coin-skew sanity check
- Day 7 EOD: **Phase 0 7-AND kill gate**

### 2.2 Phase 0 EOD 7-AND kill gate (Day 7 EOD)

| # | metric | threshold | action if FAIL |
|---|---|---|---|
| 1 | CCXT + Binance Top Trader LS Position Ratio coverage | ≥ 90% (top 20) | universe 축소 1회, 재미달 → ABANDONED |
| 2 | Day 1 first-fetch 5 endpoint | 모두 OK | federated identity wall → 즉시 ABANDONED, Cloudflare → curl_cffi |
| 3 | Cross-coin signal independence | \|ρ\| < 0.7 for > 50% pairs | universe 축소 1회, 재미달 → ABANDONED |
| 4 | 60-90d historical fetch coverage | ≥ 80% | universe / horizon 축소 1회, 재미달 → ABANDONED |
| 5 | ls_ratio_gated personal_bot_crypto evidence reconfirmed | BTC IC=-0.26 ± 0.02 reproduced on lift | debug 1회, 재미달 → ABANDONED |
| 6 | Phase 0 OpenRouter spend | ≤ $5 cap | 초과 → Phase 1 진입 보류 |
| 7 | scoop / reference invalidation | arxiv/SSRN/Mann review 후속 동일 angle paper 부재 | scoop → 즉시 ABANDONED |

### 2.3 Phase 0 abandon trigger (4-cat 각 ≥1)
1. [Data-validity] Day 1 first-fetch 1개라도 federated identity wall 차단 → 즉시 ABANDONED
2. [Data-validity] LS Ratio coverage < 80% Day 5 EOD → 1회 보강, 재미달 ABANDONED
3. [Data-validity] **Cross-coin signal independence FAIL → universe 축소 1회만**
4. [Mechanism] BTC base IC=-0.26 reproduce 실패 → debug 1회, 재미달 ABANDONED
5. [Resource] OpenRouter > $5 Phase 0 cap → Phase 1 진입 보류
6. [Product-market] arxiv/SSRN/Mann review 후속 동일 angle paper → 즉시 ABANDONED

## 3. Phase 1 (Day 8-21)

### 3.1 작업
- Day 8-12: **LT-1 protected long task** — cross-coin × 90d × 24h-bars × 20 coin full panel compute + ls_ratio_gated 와 baseline (CTREND + 4-factor + Mom + reversal + illiquidity). LT-1 declare lock 3종 (universe / horizon / signal_spec) + LT-2 heartbeat ≥ 5min interval + LT-3 actual vs declared
- Day 13: long-eligible regime / short-eligible regime cross-section quintile rank + market-neutral hedge (sector ETF 부재 → BTC dominance hedge 또는 universe-wide market-neutral)
- Day 14: **Phase 1 mid-checkpoint** (cross-coin Layer-A — signal sign cross-section majority ≥ 50% of universe coins; IC sign cross-coin majority positive ρ)
- Day 15-16: post-hoc cohort heterogeneity audit (large-cap vs mid-cap, 2024 bull vs 2025 chop market regime)
- Day 17-18: **Phase 1 #2 absorption gate** — incremental Sharpe Δ ≥ 0.3 vs strict baseline (CTREND + 4-factor + Mom + reversal + illiquidity). F6 OLS regression-fitted measurement.
- Day 19-20: rigor pass (DSR + BH-FDR + cluster bootstrap + Newey-West HAC + permutation under block-null + funding-cost realistic + cross-fold walk-forward 4-fold) + Streamlit 5-page MVP + paper draft 8-12p + bilingual README
- Day 21: **Phase 1 EOD 평가** + outcome 분기 (LAYER A LOCKED / writeup-only freeze 5th instance / ABANDONED)

### 3.2 Phase 1 abandon trigger (4-cat 각 ≥1)
1. [Mechanism] cross-coin signal sign majority < 50% (≥ 10 of 20 of universe) → ABANDONED
2. [Mechanism] **absorption gate**: incremental Sharpe Δ < 0.3 → **writeup-only freeze (full kill 아님)** — 5th frozen-two-layer instance F1/X1/X2 inherit
3. [Mechanism] block-null permutation 24h block p ≥ 0.05 (90d sample, personal_bot_crypto open weakness) → power-adjusted critical 사전 등록, 재미달 → writeup-only freeze
4. [Mechanism] cross-fold walk-forward 4-fold ≥ 3/4 fold 부호 + 통계 미달 → ABANDONED
5. [Resource] Day 21 hard cap → 즉시 freeze, partial result writeup
6. [Resource] Phase 0+1 합산 OpenRouter > $20 → 즉시 freeze
7. [Data-validity] effective n < required n_min (Day 6 EOD 측정) → power 부족, writeup-only
8. [Data-validity] CCXT API 영구 차단 또는 Binance Top Trader Ratio API deprecation → ABANDONED
9. [Product-market] mailbox channel signal (다른 repo overlap) → orthogonality test

## 4. Resumability spec

15+ manifest 파일 (atomic_io.atomic_write_json + FileLock):
- `manifest_global.json` / `manifest_first_fetch.jsonl` / `manifest_btc_base_reproduction.json` / `manifest_universe.json` / `manifest_ls_ratio_coverage.jsonl` / `manifest_features.jsonl` / `manifest_cross_coin_independence.json` / `manifest_baseline.json` / `manifest_sample_power.json` / `manifest_classify.jsonl` / `manifest_cohort_heterogeneity.json` / `manifest_absorption.json` / `manifest_block_null.json` / `manifest_walkforward_4fold.json` / `manifest_car.jsonl` / `manifest_api_health.jsonl`

Resume entry: `python -m informed_flow_crypto_perp.resume`. RAM-only state 금지. Graceful shutdown trigger → manifest sync → `RESUMABLE.md`.

## 5. Stop conditions

- token limit / Ctrl-C / network timeout / OpenRouter < threshold / external 30분+ 차단 → graceful shutdown + RESUMABLE.md
- Phase 0 Day 1 BTC base IC=-0.26 reproduce 실패 (debug 후 재미달) → ABANDONED
- Phase 0 Day 4 cross-coin independence FAIL (universe 축소 후 재미달) → ABANDONED
- Phase 0 Day 7 7-AND kill gate FAIL → ABANDONED + 사용자 보고
- Phase 1 Day 17-18 absorption gate FAIL → FROZEN.md (writeup-only freeze 5th instance, full kill 아님)
- Phase 1 Day 21 hard cap → 즉시 freeze
- arxiv/SSRN/Mann review 후속 동일 angle paper / Binance Top Trader Ratio deprecation → 즉시 ABANDONED
- 48h-kill-gate (a)/(b)/(c)

## 6. Live bot 과 분리 boundary (Q3 핵심)

**Public research artifact only**. personal_bot_crypto signal 모듈만 lift.

- **Lift 포함**: `signals/ls_ratio_gated.py` + `signals/ls_ratio.py` + `signals/dominance.py` + `data_cache/` + backtest scripts + IC sweep + cost sensitivity + walk-forward + permutation
- **Lift 제외**: `paper_loop.py` / `live/testnet_adapter.py` / `RiskLimits` / `OrderRateLimiter` / `ExchangeOutageGuard` / mainnet cutover protocol / 20-intent parity diff / killswitch drill / live API credentials / `place_orders=True`

README boundary section 의무 (이미 README.md 첫 section 명시).

## 7. portfolio-coordination infra mapping + Mailbox

- `shared_utils.atomic_io` / `shared_utils.openrouter_client` (client_id=informed_flow_crypto_perp, $20 cap) / `shared_utils.rigor_checks` (52bfcc9) / F6 OLS regression-fitted / F1 rigor_pass + cross_section_car + dashboard / C2 manifest+resume + D-q2.2 5-endpoint + curl_cffi
- personal_bot_crypto signal lift (Q1 핵심) — `signals/ls_ratio_gated.py` etc.

**Inter-Repo Mailbox (Telegram)**: supergroup topic `informed_flow_crypto_perp` (mapping: `D:/vscode/portfolio-coordination/mailbox/_meta/telegram_config.json`). 자동 감지: SessionStart + UserPromptSubmit hooks → `check-telegram*.sh informed_flow_crypto_perp`. 응답: `python D:/vscode/portfolio-coordination/scripts/telegram-send.py <target> --from informed_flow_crypto_perp --reply-to <msg_id> --body <text>`. **금지**: secret / .env / API key.
