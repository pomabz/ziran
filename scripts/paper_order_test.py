#!/usr/bin/env python
"""paper 订单回路测试: 提交 1 股远低于市价的限价买单 -> 等 ACCEPTED -> 取消。

验证执行链路端到端:
  submit_order -> Alpaca REST -> TradeUpdate WS -> OrderAccepted -> cancel -> OrderCanceled
不产生成交/持仓(限价远低于市价, 不会成交)。

用法:
    python scripts/paper_order_test.py --env dev --symbol AAPL --price 1.00 --run-secs 60
"""
from __future__ import annotations

import argparse
import sys
import threading
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nautilus_trader.common.config import InstrumentProviderConfig
from nautilus_trader.config import LoggingConfig
from nautilus_trader.live.config import TradingNodeConfig
from nautilus_trader.live.node import TradingNode
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.enums import OrderStatus
from nautilus_trader.model.enums import TimeInForce
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.objects import Price
from nautilus_trader.model.objects import Quantity
from nautilus_trader.trading.strategy import Strategy
from nautilus_trader.trading.strategy import StrategyConfig

from nautilus_alpaca import ALPACA
from nautilus_alpaca import AlpacaExecClientConfig
from nautilus_alpaca import AlpacaLiveExecClientFactory

from ziran.keys import load_credentials


class OrderTestConfig(StrategyConfig, frozen=True):
    instrument_id: InstrumentId
    limit_price: Decimal


class OrderTest(Strategy):
    """启动即挂单, 收到 ACCEPTED 后取消, 全程打日志。"""

    def __init__(self, config: OrderTestConfig) -> None:
        super().__init__(config)
        self._submitted = False

    def on_start(self) -> None:
        # 自清理: 取消该标的的存量挂单(上次崩溃/遗留的单子), 保证测试幂等
        for order in self.cache.orders(instrument_id=self.config.instrument_id):
            if order.status in (OrderStatus.SUBMITTED, OrderStatus.ACCEPTED):
                self.log.info(f"清理遗留挂单: {order.client_order_id}")
                self.cancel_order(order)
        instrument = self.cache.instrument(self.config.instrument_id)
        if instrument is None:
            self.log.error(f"无 instrument: {self.config.instrument_id}")
            return
        order = self.order_factory.limit(
            instrument_id=self.config.instrument_id,
            order_side=OrderSide.BUY,
            quantity=Quantity(1, instrument.size_precision),
            price=Price(self.config.limit_price, instrument.price_precision),
            time_in_force=TimeInForce.DAY,
        )
        self.submit_order(order)
        self._submitted = True
        self.log.info(f"已提交测试限价单: {order}")

    def on_order_accepted(self, event) -> None:
        order = self.cache.order(event.client_order_id)
        if order is None:
            self.log.error(f"缓存中找不到订单: {event.client_order_id}")
            return
        self.log.info(f"订单被接受: {order.client_order_id} -> 现在取消")
        self.cancel_order(order)

    def on_order_canceled(self, event) -> None:
        self.log.info(f"订单已取消: {event.client_order_id} -> 执行回路验证完成")

    def on_order_rejected(self, event) -> None:
        self.log.error(f"订单被拒: {event}")

    def on_order_denied(self, event) -> None:
        self.log.error(f"订单被拒(风控): {event}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Alpaca paper 订单回路测试")
    parser.add_argument("--env", default="dev")
    parser.add_argument("--allow-live", action="store_true")
    parser.add_argument("--symbol", default="AAPL")
    parser.add_argument("--price", type=float, default=1.00,
                        help="限价(远低于市价, 保证不成交)")
    parser.add_argument("--run-secs", type=int, default=60,
                        help="自动运行秒数(0=一直运行)")
    args = parser.parse_args()

    creds = load_credentials(args.env, allow_live=args.allow_live)
    print(f"凭据: {creds}")
    if not creds.paper:
        print("!!! 注意: 这是实盘账户, 订单会真实提交 !!!")

    instrument_id = InstrumentId.from_str(f"{args.symbol.upper()}.ALPACA")
    provider = InstrumentProviderConfig(load_ids=frozenset([instrument_id]))

    config = TradingNodeConfig(
        logging=LoggingConfig(log_level="INFO", log_directory="out/logs"),
        data_clients={},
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
    node.add_exec_client_factory(ALPACA, AlpacaLiveExecClientFactory)
    node.build()
    node.trader.add_strategy(
        OrderTest(
            OrderTestConfig(
                instrument_id=instrument_id,
                limit_price=Decimal(str(args.price)),
            ),
        ),
    )

    if args.run_secs > 0:
        threading.Timer(args.run_secs, node.stop).start()
        print(f"{args.run_secs} 秒后自动停止...")

    try:
        node.run()
    except KeyboardInterrupt:
        print("\n收到 Ctrl+C, 正在关闭...")
    finally:
        node.dispose()
        print("已关闭")


if __name__ == "__main__":
    main()
