"""Streamlit 5-page MVP dashboard for informed_flow_crypto_perp.

Run:
    streamlit run src/informed_flow_crypto_perp/streamlit_app.py

Reads from data/parquet/lt1_panel.parquet + manifest_global.json.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st
from scipy import stats

from informed_flow_crypto_perp import manifest

st.set_page_config(
    page_title="informed_flow_crypto_perp",
    page_icon=None,
    layout="wide",
)


@st.cache_data(show_spinner=False)
def _load_panel() -> pd.DataFrame:
    p = pd.read_parquet(manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet")
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    return p


@st.cache_data(show_spinner=False)
def _load_global() -> dict:
    return manifest.read_json("manifest_global") or {}


def _ls_returns(panel: pd.DataFrame, target_col: str, n_q: int = 5) -> pd.Series:
    p = panel.copy()
    if "ts" not in p.columns:
        p = p.reset_index()

    def _assign_q(g):
        s = g["signal_gated"].dropna()
        out = pd.Series(np.nan, index=g.index, dtype=float)
        if len(s) >= n_q:
            q = pd.qcut(s.rank(method="first"), n_q, labels=False) + 1
            out.loc[s.index] = q.astype(float).values
        return out

    p["q"] = p.groupby("ts", group_keys=False, sort=False).apply(_assign_q)
    daily_ls = (
        p.dropna(subset=["q", target_col])
        .groupby(["ts", "q"])[target_col].mean()
        .unstack("q")
    )
    if n_q not in daily_ls.columns or 1 not in daily_ls.columns:
        return pd.Series(dtype=float)
    s = (daily_ls[n_q] - daily_ls[1]).dropna()
    s.index = pd.to_datetime(s.index, utc=True)
    return s


# ─────── Sidebar ───────
st.sidebar.title("informed_flow_crypto_perp")
st.sidebar.markdown(
    "Public research artifact — cross-coin extension of personal_bot_crypto's `ls_ratio_gated` signal."
)
page = st.sidebar.radio(
    "Page",
    [
        "1. Headline & status",
        "2. Cross-sectional IC distribution",
        "3. Cohort decomposition",
        "4. Walk-forward + rigor pass",
        "5. Sign convention explainer",
    ],
)
st.sidebar.markdown("---")
st.sidebar.caption(
    "Data: Binance USDM perp 30d × 1h, 20 coins, 10,232 bar-coin rows."
    " LLM spend: $0.00 of $20."
)

g = _load_global()
panel = _load_panel()


# ───────────────────────────────────── Page 1
if page.startswith("1"):
    st.title("Phase 1 LAYER A LOCKED")
    st.caption(f"Phase: `{g.get('phase', '?')}`  ·  locked at `{g.get('locked_at', '?')}`  ·  data updated `{g.get('_updated_at', '?')}`")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Headline horizon", "1h")
    col2.metric("L/S Sharpe (annualized)", f"+{g.get('headline_sharpe', 0):.2f}")
    col3.metric("Block-null p", f"{g.get('headline_block_null_p', 0):.3f}")
    col4.metric("Walk-forward folds", g.get("headline_walk_forward", "?"))

    st.markdown("---")
    st.subheader("Multi-horizon rigor pass summary")

    mh = g.get("day19_rigor_pass_multi_horizon", {})
    if mh:
        rows = []
        for h, r in mh.items():
            rows.append({
                "horizon": h,
                "L/S Sharpe (annualized)": round(r["ls_sharpe_annualized"], 2),
                "NW HAC t": round(r["newey_west"]["t_hac"], 2),
                "NW HAC p": round(r["newey_west"]["p_hac"], 4),
                "Block-null p": round(r["block_null"]["block_p_one_sided_geq"], 4),
                "WF positive folds": f"{r['walk_forward'].get('n_positive', 0)} / 4",
                "Block-null PASS": "✓" if r["block_null_pass_5pct"] else "✗",
                "WF PASS (≥3/4)": "✓" if r["wf_pass_3of4"] else "✗",
            })
        st.dataframe(pd.DataFrame(rows).set_index("horizon"), use_container_width=True)

    st.markdown("---")
    st.subheader("Headline economic claim")
    st.markdown(
        """
        **Top-trader long/short positioning carries two distinct alpha sources separable by cohort.**

        - **Large-cap (BTC, ETH, SOL, BNB, XRP)** — top traders are informed; trade WITH them on each coin's time series (FOLLOW).
        - **Mid-cap (15 alts/memes)** — top traders are uninformed crowd; trade AGAINST them cross-sectionally (FADE).

        The cross-section sort over the full 20-coin universe expresses the mid-cap FADE alpha as
        a clean panel sort, achieving **Sharpe +7.92 at the 1-hour horizon** (block-null p=0.034,
        walk-forward 4/4 folds positive, deflated Sharpe ratio = 1.000).
        """
    )

    st.subheader("Spend ledger")
    col1, col2 = st.columns(2)
    col1.metric("OpenRouter spend total", "$0.00")
    col2.metric("Cap", "$20.00")
    st.caption("LLM-free numeric stack throughout — full $20 budget preserved.")


# ───────────────────────────────────── Page 2
elif page.startswith("2"):
    st.title("Cross-sectional rank IC distribution")
    st.caption("At each timestamp, compute Pearson correlation between signal_gated and ret_24h_fwd across the panel of 20 symbols. Plot the time-series of these per-ts cross-sectional ICs.")

    def _xs_ic(g):
        s = g["signal_gated"].dropna()
        f = g.loc[s.index, "ret_24h_fwd"].dropna()
        idx = s.index.intersection(f.index)
        if len(idx) < 5:
            return np.nan
        return float(stats.pearsonr(g.loc[idx, "signal_gated"].astype(float).values, g.loc[idx, "ret_24h_fwd"].astype(float).values)[0])

    xs_ic = panel.groupby("ts").apply(_xs_ic).dropna()
    st.metric("n timestamps with valid xs IC", len(xs_ic))

    col1, col2, col3 = st.columns(3)
    col1.metric("Mean xs IC", f"{xs_ic.mean():+.4f}")
    col2.metric("Median xs IC", f"{xs_ic.median():+.4f}")
    t_stat, _ = stats.ttest_1samp(xs_ic.values, 0.0)
    col3.metric("t-stat (vs 0)", f"{t_stat:+.2f}")

    st.subheader("Distribution histogram")
    hist_df = pd.DataFrame({"xs_pearson_ic": xs_ic.values})
    st.bar_chart(hist_df["xs_pearson_ic"].value_counts(bins=40).sort_index())

    st.subheader("Time series of cross-sectional IC")
    st.line_chart(xs_ic)

    st.subheader("Quantile summary")
    q = pd.Series({f"q{int(p*100):02d}": xs_ic.quantile(p) for p in [0.05, 0.25, 0.50, 0.75, 0.95]})
    st.dataframe(q.rename("xs_pearson_ic"), use_container_width=True)


# ───────────────────────────────────── Page 3
elif page.startswith("3"):
    st.title("Cohort decomposition — large-cap vs mid-cap")
    st.caption("Cross-sectional alpha is concentrated in mid-cap coins; large-cap alone is noise.")

    LARGE_CAP = {"BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "BNB/USDT:USDT", "XRP/USDT:USDT"}
    panel_lc = panel[panel["symbol"].isin(LARGE_CAP)].copy()
    panel_mc = panel[~panel["symbol"].isin(LARGE_CAP)].copy()

    st.subheader("Per-symbol time-series IC @ 24h horizon")
    rows = []
    for sym, sub in panel.groupby("symbol"):
        s = sub["signal_gated"].astype(float).values
        f = sub["ret_24h_fwd"].astype(float).values
        if len(s) < 30:
            continue
        r, p = stats.pearsonr(s, f)
        rows.append({
            "symbol": sym,
            "cohort": "large_cap" if sym in LARGE_CAP else "mid_cap",
            "n": len(s),
            "ts_ic_24h": float(r),
            "p_value": float(p),
            "sign": "FOLLOW (neg)" if r < 0 else "FADE (pos)",
        })
    ic_df = pd.DataFrame(rows).sort_values(["cohort", "ts_ic_24h"])
    st.dataframe(ic_df, use_container_width=True)

    st.subheader("Cohort summary")
    summary = (
        ic_df.groupby("cohort")["ts_ic_24h"]
        .agg(["count", "mean", "median", "min", "max"])
        .round(4)
    )
    st.dataframe(summary, use_container_width=True)

    st.subheader("Headline cross-sectional IC by cohort")
    cohort_summary = []
    for label, sub in [("large_cap (5)", panel_lc), ("mid_cap (15)", panel_mc), ("all 20", panel)]:
        def _xs_ic(g):
            sa = g["signal_gated"].dropna()
            fa = g.loc[sa.index, "ret_24h_fwd"].dropna()
            idx = sa.index.intersection(fa.index)
            if len(idx) < 3:
                return np.nan
            return float(stats.pearsonr(g.loc[idx, "signal_gated"].astype(float).values,
                                         g.loc[idx, "ret_24h_fwd"].astype(float).values)[0])
        s = sub.groupby("ts").apply(_xs_ic).dropna()
        if len(s) < 5:
            continue
        t, p_ = stats.ttest_1samp(s.values, 0.0, alternative="two-sided")
        cohort_summary.append({
            "cohort": label,
            "n_ts_with_xs_ic": int(len(s)),
            "xs_ic_mean": round(float(s.mean()), 4),
            "xs_ic_median": round(float(s.median()), 4),
            "t_stat": round(float(t), 2),
            "p_two_sided": f"{p_:.3g}",
            "verdict": "STRONG positive" if (p_ < 0.05 and float(s.mean()) > 0) else (
                "STRONG negative" if (p_ < 0.05 and float(s.mean()) < 0) else "noise"
            ),
        })
    st.dataframe(pd.DataFrame(cohort_summary), use_container_width=True)


# ───────────────────────────────────── Page 4
elif page.startswith("4"):
    st.title("Walk-forward + rigor pass")

    mh = g.get("day19_rigor_pass_multi_horizon", {})
    if not mh:
        st.warning("Multi-horizon rigor pass results not in manifest. Run rigor_pass_multi_horizon.py first.")
        st.stop()

    st.subheader("Walk-forward 4-fold by horizon")
    wf_rows = []
    for h, r in mh.items():
        wf = r.get("walk_forward", {}).get("folds", [])
        for f in wf:
            wf_rows.append({
                "horizon": h, "fold": f["fold"], "n_obs": f["n"],
                "Sharpe (annualized)": round(f.get("sharpe_annual", 0), 2),
                "sign": f["sign"], "ts_min": f.get("ts_min", "?"), "ts_max": f.get("ts_max", "?"),
            })
    st.dataframe(pd.DataFrame(wf_rows), use_container_width=True)

    st.subheader("Block-null permutation by horizon")
    bn_rows = []
    for h, r in mh.items():
        bn = r.get("block_null", {})
        bn_rows.append({
            "horizon": h, "block_hours": bn.get("block_hours"),
            "obs Sharpe": round(bn.get("obs_sharpe", 0), 2),
            "null mean": round(bn.get("null_mean", 0), 2),
            "null std": round(bn.get("null_std", 0), 2),
            "null p95": round(bn.get("null_p95", 0), 2),
            "p (one-sided ≥)": bn.get("block_p_one_sided_geq"),
            "PASS": "✓" if r.get("block_null_pass_5pct") else "✗",
        })
    st.dataframe(pd.DataFrame(bn_rows), use_container_width=True)

    st.subheader("Newey-West HAC by horizon")
    nw_rows = []
    for h, r in mh.items():
        nw = r.get("newey_west", {})
        nw_rows.append({
            "horizon": h, "n": nw.get("n"),
            "mean": nw.get("mean"),
            "se_HAC": nw.get("se_hac"),
            "t_HAC": round(nw.get("t_hac", 0), 2),
            "p_HAC": nw.get("p_hac"),
        })
    st.dataframe(pd.DataFrame(nw_rows), use_container_width=True)

    st.subheader("Deflated Sharpe Ratio (Bailey-LdP, N=3 horizon trials)")
    dsr = g.get("day19_dsr_multi_horizon", {})
    if dsr:
        dsr_rows = []
        for h, r in dsr.items():
            dsr_rows.append({
                "horizon": h, "T (sample)": r.get("T"),
                "Sharpe": round(r.get("sharpe_observed", 0), 2),
                "skew": round(r.get("skew", 0), 3),
                "kurtosis": round(r.get("pearson_kurtosis", 0), 2),
                "Sharpe_0 (null max)": round(r.get("sharpe_threshold_under_null", 0), 4),
                "DSR": round(r.get("deflated_sharpe_ratio", 0), 4),
                "verdict": "very strong" if r.get("deflated_sharpe_ratio", 0) > 0.99 else "strong" if r.get("deflated_sharpe_ratio", 0) > 0.95 else "marginal",
            })
        st.dataframe(pd.DataFrame(dsr_rows), use_container_width=True)


# ───────────────────────────────────── Page 5
elif page.startswith("5"):
    st.title("Sign convention explainer")

    st.markdown(
        """
        ## Signal definition

        ```python
        signal_gated = -zscore(log(LS_ratio), 24h, past-only)
                       where dominance_z > 0.5 (BTC dominance rising regime)
        ```

        - `LS_ratio = top_trader_long_USD / top_trader_short_USD` (Binance public API)
        - `zscore(log(LS), 24h)` = past-only 24-hour rolling normalisation of log positioning
        - Negative-z convention: signal is HIGH when LS is LOW (top traders very SHORT)
        - Dominance gate: only emit signal when BTC dominance is above its 30-day rolling mean by > 0.5σ

        ## Reading the sign of correlations

        | Sign of `corr(signal, fwd_ret)` | Economic reading |
        |---|---|
        | NEGATIVE (signal high → ret low) | Top traders **CORRECT**; trade WITH them — **FOLLOW** |
        | POSITIVE (signal high → ret high) | Top traders **WRONG**; trade AGAINST them — **FADE** |

        Within-coin BTC time-series IC: NEGATIVE (−0.29) → BTC top traders are FOLLOW.
        Within-coin RAVE time-series IC: POSITIVE (+0.35) → RAVE top traders are FADE.
        Cross-sectional IC across 20 coins: POSITIVE (+0.10) → cross-sectionally FADE the crowd.

        The sign of the cross-sectional IC is the **sign of the mid-cap FADE alpha** because the
        mid-cap cohort dominates the panel (15 of 20 coins) and the large-cap cohort has near-zero
        cross-sectional IC.

        ## Trading rules implied

        Two separate strategies, no overlap:

        ### Strategy A — BTC TS FOLLOW (single coin)
        - On BTC: long when top traders heavily long, short when top traders heavily short
        - Signal direction: `trade = -sign(signal)` = `sign(z(log(LS)))`
        - Source: original personal_bot_crypto promoted strategy, BTC-only

        ### Strategy B — mid-cap cross-section FADE (this paper)
        - At each ts, sort 15 mid-cap coins by signal value
        - LONG the 3 highest-signal coins (top traders most short → these will outperform)
        - SHORT the 3 lowest-signal coins (top traders most long → these will underperform)
        - Source: this repository's cross-coin extension

        Both strategies can be deployed simultaneously without correlation.
        """
    )

st.sidebar.markdown("---")
st.sidebar.markdown(
    "**Live-bot separation:** This is a public research artifact. The private trading bot "
    "(`personal_bot_crypto`, BTC-only live deployment) is unaffected. No live trading code is "
    "in this repository."
)
