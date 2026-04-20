# ============================================================
# BTC 自动交易配置文件
# ============================================================

# --- Binance API ---
# 默认域名（连接失败会自动尝试备用域名）
BINANCE_REST_URL = "https://api.binance.com"
# 备用域名列表（按优先顺序，失败自动切换下一个）
BINANCE_FALLBACK_URLS = [
    "https://api-gcp.binance.com",
    "https://api1.binance.com",
    "https://api2.binance.com",
    "https://api3.binance.com",
    "https://api4.binance.com",
]
# WebSocket
BINANCE_WS_URL = "wss://stream.binance.com:9443/ws"

# 交易对
SYMBOL = "BTCUSDT"
# K线周期
KLINE_INTERVAL = "1m"
# 历史K线条数
KLINE_LIMIT = 200

# --- 技术指标参数 ---
# RSI
RSI_PERIOD = 6
RSI_OVERBOUGHT = 70   # 超买阈值
RSI_OVERSOLD = 30     # 超卖阈值

# MACD
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

# 布林带
BOLL_PERIOD = 20
BOLL_STD = 2

# 均线
MA_SHORT = 7
MA_MID = 25
MA_LONG = 99

# --- 下单冷却时间（秒），避免频繁下单 ---
ORDER_COOLDOWN = 60

# --- MoMo模拟器 ADB ---
# ADB 路径（MoMo自带ADB或系统ADB）
ADB_PATH = r"C:\Program Files\MuMu\emulator\nemu\vmonitor\bin\adb_server.exe"
# MoMo ADB 连接地址
ADB_HOST = "127.0.0.1"
ADB_PORT = 7555

# 按钮坐标（需要根据你的APP实际截图确定）
# 格式: (x, y)
BTN_BUY = (300, 1200)     # 买入/做多按钮坐标
BTN_SELL = (500, 1200)    # 卖出/做空按钮坐标
BTN_CONFIRM = (400, 1400)  # 确认下单按钮坐标

# 每次点击间隔（秒）
CLICK_DELAY = 0.5

# --- 日志 ---
LOG_FILE = "btc_trader.log"
