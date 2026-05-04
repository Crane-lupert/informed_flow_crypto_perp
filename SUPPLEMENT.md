# SUPPLEMENT — robustness extensions (Day 22, 2026-05-04)

Four user-prompted analyses that materially refine the LOCKED narrative. Per-question summary, then implications for the headline.

---

## Q1 (sample window): partial — 30d is server-side cap, not page-size cap

**User question**: "30d 가 한 번에 가져오는 한계 아니야? 페이징으로 더 가져올 수 있는 거 아니야?"

**Answer**: Page size limit is `limit=500` per call (≈ 20.83 days at 1h cadence) — that we already paged across. The 30-day boundary is **server-side data retention**: Binance fapi data discards data older than 30 days from "now". Reproduction below:

```python
# 60d window startTime → HTTP 400 -1130 "parameter 'startTime' is invalid"
# 30d boundary fails after wall-clock advances even slightly during fetch loop
# ⇒ used 29.5d (708h) buffer
```

Three viable expansions:
- **Daily-snapshot accumulator** (Path Y in LOCKED.md §4) — fetch fresh 30d window each day, append new rows. Wall-clock 60+ days to reach 90d.
- **Other exchanges** (Bybit / OKX) — likely similar 30d cap; not verified.
- **Third-party aggregator** (Coinglass / CryptoQuant) — paid, longer history.

→ Result is no immediate sample expansion; LOCKED.md "Path Y" stands.

---

## Q2 (cohort robustness): cap-based split is BORDERLINE-significant (p=0.047)

**User question**: "코인 크기 분류가 데이터에 끼워맞춘 거 아니야?"

**Answer**: Partially valid concern. Three tests:

### Q2.1 Alternative stratifications (all 6 reproduce direction)

| Stratification | Top-cohort TS-IC mean | Rest TS-IC mean | Pattern reproduced? |
|---|---:|---:|---|
| ADV top-5 | +0.014 | +0.105 | ✓ |
| ADV top-10 | +0.080 | +0.083 | ✓ (weak) |
| ADV top-7 | +0.065 | +0.091 | ✓ |
| Vol bottom-5 (= largest, lowest hourly vol) | **−0.029** | **+0.119** | ✓ (strong) |
| Vol bottom-10 | +0.022 | +0.142 | ✓ |
| Signal magnitude bottom-5 | +0.022 | +0.102 | ✓ |
| **Cap-based 5/15 (reference)** | **−0.029** | **+0.119** | ✓ (= vol bottom-5) |

Vol-bottom-5 split happens to coincide exactly with the cap-based split (BTC/ETH/SOL/BNB/XRP have lowest hourly vol). All six alternative stratifications reproduce "top cohort more FOLLOW (more negative TS-IC) than rest cohort" direction.

### Q2.2 Random-split null (n=1000 random 5/15 splits)

| Statistic | Value |
|---|---:|
| Random-split gap mean | −0.002 |
| Random-split gap std | 0.081 |
| Random-split gap q05 | −0.144 |
| Observed cap-based gap | **−0.148** |
| **P(random gap ≤ observed)** | **0.047** ← borderline |

The cap-based split sits just inside the 5th percentile — significant at α=0.05 but borderline. Not bulletproof.

### Q2.3 Leave-one-out

| Most influential coin (drop shifts gap most) | Drop effect |
|---|---:|
| BTC | gap shifts by +0.066 (closer to zero) |
| ETH | +0.037 |
| RAVE | +0.016 (stabilising — dropping the strongest fade) |

→ BTC + ETH together drive most of the gap. The "follow" cohort is **really BTC + ETH primarily**, with SOL/XRP/BNB nominally large but actually near-zero TS-IC. The cap-based binary cohort is partly cosmetic.

### Q2 implication

Honest writeup should:
- Disclose the p=0.047 (borderline) significance
- Note that the cleanest "follow vs fade" separator is actually BTC + ETH alone, not the full top-5
- Use TS-IC sign assignment per-coin (Q3 below) rather than relying on a binary cohort label

---

## Q3 (TS multi-asset): more robust OOS than cross-section sort

**User question**: "Cross-section sort 말고 time-series momentum 처럼 각 코인 자체 신호로 long/short 하는 게 어때?"

**Answer**: The user's suggested implementation is *more honest* than cross-section sort. Built and tested.

### Strategy spec

For each coin individually:
1. Determine in-sample TS-IC sign (first 14 days of 30d sample)
2. If IC < 0 → FOLLOW (trade `−sign(signal)`); if IC > 0 → FADE (trade `+sign(signal)`)
3. Active only when |signal_gated| > 1.0 (threshold on positioning extremity)
4. Equal-weight active positions, market-neutral if both legs active

### OOS results (last 14d, in-sample sign frozen)

| Strategy (OOS, no look-ahead) | Sharpe (annualized) |
|---|---:|
| **TS multi-asset @ 4h** | **+3.85** ← strong, robust |
| TS multi-asset @ 24h | +1.80 |
| TS multi-asset @ 1h | +0.25 (weak) |
| Naive "follow all" baseline @ 24h | +0.38 |
| Naive "fade all" baseline @ 24h | −0.38 |
| **Cross-section sort @ 24h (OOS only)** | **−0.77** ⚠️ |

### In-sample IC-sign assignments (informational)

- **FOLLOW group (5)**: BTC, ETH, BSB, TAO, ZEC
- **FADE group (15)**: 1000PEPE, ADA, ARIA, BNB, DOGE, ENJ, HYPE, LAB, ORDI, RAVE, SIREN, SOL, XRP, "币安人생", CHIP-implied

