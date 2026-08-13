#!/usr/bin/env python
"""用 out/catalog 的数据回测 EMA 交叉策略, 报告输出到 out/reports/。

用法:
    python scripts/backtest.py --catalog out/catalog --symbols AAPL,MSFT,SPY
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nautilus_trader.backtest.config import BacktestEngineConfig
from nautilus_trader.backtest.engine import BacktestEngine
from nautilus_trader.config import DataCatalogConfig
from nautilus_trader.config import LoggingConfig
from nautilus_trader.model.currencies import USD
from nautilus_trader.model.data import BarType
from nautilus_trader.model.enums import AccountType
from nautilus_trader.model.enums import OmsType
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.model.identifiers import Venue
from nautilus_trader.model.instruments import Equity
from nautilus_trader.model.objects import Money
from nautilus_trader.persistence.catalog import ParquetDataCatalog

from ziran.strategies.ema_cross import BARS_SUFFIX
from ziran.strategies.ema_cross import EmaCross
from ziran.strategies.ema_cross import EmaCrossConfig

CASH_START = 100_000.0  # 起始资金(USD)


def main() -> None:
    parser = argparse.ArgumentParser(description="回测 EMA 交叉策略")
    parser.add_argument("--catalog", default="out/catalog")
    parser.add_argument("--symbols", default="AAPL,MSFT,SPY")
    parser.add_argument("--fast", type=int, default=21)
    parser.add_argument("--slow", type=int, default=55)
    parser.add_argument("--qty", type=float, default=1.0)
    parser.add_argument("--out", default="out/reports")
    args = parser.parse_args()

    catalog = ParquetDataCatalog(Path(args.catalog))
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    engine = BacktestEngine(
        config=BacktestEngineConfig(
            catalogs=[DataCatalogConfig(path=str(Path(args.catalog)))],
            logging=LoggingConfig(log_level="WARN", log_directory="out/logs"),
            run_analysis=False,
        ),
    )
    try:
        symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
        engine.add_venue(
            Venue("ALPACA"),
            oms_type=OmsType.NETTING,
            account_type=AccountType.CASH,
            starting_balances=[Money(CASH_START, USD)],
        )
        for symbol in symbols:
            instrument_id = InstrumentId.from_str(f"{symbol}.ALPACA")
            instrument = catalog.instruments(
                instrument_type=Equity,
                instrument_ids=[str(instrument_id)],
            )[0]
            engine.add_instrument(instrument)
            bar_type = BarType.from_str(f"{instrument_id}-{BARS_SUFFIX}")
            bars = catalog.bars(bar_types=[str(bar_type)])
            engine.add_data(bars)
            engine.add_strategy(
                EmaCross(
                    EmaCrossConfig(
                        instrument_id=instrument_id,
                        fast_period=args.fast,
                        slow_period=args.slow,
                        qty=str(args.qty),
                    ),
                ),
            )
            print(f"{symbol}: {len(bars)} bars 已加载")

        print("开始回测...")
        engine.run()
        print("回测完成")

        # 报告: 成交明细 / 持仓 / 账户(资金曲线)
        fills = engine.trader.generate_order_fills_report()
        positions = engine.trader.generate_positions_report()
        account = engine.trader.generate_account_report(venue=Venue("ALPACA"))

        fills.to_csv(out_dir / "fills.tsv", sep="\t", index=False)
        positions.to_csv(out_dir / "positions.tsv", sep="\t", index=False)
        account.to_csv(out_dir / "account.tsv", sep="\t", index=False)

        print(f"\n成交笔数: {len(fills)}")
        if len(fills):
            print(f"成交额: {fills['side'].value_counts().to_dict()}")
        if len(positions) and "realized_pnl" in positions.columns:
            pnl = (
                positions["realized_pnl"]
                .astype(str)
                .str.replace(" USD", "", regex=False)
                .astype(float)
                .sum()
            )
            print(f"已实现盈亏(汇总): {pnl:.2f} USD")
        final_cash = account["free"] if "free" in account.columns else None
        if final_cash is not None and len(final_cash):
            print(f"期末可用现金: {float(final_cash.iloc[-1]):,.2f} USD")
        print(f"\n报告目录: {out_dir.resolve()}")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
