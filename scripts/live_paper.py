#!/usr/bin/env python
"""连接 Alpaca paper, 用 EMA 交叉策略实盘(paper)跑 1m bars。

默认 paper 环境(dev/bo/prod), 实盘(real)必须显式 --allow-live。
指定 --run-secs N 可自动运行 N 秒后停止(用于验证)。

用法:
    python scripts/live_paper.py --env dev --symbols AAPL --qty 1 --run-secs 90
"""
from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nautilus_trader.common.config import InstrumentProviderConfig
from nautilus_trader.config import LoggingConfig
from nautilus_trader.live.config import TradingNodeConfig
from nautilus_trader.live.node import TradingNode
from nautilus_trader.model.identifiers import InstrumentId

from nautilus_alpaca import ALPACA
from nautilus_alpaca import AlpacaDataClientConfig
from nautilus_alpaca import AlpacaExecClientConfig
from nautilus_alpaca import AlpacaLiveDataClientFactory
from nautilus_alpaca import AlpacaLiveExecClientFactory

from ziran.keys import load_credentials
from ziran.strategies.ema_cross import EmaCross
from ziran.strategies.ema_cross import EmaCrossConfig


def main() -> None:
    parser = argparse.ArgumentParser(description="Alpaca paper 实盘(EMA 交叉)")
    parser.add_argument("--env", default="dev", help="密钥环境: dev/bo/prod/real")
    parser.add_argument("--allow-live", action="store_true", help="允许加载实盘环境(real)")
    parser.add_argument("--symbols", default="AAPL", help="逗号分隔的标的列表")
    parser.add_argument("--fast", type=int, default=21)
    parser.add_argument("--slow", type=int, default=55)
    parser.add_argument("--qty", type=float, default=1.0)
    parser.add_argument("--run-secs", type=int, default=0,
                        help="自动运行秒数(0=一直运行, Ctrl+C 停止)")
    args = parser.parse_args()

    creds = load_credentials(args.env, allow_live=args.allow_live)
    print(f"凭据: {creds}")
    if not creds.paper:
        print("!!! 注意: 这是实盘账户, 订单会真实成交 !!!")

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    instrument_ids = frozenset(InstrumentId.from_str(f"{s}.ALPACA") for s in symbols)
    provider = InstrumentProviderConfig(load_ids=instrument_ids)

    config = TradingNodeConfig(
        logging=LoggingConfig(log_level="INFO", log_directory="out/logs"),
        data_clients={
            ALPACA: AlpacaDataClientConfig(
                api_key=creds.api_key,
                api_secret=creds.api_secret,
                paper=creds.paper,
                instrument_provider=provider,
                use_crypto_stream=False,  # MVP 只做美股, 省资源
            ),
        },
        exec_clients={
            ALPACA: AlpacaExecClientConfig(
                api_key=creds.api_key,
                api_secret=creds.api_secret,
                paper=creds.paper,
                instrument_provider=provider,
            ),
        },
        strategies=[],
    )

    node = TradingNode(config=config)
    node.add_data_client_factory(ALPACA, AlpacaLiveDataClientFactory)
    node.add_exec_client_factory(ALPACA, AlpacaLiveExecClientFactory)
    node.build()

    for instrument_id in instrument_ids:
        node.trader.add_strategy(
            EmaCross(
                EmaCrossConfig(
                    instrument_id=instrument_id,
                    fast_period=args.fast,
                    slow_period=args.slow,
                    qty=str(args.qty),
                ),
            ),
        )

    # 自动停止(验证用)
    if args.run_secs > 0:
        timer = threading.Timer(args.run_secs, node.stop)
        timer.daemon = True
        timer.start()
        print(f"{args.run_secs} 秒后自动停止...")

    try:
        print("节点启动, 连接 Alpaca paper... (Ctrl+C 停止)")
        node.run()
    except KeyboardInterrupt:
        print("\n收到 Ctrl+C, 正在关闭...")
    finally:
        node.dispose()
        print("已关闭")


if __name__ == "__main__":
    main()
