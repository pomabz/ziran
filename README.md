# ziran — NautilusTrader + Alpaca MVP

基于 [NautilusTrader](https://nautilustrader.io/) 的 Alpaca(美股)最小可用工程:
历史数据下载 -> ParquetDataCatalog -> 回测 -> paper 实盘连接/下单。

> 说明: 官方 nautilus_trader(1.231.0)已移除 Alpaca adapter, 本工程使用社区
> adapter [`nautilus-alpaca`](https://github.com/gmatrunich/nautilus-alpaca)
> (Apache-2.0, alpha 状态), 源码固定在 `external/nautilus-alpaca/`。

## 环境

- Python 3.12+ (venv 已建: `.venv/`, 依赖已装)
- Alpaca 密钥: 复用 `/home/pos/ws/keys/alpaca-api-key.{env}.json`
  - `dev` / `bo` / `prod` = paper 账户 (PK 前缀)
  - `real` = 实盘账户 (AK 前缀, 需 `--allow-live` 才允许加载)
  - 默认环境 `dev`, 可用 `ZIRAN_ALPACA_ENV` 覆盖

## 用法

```bash
# 1. 下载历史 1m bars 到 out/catalog (回测数据源)
.venv/bin/python scripts/download_data.py --env dev --symbols AAPL,MSFT,SPY --days 21

# 2. 回测 EMA 交叉策略(21/55), 报告输出 out/reports/
.venv/bin/python scripts/backtest.py --catalog out/catalog --symbols AAPL,MSFT,SPY

# 3. paper 实盘连接 + 策略运行(90 秒自动停止, 验证用)
.venv/bin/python scripts/live_paper.py --env dev --symbols AAPL --qty 1 --run-secs 90

# 4. 订单回路测试: 挂 1 股远低于市价的限价买单 -> ACCEPTED -> 取消(不成交)
#    启动时自动清理该标的遗留挂单, 可重复跑
.venv/bin/python scripts/paper_order_test.py --env dev --symbol AAPL --price 1.00

# 5. 一直运行(Ctrl+C 停止)
.venv/bin/python scripts/live_paper.py --env dev --symbols AAPL,MSFT --qty 1
```

## 验证结果(dev paper, 2026-08-13)

- 历史数据: AAPL 6064 / MSFT 5985 / SPY 5942 根 1m bar → out/catalog
- 回测 EMA(21/55): 302 笔成交, 已实现盈亏 +101.71 USD → out/reports/
- 实盘连接: Data/ExecClient Connected, 账户对账成功, 策略订阅 1m bars 正常
- 订单回路: submit -> OrderAccepted -> cancel -> OrderCanceled 全通, 退出码 0

## 对社区 adapter 的本地补丁(external/nautilus-alpaca/)

nautilus_trader 1.231 API 与 adapter 目标版本有差异, 打了 2 个补丁:

1. `execution.py _build_order_status_report`: 有 stop_price 的订单补
   `trigger_type=TriggerType.DEFAULT`(1.231 校验 trigger_type != NO_TRIGGER,
   否则启动对账崩溃 -> 策略永不启动)
2. `execution.py _connect`: provider 加载的 instrument 同步进 cache
   (exec-only 场景 cache.instrument() 查不到, 无法下单)

若更新 adapter 上游版本, 需重新检查这两个补丁是否还适用。

## 结构

```
ziran/
  keys.py            # Alpaca 凭据加载(复用 omni 密钥库, 防误触实盘)
  strategies/ema_cross.py   # EMA 交叉策略(1m bar, 金叉买入/死叉平仓)
scripts/
  download_data.py   # 历史数据 -> out/catalog (ParquetDataCatalog)
  backtest.py        # 回测 + 报告(out/reports/)
  live_paper.py      # TradingNode + Alpaca 实盘(paper)连接
external/
  nautilus-alpaca/   # 社区 Alpaca adapter(源码固定)
out/                 # 生成物(catalog/日志/报告), gitignored
```

## 备注

- 数据源: Alpaca IEX feed(免费档, 1m bars 实时有延迟, 历史数据完整)。
- 策略 bar type: `<SYMBOL>.ALPACA-1-MINUTE-LAST-EXTERNAL`(与 adapter 一致)。
- MVP 策略只做演示信号->订单流; 风控(止损/仓位上限)后续再加。
