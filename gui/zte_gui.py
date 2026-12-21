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

界面全部使用 tk 原生控件（不用 ttk 主题）——颜色写在控件上，
PyInstaller 打包后不依赖任何 ttk 主题资源，浅色风稳定生效。
"""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox

import zteonu_telnet as core

APP_TITLE = "ZTE 光猫 Telnet 工具箱  ·  ZX279133 统一前端"
VERSION = "2.0.0"
LOG_FONT_SIZE = 12          # 日志默认字号（可点 A-/A+ 调整）
LOG_FONT_FAMILY = "Microsoft YaHei UI"   # 中文字体，避免 Consolas 回退宋体发虚

# 浅色风配色：所有颜色直接写在 tk 控件上，不经过 ttk 主题
WHITE    = "#FFFFFF"
INK      = "#1A1C1E"
SUBINK   = "#5F6368"
BLUE     = "#2563EB"
BLUE_D   = "#1D4ED8"
BLUE_LT  = "#E8F0FE"
LINE     = "#D7DBE0"
SOFT     = "#F1F3F6"
OK_GREEN = "#0B6E3A"
ERR_RED  = "#B3261E"
WARN     = "#8A5A00"
FONT     = ("Microsoft YaHei UI", 10)
FONT_B   = ("Microsoft YaHei UI", 10, "bold")
FONT_SM  = ("Microsoft YaHei UI", 9)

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
        self.geometry("1000x820")
        self.minsize(900, 700)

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
        self.after(120, self._drain_log)

    # ---------------- 界面 ----------------
    def _style(self):
        """窗口底色设为纯白；控件颜色在 _build 里逐个写死。"""
        self.configure(bg=WHITE)

    def _mkframe(self, parent, text=None):
        """带浅色描边、白色底面的分组框（tk 原生，外观不依赖主题）。"""
        kw = dict(bg=WHITE, bd=1, relief="groove")
        if text:
            kw.update(text="  " + text + "  ", fg=BLUE, font=FONT_B)
        return tk.LabelFrame(parent, **kw)

    def _lbl(self, parent, text, row, col, **kw):
        tk.Label(parent, text=text, bg=WHITE, fg=INK, font=FONT,
                 anchor="w").grid(row=row, column=col, sticky="w", padx=6, pady=3, **kw)

    def _entry(self, parent, width=18, show=None):
        kw = dict(width=width, bg=WHITE, fg=INK, font=FONT,
                  insertbackground=BLUE, relief="solid", bd=1, highlightthickness=0)
        if show:
            kw["show"] = show
        return tk.Entry(parent, **kw)

    def _button(self, parent, text, command, primary=False, width=None):
        kw = dict(text=text, command=command, font=FONT_B if primary else FONT,
                  relief="flat", bd=1, cursor="hand2",
                  activebackground=BLUE_D if primary else SOFT)
        if primary:
            kw.update(bg=BLUE, fg=WHITE, activeforeground=WHITE, padx=12, pady=6)
        else:
            kw.update(bg=SOFT, fg=INK, activeforeground=INK, padx=8, pady=5)
        if width:
            kw["width"] = width
        return tk.Button(parent, **kw)

    def _dropdown(self, parent, var, values, width=28):
        m = tk.Menubutton(parent, textvariable=var, width=width, bg=WHITE, fg=INK,
                          font=FONT, relief="solid", bd=1, highlightthickness=0,
                          indicatoron=True, direction="below", cursor="hand2")
        menu = tk.Menu(m, tearoff=0, bg=WHITE, fg=INK, activebackground=BLUE,
                       activeforeground=WHITE, font=FONT)
        for v in values:
            menu.add_radiobutton(label=v, variable=var)
        m.configure(menu=menu)
        return m

    def _build(self):
        root = tk.Frame(self, bg=WHITE, padx=12, pady=10)
        root.pack(fill="both", expand=True)

        # 顶部：引擎选择
        top = self._mkframe(root, "引擎（按固件批次选择）")
        top.pack(fill="x", pady=(0, 8))
        self.engine = tk.StringVar(value="python")
        tk.Radiobutton(top, text="Python 核心（内置 · v1/v2/re_rand34）",
                       variable=self.engine, value="python", command=self._on_engine,
                       bg=WHITE, fg=INK, font=FONT, selectcolor=BLUE,
                       activebackground=WHITE, anchor="w").grid(
                           row=0, column=0, sticky="w", padx=8, pady=6)
        tk.Radiobutton(top, text="Go 核心（外置 exe · V1/V2/V3 rerand22/34 · MIPS）",
                       variable=self.engine, value="go", command=self._on_engine,
                       bg=WHITE, fg=INK, font=FONT, selectcolor=BLUE,
                       activebackground=WHITE, anchor="w").grid(
                           row=0, column=1, sticky="w", padx=8, pady=6)
        self.go_status = tk.Label(top, text="", bg=WHITE, fg=WARN, font=FONT_SM,
                                  anchor="w")
        self.go_status.grid(row=1, column=0, columnspan=2, sticky="w", padx=8, pady=(0, 6))
        self._refresh_go_status()

        # 连接 + 凭据
        conn = self._mkframe(root, "连接与凭据")
        conn.pack(fill="x", pady=(0, 8))
        self._lbl(conn, "光猫 IP", 0, 0)
        self.ip = self._entry(conn, 18); self.ip.insert(0, "192.168.1.1")
        self.ip.grid(row=0, column=1, sticky="w", pady=4)
        self._lbl(conn, "HTTP 端口", 0, 2)
        self.port = self._entry(conn, 8); self.port.insert(0, "80")
        self.port.grid(row=0, column=3, sticky="w", pady=4)
        self._lbl(conn, "Telnet 端口", 0, 4)
        self.tport = self._entry(conn, 8); self.tport.insert(0, "23")
        self.tport.grid(row=0, column=5, sticky="w", pady=4)

        self._lbl(conn, "凭据预设", 1, 0)
        self.preset_var = tk.StringVar(value=CRED_PRESETS[0][0])
        self.preset = self._dropdown(conn, self.preset_var,
                                     [p[0] for p in CRED_PRESETS], 30)
        self.preset.grid(row=1, column=1, columnspan=3, sticky="w", pady=4)
        self.preset_var.trace_add("write", self._on_preset)
        self._lbl(conn, "用户名", 2, 0)
        self.user = self._entry(conn, 24); self.user.insert(0, "CMCCAdmin")
        self.user.grid(row=2, column=1, sticky="w", pady=4)
        self._lbl(conn, "密码", 2, 2)
        self.passwd = self._entry(conn, 24, show="*"); self.passwd.insert(0, "aDm8H%MdA")
        self.passwd.grid(row=2, column=3, columnspan=3, sticky="w", pady=4)

        self._lbl(conn, "客户端 MAC（SendInfo）", 3, 0)
        self.mac = self._entry(conn, 24)
        self.mac.grid(row=3, column=1, sticky="w", pady=4)
        self.btn_mgmt = self._button(conn, "□ 启用管理 MAC", self._toggle_mgmt_mac)
        self.btn_mgmt.grid(row=3, column=2, sticky="w", padx=(6, 0), pady=4)
        self._lbl(conn, "设备 MAC（newrand）", 3, 3)
        self.devmac = self._entry(conn, 24)
        self.devmac.grid(row=3, column=4, columnspan=2, sticky="w", pady=4)
        tk.Label(conn,
                 text="客户端 MAC 留空则自动探测；走隧道/跨网段时填出口网卡 MAC。"
                      "报 info error 时点「启用管理 MAC」自动填入并锁定中兴通吃值 %s"
                      "（开/关一键切换，无需真改本机网卡）。" % MGMT_MAC,
                 bg=WHITE, fg=SUBINK, font=FONT_SM, anchor="w", justify="left").grid(
                     row=4, column=0, columnspan=6, sticky="w", padx=6, pady=(2, 4))
        tk.Label(conn,
                 text="✓ Telnet 账号：固化后固定为  root / Zte521　｜　①开临时 Telnet 拿到的是随机账号，成功后打印在下方实时日志",
                 bg=WHITE, fg=BLUE, font=FONT_B, anchor="w").grid(
                     row=5, column=0, columnspan=6, sticky="w", padx=6, pady=2)
        tk.Label(conn,
                 text="（上方「用户名/密码」是 Web 工厂模式登录用的超管账号，与 Telnet 账号不是一回事。）",
                 bg=WHITE, fg=SUBINK, font=FONT_SM, anchor="w").grid(
                     row=6, column=0, columnspan=6, sticky="w", padx=6, pady=(0, 4))

        # 选项
        opt = self._mkframe(root, "选项")
        opt.pack(fill="x", pady=(0, 8))
        # 用显式 ✓ / □ 标记，避免不同主题把选中态画成叉号
        self.adapt = tk.BooleanVar(value=True)
        self.chk_adapt = tk.Label(opt, text="", bg=WHITE, font=FONT,
                                  anchor="w", cursor="hand2")
        self.chk_adapt.grid(row=0, column=0, sticky="w", padx=8, pady=6)
        self.chk_adapt.bind("<Button-1>", self._toggle_adapt)
        self._refresh_adapt()
        self._lbl(opt, "Go proof 布局", 0, 1)
        self.proof_var = tk.StringVar(value="rerand22")
        self.proof = self._dropdown(opt, self.proof_var, ["rerand22", "rerand34"], 10)
        self.proof.grid(row=0, column=2, sticky="w", pady=4)
        tk.Label(opt, text="rerand22=2024/25 固件；rerand34=2026 固件。Go 核心会先自动探测。",
                 bg=WHITE, fg=SUBINK, font=FONT_SM, anchor="w").grid(
                     row=1, column=0, columnspan=5, sticky="w", padx=8, pady=(0, 4))

        self._lbl(opt, "已有临时账号（②失败时改用）", 2, 0)
        self._lbl(opt, "用户名", 2, 1)
        self.tmp_user = self._entry(opt, 18)
        self.tmp_user.grid(row=2, column=2, sticky="w", pady=4)
        self._lbl(opt, "密码", 2, 3)
        self.tmp_pass = self._entry(opt, 18, show="*")
        self.tmp_pass.grid(row=2, column=4, sticky="w", pady=4)
        tk.Label(opt,
                 text="工厂通道一台设备通常只能走一次；若②报 401 / 连接被拒，"
                      "填入①当时拿到的临时账号，点④直接固化，别反复重试。",
                 bg=WHITE, fg=SUBINK, font=FONT_SM, anchor="w", justify="left").grid(
                     row=3, column=0, columnspan=5, sticky="w", padx=8, pady=(0, 4))

        # 操作按钮
        btns = tk.Frame(root, bg=WHITE)
        btns.pack(fill="x", pady=(0, 8))
        self.btn_temp = self._button(btns, "① 开临时 Telnet", lambda: self._run("temp"), True)
        self.btn_solid = self._button(btns, "② 固化（原地重启 telnetd）", lambda: self._run("solidify"))
        self.btn_reboot = self._button(btns, "③ 固化并重启设备", lambda: self._run("solidify_reboot"))
        self.btn_escape = self._button(btns, "④ 用已有临时账号固化", lambda: self._run("solidify_login"))
        self.btn_test = self._button(btns, "自检", self._self_test)
        self.btn_clear = self._button(btns, "清空日志", self._clear_log)
        self.btn_copy = self._button(btns, "复制日志", self._copy_log)
        for i, b in enumerate([self.btn_temp, self.btn_solid, self.btn_reboot,
                               self.btn_escape, self.btn_test, self.btn_clear, self.btn_copy]):
            b.grid(row=0, column=i, padx=(0, 6), pady=3)

        # 日志
        logf = self._mkframe(root, "实时日志")
        logf.pack(fill="both", expand=True)

        # 日志工具条：字号可调，默认就比上一版大
        logbar = tk.Frame(logf, bg=WHITE)
        logbar.pack(fill="x", pady=(0, 5))
        tk.Label(logbar, text="字号可点 A+ / A- 调整；「复制日志」可导出全文",
                 bg=WHITE, fg=SUBINK, font=FONT_SM, anchor="w").pack(side="left")
        self._button(logbar, "A-", lambda: self._zoom_log(-1), width=3).pack(side="right", padx=(3, 0))
        self._button(logbar, "A+", lambda: self._zoom_log(1), width=3).pack(side="right")
        self.log_size_lbl = tk.Label(logbar, text="%d 号" % LOG_FONT_SIZE,
                                     bg=WHITE, fg=SUBINK, font=FONT_SM)
        self.log_size_lbl.pack(side="right", padx=(0, 6))

        self.log = tk.Text(logf, wrap="word", height=16,
                           font=(LOG_FONT_FAMILY, LOG_FONT_SIZE), bg=WHITE,
                           fg="#000000", insertbackground="#000000",
                           highlightbackground=LINE, highlightthickness=1,
                           borderwidth=0, selectbackground=BLUE_LT, padx=10, pady=8,
                           spacing1=2, spacing3=2)
        sb = tk.Scrollbar(logf, orient="vertical", command=self.log.yview,
                          bg=SOFT, troughcolor=WHITE, bd=0, highlightthickness=0)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._apply_log_tags()

        self.status = tk.Label(root, text="就绪  ·  仅用于你自己的设备；写 flash / 上传固件时严禁断电",
                               bg=WHITE, fg=SUBINK, font=FONT_SM, anchor="w")
        self.status.pack(anchor="w", pady=(6, 0))

    def _apply_log_tags(self):
        """日志 tag 用深色 + 加粗，字号跟随基础字体。"""
        self.log.tag_config("err", foreground=ERR_RED, font=(LOG_FONT_FAMILY, LOG_FONT_SIZE, "bold"))
        self.log.tag_config("ok", foreground=OK_GREEN, font=(LOG_FONT_FAMILY, LOG_FONT_SIZE, "bold"))
        self.log.tag_config("cmd", foreground=BLUE, font=(LOG_FONT_FAMILY, LOG_FONT_SIZE, "bold"))

    def _zoom_log(self, delta):
        global LOG_FONT_SIZE
        LOG_FONT_SIZE = max(9, min(24, LOG_FONT_SIZE + delta))
        self.log.configure(font=(LOG_FONT_FAMILY, LOG_FONT_SIZE))
        self._apply_log_tags()
        self.log_size_lbl.configure(text="%d 号" % LOG_FONT_SIZE)

    # ---------------- 事件 ----------------
    def _on_preset(self, *_):
        label = self.preset_var.get()
        for name, u, p in CRED_PRESETS:
            if name == label:
                self.user.delete(0, "end"); self.user.insert(0, u)
                self.passwd.delete(0, "end"); self.passwd.insert(0, p)
                break

    def _refresh_adapt(self):
        """勾选=✓，未勾选=□；Go 核心下该选项无效但保留可见。"""
        mark = "✓" if self.adapt.get() else "□"
        suffix = "" if self.engine.get() == "python" else "  〔仅 Python 核心生效〕"
        color = INK if self.adapt.get() else SUBINK
        if self.engine.get() != "python":
            color = "#9AA0A6"
        self.chk_adapt.configure(
            text="%s 新固件适配模式（2024-10+，Python 核心）%s" % (mark, suffix),
            fg=color)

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
        self.proof.configure(state="normal" if eng == "go" else "disabled")
        self.btn_escape.configure(state="normal" if eng == "python" else "disabled")
        self._log("[引擎] 已切换为 %s 核心" % ("Python" if eng == "python" else "Go"), "cmd")

    def _refresh_go_status(self):
        path = go_exe_path()
        if os.path.isfile(path):
            self.go_status.configure(text="Go 引擎可用：%s" % path, fg=OK_GREEN)
        else:
            self.go_status.configure(
                text="Go 引擎 exe 未找到（%s）；请用 GitHub Actions 的 build-gui 编译，或只用 Python 核心。" % path,
                fg=ERR_RED)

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
        cmd += ["--proof", self.proof_var.get()]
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
