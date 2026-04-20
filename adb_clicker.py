"""
MoMo模拟器 ADB 自动点击模块
通过ADB命令控制模拟器内APP的按钮点击
"""

import time
import subprocess
import logging
from config import ADB_PATH, ADB_HOST, ADB_PORT, BTN_BUY, BTN_SELL, BTN_CONFIRM, CLICK_DELAY

logger = logging.getLogger("adb_clicker")


class ADBClicker:
    """通过ADB控制MoMo模拟器进行自动点击"""

    def __init__(self):
        self.device = f"{ADB_HOST}:{ADB_PORT}"
        self.connected = False

    def _run_adb(self, *args) -> str:
        """执行ADB命令"""
        cmd = [ADB_PATH] + list(args)
        try:
            result = subprocess.run(
                cmd, capture_output=True, text=True, timeout=10
            )
            if result.returncode != 0:
                logger.error("ADB命令失败: %s | stderr: %s",
                             cmd, result.stderr.strip())
            return result.stdout.strip()
        except FileNotFoundError:
            logger.error("ADB路径不存在: %s，请检查config.py中的ADB_PATH", ADB_PATH)
            return ""
        except subprocess.TimeoutExpired:
            logger.error("ADB命令超时: %s", cmd)
            return ""

    def connect(self) -> bool:
        """连接MoMo模拟器"""
        output = self._run_adb("connect", self.device)
        if "connected" in output.lower():
            self.connected = True
            logger.info("ADB已连接: %s", self.device)
            return True
        logger.error("ADB连接失败: %s", output)
        return False

    def tap(self, x: int, y: int):
        """点击指定坐标"""
        self._run_adb("-s", self.device, "shell",
                      "input", "tap", str(x), str(y))
        logger.info("点击坐标: (%d, %d)", x, y)
        time.sleep(CLICK_DELAY)

    def screenshot(self, local_path: str = "screen.png"):
        """截图保存（调试用）"""
        self._run_adb("-s", self.device, "shell",
                      "screencap", "-p", "/sdcard/screen.png")
        self._run_adb("-s", self.device, "pull",
                      "/sdcard/screen.png", local_path)
        logger.info("截图保存到: %s", local_path)

    def execute_buy(self):
        """执行买入/做多操作"""
        logger.warning(">>> 执行买入操作")
        self.tap(*BTN_BUY)
        time.sleep(CLICK_DELAY)
        self.tap(*BTN_CONFIRM)
        logger.warning(">>> 买入操作完成")

    def execute_sell(self):
        """执行卖出/做空操作"""
        logger.warning(">>> 执行卖出操作")
        self.tap(*BTN_SELL)
        time.sleep(CLICK_DELAY)
        self.tap(*BTN_CONFIRM)
        logger.warning(">>> 卖出操作完成")

    def execute_order(self, direction: int):
        """
        根据方向执行下单
        direction: 1=买入/做多, -1=卖出/做空
        """
        if not self.connected:
            logger.error("ADB未连接，跳过下单")
            return False

        if direction == 1:
            self.execute_buy()
        elif direction == -1:
            self.execute_sell()
        else:
            return False
        return True
