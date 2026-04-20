"""
交易信号判断模块
策略已清空，evaluate 始终返回 0（不自动下单）
后续可在此处自行编写策略逻辑
"""

import logging
from indicators import get_indicator_values

logger = logging.getLogger("signal")


class SignalJudge:
    """信号判断（当前无策略，仅记录指标值）"""

    def __init__(self):
        self.last_order_time = 0.0
        self.last_direction = 0

    def evaluate(self, closes) -> int:
        """
        评估当前是否应该下单。
        返回: 1=做多, -1=做空, 0=不操作
        当前无策略，始终返回0
        """
        values = get_indicator_values(closes)
        logger.info(
            "价格=%.2f | RSI=%.2f | MACD_H=%.2f | BOLL=[%.2f,%.2f]",
            values["price"], values["rsi"], values["macd_hist"],
            values["boll_lower"], values["boll_upper"],
        )
        return 0
