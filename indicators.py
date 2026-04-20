"""
技术指标计算模块
纯numpy实现，不依赖ta-lib
"""

import numpy as np
from config import (
    RSI_PERIOD,
    MACD_FAST, MACD_SLOW, MACD_SIGNAL,
    BOLL_PERIOD, BOLL_STD,
    MA_SHORT, MA_LONG,
)


def ema(data: np.ndarray, period: int) -> np.ndarray:
    """指数移动平均"""
    alpha = 2.0 / (period + 1)
    out = np.empty_like(data)
    out[0] = data[0]
    for i in range(1, len(data)):
        out[i] = alpha * data[i] + (1 - alpha) * out[i - 1]
    return out


def sma(data: np.ndarray, period: int) -> np.ndarray:
    """简单移动平均"""
    out = np.full_like(data, np.nan)
    if len(data) < period:
        return out
    cumsum = np.cumsum(data)
    out[period - 1:] = (cumsum[period - 1:] -
                        np.concatenate(([0], cumsum[:-period]))) / period
    return out


# ===================== RSI =====================
def calc_rsi(closes: np.ndarray, period: int = RSI_PERIOD) -> float:
    """计算当前RSI值"""
    if len(closes) < period + 1:
        return 50.0
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0.0)
    losses = np.where(deltas < 0, -deltas, 0.0)
    avg_gain = ema(gains, period)
    avg_loss = ema(losses, period)
    rs = avg_gain[-1] / avg_loss[-1] if avg_loss[-1] != 0 else 100.0
    rsi = 100.0 - 100.0 / (1.0 + rs)
    return rsi


# ===================== MACD =====================
def calc_macd(closes: np.ndarray):
    """返回 (macd_line, signal_line, histogram) 的最新值"""
    if len(closes) < MACD_SLOW + MACD_SIGNAL:
        return 0.0, 0.0, 0.0
    fast_ema = ema(closes, MACD_FAST)
    slow_ema = ema(closes, MACD_SLOW)
    macd_line = fast_ema - slow_ema
    signal_line = ema(macd_line, MACD_SIGNAL)
    hist = macd_line - signal_line
    return macd_line[-1], signal_line[-1], hist[-1]


# ===================== 布林带 =====================
def calc_bollinger(closes: np.ndarray):
    """返回 (upper, middle, lower) 最新值"""
    if len(closes) < BOLL_PERIOD:
        mid = closes[-1]
        return mid, mid, mid
    window = closes[-BOLL_PERIOD:]
    mid = np.mean(window)
    std = np.std(window)
    upper = mid + BOLL_STD * std
    lower = mid - BOLL_STD * std
    return upper, mid, lower


# ===================== 指标数值（用于界面展示） =====================
def get_indicator_values(closes: np.ndarray) -> dict:
    """获取所有指标当前数值"""
    rsi = calc_rsi(closes)
    macd_l, sig_l, hist = calc_macd(closes)
    upper, mid, lower = calc_bollinger(closes)
    ma_s = sma(closes, MA_SHORT)
    ma_l = sma(closes, MA_LONG)
    return {
        "price": closes[-1] if len(closes) > 0 else 0,
        "rsi": round(rsi, 2),
        "macd": round(macd_l, 2),
        "macd_signal": round(sig_l, 2),
        "macd_hist": round(hist, 2),
        "boll_upper": round(upper, 2),
        "boll_mid": round(mid, 2),
        "boll_lower": round(lower, 2),
        "ma_short": round(ma_s[-1], 2) if not np.isnan(ma_s[-1]) else None,
        "ma_long": round(ma_l[-1], 2) if not np.isnan(ma_l[-1]) else None,
    }
