#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZTE 光猫工厂模式 Telnet 统一工具箱 (Windows GUI)

把三家开源实现整合到一个界面：
  * Python 核心 (traceless/zte133-flash) —— 内置，覆盖 v1 / v2(newrand) /
    v3(re_rand34)，带 telnet 登录验证与固化。无需额外文件。
  * Go 核心 (Septrum101/zteOnu) —— 覆盖 V1 / V2 / V3(rerand22 / rerand34) /
    M(MIPS) 分支，自动探测协议、自动验证 telnet。由 CI 编译成 bin/zteonu.exe。
  * 凭据预设 (langit7/zte_modem_tools) —— 内置多组运营商默认超管账号。

纯标准库，Python 3.9+ 即可运行。日志全部回到界面，不需要控制台。
"""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import zteonu_telnet as core

APP_TITLE = "ZTE 光猫 Telnet 工具箱"
VERSION = "4.0.0"
LOG_FONT_FAMILY = "Microsoft YaHei UI"   # 中文不 fallback 发虚
LOG_FONT_SIZE = 13                       # 日志大字，够清楚

# 中兴工厂模式历史上接受的「客户端 MAC」——SendInfo 载荷编码的是它，
# 不是光猫背面那台设备的 MAC。新工具用 -m 指定即可，不必真改本机网卡。
MGMT_MAC = "00:07:29:55:35:57"

# langit7/zte_modem_tools 的默认凭据组合（label, user, pass）
CRED_PRESETS = [
    ("移动 CMCCAdmin / aDm8H%MdA", "CMCCAdmin", "aDm8H%MdA"),
    ("电信 telecomadmin / nE7jA%5m", "telecomadmin", "nE7jA%5m"),
    ("联通 CUAdmin / CUAdmin", "CUAdmin", "CUAdmin"),
    ("工厂 factorymode / nE%jA@5b", "factorymode", "nE%jA@5b"),
    ("重庆 cqadmin / cqunicom", "cqadmin", "cqunicom"),
    ("常见 admin / admin", "admin", "admin"),
    ("自定义", "", ""),
]


def go_exe_path():
    """Go 引擎可执行文件：打包后在 _MEIPASS/bin，源码旁在 ./bin。"""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "bin", "zteonu.exe")


# 这些控件自己要用滚轮（下拉框改选项），整页滚动时让它们优先
WHEEL_SELF = (ttk.Combobox,) + ((ttk.Spinbox,) if hasattr(ttk, "Spinbox") else ())


class LogPipe(threading.Thread):
    """把子进程的 stdout 逐行转成文本，塞进队列供界面刷新。"""

    def __init__(self, pipe, logq):
        super().__init__(daemon=True)
        self.pipe = pipe
        self.logq = logq

    def run(self):
        try:
            for raw in iter(self.pipe.readline, ""):
                if not raw:
                    break
                self.logq.put(raw.rstrip("\r\n"))
        except Exception as exc:
            self.logq.put("[读取子进程输出失败] %s" % exc)
        finally:
            try:
                self.pipe.close()
            except Exception:
                pass


class GuiStdout:
    """core.log() 默认写 sys.stdout；windowed 打包时 stdout 可能为 None。
    这里把它接进日志队列，避免丢日志或报错。"""

    def __init__(self, logq, real=None):
        self.logq = logq
        self.real = real
        self._buf = ""

    def write(self, text):
        if self.real:
            try:
                self.real.write(text)
            except Exception:
                pass
        self._buf += text
        while "\n" in self._buf:
            line, self._buf = self._buf.split("\n", 1)
            if line.strip():
                self.logq.put(line)

    def flush(self):
        if self.real:
            try:
                self.real.flush()
            except Exception:
                pass
        if self._buf.strip():
            self.logq.put(self._buf.rstrip())
        self._buf = ""


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE)
        # 初始尺寸按屏幕可用高度收，剩下的靠右侧滚动条看（高分屏缩放时不再被裁掉）
        scr_w, scr_h = self.winfo_screenwidth(), self.winfo_screenheight()
        win_w = min(1000, max(820, scr_w - 160))
        win_h = min(860, max(560, scr_h - 160))
        self.geometry("%dx%d" % (win_w, win_h))
        self.minsize(760, 480)

        self.logq = queue.Queue()
        self.busy = False
        self.proc = None
        self.cancel = threading.Event()

        # 让内置核心的 print 日志进入界面
        self._real_stdout = sys.stdout
        self._real_stderr = sys.stderr
        sys.stdout = GuiStdout(self.logq, None)
        sys.stderr = GuiStdout(self.logq, None)

        self._style()
        self._build()
        self._autosize()
        self.after(120, self._drain_log)

    # ---------------- 界面 ----------------
    def _style(self):
        """现代浅色 ttk 模板：白底 + 蓝色主色。

        发灰根因修复：clam 主题下某些 style 不认个别选项（如 bordercolor /
        relief），旧代码把全部选项一次性交给 configure，只要一个选项不被支持，
        整批 configure 抛 TclError 被 try/except 吞掉，控件套不上配色 → 发灰。
        这里改为逐项配置：每项单独尝试，一项失败不影响其它项，确保浅色真正落地。
        """
        self.configure(bg="#FFFFFF")
        st = ttk.Style(self)

        # 强制 clam（ttk 内置主题，PyInstaller 会打包主题脚本）；失败逐个回退
        used = None
        for name in ("clam", "vista", "default"):
            try:
                st.theme_use(name)
                used = name
                break
            except Exception:
                continue
        self._ttk_theme = used

        FONT = ("Microsoft YaHei UI", 10)
        FONT_B = ("Microsoft YaHei UI", 10, "bold")

        def one(style, opt, val):
            try:
                st.configure(style, **{opt: val})
            except Exception:
                pass

        def many(style, pairs):
            for opt, val in pairs.items():
                one(style, opt, val)

        def mapping(style, opt, states):
            try:
                st.map(style, **{opt: states})
            except Exception:
                pass

        # 现代蓝白配色（参考 GitHub / Vercel 浅色风）
        C_BG    = "#FFFFFF"   # 主背景
        C_SOFT  = "#F6F8FA"   # 次要底 / 按钮底
        C_INK   = "#1F2328"   # 主文字
        C_SUB   = "#656D76"   # 次文字
        C_BLUE  = "#2563EB"   # 主色
        C_BLUE_H= "#1D4ED8"   # hover
        C_BLUE_A= "#1447C7"   # pressed
        C_LINE  = "#D0D7DE"   # 描边
        C_WHITE = "#FFFFFF"

        many("TFrame", {"background": C_BG})
        many("TLabel", {"background": C_BG, "foreground": C_INK, "font": FONT})
        many("TLabelframe", {"background": C_BG, "bordercolor": C_LINE,
                             "relief": "groove", "borderwidth": 1})
        many("TLabelframe.Label", {"background": C_BG, "foreground": C_BLUE,
                                   "font": FONT_B})

        many("TButton", {"font": FONT, "padding": (10, 5), "background": C_SOFT,
                         "foreground": C_INK, "bordercolor": C_LINE,
                         "relief": "flat", "focuscolor": C_SOFT})
        mapping("TButton", "background", [("active", "#E9EDF2"),
                                          ("pressed", "#DDE3EA"),
                                          ("disabled", "#F2F4F7")])
        mapping("TButton", "foreground", [("disabled", "#9AA4B0")])

        many("Run.TButton", {"font": FONT_B, "padding": (12, 6),
                             "background": C_BLUE, "foreground": C_WHITE,
                             "bordercolor": C_BLUE, "relief": "flat",
                             "focuscolor": C_BLUE})
        mapping("Run.TButton", "background", [("active", C_BLUE_H),
                                              ("pressed", C_BLUE_A),
                                              ("disabled", "#B9C6E4")])
        mapping("Run.TButton", "foreground", [("disabled", "#EDF0F5")])

        many("TEntry", {"fieldbackground": C_WHITE, "foreground": C_INK,
                        "bordercolor": C_LINE, "padding": (6, 4),
                        "insertcolor": C_BLUE})
        mapping("TEntry", "bordercolor", [("focus", C_BLUE)])
        many("TCombobox", {"fieldbackground": C_WHITE, "background": C_WHITE,
                           "foreground": C_INK, "bordercolor": C_LINE,
                           "padding": (6, 4), "arrowcolor": C_SUB})
        mapping("TCombobox", "bordercolor", [("focus", C_BLUE)])
        many("TRadiobutton", {"background": C_BG, "foreground": C_INK,
                              "font": FONT, "selectcolor": C_BLUE})
        mapping("TRadiobutton", "background", [("active", C_BG)])
        many("Vertical.TScrollbar", {"background": C_SOFT, "troughcolor": C_BG,
                                     "bordercolor": C_LINE, "arrowcolor": C_SUB})

    def _lbl(self, parent, text, row, col, **kw):
        ttk.Label(parent, text=text).grid(row=row, column=col, sticky="w", padx=6, pady=3, **kw)

    def _build(self):
        # 整个页面塞进 Canvas：内容比窗口高时，右侧出现滚动条，可以从头滚到底（含最下方日志）
        outer = ttk.Frame(self)
        outer.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(outer, background="#FFFFFF", highlightthickness=0,
                                borderwidth=0, takefocus=0)
        self.vsb = ttk.Scrollbar(outer, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        root = ttk.Frame(self.canvas, padding=10)
        self._inner = root
        self._win = self.canvas.create_window((0, 0), window=root, anchor="nw")
        root.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.bind_all("<MouseWheel>", self._on_wheel)
        self.bind_all("<Button-4>", self._on_wheel)
        self.bind_all("<Button-5>", self._on_wheel)

        # 顶部：引擎选择
        top = ttk.LabelFrame(root, text="引擎（按固件批次选择）", padding=10)
        top.pack(fill="x", pady=(0, 8))
        self.engine = tk.StringVar(value="python")
        ttk.Radiobutton(top, text="Python 核心（内置 · v1/v2/re_rand34）",
                        variable=self.engine, value="python", command=self._on_engine).grid(
                            row=0, column=0, sticky="w", padx=6)
        ttk.Radiobutton(top, text="Go 核心（外置 exe · V1/V2/V3 rerand22/34 · MIPS）",
                        variable=self.engine, value="go", command=self._on_engine).grid(
                            row=0, column=1, sticky="w", padx=6)
        self.go_status = ttk.Label(top, text="", foreground="#7a5c00")
        self.go_status.grid(row=1, column=0, columnspan=2, sticky="w", padx=6, pady=(4, 0))
        self._refresh_go_status()

        # 连接 + 凭据
        conn = ttk.LabelFrame(root, text="连接与凭据", padding=10)
        conn.pack(fill="x", pady=(0, 8))
        # 左右两栏，每栏内部只有「标签 + 输入」两列，宽度可控、绝不把输入框挤出窗口
        cols = ttk.Frame(conn)
        cols.pack(fill="x")
        left_c = ttk.Frame(cols); left_c.pack(side="left", fill="x", expand=True, padx=(0, 12))
        right_c = ttk.Frame(cols); right_c.pack(side="left", fill="x", expand=True)

        # 左栏
        ttk.Label(left_c, text="光猫 IP").grid(row=0, column=0, sticky="w", pady=3)
        self.ip = ttk.Entry(left_c, width=20); self.ip.insert(0, "192.168.1.1")
        self.ip.grid(row=0, column=1, sticky="w", padx=(6, 0), pady=3)

        ttk.Label(left_c, text="凭据预设").grid(row=1, column=0, sticky="w", pady=3)
        self.preset = ttk.Combobox(left_c, width=22, state="readonly",
                                   values=[p[0] for p in CRED_PRESETS])
        self.preset.current(0)
        self.preset.grid(row=1, column=1, sticky="w", padx=(6, 0), pady=3)
        self.preset.bind("<<ComboboxSelected>>", self._on_preset)

        ttk.Label(left_c, text="用户名").grid(row=2, column=0, sticky="w", pady=3)
        self.user = ttk.Entry(left_c, width=22); self.user.insert(0, "CMCCAdmin")
        self.user.grid(row=2, column=1, sticky="w", padx=(6, 0), pady=3)

        ttk.Label(left_c, text="客户端 MAC").grid(row=3, column=0, sticky="w", pady=3)
        self.mac = ttk.Entry(left_c, width=22)
        self.mac.grid(row=3, column=1, sticky="w", padx=(6, 0), pady=3)
        self.btn_mgmt = ttk.Button(left_c, text="□ 启用管理 MAC", command=self._toggle_mgmt_mac)
        self.btn_mgmt.grid(row=4, column=1, sticky="w", padx=(6, 0), pady=(0, 3))

        # 右栏
        ttk.Label(right_c, text="HTTP 端口").grid(row=0, column=0, sticky="w", pady=3)
        self.port = ttk.Entry(right_c, width=9); self.port.insert(0, "80")
        self.port.grid(row=0, column=1, sticky="w", padx=(6, 0), pady=3)
        ttk.Label(right_c, text="Telnet 端口").grid(row=0, column=2, sticky="w", padx=(14, 0), pady=3)
        self.tport = ttk.Entry(right_c, width=9); self.tport.insert(0, "23")
        self.tport.grid(row=0, column=3, sticky="w", padx=(6, 0), pady=3)

        ttk.Label(right_c, text="密码").grid(row=1, column=0, sticky="w", pady=3)
        self.passwd = ttk.Entry(right_c, width=22, show="*"); self.passwd.insert(0, "aDm8H%MdA")
        self.passwd.grid(row=1, column=1, sticky="w", padx=(6, 0), pady=3)

        ttk.Label(right_c, text="设备 MAC").grid(row=2, column=0, sticky="w", pady=3)
        self.devmac = ttk.Entry(right_c, width=22)
        self.devmac.grid(row=2, column=1, sticky="w", padx=(6, 0), pady=3)

        # 说明文字跨整宽
        ttk.Label(conn,
                  text="客户端 MAC 留空则自动探测；走隧道/跨网段时填出口网卡 MAC。"
                       "报 info error 时点「启用管理 MAC」自动填入并锁定中兴通吃值 %s"
                       "（开/关一键切换，无需真改本机网卡）。" % MGMT_MAC,
                  foreground="#656D76").pack(fill="x", pady=(6, 0))
        ttk.Label(conn,
                  text="✓ Telnet 账号：固化后固定为  root / Zte521　｜　①开临时 Telnet 时拿到的是随机账号，成功后打印在下方实时日志",
                  foreground="#2563EB",
                  font=("Microsoft YaHei UI", 10, "bold")).pack(fill="x", pady=(3, 0))
        ttk.Label(conn,
                  text="（上方「用户名/密码」是 Web 工厂模式登录用的超管账号，与 Telnet 账号不是一回事。）",
                  foreground="#656D76").pack(fill="x", pady=(2, 0))

        # 选项
        opt = ttk.LabelFrame(root, text="选项", padding=10)
        opt.pack(fill="x", pady=(0, 8))
        # 用显式 ✓ / □ 标记，避免不同 ttk 主题把选中态画成叉号
        self.adapt = tk.BooleanVar(value=True)
        self.chk_adapt = ttk.Label(opt, text="", cursor="hand2")
        self.chk_adapt.grid(row=0, column=0, sticky="w", padx=6)
        self.chk_adapt.bind("<Button-1>", self._toggle_adapt)
        self._refresh_adapt()
        self._lbl(opt, "Go proof 布局", 0, 2)
        self.proof = ttk.Combobox(opt, width=10, state="readonly",
                                  values=["rerand22", "rerand34"])
        self.proof.current(0)
        self.proof.grid(row=0, column=3, sticky="w")
        ttk.Label(opt, text="rerand22=2024/25 固件；rerand34=2026 固件。Go 核心会先自动探测。",
                  foreground="#666").grid(row=1, column=0, columnspan=5, sticky="w", padx=6, pady=(3, 0))

        self._lbl(opt, "已有临时账号（②失败时改用）", 2, 0)
        self._lbl(opt, "用户名", 2, 1)
        self.tmp_user = ttk.Entry(opt, width=18)
        self.tmp_user.grid(row=2, column=2, sticky="w")
        self._lbl(opt, "密码", 2, 3)
        self.tmp_pass = ttk.Entry(opt, width=18, show="*")
        self.tmp_pass.grid(row=2, column=4, sticky="w")
        ttk.Label(opt,
                  text="工厂通道一台设备通常只能走一次；若②报 401 / 连接被拒，"
                       "填入①当时拿到的临时账号，点④直接固化，别反复重试。",
                  foreground="#666").grid(row=3, column=0, columnspan=5, sticky="w", padx=6, pady=(3, 0))

        # 操作按钮
        btns = ttk.Frame(root, padding=(0, 2))
        btns.pack(fill="x", pady=(0, 8))
        self.btn_temp = ttk.Button(btns, text="① 开临时 Telnet", style="Run.TButton",
                                   command=lambda: self._run("temp"))
        self.btn_solid = ttk.Button(btns, text="② 固化（原地重启 telnetd）",
                                    command=lambda: self._run("solidify"))
        self.btn_reboot = ttk.Button(btns, text="③ 固化并重启设备",
                                     command=lambda: self._run("solidify_reboot"))
        self.btn_escape = ttk.Button(btns, text="④ 用已有临时账号固化",
                                     command=lambda: self._run("solidify_login"))
        self.btn_test = ttk.Button(btns, text="自检", command=self._self_test)
        self.btn_clear = ttk.Button(btns, text="清空日志", command=self._clear_log)
        self.btn_copy = ttk.Button(btns, text="复制日志", command=self._copy_log)
        for i, b in enumerate([self.btn_temp, self.btn_solid, self.btn_reboot,
                               self.btn_escape, self.btn_test, self.btn_clear, self.btn_copy]):
            b.grid(row=0, column=i, padx=(0, 6), pady=3)

        # 日志
        logf = ttk.LabelFrame(root, text="实时日志", padding=6)
        logf.pack(fill="both", expand=True)
        self.log = tk.Text(logf, wrap="word", height=16,
                           font=(LOG_FONT_FAMILY, LOG_FONT_SIZE), background="#FFFFFF",
                           foreground="#000000", insertbackground="#000000",
                           highlightbackground="#D0D7DE", highlightthickness=1,
                           borderwidth=0, selectbackground="#D3E3FD", padx=10, pady=8,
                           spacing1=3, spacing3=3)
        sb = ttk.Scrollbar(logf, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        _lf = (LOG_FONT_FAMILY, LOG_FONT_SIZE, "bold")
        self.log.tag_config("err", foreground="#CF222E", font=_lf)
        self.log.tag_config("ok", foreground="#1A7F37", font=_lf)
        self.log.tag_config("cmd", foreground="#2563EB", font=_lf)

        self.status = ttk.Label(root, text="就绪  ·  仅用于你自己的设备；写 flash / 上传固件时严禁断电",
                                foreground="#5F6368")
        self.status.pack(anchor="w", pady=(6, 0))

    # ---------------- 事件 ----------------
    def _on_preset(self, _=None):
        idx = self.preset.current()
        _, u, p = CRED_PRESETS[idx]
        self.user.delete(0, "end"); self.user.insert(0, u)
        self.passwd.delete(0, "end"); self.passwd.insert(0, p)

    def _refresh_adapt(self):
        """勾选=✓，未勾选=□；Go 核心下该选项无效但保留可见。"""
        mark = "✓" if self.adapt.get() else "□"
        suffix = "" if self.engine.get() == "python" else "  〔仅 Python 核心生效〕"
        color = "#222" if self.adapt.get() else "#666"
        if self.engine.get() != "python":
            color = "#999"
        self.chk_adapt.configure(
            text="%s 新固件适配模式（2024-10+，Python 核心）%s" % (mark, suffix),
            foreground=color)

    def _toggle_adapt(self, _=None):
        if self.engine.get() != "python":
            self._log("[提示] 新固件适配模式只对 Python 核心生效", "cmd")
            return
        self.adapt.set(not self.adapt.get())
        self._refresh_adapt()
        self._log("[选项] 新固件适配模式：%s" % ("开启" if self.adapt.get() else "关闭"), "cmd")

    def _toggle_mgmt_mac(self):
        """开/关一键切换：开启时填入并锁定管理 MAC，所有操作自动带上它。"""
        on = getattr(self, "mgmt_on", False)
        if on:
            self.mac.configure(state="normal")
            self.mac.delete(0, "end")
            self.mgmt_on = False
            self.btn_mgmt.configure(text="□ 启用管理 MAC")
            self._log("[MAC] 已关闭管理 MAC，客户端 MAC 恢复手动输入 / 自动探测", "cmd")
        else:
            self.mac.configure(state="normal")
            self.mac.delete(0, "end")
            self.mac.insert(0, MGMT_MAC)
            self.mac.configure(state="readonly")
            self.mgmt_on = True
            self.btn_mgmt.configure(text="✓ 管理 MAC 已启用")
            self._log("[MAC] 已启用管理 MAC %s（锁定；所有操作自动使用）" % MGMT_MAC, "cmd")

    def _on_engine(self):
        self._refresh_go_status()
        eng = self.engine.get()
        self._refresh_adapt()
        self.proof.configure(state="readonly" if eng == "go" else "disabled")
        self.btn_escape.configure(state="normal" if eng == "python" else "disabled")
        self._log("[引擎] 已切换为 %s 核心" % ("Python" if eng == "python" else "Go"), "cmd")

    # ---------------- 整页滚动 ----------------
    def _autosize(self):
        """按内容实际高度定窗口大小：装得下就一次显示全，装不下就靠右侧滚动条。"""
        try:
            self.update_idletasks()
            need_w = self._inner.winfo_reqwidth() + 28
            need_h = self._inner.winfo_reqheight() + 8
            scr_w, scr_h = self.winfo_screenwidth(), self.winfo_screenheight()
            win_w = min(max(1000, need_w), max(820, scr_w - 80))
            win_h = min(max(620, need_h), max(520, scr_h - 120))
            self.geometry("%dx%d" % (win_w, win_h))
        except Exception:
            pass

    def _on_inner_configure(self, _=None):
        """内容尺寸变了就刷新可滚动范围。"""
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except Exception:
            pass

    def _on_canvas_configure(self, event):
        """视口变化：内容宽度跟随窗口；比视口矮时撑满高度，日志区仍可继续拉伸。"""
        try:
            need = self._inner.winfo_reqheight()
            self.canvas.itemconfigure(self._win, width=event.width,
                                      height=max(event.height, need))
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        except Exception:
            pass

    def _on_wheel(self, event):
        """滚轮滚整页；指针在日志框 / 下拉框上时交给控件自己处理。"""
        w = self.winfo_containing(event.x_root, event.y_root)
        while w is not None:
            if w is self.log or isinstance(w, WHEEL_SELF):
                return None
            w = getattr(w, "master", None)
        first, last = self.canvas.yview()
        if first <= 0.0 and last >= 1.0:      # 内容装得下，整页不用滚
            return None
        num = getattr(event, "num", None)
        if num == 4:
            step = -1
        elif num == 5:
            step = 1
        else:
            step = -1 if getattr(event, "delta", 0) > 0 else 1
        self.canvas.yview_scroll(step * 3, "units")
        return "break"

    def _refresh_go_status(self):
        path = go_exe_path()
        if os.path.isfile(path):
            # 找得到就静默可用，不再显示「Go 引擎可用：<临时路径>」这句
            self.go_status.configure(text="")
            self.go_status.grid_remove()
        else:
            self.go_status.grid()
            self.go_status.configure(
                text="Go 引擎 exe 未找到（%s）；请用 GitHub Actions 的 build-gui 编译，或只用 Python 核心。" % path,
                foreground="#c0392b")

    def _set_busy(self, busy):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_temp, self.btn_solid, self.btn_reboot, self.btn_test):
            b.configure(state=state)
        if busy:
            self.status.configure(text="运行中…")
        else:
            self.status.configure(text="就绪  ·  仅用于你自己的设备；写 flash / 上传固件时严禁断电")

    # ---------------- 日志 ----------------
    def _log(self, text, tag=None):
        self.log.insert("end", text + "\n", tag or ())
        self.log.see("end")

    def _drain_log(self):
        try:
            while True:
                line = self.logq.get_nowait()
                if line is None:  # worker 结束哨兵
                    self._set_busy(False)
                    continue
                tag = "err" if any(k in line for k in
                                   ("failed", "error", "拒绝", "Traceback", "失败", "Fatal")) else None
                if ("login verified" in line or "Permanent Telnet" in line
                        or "成功" in line or "[Telnet 账号]" in line):
                    tag = "ok"
                self._log(line, tag)
        except queue.Empty:
            pass
        self.after(120, self._drain_log)

    def _clear_log(self):
        self.log.delete("1.0", "end")

    def _copy_log(self):
        self.clipboard_clear()
        self.clipboard_append(self.log.get("1.0", "end"))

    # ---------------- 任务 ----------------
    def _opts(self, action):
        return {
            "action": "solidify" if action == "solidify" else (
                      "solidify-login" if action == "solidify_login" else "temp"),
            "ip": self.ip.get().strip() or "192.168.1.1",
            "port": int(self.port.get().strip() or 80),
            "user": self.user.get(),
            "pass": self.passwd.get(),
            "telnet_port": int(self.tport.get().strip() or 23),
            "mac": self.mac.get().strip(),
            "dev_mac": self.devmac.get().strip(),
            "adapt": self.adapt.get(),
            "mode": "reboot" if action == "solidify_reboot" else "restart",
            "temp_user": self.tmp_user.get().strip(),
            "temp_pass": self.tmp_pass.get().strip(),
        }

    def _run(self, action):
        if self.busy:
            return
        if action == "solidify_reboot":
            if not messagebox.askyesno("确认", "将重启光猫设备，业务会短暂中断。确认继续？"):
                return
        self._log("\n>>> %s  [%s 核心]" % (
            action, "Python" if self.engine.get() == "python" else "Go"), "cmd")
        self._set_busy(True)
        self.cancel.clear()
        if self.engine.get() == "python":
            t = threading.Thread(target=self._worker_python, args=(action,), daemon=True)
        else:
            t = threading.Thread(target=self._worker_go, args=(action,), daemon=True)
        t.start()

    def _worker_python(self, action):
        opts = self._opts(action)
        if action == "solidify_login" and (not opts["temp_user"] or not opts["temp_pass"]):
            self.logq.put("[参数] 使用「④ 用已有临时账号固化」前，请先填入①开临时 Telnet 时拿到的临时账号和密码")
            self.logq.put(None)
            return
        try:
            core.run_task(opts)
            self.logq.put("[完成] 任务结束")
        except Exception as exc:
            self.logq.put("[失败] %s: %s" % (type(exc).__name__, exc))
        finally:
            self.logq.put("[Telnet 账号] 固化后登录：root / Zte521；临时账号为随机值，见日志中的 temp user / temp password")
            self.logq.put(None)

    def _worker_go(self, action):
        exe = go_exe_path()
        if not os.path.isfile(exe):
            self.logq.put("[失败] 未找到 Go 引擎：%s。请在 Actions 里运行 build-gui 生成 exe。" % exe)
            self.logq.put(None)
            return
        if action == "solidify_login":
            self.logq.put("[提示] Go 核心不支持「④ 用已有临时账号固化」，请切到 Python 核心")
            self.logq.put(None)
            return
        cmd = [exe, "-i", self.ip.get().strip() or "192.168.1.1"]
        if self.user.get():
            cmd += ["--user", self.user.get()]
        if self.passwd.get():
            cmd += ["--pass", self.passwd.get()]
        if self.mac.get().strip():
            cmd += ["-m", self.mac.get().strip()]
        cmd += ["--proof", self.proof.get()]
        if action == "solidify":
            cmd += ["--telnet"]
        elif action == "solidify_reboot":
            cmd += ["--telnet-restart"]
        self.logq.put("[命令] " + " ".join(cmd))
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True,
                                         encoding="utf-8", errors="replace",
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            LogPipe(self.proc.stdout, self.logq).start()
            code = self.proc.wait()
            self.logq.put("[完成] Go 引擎退出码 %d" % code)
        except Exception as exc:
            self.logq.put("[失败] 启动 Go 引擎失败：%s" % exc)
        finally:
            self.proc = None
            self.logq.put("[Telnet 账号] 固化后登录：root / Zte521；临时账号为随机值，见日志中的 temp user / temp password")
            self.logq.put(None)

    def _self_test(self):
        if self.busy:
            return
        self._clear_log()
        self._log(">>> 运行 Python 核心协议自检…", "cmd")
        ok = core.self_test()
        self._log("自检结果：%s" % ("通过" if ok else "失败"), "ok" if ok else "err")

    def on_close(self):
        # 恢复 stdout，避免解释器退出时对被包装对象的 flush 报错
        try:
            sys.stdout.flush(); sys.stderr.flush()
        except Exception:
            pass
        sys.stdout = self._real_stdout
        sys.stderr = self._real_stderr
        self.destroy()


if __name__ == "__main__":
    app = App()
    app.protocol("WM_DELETE_WINDOW", app.on_close)
    app.mainloop()
