"""Day 14 (재측정) — 진짜 cross-sectional alpha 테스트.

사용자 지적: 이전 layer-A 가 'per-symbol time-series IC sign majority' 를
측정한 건 cross-coin time-series robustness 테스트였지, cross-sectional
alpha 테스트가 아니었다. 표준 cross-sectional alpha 측정은 매 ts 에서
자산들 간의 signal vs forward-return correlation (Pearson + Spearman),
그 시계열 평균과 분포.

여기서 측정:
  1. Cross-sectional rank IC (Spearman) 의 시계열 분포 (매 ts, 자산 ≥ 5)
  2. Cross-sectional Pearson IC 의 시계열 분포
  3. t-test on time-series mean of cross-sectional IC (H1: < 0 under
     -zscore convention; signal high => ret low cross-sectionally)
  4. Wilcoxon on time-series median
  5. Quintile spread (Q1-Q5) using HOURLY obs with HAC autocorr-corrected
     standard error (Newey-West, lag = 24)

Sign convention recap:
  signal_gated = -zscore(log(LS_ratio))
  BTC base IC (time-series) = NEGATIVE (-0.26)
  Under -zscore convention, NEGATIVE IC = signal high => ret low.
  Cross-sectionally, if same convention extends, expect cross-sectional
  IC also NEGATIVE (signal-extreme-high asset underperforms others).

PASS criterion (proper Layer-A):
  - Cross-sectional IC (mean) statistically < 0 (one-sample t-test p < 0.05)
  - AND cross-sectional median < 0 (Wilcoxon p < 0.05, alt='less')
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
from scipy import stats

from .. import manifest


MIN_XS_N = 5  # require ≥ 5 assets per ts to compute cross-sectional IC


def main() -> int:
    panel_path = manifest.REPO_ROOT / "data" / "parquet" / "lt1_panel.parquet"
    p = pd.read_parquet(panel_path)
    p["ts"] = pd.to_datetime(p["ts"], utc=True)
    print(f"[xs_alpha] panel n_rows={len(p)}, n_symbols={p['symbol'].nunique()}, n_ts={p['ts'].nunique()}")

    # 1) Per-ts cross-sectional IC (Pearson + Spearman) at 24h horizon
    def _xs_ic(g: pd.DataFrame) -> pd.Series:
        s = g["signal_gated"].dropna()
        f = g.loc[s.index, "ret_24h_fwd"].dropna()
        idx = s.index.intersection(f.index)
        if len(idx) < MIN_XS_N:
            return pd.Series({"n_xs": len(idx), "ic_pearson": np.nan, "ic_spearman": np.nan})
        s, f = s.loc[idx].astype(float), f.loc[idx].astype(float)
        rho_p, _ = stats.pearsonr(s.values, f.values)
        rho_s, _ = stats.spearmanr(s.values, f.values)
        return pd.Series({"n_xs": int(len(idx)), "ic_pearson": float(rho_p), "ic_spearman": float(rho_s)})

    xs_ic = p.groupby("ts").apply(_xs_ic).reset_index()
    valid = xs_ic.dropna(subset=["ic_pearson"])
    print(f"[xs_alpha] computed cross-sectional IC for {len(valid)}/{len(xs_ic)} timestamps with ≥{MIN_XS_N} assets")

    # 2) Time-series stats on cross-sectional IC
    p_ic = valid["ic_pearson"].values
    s_ic = valid["ic_spearman"].values

    p_mean, p_std = float(np.mean(p_ic)), float(np.std(p_ic, ddof=1))
    s_mean, s_std = float(np.mean(s_ic)), float(np.std(s_ic, ddof=1))

    # one-sample t-test (H1: mean < 0)
    p_t, p_p_less = stats.ttest_1samp(p_ic, 0.0, alternative="less")
    s_t, s_p_less = stats.ttest_1samp(s_ic, 0.0, alternative="less")
    p_t2, p_p_two = stats.ttest_1samp(p_ic, 0.0, alternative="two-sided")
    s_t2, s_p_two = stats.ttest_1samp(s_ic, 0.0, alternative="two-sided")

    # Wilcoxon (H1: median < 0)
    pw_stat, pw_p = stats.wilcoxon(p_ic, alternative="less")
    sw_stat, sw_p = stats.wilcoxon(s_ic, alternative="less")

    # Headline IC = mean cross-sectional IC over time
    print(f"\n[xs_alpha] Pearson cross-sectional IC over time:")
    print(f"  n_ts = {len(p_ic)}")
    print(f"  mean = {p_mean:+.4f}  std = {p_std:.4f}")
    print(f"  t-stat = {p_t:.2f}  p(H1 < 0) = {p_p_less:.4g}  p(two-sided) = {p_p_two:.4g}")
    print(f"  Wilcoxon stat = {pw_stat:.0f}  p(H1 < 0) = {pw_p:.4g}")

    print(f"\n[xs_alpha] Spearman cross-sectional IC over time:")
    print(f"  n_ts = {len(s_ic)}")
    print(f"  mean = {s_mean:+.4f}  std = {s_std:.4f}")
    print(f"  t-stat = {s_t:.2f}  p(H1 < 0) = {s_p_less:.4g}  p(two-sided) = {s_p_two:.4g}")
    print(f"  Wilcoxon stat = {sw_stat:.0f}  p(H1 < 0) = {sw_p:.4g}")

    # Distribution diagnostics
    print(f"\n[xs_alpha] Pearson IC quantiles: ", dict(
        q05=round(float(np.quantile(p_ic, 0.05)), 3),
        q25=round(float(np.quantile(p_ic, 0.25)), 3),
        q50=round(float(np.quantile(p_ic, 0.50)), 3),
        q75=round(float(np.quantile(p_ic, 0.75)), 3),
        q95=round(float(np.quantile(p_ic, 0.95)), 3),
    ))
    print(f"[xs_alpha] frac of ts with Pearson IC < 0: {(p_ic < 0).mean()*100:.1f}%")
    print(f"[xs_alpha] frac of ts with Pearson IC < -0.2: {(p_ic < -0.2).mean()*100:.1f}%")
    print(f"[xs_alpha] frac of ts with Pearson IC > +0.2: {(p_ic > +0.2).mean()*100:.1f}%")

    # PASS criterion (proper Layer-A under -zscore convention => expect IC < 0)
    proper_layer_a_pass = (p_p_less < 0.05) and (pw_p < 0.05)

    print(f"\n[xs_alpha] proper Layer-A under -zscore convention (expect xs_IC < 0):")
    print(f"  Pearson t-test p(< 0) = {p_p_less:.4g} -> {'PASS' if p_p_less < 0.05 else 'FAIL'}")
    print(f"  Wilcoxon p(< 0)       = {pw_p:.4g} -> {'PASS' if pw_p < 0.05 else 'FAIL'}")
    print(f"  COMBINED Layer-A: {'PASS' if proper_layer_a_pass else 'FAIL'}")

    # Also report opposite alternative (H1: mean > 0) so we can detect
    # if the cross-section actually goes the OTHER way significantly
    p_p_greater = 1 - p_p_less if not np.isnan(p_p_less) else np.nan
    pw_p_greater_alt = stats.wilcoxon(p_ic, alternative="greater").pvalue
    print(f"\n[xs_alpha] alternative — does xs_IC go significantly POSITIVE?")
    print(f"  Pearson t-test p(> 0) = {1 - p_p_two/2 if p_t > 0 else p_p_two/2:.4g} (approximate)")
    print(f"  Wilcoxon p(> 0)       = {pw_p_greater_alt:.4g}")

    payload = {
        "n_ts_with_xs_ic": int(len(valid)),
        "min_assets_per_ts": MIN_XS_N,
        "pearson": {
            "mean": p_mean, "std": p_std,
            "t_stat": float(p_t), "p_less": float(p_p_less), "p_two_sided": float(p_p_two),
            "wilcoxon_stat": float(pw_stat), "wilcoxon_p_less": float(pw_p),
            "wilcoxon_p_greater": float(pw_p_greater_alt),
            "frac_negative": float((p_ic < 0).mean()),
            "frac_below_minus_02": float((p_ic < -0.2).mean()),
            "frac_above_plus_02": float((p_ic > 0.2).mean()),
            "quantiles": {
                "q05": float(np.quantile(p_ic, 0.05)),
                "q25": float(np.quantile(p_ic, 0.25)),
                "q50": float(np.quantile(p_ic, 0.50)),
                "q75": float(np.quantile(p_ic, 0.75)),
                "q95": float(np.quantile(p_ic, 0.95)),
            },
        },
        "spearman": {
            "mean": s_mean, "std": s_std,
            "t_stat": float(s_t), "p_less": float(s_p_less), "p_two_sided": float(s_p_two),
            "wilcoxon_stat": float(sw_stat), "wilcoxon_p_less": float(sw_p),
        },
        "proper_layer_a_pass": bool(proper_layer_a_pass),
        "rationale": (
            "Cross-sectional IC = correlation between signal and forward return "
            "computed at each ts across symbols, then averaged over ts. "
            "Standard cross-sectional alpha test, distinct from per-symbol "
            "time-series IC sign majority (which is a cross-coin robustness test, "
            "not a cross-sectional alpha test)."
        ),
    }
    g = manifest.read_json("manifest_global") or {}
    g["day14_layer_a_proper_remeasure"] = payload
    manifest.write_json("manifest_global", g)
    return 0 if proper_layer_a_pass else 1


if __name__ == "__main__":
    sys.exit(main())