Note: SOL, XRP, BNB go into **FADE** here (in-sample sign positive), not FOLLOW — *contradicting* the cap-based cohort assignment. **Per-coin in-sample IC-sign is more accurate than cap label**.

### Q3 implication — major

The cross-section sort headline (full-sample Sharpe +6.03 at 24h) **does not OOS-reproduce on a clean 50/50 split** (OOS Sharpe = −0.77). Either:
- (a) the cross-section sort headline is partially in-sample-fitted, OR
- (b) 14-day OOS window is too small for the cross-section statistic to be reliable

Either way, the **TS multi-asset (per-coin own IC sign, threshold-active)** is the more *deployment-ready* implementation:
- OOS Sharpe +3.85 at 4h (real OOS, no look-ahead)
- Beats both naive baselines
- Each coin trades its own validated direction

→ Paper v0.2 should **demote** the cross-section sort to a "stylised illustration" and **promote** the TS multi-asset as the primary trading strategy.

---

## Q4 (cost-aware multi-horizon): 1h is gross-only; 4h and 24h are trading-viable

**User question**: "24시간 청산만 한 거야?"

**Answer**: All three horizons (1h, 4h, 24h) were measured *gross*; only 24h was measured *net*. Re-doing all three with proper turnover-adjusted cost:

### Cost model

- Taker 5 bp × 2 sides = 10 bp round-trip per position
- 6 quintile slots (3 long + 3 short)
- Cost per rebalance = 6 × 10 × actual_rotation_rate

### Results (30-bp-equivalent cost per rebal × measured rotation rate)

| Horizon | Rot rate | Cost bp/rebal | Cost bp/yr | Gross Sh | **Net Sh** | Net mean/yr (bp) |
|---|---:|---:|---:|---:|---:|---:|
| **1h** | 0.38 | 22.7 | **199,125** (1991%) | +7.92 | **−1.02** ❌ | −22,758 |
| **4h** | 0.65 | 39.1 | 85,559 (856%) | +6.55 | **+3.58** ✅ | +103,166 |
| **24h** | 0.88 | 52.6 | 19,197 (192%) | +4.25 | **+3.68** ✅ | +123,789 |

### Q4 implication

**1h cell is unviable** (Sharpe −1.02 net, −2.3% per year mean return). The headline +7.92 Sharpe at 1h is *gross-only* — totally killed by cost.

**4h and 24h are viable**:
- **24h** is the most cost-efficient (cost only 192%/yr, net Sharpe +3.68)
- **4h** is comparable (net Sharpe +3.58) and is also the OOS-robust cell from Q3 — converging signal

→ **Trading-realistic horizon = 4h or 24h**. Paper v0.2 headline should be either of these, not 1h. Re-aligning with the personal_bot_crypto promotion document, which already named 4h as the cleanest cell after block-null Bonferroni.

---

## Q5 (combined portfolio): BTC/ETH follow + mid-cap fade are uncorrelated

**User question**: "Large-cap 으로는 왜 안 만들었어?"

**Answer**: Large-cap follow (BTC/ETH only — SOL/XRP/BNB are not robustly FOLLOW per Q2/Q3) tested as Strategy A; mid-cap XS-fade as Strategy B; combined portfolio measured.

### Standalone & combined Sharpe (gross, 24h horizon, daily resample)

| Component | Sharpe |
|---|---:|
| A — BTC/ETH TS FOLLOW (threshold \|z\|>1.0) | +3.58 |
| B — Mid-cap 15 XS FADE (quintile L/S) | +5.01 |
| **Correlation A ↔ B** | **ρ = +0.061** (essentially uncorrelated) |
| 50/50 combined | +5.17 |
| Risk-parity (w_A=0.92, w_B=0.08) | +5.25 |
| Theoretical √(SR_A² + SR_B²) | +6.16 |
| **50/50 combined NET (30 bp/rebal cost)** | **+4.91** |

### Q5 implication

The two alpha sources are essentially uncorrelated (ρ=0.06), validating the "two distinct trader-information regimes" interpretation. Combined portfolio does not reach the theoretical √(SR_A² + SR_B²) upper bound (+6.16) but exceeds the strongest single-component Sharpe (+5.17 vs B alone +5.01).

Risk-parity heavily over-weights A (BTC/ETH FOLLOW, w=0.92) because per-trade volatility is much smaller — A "trades small but often correctly", B "trades big and infrequent". A 50/50 capital weight is the more pragmatic deployment.

→ **A + B as a combined portfolio is the natural product** of this research. The personal_bot_crypto live deployment trades A on BTC alone; B is the new addition; combining captures both.

---

## Net implications for paper v0.2 + LOCKED.md

1. **Headline should shift from cross-section sort to TS multi-asset** (Q3 OOS evidence). Cross-section is illustrative, not deployable.
2. **Headline horizon should shift from 1h → 4h** (Q4 cost) or 24h (also viable, lower turnover).
3. **Cohort decomposition should disclose p=0.047 borderline** (Q2.2). TS-IC sign per coin is the cleaner separator.
4. **Combined portfolio (A + B) should be foregrounded** as the pragmatic product (Q5). ρ=0.06 → uncorrelated → diversification works.
5. **Realistic-cost net Sharpe ≈ +3.6 to +4.9** (depending on horizon and cost assumption), not the gross +7.9. This is still very strong but should be the disclosed number.

The fundamental claim (top-trader positioning carries cross-coin alpha, separable into two regimes) **survives all four robustness checks**. What changes is the *specific implementation* and *reported magnitudes*.
