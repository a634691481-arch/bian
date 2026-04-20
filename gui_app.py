"""
BTC 自动交易系统 - GUI 仪表盘
集成实时行情、技术指标、交易信号、下单记录于一体
"""

import tkinter as tk
from tkinter import ttk, scrolledtext
import threading
import asyncio
import time
import logging
import sys
import os
from datetime import datetime, timedelta

from market_data import KlineBuffer, ws_kline_stream, fetch_klines
from indicators import (
    calc_rsi, calc_macd, calc_bollinger, get_indicator_values,
    sma,
)
from signal_judge import SignalJudge
from adb_clicker import ADBClicker
from backtest import run_backtest
from config import (
    SYMBOL, KLINE_INTERVAL, ORDER_COOLDOWN,
    ADB_HOST, ADB_PORT,
    MA_SHORT, MA_LONG,
    RSI_OVERSOLD, RSI_OVERBOUGHT,
)


class GUILogHandler(logging.Handler):
    """将日志输出到GUI文本框"""

    def __init__(self, text_widget):
        super().__init__()
        self.text_widget = text_widget

    def emit(self, record):
        msg = self.format(record)
        try:
            self.text_widget.after(0, self._append, msg)
        except Exception:
            pass

    def _append(self, msg):
        self.text_widget.configure(state="normal")
        self.text_widget.insert(tk.END, msg + "\n")
        self.text_widget.see(tk.END)
        # 限制日志行数
        lines = int(self.text_widget.index("end-1c").split(".")[0])
        if lines > 500:
            self.text_widget.delete("1.0", "100.0")
        self.text_widget.configure(state="disabled")


