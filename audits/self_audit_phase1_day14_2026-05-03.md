# Self-audit — Phase 1 Day 14 mid-checkpoint Layer-A FAIL → ABANDONED (2026-05-03)

**Project**: informed_flow_crypto_perp (Path 2-Revised)
**Phase**: Phase 1 Day 14 mid-checkpoint
**Author**: overnight autonomous run
**Outcome**: full ABANDONED per CLAUDE.md §3.2 trigger 1

---

## 1. The headline number

| Metric | Required | Observed | Verdict |
|--------|----------|----------|---------|
| Cross-coin signal sign majority (negative IC) | ≥ 50% (≥ 10/20) | **5/20 = 25%** | FAIL |
| Cross-coin median IC across 20 symbols | < 0 | **+0.110** | FAIL |
| Wilcoxon (H1: median IC < 0) p-value | < 0.05 | **0.9904** | FAIL |
| Cross-section L/S annualized Sharpe (Day 13) | > 0 | **−4.25** | FAIL (independent confirmation) |

The Wilcoxon p-value of 0.9904 is not a "marginal fail" — it is an emphatic statement that cross-coin median IC is, if anything, *positive* (= signal works in OPPOSITE direction).

---

## 2. Why this is a real finding (not noise)

- BTC IC=−0.293 (p=7e−12) on the same window — strong, significant, mechanism intact at the original locus
- ETH IC=−0.179 (p=4e−05) — also significant negative
- 9 coins have **statistically significant** positive IC at p<0.05 (RAVE, ORDI, 币安人生, XRP, ZEC, SIREN, SOL, ARIA, HYPE) — these are not noise, they're robustly *opposite-sign* relationships
- Coherent pattern: large/established coins (BTC, ETH) have negative IC; alts/memes (RAVE +0.35, ORDI +0.29) have positive IC

The economic reading: top-trader long/short positioning is informational on BTC/ETH (mean-reverts — top traders are crowd-followed → fade them) but predictive in the *same* direction on alt/memes (top traders carry information → trade with them).

---

## 3. Decision tree at this gate

| Option | Action | Per CLAUDE.md |
|--------|--------|--------------|
| A | Continue to Day 17-18 absorption gate anyway | NOT allowed — Day 14 trigger fires before Day 17-18 even runs |
| B | "Debug 1회" allowance | NOT allowed — debug only available for Day 1 Q1 (CLAUDE.md row 5) |
| C | Universe shrink (top 10 large-cap) | NOT explicitly allowed at Day 14, but CLAUDE.md §2.3 trigger 3 allows shrink at Day 4 only |
| D | Pivot to single-coin BTC writeup | Out of scope — CLAUDE.md is an academic-grade cross-coin extension; pivot requires user decision |
| E | **ABANDONED** | Default per §3.2 trigger 1 |

Default mechanical action: **E — ABANDONED**. Logged in `ABANDONED.md`.

---

## 4. Self-strategy attempt → 48h-kill-gate (Karpathy + harness rule 6)

| (a) no solution → kill | (b) solution exists but loses purpose → kill | (c) solution + 48h verifiable → adopt |
|---|---|---|
| ❌ — pivot to BTC-only is *technically* possible | ✅ — pivoting away from cross-coin extension defeats the entire reframe rationale (Path 1 polonged this exact concern; Path 2 reframe was specifically to make a cross-coin claim) | ❌ — even if user authorises pivot, validating new claim ≠ 48h |

**Decision**: option (a) ABANDONED. Do **not** quietly pivot — it would be drift (the project re-defines itself to survive its own failure, which is precisely the meta-harness drift-watchdog rule violation).

---

## 5. What was checked NOT to do (drift-watchdog Rule 21-26)

- **Did not** silently flip the sign convention to make Sharpe positive (would convert legit negative finding into spurious positive — same trap as a sign-bug confirmation bias)
- **Did not** drop the alt coins to make the majority pass — that's universe-shrink not authorised at Day 14
- **Did not** retry with different signal parameters until something passes — that's hypothesis fishing
- **Did not** invoke "debug 1회" on Layer-A — that allowance is reserved for Day 1 Q1 (the only stated reproducer)
- **Did not** continue to Day 17-18 ignoring Layer-A FAIL — CLAUDE.md is explicit Day 14 fires before Day 17-18

---

## 6. Comparison with portfolio twin-freeze pattern (Bayesian prior 4/9)

Per CLAUDE.md L5 + meta-harness audit `2026-05-03-portfolio-twin-freeze`:
- Prior to launch: 4/9 (44%) of portfolio repos had ended in frozen-two-layer outcome
- This project's escape mechanism (3 listed): event-driven natural fit, n adequate, baseline-外 component
- Even with these escapes, the project failed at an *earlier* gate than the absorption gate

Updated portfolio Bayesian prior:
- 4 frozen-two-layer + 1 ABANDONED-at-mid-checkpoint = 5/10 = 50% non-success
- Specifically for "cross-coin extension of single-asset signal" hypothesis class: 1/1 (100%) ABANDONED so far

This is itself a portfolio-level finding. Subsequent crypto cross-coin proposals should pre-register the per-symbol sign-majority test BEFORE building any panel infrastructure, to fail-fast at Day 4 (not Day 14).

---

## 7. Spend ledger at abandonment

| Phase | OpenRouter spend |
|-------|------------------|
| Phase 0 | $0.00 |
| Phase 1 (through Day 14) | $0.00 |
| Total | **$0.00 of $20 cap** |

LLM-free overnight: numeric stack (CCXT + httpx + scipy + statsmodels) was sufficient to reach the abandon decision. No tokens spent, no buffer consumed.

---

## 8. Carry-forward research artifacts

Even though the project is abandoned, the following artifacts are preserved + re-usable:
- `data/parquet/baseline_panel.parquet` — 14,092-row 6-factor crypto cross-section panel (re-usable for any other crypto cross-section research, Day 5 work)
- `data/parquet/lt1_panel.parquet` — joined panel with signal_gated (10,232 rows × 15 cols)
- `data/parquet/xs_returns.parquet` — Day 13 cross-section L/S returns
- `data/parquet/ls_top_pos_*_1h_30d.parquet` × 20 — per-symbol 30d × 1h Binance Top Trader LS Position Ratio (preserves a snapshot for any future replication)
- `data/parquet/perp_*_1h_30d.parquet` × 20 — per-symbol 30d × 1h Binance USDM perp klines

The data infrastructure (CCXT fetchers + atomic_io + manifest layer + scripts) can be reused for any future crypto cross-section research. The negative finding does NOT invalidate the data layer.

---

## 9. Notification + handoff

Per CLAUDE.md §6 (a) "abandon trigger fire", user notification is **required**. This audit + `ABANDONED.md` constitute the notification artefact. Next session: do NOT auto-resume Phase 1; await user direction on pivot vs full close.

---

*Audit closed 2026-05-03 — overnight autonomous run halted at Phase 1 Day 14 abandon trigger.*
