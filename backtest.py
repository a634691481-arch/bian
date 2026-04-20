"""
历史回测引擎
拉取历史1m K线，模拟策略运行，生成订单记录
事件合约逻辑：每次下单后10分钟判定胜负
当前无策略，回测将返回空列表；后续在此处自行编写策略
"""

import time as _time
import logging
import requests
import numpy as np
from datetime import datetime
from config import BINANCE_REST_URL, BINANCE_FALLBACK_URLS, SYMBOL

logger = logging.getLogger("backtest")

# 所有域名：默认 + 备用
API_URLS = [BINANCE_REST_URL] + BINANCE_FALLBACK_URLS


def _request_with_retry(params, max_retries=3):
    """带重试和备用域名切换的请求"""
    for base_url in API_URLS:
        url = f"{base_url}/api/v3/klines"
        for attempt in range(max_retries):
            try:
                resp = requests.get(url, params=params, timeout=20)
                resp.raise_for_status()
                logger.info("请求成功: %s", base_url)
                return resp.json()
            except Exception as e:
                logger.warning("请求失败 %s (第%d次): %s", base_url, attempt + 1, e)
                _time.sleep(1 * (attempt + 1))
        logger.warning("域名 %s 全部失败，尝试下一个", base_url)
    logger.error("所有域名均请求失败")
    return None


def fetch_history_klines(start_date: str, end_date: str, interval: str = "1m") -> list[dict]:
    """拉取指定日期范围的历史K线"""
    start_ts = int(datetime.strptime(
        start_date, "%Y-%m-%d").timestamp() * 1000)
    end_ts = int(datetime.strptime(end_date, "%Y-%m-%d").timestamp() * 1000)

    all_klines = []
    current = start_ts

    while current < end_ts:
        params = {
            "symbol": SYMBOL, "interval": interval,
            "startTime": current, "endTime": end_ts, "limit": 1000,
        }
        raw = _request_with_retry(params)
        if not raw:
            break
        for k in raw:
            all_klines.append({
                "open_time": k[0], "open": float(k[1]),
                "high": float(k[2]), "low": float(k[3]),
                "close": float(k[4]), "volume": float(k[5]),
                "close_time": k[6],
            })
        current = raw[-1][6] + 1
        if len(raw) < 1000:
            break

    logger.info("回测拉取完成: %s ~ %s, 共 %d 条 %s K线",
                start_date, end_date, len(all_klines), interval)
    return all_klines


def run_backtest(start_date: str, end_date: str, progress_cb=None) -> list[dict]:
    """
    运行回测，返回订单列表
    当前无策略，直接返回空列表
    后续可在此处编写自定义策略逻辑
    """
    klines = fetch_history_klines(start_date, end_date, interval="1m")
    if len(klines) < 200:
        logger.error("K线数据不足，无法回测")
        return []

    orders = []
    # TODO: 在此处编写策略逻辑
    # 示例框架:
    # for i in range(200, len(klines)):
    #     closes = np.array([k["close"] for k in klines[i-200:i]])
    #     direction = 0  # 你的策略判断: 1=做多, -1=做空, 0=不操作
    #     if direction == 0:
    #         continue
    #     entry_price = klines[i]["close"]
    #     exit_idx = min(i + 10, len(klines) - 1)
    #     exit_price = klines[exit_idx]["close"]
    #     ...

    logger.info("回测完成: %d笔", len(orders))
    return orders
