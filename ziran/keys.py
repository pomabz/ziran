"""Alpaca 凭据加载: 复用 /home/pos/ws/keys/alpaca-api-key.{env}.json.

环境约定(与 omni 一致):
  dev / bo / prod -> PK 前缀, paper 账户
  real            -> AK 前缀, 实盘账户(使用前必须显式 --live)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

KEYS_DIR = Path(os.environ.get("ALPACA_KEYS_DIR", "/home/pos/ws/keys"))
ENVS = ("dev", "bo", "prod", "real")
LIVE_ENVS = frozenset({"real"})


class AlpacaCredentials:
    """从密钥 JSON 文件加载的凭据(不落盘、不打印明文)。"""

    def __init__(self, api_key: str, api_secret: str, paper: bool, env: str):
        self.api_key = api_key
        self.api_secret = api_secret
        self.paper = paper
        self.env = env

    def __repr__(self) -> str:
        masked = self.api_key[:4] + "…" if self.api_key else "<empty>"
        return f"AlpacaCredentials(api_key={masked}, env={self.env}, paper={self.paper})"


def load_credentials(env: str | None = None, allow_live: bool = False) -> AlpacaCredentials:
    """加载指定环境的 Alpaca 密钥。

    Parameters
    ----------
    env : str, optional
        密钥环境, 默认取环境变量 ZIRAN_ALPACA_ENV, 再默认 'dev'。
    allow_live : bool
        是否允许加载实盘环境('real')。默认为 False, 防止误触实盘。
    """
    env = env or os.environ.get("ZIRAN_ALPACA_ENV", "dev")
    if env not in ENVS:
        raise ValueError(f"未知密钥环境 {env!r}, 可选: {ENVS}")
    if env in LIVE_ENVS and not allow_live:
        raise ValueError(
            f"环境 {env!r} 是实盘账户(AK 前缀)! 必须显式传 --allow-live 才能使用。",
        )
    path = KEYS_DIR / f"alpaca-api-key.{env}"
    if not path.exists():
        alt = KEYS_DIR / f"alpaca-api-key.{env}.json"
        path = alt if alt.exists() else path
    if not path.exists():
        raise FileNotFoundError(f"未找到密钥文件: {path}")
    data = json.loads(path.read_text())
    return AlpacaCredentials(
        api_key=data["api_key"],
        api_secret=data["secret_key"],
        paper=env not in LIVE_ENVS,
        env=env,
    )
