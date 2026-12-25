#!/usr/bin/env python3
"""Apply minimal, idempotent bugfixes to upstream traceless/zte133-flash bootstrap.

Stock F7005MV3 (14-partition /proc/mtd, mtd0 = whole flash) hits two upstream issues:

1. `bootweb_mtdrw.mtd_writable()` only parses `/tmp/mtdrw info` output, while
   `bootweb_menu.Device.__init__` skips uploading mtdrw whenever
   `write_mode != "partition"` and the device has `mtd_debug`.  On stock F7005
   `write_mode == "whole"`, so /tmp/mtdrw is absent during [1] self-check and
   writable is wrongly reported as NO even though sysfs flags == 0x400
   (MTD_WRITEABLE).  [3]/[4] then refuse to run, and write_range() hard-depends
   on /tmp/mtdrw anyway.  Fix: read sysfs flags first (via mtd_flags()), and
   always ensure /tmp/mtdrw is present in Device.__init__ (ensure_mtdrw() is a
   no-op when the MD5 already matches).

2. `boards.detect()` maps any layout containing `kernel1` + `others` to SG350H,
   misclassifying stock F7005 which has kernel1/kernel2/u-boot/whole flash.
   Fix: recognize the F7005 stock signature before the SG350H rule.

Replacements are exact and idempotent: if upstream fixes the same code later,
the corresponding patch is skipped instead of clobbering newer upstream logic.
"""

import argparse
import sys
from pathlib import Path

PATCHES = [
    (
        "bootweb_mtdrw.py",
        '''def mtd_writable(t, dev):
    info = t.run(f"/tmp/mtdrw info {dev}", 20)
    m = re.search(r"flags=(0x[0-9a-fA-F]+)", info)
    return bool(m and (int(m.group(1), 16) & 0x400))
''',
        '''def mtd_writable(t, dev):
    """Prefer sysfs MTD flags (0x400 = MTD_WRITEABLE); fall back to /tmp/mtdrw info."""
    fl = mtd_flags(t, dev)
    if fl is not None:
        return bool(fl & 0x400)
    info = t.run(f"/tmp/mtdrw info {dev}", 20)
    m = re.search(r"flags=(0x[0-9a-fA-F]+)", info)
    return bool(m and (int(m.group(1), 16) & 0x400))
''',
    ),
    (
        "bootweb_menu.py",
        '''        # SG350H 的 partitions 写入优先用项目自带 mtdrw（坏块/NAND 处理更可靠）；
        # 其他机型设备自带 mtd_debug 时可不依赖外部二进制。
        if board.write_mode == "partition" or not have_cmd(self.t, "mtd_debug"):
            ensure_mtdrw(self.t, self.ip, self.port)
''',
        '''        # 自检的 mtd_writable/mtd_erasesize 与写路径都依赖 /tmp/mtdrw，
        # 无论 write_mode 或设备是否带 mtd_debug 都必须先确保它就绪；
        # MD5 已匹配时 ensure_mtdrw() 直接返回，无额外上传开销。
        ensure_mtdrw(self.t, self.ip, self.port)
''',
    ),
    (
        "boards.py",
        '''    # SG350H 用 kernel1 和 8 个典型节点，优先匹配，避免和 F7005 的 kernel 混淆。
    if {"kernel1", "others"} <= have:
        return SG350H
''',
        '''    # 原厂 F7005MV3 同时有 u-boot / kernel1 / kernel2 / whole flash，
    # 不能仅凭 kernel1 + others 误判为 SG350H（SG350H 是单 kernel1 的 7 节点布局）。
    if {"u-boot", "kernel1", "kernel2"} <= have:
        return F7005MV3
    # SG350H 用 kernel1 和 8 个典型节点，优先匹配，避免和 F7005 的 kernel 混淆。
    if {"kernel1", "others"} <= have:
        return SG350H
''',
    ),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="path to upstream flash-script/")
    a = ap.parse_args()
    root = Path(a.src).resolve()
    applied = 0
    for name, old, new in PATCHES:
        p = root / name
        text = p.read_text(encoding="utf-8")
        if new in text:
            print(f"[skip] {name}: already patched")
            continue
        if old not in text:
            sys.exit(f"[error] {name}: expected upstream snippet not found; "
                     "upstream may have changed, review patch-bootstrap.py")
        p.write_text(text.replace(old, new, 1), encoding="utf-8")
        print(f"[patch] {name}")
        applied += 1
    print(f"bootstrap patches applied: {applied}/{len(PATCHES)}")


if __name__ == "__main__":
    main()
