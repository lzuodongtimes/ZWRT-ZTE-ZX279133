#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Package traceless/zte133-flash bootweb kit into one ready-to-run zip.

Usage:
  python3 scripts/package-bootweb.py \
      --src src/flash-script \
      --image build-f7005/bootweb-f7005-becab8d8-ubi.img \
      --image build-f7005/bootweb-f7005-8b8a9c40-ubi.img \
      --extra build-f7005/offline-verification.json \
      --extra release-f7005/SUPPORTED-MODELS.txt \
      --out release-f7005/f7005-bootweb-kit-<sha>.zip

The zip root mirrors flash-script/ (bootweb_menu.py and all Python deps, mtdrw,
kexec-kit/) and puts the bootweb images next to bootweb_menu.py so the menu's
self-check (`find_one`) picks them up directly after extraction.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import zipfile

PYTHON_DEPS = (
    "aes_ecb.py", "boards.py", "bootweb_env.py", "bootweb_kexec.py",
    "bootweb_menu.py", "bootweb_mtdrw.py", "tftp_server.py", "zteonu.py",
)

README = """F7005MV3 免拆刷机整包 (traceless/zte133-flash)
================================================

Windows 下直接解压本 zip 到任意文件夹即可，无需安装、无需再下载其他文件。

目录内容:
  bootweb_menu.py             主菜单，运行: python bootweb_menu.py
  aes_ecb.py boards.py bootweb_env.py bootweb_kexec.py
  bootweb_mtdrw.py zteonu.py tftp_server.py     全部 Python 依赖
  mtdrw                       设备端读写程序（菜单自动调用）
  kexec-kit/                  完整 kexec 工具包（Image-diag / kexec / initramfs 模板等）
  bootweb-f7005-becab8d8-ubi.img   F7005MV3 镜像，对应 U-Boot 指纹 becab8d8
  bootweb-f7005-8b8a9c40-ubi.img   F7005MV3 镜像，对应 U-Boot 指纹 8b8a9c40
  offline-verification.json   离线校验报告
  SUPPORTED-MODELS.txt        支持机型、镜像精确 SHA256 与指纹对照

使用步骤（先开启并固化 Telnet root/Zte521，务必先做全片备份）:
  1. python bootweb_menu.py -> 选 [1] F7005MV3 -> 选连接方式 -> [1] 自检/巡检
     按自检输出的 U-Boot 指纹，只保留匹配的那一个 bootweb-f7005-*-ubi.img
     在本目录（把另一个移走，避免菜单误选）。
  2. [2] 备份 env/指纹 -> [3] 写 bootweb -> [4] 写 env 引导参数
     5 分区 OpenWrt 会自动使用 kexec-kit/ 的临时诊断内核路径。
  3. [5] 重启进 bootweb：LAN 灯亮时按住 Reset 3-4 秒，电脑设 192.168.9.2/24，
     浏览器打开 http://192.168.9.1 上传 sysupgrade.bin。
  4. 进系统后验收 /proc/mtd。

注意:
  - 镜像绑定本机 0x0..0x20000 的 U-Boot SHA256 指纹，严禁跨批次/跨机型刷写。
  - 写 flash 前务必备份 env 与整片闪存，全程严禁断电。
  - 上游标注 telnet/SSH bootstrap 步骤尚未完全真机验证；失败请用 TTL + TFTP
    initramfs 兜底。
  - kexec-kit/Image-diag* 仅用于安装流程，不能作为日常固件发布。
  - 完整上游源码见同 Release 的 source-*.tar.gz。
"""


def zip_add(z: zipfile.ZipFile, rel: str, data: bytes, executable: bool = False) -> None:
    zi = zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0))
    zi.create_system = 3  # Unix, so external_attr carries POSIX permission bits
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = (0o100755 if executable else 0o100644) << 16
    z.writestr(zi, data)


def add_tree(z: zipfile.ZipFile, root: pathlib.Path, prefix: str) -> int:
    count = 0
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = prefix + p.relative_to(root).as_posix()
        exec_bit = os.access(p, os.X_OK) or p.name in ("kexec", "init", "mtdrw") \
            or p.suffix == ".sh"
        zip_add(z, rel, p.read_bytes(), executable=exec_bit)
        count += 1
    return count


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="upstream flash-script directory")
    ap.add_argument("--image", action="append", default=[], help="bootweb image (repeatable)")
    ap.add_argument("--extra", action="append", default=[], help="extra file placed at zip root")
    ap.add_argument("--out", required=True, help="output .zip path")
    a = ap.parse_args()

    src = pathlib.Path(a.src)
    kit = src / "kexec-kit"
    mtdrw = src / "mtdrw"
    if not kit.is_dir() or not mtdrw.is_file():
        raise SystemExit("missing kexec-kit/ or mtdrw under %s" % src)

    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for name in PYTHON_DEPS:
            p = src / name
            if not p.is_file():
                raise SystemExit("missing dependency: %s" % p)
            zip_add(z, name, p.read_bytes())
        zip_add(z, "mtdrw", mtdrw.read_bytes(), executable=True)
        kit_files = add_tree(z, kit, "kexec-kit/")
        for image in a.image:
            p = pathlib.Path(image)
            if not p.is_file():
                raise SystemExit("missing image: %s" % p)
            zip_add(z, p.name, p.read_bytes())
        for extra in a.extra:
            p = pathlib.Path(extra)
            if not p.is_file():
                raise SystemExit("missing extra file: %s" % p)
            zip_add(z, p.name, p.read_bytes())
        zip_add(z, "README.txt", README.encode("utf-8"))

    with zipfile.ZipFile(out) as z:
        bad = z.testzip()
        if bad:
            raise SystemExit("zip CRC failed: %s" % bad)
        print("wrote %s (%d bytes, %d files, kexec-kit files=%d)"
              % (out, out.stat().st_size, len(z.infolist()), kit_files))


if __name__ == "__main__":
    main()
