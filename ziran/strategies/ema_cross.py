"""EMA 交叉策略(1m bar, 美股单标的)。

规则:
  - 快 EMA 上穿慢 EMA 且当前无仓位 -> 市价买入 1 股(可配)
  - 快 EMA 下穿慢 EMA 且有仓位   -> 市价平仓
  - 单仓、TIF=DAY, 最小可用 MVP 示例
"""
from __future__ import annotations

from decimal import Decimal

from nautilus_trader.indicators import ExponentialMovingAverage
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.data import Bar
from nautilus_trader.model.data import BarType
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.enums import TimeInForce
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.objects import Quantity
from nautilus_trader.trading.strategy import Strategy
from nautilus_trader.trading.strategy import StrategyConfig

# Alpaca 1m bar 的 bar type 后缀(LAST 聚合 + EXTERNAL spec, 与 adapter 一致)
BARS_SUFFIX = "1-MINUTE-LAST-EXTERNAL"


class EmaCrossConfig(StrategyConfig, frozen=True):
    instrument_id: InstrumentId
    fast_period: int = 21
    slow_period: int = 55
    qty: Decimal = Decimal("1")


class EmaCross(Strategy):
    def __init__(self, config: EmaCrossConfig) -> None:
        super().__init__(config)
        self._fast = ExponentialMovingAverage(config.fast_period)
        self._slow = ExponentialMovingAverage(config.slow_period)
        self._prev_fast: float | None = None
        self._prev_slow: float | None = None

    # ── 生命周期 ─────────────────────────────────────────────────────────

    def on_start(self) -> None:
        self.subscribe_bars(BarType.from_str(f"{self.config.instrument_id}-{BARS_SUFFIX}"))
        # 打印账户信息便于确认连接成功(paper/实盘余额)
        try:
            for account in self.cache.accounts():
                balances = [b for b in account.balances() if b.currency == USD]
                self.log.info(f"账户 {account.id} 余额: {balances}")
        except Exception as e:  # noqa: BLE001 - 账户信息只是诊断输出, 不阻塞
            self.log.warning(f"读取账户信息失败: {e}")
        self.log.info(f"策略启动: {self.config.instrument_id} "
                      f"EMA({self.config.fast_period}/{self.config.slow_period}) "
                      f"qty={self.config.qty}")

    def on_stop(self) -> None:
        self.log.info(f"策略停止: {self.config.instrument_id}")

    # ── 信号 ─────────────────────────────────────────────────────────────

    def on_bar(self, bar: Bar) -> None:
        if bar.bar_type.instrument_id != self.config.instrument_id:
            return
        self._fast.update_raw(bar.close.as_double())
        self._slow.update_raw(bar.close.as_double())
        if not (self._fast.initialized and self._slow.initialized):
            return
        fast = self._fast.value
        slow = self._slow.value
        if self._prev_fast is None:
            self._prev_fast, self._prev_slow = fast, slow
            return

        positions = self.cache.positions(instrument_id=self.config.instrument_id)
        position = positions[0] if positions else None
        has_position = position is not None and position.is_open

        # 金叉: 快线上穿慢线, 且当前无仓 -> 买入
        if self._prev_fast <= self._prev_slow and fast > slow and not has_position:
            self._market(OrderSide.BUY, Quantity(Decimal(str(self.config.qty)), self._precision()))
            self.log.info(f"金叉信号 -> 买入 {self.config.instrument_id}")
        # 死叉: 快线下穿慢线, 且有仓 -> 平仓
        elif self._prev_fast >= self._prev_slow and fast < slow and has_position:
            close_side = OrderSide.SELL if position.is_long else OrderSide.BUY
            self._market(close_side, position.quantity)
            self.log.info(f"死叉信号 -> 平仓 {self.config.instrument_id}")

        self._prev_fast, self._prev_slow = fast, slow

    # ── 工具 ─────────────────────────────────────────────────────────────

    def _precision(self) -> int:
        instrument = self.cache.instrument(self.config.instrument_id)
        return instrument.size_precision if instrument is not None else 0

    def _market(self, side: OrderSide, quantity: Quantity) -> None:
        instrument = self.cache.instrument(self.config.instrument_id)
        if instrument is None:
            self.log.error(f"无 instrument: {self.config.instrument_id}")
            return
        order = self.order_factory.market(
            instrument_id=self.config.instrument_id,
            order_side=side,
            quantity=quantity,
            time_in_force=TimeInForce.DAY,
        )
        self.submit_order(order)