class TradingDashboard:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("BTC 自动交易系统")
        self.root.geometry("1200x850")
        self.root.configure(bg="#0F172A")
        self.root.minsize(1050, 750)

        # 数据
        self.buffer = KlineBuffer()
        self.judge = SignalJudge()
        self.clicker = ADBClicker()
        self.adb_connected = False
        self.ws_connected = False
        self.running = False
        self.orders = []  # [{time, direction, price, index}]

        # 样式
        self.style = ttk.Style()
        self.style.theme_use("clam")
        self._setup_styles()

        # 构建界面
        self._build_ui()

        # 日志处理
        self._setup_logging()

    def _setup_styles(self):
        # 现代暗色主题调色板 (参考 Tailwind CSS)
        bg_main = "#0F172A"      # Slate 900
        bg_card = "#1E293B"      # Slate 800
        fg_primary = "#F8FAFC"   # Slate 50
        fg_secondary = "#94A3B8"  # Slate 400
        fg_accent = "#38BDF8"    # Sky 400
        fg_up = "#10B981"        # Emerald 500
        fg_down = "#EF4444"      # Red 500
        border_color = "#334155"  # Slate 700

        font_main = ("Segoe UI", 10)
        font_title = ("Segoe UI", 18, "bold")
        font_price = ("Consolas", 36, "bold")
        font_mono = ("Consolas", 11)
        font_mono_lg = ("Consolas", 12, "bold")

        self.style.configure("Main.TFrame", background=bg_main)
        self.style.configure("Card.TFrame", background=bg_card)

        self.style.configure("Title.TLabel", background=bg_main,
                             foreground=fg_primary, font=font_title)
        self.style.configure("Status.TLabel", background=bg_main,
                             foreground=fg_secondary, font=font_main)

        self.style.configure("Price.TLabel", background=bg_card,
                             foreground=fg_up, font=font_price)
        self.style.configure("Up.TLabel", background=bg_card,
                             foreground=fg_up, font=font_mono_lg)
        self.style.configure("Down.TLabel", background=bg_card,
                             foreground=fg_down, font=font_mono_lg)
        self.style.configure("Neutral.TLabel", background=bg_card,
                             foreground=fg_secondary, font=font_mono)
        self.style.configure("Info.TLabel", background=bg_card,
                             foreground=fg_secondary, font=font_main)

        # 卡片边框样式
        self.style.configure("Card.TLabelframe", background=bg_card, bordercolor=border_color,
                             lightcolor=bg_card, darkcolor=border_color, borderwidth=1, relief="solid")
        self.style.configure("Card.TLabelframe.Label", background=bg_card, foreground=fg_accent,
                             font=("Segoe UI", 11, "bold"), padding=(5, 0))

    def _build_ui(self):
        # 顶部标题栏
        top = ttk.Frame(self.root, style="Main.TFrame")
        top.pack(fill="x", padx=20, pady=(20, 10))
        ttk.Label(top, text=f"BTC 自动交易系统",
                  style="Title.TLabel").pack(side="left")

        # 副标题标签 (币种和时间周期)
        subtitle_frame = ttk.Frame(top, style="Main.TFrame")
        subtitle_frame.pack(side="left", padx=15, pady=5)
        ttk.Label(subtitle_frame, text=f"{SYMBOL} | {KLINE_INTERVAL}",
                  background="#334155", foreground="#F8FAFC", font=("Consolas", 10, "bold"),
                  padding=(8, 4)).pack(side="left")

        self.lbl_time = ttk.Label(top, text="", style="Status.TLabel")
        self.lbl_time.pack(side="right", pady=5)

        # 主体区域
        body = ttk.Frame(self.root, style="Main.TFrame")
        body.pack(fill="both", expand=True, padx=20, pady=5)

        # 左列：价格 + 指标
        left = ttk.Frame(body, style="Main.TFrame")
        left.pack(side="left", fill="both", expand=True, padx=(0, 10))

        # --- 价格卡片 ---
        self.price_frame = ttk.LabelFrame(
            left, text=" 实时行情 ", style="Card.TLabelframe", padding=20)
        self.price_frame.pack(fill="x", pady=(0, 15))

        price_inner = ttk.Frame(self.price_frame, style="Card.TFrame")
        price_inner.pack(fill="x")

        self.lbl_price = ttk.Label(
            price_inner, text="--", style="Price.TLabel")
        self.lbl_price.pack(side="left")

        price_details = ttk.Frame(price_inner, style="Card.TFrame")
        price_details.pack(side="right", anchor="e")
        self.lbl_change = ttk.Label(
            price_details, text="涨跌: --", style="Neutral.TLabel")
        self.lbl_change.pack(anchor="e", pady=(5, 2))
        self.lbl_high_low = ttk.Label(
            price_details, text="24H高/低: -- / --", style="Info.TLabel")
        self.lbl_high_low.pack(anchor="e")

        # --- 技术指标卡片 ---
        self.ind_frame = ttk.LabelFrame(
            left, text=" 技术指标 ", style="Card.TLabelframe", padding=20)
        self.ind_frame.pack(fill="x", pady=15)

        def create_indicator_row(parent, label_text):
            row = ttk.Frame(parent, style="Card.TFrame")
            row.pack(fill="x", pady=8)
            ttk.Label(row, text=label_text, style="Info.TLabel",
                      width=10).pack(side="left")
            val_lbl = ttk.Label(row, text="--", style="Neutral.TLabel")
            val_lbl.pack(side="left", padx=10)
            extra_lbl = ttk.Label(row, text="", style="Neutral.TLabel")
            extra_lbl.pack(side="left")
            return val_lbl, extra_lbl

        self.lbl_rsi, self.lbl_rsi_bar = create_indicator_row(
            self.ind_frame, "RSI(14):")
        self.lbl_macd, self.lbl_macd_hist = create_indicator_row(
            self.ind_frame, "MACD:")
        self.lbl_boll, _ = create_indicator_row(self.ind_frame, "布林带:")
        self.lbl_ma, _ = create_indicator_row(self.ind_frame, "均线:")

        # --- 信号卡片 ---
        self.sig_frame = ttk.LabelFrame(
            left, text=" 交易信号分析 ", style="Card.TLabelframe", padding=20)
        self.sig_frame.pack(fill="x", pady=15)

        sig_row = ttk.Frame(self.sig_frame, style="Card.TFrame")
        sig_row.pack(fill="x", pady=(0, 15))

        def create_signal_label(parent, text):
            frame = ttk.Frame(parent, style="Card.TFrame")
            frame.pack(side="left", expand=True)
            lbl = ttk.Label(frame, text=text, style="Neutral.TLabel")
            lbl.pack()
            return lbl

        self.lbl_sig_rsi = create_signal_label(sig_row, "RSI: -")
        self.lbl_sig_macd = create_signal_label(sig_row, "MACD: -")
        self.lbl_sig_boll = create_signal_label(sig_row, "BOLL: -")
        self.lbl_sig_ma = create_signal_label(sig_row, "MA: -")

        # 综合信号面板
        final_sig_bg = "#0F172A"
        self.final_sig_panel = ttk.Frame(self.sig_frame, style="Card.TFrame")
        self.final_sig_panel.pack(fill="x", pady=5)

        # 使用 tk.Label 以便自由更改背景颜色而不受 ttk 主题限制
        self.lbl_final_signal = tk.Label(self.final_sig_panel, text="综合建议: 等待数据...",
                                         font=("Segoe UI", 16, "bold"),
                                         bg=final_sig_bg, fg="#94A3B8", pady=15)
        self.lbl_final_signal.pack(fill="x")

        # 右列：状态 + 订单 + 日志
        right = ttk.Frame(body, style="Main.TFrame", width=450)
        right.pack(side="right", fill="both", expand=True, padx=(10, 0))

        # --- 状态卡片 ---
        status_frame = ttk.LabelFrame(
            right, text=" 系统状态 ", style="Card.TLabelframe", padding=15)
        status_frame.pack(fill="x", pady=(0, 15))

        status_grid = ttk.Frame(status_frame, style="Card.TFrame")
        status_grid.pack(fill="x")

        self.lbl_ws_status = ttk.Label(
            status_grid, text="● WebSocket: 未连接", style="Neutral.TLabel")
        self.lbl_ws_status.grid(
            row=0, column=0, sticky="w", pady=4, padx=(0, 20))

        self.lbl_adb_status = ttk.Label(
            status_grid, text="● ADB模拟器: 未连接", style="Neutral.TLabel")
        self.lbl_adb_status.grid(row=0, column=1, sticky="w", pady=4)

        self.lbl_kline_count = ttk.Label(
            status_grid, text="● K线数据: 0 条", style="Info.TLabel")
        self.lbl_kline_count.grid(row=1, column=0, sticky="w", pady=4)

        self.lbl_config_info = ttk.Label(
            status_grid,
            text=f"● 冷却={ORDER_COOLDOWN}s | ADB={ADB_HOST}:{ADB_PORT}",
            style="Info.TLabel")
        self.lbl_config_info.grid(row=1, column=1, sticky="w", pady=4)

        # --- 下单记录 + 回测 ---
        order_frame = ttk.LabelFrame(
            right, text=" 下单记录 ", style="Card.TLabelframe", padding=10)
        order_frame.pack(fill="x", pady=15)

        # 回测控制栏
        bt_bar = ttk.Frame(order_frame, style="Card.TFrame")
        bt_bar.pack(fill="x", padx=5, pady=(0, 5))

        ttk.Label(bt_bar, text="起始:", style="Info.TLabel").pack(side="left")
        default_start = (datetime.now() - timedelta(days=30)
                         ).strftime("%Y-%m-%d")
        self.entry_bt_start = tk.Entry(bt_bar, width=10, bg="#0F172A", fg="#F8FAFC",
                                       font=("Consolas", 10), insertbackground="#F8FAFC",
                                       borderwidth=1, relief="solid")
        self.entry_bt_start.insert(0, default_start)
        self.entry_bt_start.pack(side="left", padx=(3, 8))

        ttk.Label(bt_bar, text="结束:", style="Info.TLabel").pack(side="left")
        default_end = datetime.now().strftime("%Y-%m-%d")
        self.entry_bt_end = tk.Entry(bt_bar, width=10, bg="#0F172A", fg="#F8FAFC",
                                     font=("Consolas", 10), insertbackground="#F8FAFC",
                                     borderwidth=1, relief="solid")
        self.entry_bt_end.insert(0, default_end)
        self.entry_bt_end.pack(side="left", padx=(3, 8))

        self.btn_backtest = tk.Button(bt_bar, text="回测", bg="#F59E0B", fg="white",
                                      font=("Consolas", 9, "bold"), relief="flat",
                                      cursor="hand2", command=self._run_backtest,
                                      width=6, pady=2)
        self.btn_backtest.pack(side="left", padx=5)

        self.lbl_bt_stat = ttk.Label(bt_bar, text="", style="Info.TLabel")
        self.lbl_bt_stat.pack(side="right")

        self.order_list = tk.Listbox(order_frame, height=8, bg="#0F172A", fg="#10B981",
                                     font=("Consolas", 10), selectbackground="#334155",
                                     selectforeground="#F8FAFC", borderwidth=0,
                                     highlightthickness=0)
        self.order_list.pack(fill="x", pady=5, padx=5)

        # --- 运行日志 + 清空按钮 ---
        log_frame = ttk.LabelFrame(
            right, text=" 运行日志 ", style="Card.TLabelframe", padding=10)
        log_frame.pack(fill="both", expand=True, pady=(15, 0))

        log_header = ttk.Frame(log_frame, style="Card.TFrame")
        log_header.pack(fill="x", padx=5, pady=(5, 0))
        ttk.Label(log_header, text="实时日志",
                  style="Info.TLabel").pack(side="left")
        tk.Button(log_header, text="清空", bg="#334155", fg="#94A3B8",
                  font=("Consolas", 9, "bold"), relief="flat", cursor="hand2",
                  command=self._clear_log, width=6, pady=2).pack(side="right")

        self.log_text = scrolledtext.ScrolledText(
            log_frame, height=10, bg="#0F172A", fg="#94A3B8",
            font=("Consolas", 10), state="disabled", borderwidth=0,
            highlightthickness=0, insertbackground="#F8FAFC")
        self.log_text.pack(fill="both", expand=True, pady=5, padx=5)

        # 底部控制栏
        bottom = ttk.Frame(self.root, style="Main.TFrame")
        bottom.pack(fill="x", padx=20, pady=20)

        # 按钮统一样式配置
        btn_font = ("Segoe UI", 11, "bold")
        btn_opts = {"font": btn_font, "relief": "flat",
                    "borderwidth": 0, "cursor": "hand2", "pady": 10}

        self.btn_toggle = tk.Button(bottom, text="▶ 启动监控", bg="#10B981", fg="white",
                                    activebackground="#059669", activeforeground="white",
                                    command=self._toggle, width=20, **btn_opts)
        self.btn_toggle.pack(side="left")

        # 右侧操作按钮
        right_btns = ttk.Frame(bottom, style="Main.TFrame")
        right_btns.pack(side="right")

        self.btn_adb = tk.Button(right_btns, text="连接 ADB", bg="#6366F1", fg="white",
                                 activebackground="#4F46E5", activeforeground="white",
                                 command=self._connect_adb, width=12, **btn_opts)
        self.btn_adb.pack(side="left", padx=10)

        self.btn_screenshot = tk.Button(right_btns, text="📷 截图", bg="#0EA5E9", fg="white",
                                        activebackground="#0284C7", activeforeground="white",
                                        command=self._take_screenshot, width=10, **btn_opts)
        self.btn_screenshot.pack(side="left", padx=(10, 0))

    def _setup_logging(self):
        handler = GUILogHandler(self.log_text)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(name)s] %(levelname)s: %(message)s",
                                               datefmt="%H:%M:%S"))
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        root_logger.addHandler(handler)
        # 也输出到文件
        fh = logging.FileHandler("btc_trader.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter(
            "%(asctime)s [%(name)s] %(levelname)s: %(message)s"))
        root_logger.addHandler(fh)

    def _clear_log(self):
        self.log_text.configure(state='normal')
        self.log_text.delete('1.0', tk.END)
        self.log_text.configure(state='disabled')

    def _update_time(self):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.lbl_time.configure(text=now)
        self.root.after(1000, self._update_time)

    def _update_display(self):
        """定时刷新界面数据"""
        if not self.running:
            return
        try:
            closes = self.buffer.closes
            if len(closes) < 30:
                self.root.after(1000, self._update_display)
                return

            price = closes[-1]
            prev_price = closes[-2] if len(closes) > 1 else price
            change = price - prev_price
            change_pct = (change / prev_price * 100) if prev_price else 0

            # 价格
            self.lbl_price.configure(text=f"${price:,.2f}")
            if change >= 0:
                self.lbl_change.configure(text=f"+{change:,.2f} ({change_pct:+.3f}%)",
                                          style="Up.TLabel")
            else:
                self.lbl_change.configure(text=f"{change:,.2f} ({change_pct:+.3f}%)",
                                          style="Down.TLabel")

            # 高低
            highs = self.buffer.highs
            lows = self.buffer.lows
            self.lbl_high_low.configure(
                text=f"区间高/低: {highs.max():,.2f} / {lows.min():,.2f}")

            # 指标
            values = get_indicator_values(closes)
            # RSI
            rsi = values["rsi"]
            rsi_color = "Up.TLabel" if rsi < RSI_OVERSOLD else (
                "Down.TLabel" if rsi > RSI_OVERBOUGHT else "Neutral.TLabel")
            self.lbl_rsi.configure(text=f"{rsi:.2f}", style=rsi_color)
            bar_len = int(rsi / 5)
            self.lbl_rsi_bar.configure(
                text="█" * bar_len + "░" * (20 - bar_len))

            # MACD
            hist = values["macd_hist"]
            macd_style = "Up.TLabel" if hist > 0 else "Down.TLabel"
            self.lbl_macd.configure(
                text=f"DIF:{values['macd']:.1f} DEA:{values['macd_signal']:.1f}",
                style=macd_style)
            self.lbl_macd_hist.configure(
                text=f"HIST:{hist:+.2f}", style=macd_style)

            # 布林带
            self.lbl_boll.configure(
                text=f"上:{values['boll_upper']:,.0f} 中:{values['boll_mid']:,.0f} 下:{values['boll_lower']:,.0f}")

            # 均线
            ma_s = values["ma_short"]
            ma_l = values["ma_long"]
            ma_text = f"MA{MA_SHORT}:{ma_s:,.0f}  MA{MA_LONG}:{ma_l:,.0f}" if ma_s and ma_l else "--"
            self.lbl_ma.configure(text=ma_text)

            # 信号区域（无策略，显示指标状态）
            self.lbl_sig_rsi.configure(text="RSI: --", style="Neutral.TLabel")
            self.lbl_sig_macd.configure(
                text="MACD: --", style="Neutral.TLabel")
            self.lbl_sig_boll.configure(
                text="BOLL: --", style="Neutral.TLabel")
            self.lbl_sig_ma.configure(text="MA: --", style="Neutral.TLabel")

            self.lbl_final_signal.configure(
                text="综合建议: 无策略（请在signal_judge.py编写）",
                fg="#94A3B8")

            # K线数量
            self.lbl_kline_count.configure(
                text=f"● K线数据: {len(self.buffer.data)} 条")

            # 更新订单盈亏
            if self.orders:
                self._update_order_pnl(price)

        except Exception as e:
            logging.getLogger("gui").error("界面刷新异常: %s", e)

        self.root.after(1000, self._update_display)

    def _update_signal_label(self, label, name, value):
        if value == 1:
            label.configure(text=f"{name}:多↑", style="Up.TLabel")
        elif value == -1:
            label.configure(text=f"{name}:空↓", style="Down.TLabel")
        else:
            label.configure(text=f"{name}: -", style="Neutral.TLabel")

    def _add_order_record(self, direction, price):
        now = datetime.now()
        time_str = now.strftime("%H:%M:%S")
        action = "做多" if direction == 1 else "做空"
        # 旧订单 index 全部 +1（新订单插入到顶部）
        for o in self.orders:
            o["index"] += 1
        idx = 0
        record = f"[{time_str}] {action} @ ${price:,.2f}  10:00  --"
        self.orders.append({
            "time": time_str, "direction": direction,
            "price": price, "index": idx,
            "created": now,
        })
        self.order_list.insert(0, record)
        self.order_list.see(0)
        if self.order_list.size() > 50:
            last_idx = self.order_list.size() - 1
            self.order_list.delete(last_idx)
            self.orders = [o for o in self.orders if o["index"] != last_idx]
            for o in self.orders:
                if o["index"] > last_idx:
                    o["index"] -= 1

    def _update_order_pnl(self, current_price):
        """更新所有订单盈亏状态和倒计时"""
        now = datetime.now()
        for order in self.orders:
            idx = order["index"]
            if idx >= self.order_list.size():
                continue
            d = order["direction"]
            entry = order["price"]
            pnl = (current_price - entry) if d == 1 else (entry - current_price)
            pnl_pct = (pnl / entry * 100) if entry else 0
            # 10分钟倒计时
            elapsed = (now - order["created"]).total_seconds()
            remain = max(0, 600 - elapsed)
            mins = int(remain // 60)
            secs = int(remain % 60)
            countdown = f"{mins:02d}:{secs:02d}"
            if remain <= 0:
                countdown = "00:00"
            tag = f"WIN {pnl:+,.2f} ({pnl_pct:+.3f}%)" if pnl >= 0 else f"LOSS {pnl:+,.2f} ({pnl_pct:+.3f}%)"
            time_str = order["time"]
            action = "做多" if d == 1 else "做空"
            new_text = f"[{time_str}] [{countdown}] {action} @ ${entry:,.2f}  {tag}"
            self.order_list.delete(idx)
            self.order_list.insert(idx, new_text)
            self.order_list.itemconfig(
                idx, fg="#10B981" if pnl >= 0 else "#EF4444")

    # ========== 控制逻辑 ==========
    def _toggle(self):
        if self.running:
            self.running = False
            self.btn_toggle.configure(
                text="▶ 启动监控", bg="#10B981", activebackground="#059669")
            self.lbl_ws_status.configure(
                text="● WebSocket: 已停止", style="Neutral.TLabel")
            logging.getLogger("main").info("已手动停止监控")
        else:
            self.running = True
            self.btn_toggle.configure(
                text="■ 暂停监控", bg="#EF4444", activebackground="#DC2626")
            self.lbl_ws_status.configure(
                text="● WebSocket: 连接中...", style="Neutral.TLabel")
            # 只有buffer为空时才启新线程拉数据，否则复用已有数据
            if len(self.buffer.data) == 0:
                t = threading.Thread(target=self._run_async_loop, daemon=True)
                t.start()
            else:
                # buffer已有数据，直接恢复显示刷新
                self.lbl_ws_status.configure(
                    text="● WebSocket: 已连接 ✓", style="Up.TLabel")
            self._update_display()

    def _connect_adb(self):
        def _do():
            ok = self.clicker.connect()
            self.adb_connected = ok
            if ok:
                self.root.after(0, lambda: self.lbl_adb_status.configure(
                    text="● ADB模拟器: 已连接 ✓", style="Up.TLabel"))
            else:
                self.root.after(0, lambda: self.lbl_adb_status.configure(
                    text="● ADB模拟器: 连接失败 ✗", style="Down.TLabel"))
        threading.Thread(target=_do, daemon=True).start()

    def _take_screenshot(self):
        def _do():
            self.clicker.screenshot("screen.png")
        if self.adb_connected:
            threading.Thread(target=_do, daemon=True).start()

    def _run_backtest(self):
        """运行历史回测"""
        start = self.entry_bt_start.get().strip()
        end = self.entry_bt_end.get().strip()
        self.btn_backtest.configure(state="disabled", text="回测中...")
        self.lbl_bt_stat.configure(text="拉取数据中...")
        self.order_list.delete(0, tk.END)
        self.orders.clear()

        def _do():
            try:
                orders = run_backtest(start, end)
                self.root.after(0, self._show_backtest_result, orders)
            except Exception as e:
                self.root.after(0, lambda: self.lbl_bt_stat.configure(
                    text=f"回测失败: {e}"))
                self.root.after(0, lambda: self.btn_backtest.configure(
                    state="normal", text="回测"))

        threading.Thread(target=_do, daemon=True).start()

    def _show_backtest_result(self, orders):
        """展示回测结果到订单列表"""
        self.order_list.delete(0, tk.END)
        if not orders:
            self.order_list.insert(tk.END, "无交易信号")
            self.btn_backtest.configure(state="normal", text="回测")
            self.lbl_bt_stat.configure(text="无信号")
            return

        wins = sum(1 for o in orders if o["result"] == "WIN")
        total = len(orders)
        total_pnl = sum(o["pnl"] for o in orders)
        win_rate = wins / total * 100 if total > 0 else 0

        for o in orders:
            line = f"[{o['time']}] {o['direction']} {o['entry']:,.0f}->{o['exit']:,.0f} {o['pnl']:+,.1f} ({o['pnl_pct']:+.2f}%)"
            self.order_list.insert(0, line)
            if o["result"] == "WIN":
                self.order_list.itemconfig(0, fg="#10B981")
            else:
                self.order_list.itemconfig(0, fg="#EF4444")

        pnl_color = "#10B981" if total_pnl >= 0 else "#EF4444"
        stat = f"{total}笔 | 胜率{win_rate:.1f}% | 盈亏${total_pnl:+,.1f}"
        self.lbl_bt_stat.configure(text=stat, foreground=pnl_color)
        self.btn_backtest.configure(state="normal", text="回测")

    def _run_async_loop(self):
        """后台异步事件循环"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        logger = logging.getLogger("main")

        try:
            # 加载历史K线
            self.buffer.init_from_rest()
            self.root.after(0, lambda: self.lbl_ws_status.configure(
                text="● WebSocket: 已连接 ✓", style="Up.TLabel"))
            self.ws_connected = True
        except Exception as e:
            logger.error("历史K线加载失败: %s", e)
            self.root.after(0, lambda: self.lbl_ws_status.configure(
                text="● WebSocket: REST失败", style="Down.TLabel"))
            return

        async def on_update(buf, is_closed):
            if not self.running:
                return
            if not is_closed:
                return
            closes = buf.closes
            if len(closes) < 30:
                return
            direction = self.judge.evaluate(closes)
            if direction != 0:
                price = closes[-1]
                self.root.after(0, self._add_order_record, direction, price)
                if self.adb_connected:
                    self.clicker.execute_order(direction)

        try:
            loop.run_until_complete(ws_kline_stream(
                self.buffer, on_update=on_update))
        except Exception as e:
            if self.running:
                logger.error("WebSocket异常退出: %s", e)

    def run(self):
        self._update_time()
        # 默认启动监控：直接设置状态并启动后台线程
        self.running = True
        self.btn_toggle.configure(
            text="■ 暂停监控", bg="#EF4444", activebackground="#DC2626")
        self.lbl_ws_status.configure(
            text="● WebSocket: 连接中...", style="Neutral.TLabel")
        t = threading.Thread(target=self._run_async_loop, daemon=True)
        t.start()
        self._update_display()
        self.root.mainloop()


def main():
    app = TradingDashboard()
    app.run()


if __name__ == "__main__":
    main()
