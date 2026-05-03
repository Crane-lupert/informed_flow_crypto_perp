"""Local parquet cache lifted from personal_bot_crypto research/data_cache.

Three parquets are mirrored to data/parquet/ for Q1 BTC IC reproduction:
  - ls_top_pos_BTC_USDT_1h_30d.parquet
  - perp_BTC_USDT_1h_365d.parquet
  - dominance_365d.parquet

Future cross-coin extension (Day 2-3) will populate top-20 perp + LS
ratio caches under the same directory.
"""
