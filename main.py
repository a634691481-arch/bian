"""
BTC 自动交易主程序
实时监听 -> 计算指标 -> 判断信号 -> ADB下单
"""

import asyncio
import logging
import sys
from market_data import KlineBuffer, ws_kline_stream
from signal_judge import SignalJudge
from adb_clicker import ADBClicker
from config import LOG_FILE

# ============ 日志配置 ============
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
    ],
)
logger = logging.getLogger("main")


def main():
    logger.info("=" * 50)
    logger.info("BTC 自动交易系统启动")
    logger.info("=" * 50)

    # 1. 初始化K线缓冲区
    buffer = KlineBuffer()
    try:
        buffer.init_from_rest()
    except Exception as e:
        logger.error("历史K线加载失败: %s", e)
        logger.info("提示: 如果网络受限，请检查是否需要代理")
        sys.exit(1)

    logger.info("当前价格: %.2f", buffer.last_close)

    # 2. 初始化信号判断
    judge = SignalJudge()

    # 3. 初始化ADB
    clicker = ADBClicker()
    adb_ok = clicker.connect()
    if not adb_ok:
        logger.warning("ADB连接失败，将以【仅监控模式】运行（只看信号不下单）")

    # 4. K线更新回调
    async def on_kline_update(buf: KlineBuffer, is_closed: bool):
        closes = buf.closes
        if len(closes) < 30:
            return

        # 只在K线收盘时做完整判断（减少噪音）
        if not is_closed:
            return

        direction = judge.evaluate(closes)
        if direction != 0:
            if adb_ok:
                clicker.execute_order(direction)
            else:
                action = "做多" if direction == 1 else "做空"
                logger.warning(">>> 信号触发[%s]，但ADB未连接，跳过下单", action)

    # 5. 启动WebSocket监听
    logger.info("启动实时K线监听...")
    asyncio.run(ws_kline_stream(buffer, on_update=on_kline_update))


if __name__ == "__main__":
    main()
