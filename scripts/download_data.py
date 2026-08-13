#!/usr/bin/env python
"""下载 Alpaca 历史 1m bars -> out/catalog (ParquetDataCatalog), 供回测使用。

用法:
    python scripts/download_data.py --env dev --symbols AAPL,MSFT,SPY --days 21
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nautilus_trader.persistence.catalog import ParquetDataCatalog

from nautilus_alpaca import AlpacaHistoricalDataLoader

from ziran.keys import load_credentials

BARS_SUFFIX = "1-MINUTE-LAST-EXTERNAL"


def main() -> None:
    parser = argparse.ArgumentParser(description="下载 Alpaca 历史 1m bars")
    parser.add_argument("--env", default="dev", help="密钥环境: dev/bo/prod/real")
    parser.add_argument("--symbols", default="AAPL,MSFT,SPY", help="逗号分隔的标的列表")
    parser.add_argument("--days", type=int, default=21, help="回溯天数(自然日)")
    parser.add_argument("--out", default="out/catalog", help="catalog 输出目录")
    args = parser.parse_args()

    creds = load_credentials(args.env)
    print(f"凭据: {creds}")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = ParquetDataCatalog(out_dir)

    loader = AlpacaHistoricalDataLoader.from_env(
        paper=creds.paper,
        api_key=creds.api_key,
        api_secret=creds.api_secret,
    )

    end = datetime.now(timezone.utc)
    start = end - timedelta(days=args.days)
    print(f"区间: {start.isoformat()} -> {end.isoformat()}")

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    for symbol in symbols:
        instrument_id = f"{symbol}.ALPACA"
        # 下载并写入 instrument 元数据(回测必需)
        instrument = loader.instrument_sync(instrument_id)
        catalog.write_data([instrument])
        # 下载并写入 1m bars
        bars = loader.bars_sync(
            f"{instrument_id}-{BARS_SUFFIX}",
            start=start,
            end=end,
        )
        catalog.write_data(bars)
        n = len(bars)
        first = bars[0].ts_init if n else None
        last = bars[-1].ts_init if n else None
        print(f"{symbol}: {n} bars | {first} -> {last}")

    print(f"完成, catalog: {out_dir.resolve()}")


if __name__ == "__main__":
    main()
