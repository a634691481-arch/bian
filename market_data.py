"""
Binance 行情数据模块
"""

import json
import asyncio
import logging
import time as _time
import requests
import websockets
import numpy as np
from collections import deque
from config import (
    BINANCE_REST_URL, BINANCE_WS_URL, BINANCE_FALLBACK_URLS,
    SYMBOL, KLINE_INTERVAL, KLINE_LIMIT,
)

logger = logging.getLogger("market_data")

# 所有域名：默认 + 备用
API_URLS = [BINANCE_REST_URL] + BINANCE_FALLBACK_URLS


def fetch_klines(max_retries: int = 3) -> list[dict]:
    params = {"symbol": SYMBOL,
              "interval": KLINE_INTERVAL, "limit": KLINE_LIMIT}
    last_err = None
    for base_url in API_URLS:
        url = f"{base_url}/api/v3/klines"
        for attempt in range(max_retries):
            try:
                resp = requests.get(url, params=params, timeout=15)
                resp.raise_for_status()
                raw = resp.json()
                logger.info("REST请求成功: %s", base_url)
                return [{"open_time": k[0], "open": float(k[1]), "high": float(k[2]),
                         "low": float(k[3]), "close": float(k[4]), "volume": float(k[5]),
                         "close_time": k[6]} for k in raw]
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                last_err = e
                logger.warning("REST请求失败 %s (第%d次): %s",
                               base_url, attempt + 1, e)
                _time.sleep(2 * (attempt + 1))
        logger.warning("域名 %s 全部失败，尝试下一个", base_url)
    raise ConnectionError(f"所有域名均请求失败，最后错误: {last_err}")


class KlineBuffer:
    def __init__(self, maxlen: int = KLINE_LIMIT):
        self.maxlen = maxlen
        self.data: deque[dict] = deque(maxlen=maxlen)

    def init_from_rest(self):
        klines = fetch_klines()
        self.data.clear()
        for k in klines:
            self.data.append(k)
        logger.info("历史K线加载完成，共 %d 条", len(self.data))

    def update(self, kline_event: dict):
        k = kline_event
        new_bar = {"open_time": k["t"], "open": float(k["o"]),
                   "high": float(k["h"]), "low": float(k["l"]),
                   "close": float(k["c"]), "volume": float(k["v"]),
                   "close_time": k["T"]}
        if self.data and self.data[-1]["open_time"] == new_bar["open_time"]:
            self.data[-1] = new_bar
        else:
            self.data.append(new_bar)

    @property
    def closes(self) -> np.ndarray:
        return np.array([d["close"] for d in self.data])

    @property
    def highs(self) -> np.ndarray:
        return np.array([d["high"] for d in self.data])

    @property
    def lows(self) -> np.ndarray:
        return np.array([d["low"] for d in self.data])

    @property
    def volumes(self) -> np.ndarray:
        return np.array([d["volume"] for d in self.data])

    @property
    def last_close(self) -> float:
        return self.data[-1]["close"] if self.data else 0.0


async def ws_kline_stream(buffer: KlineBuffer, on_update=None):
    stream = f"{SYMBOL.lower()}@kline_{KLINE_INTERVAL}"
    url = f"{BINANCE_WS_URL}/{stream}"
    logger.info("WebSocket: %s", url)
    while True:
        try:
            async with websockets.connect(url, ping_interval=20) as ws:
                logger.info("WebSocket 已连接")
                async for msg in ws:
                    data = json.loads(msg)
                    if data.get("e") == "kline":
                        kline = data["k"]
                        buffer.update(kline)
                        is_closed = kline["x"]
                        if on_update:
                            await on_update(buffer, is_closed)
        except (websockets.exceptions.ConnectionClosed, Exception) as e:
            logger.warning("WebSocket 断开: %s，5秒后重连", e)
            await asyncio.sleep(5)
