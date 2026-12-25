#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""编译时从上游 README / 机型表自动生成 Release 支持机型说明。

每次构建都会读取刚 clone 的上游源码，因此上游新增或调整支持机型时，
本说明会随同一批产物自动更新，不需要手工维护。
"""
from __future__ import annotations

import argparse
import ast
import pathlib
import re

KEY = re.compile(
    r"ZX2791\d\d|支持|不支持|适用|仅限|严禁|机型|型号|"
    r"F\d{4}|G\d{4}|SG\d{3}|SK-D\d{3,4}|HX5-|DCMG",
    re.I,
)
MODEL = re.compile(
    r"\b(?:F\d{4}[A-Z0-9]{0,4}|G\d{4}[A-Z0-9]{0,4}|SG\d{3}[A-Z]|"
    r"SK-D\d{3,4}[A-Z]*|HX5-[A-Za-z0-9-]+|DCMG\d{3,4}|ZX2791\d\d)\b"
)


def board_names(path: pathlib.Path) -> list[str]:
    """从 boards.py 解析 Board(name=...) 得到权威机型表。"""
    if not path.exists():
        return []
    tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    names: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        fname = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
        if fname != "Board":
            continue
        for kw in node.keywords:
            if kw.arg == "name" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                if kw.value.value not in names:
                    names.append(kw.value.value)
    return names


def readme_excerpt(path: pathlib.Path, limit: int = 14) -> list[str]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    picked: list[str] = []
    seen: set[str] = set()
    for idx, raw in enumerate(lines[:400]):
        s = raw.strip().lstrip("|>*-• ").strip()
        if not s or len(s) > 300 or s in seen or s.startswith("http"):
            continue
        if any(ch in s for ch in ("├──", "└──", "│")) or s.startswith("# ") and idx > 4:
            continue  # 跳过目录树与代码注释
        if re.search(r"^(python3|zx_bootweb_ctl|cp |make |curl )", s):
            continue
        # 前 5 行概览 + 明确声明支持/适用/限制的行
        if idx < 5 or re.search(r"支持|不支持|适用|仅限|严禁|机型表|Board|ZX2791", s):
            seen.add(s)
            picked.append(s)
        if len(picked) >= limit:
            break
    return picked


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="上游  owner/repo")
    ap.add_argument("--sha", required=True, help="上游  commit sha")
    ap.add_argument("--readme", required=True, help="上游  README.md 路径")
    ap.add_argument("--boards", default="", help="可选：boards.py 路径")
    ap.add_argument("--out", required=True, help="输出说明文档")
    ap.add_argument("--summary-out", default="", help="输出 release body 摘要")
    args = ap.parse_args()

    readme = pathlib.Path(args.readme)
    excerpt = readme_excerpt(readme)
    names = board_names(pathlib.Path(args.boards)) if args.boards else []
    models = sorted(set(MODEL.findall(readme.read_text(encoding="utf-8", errors="replace")[:80000])))

    out = [
        "支持的光猫型号与编译说明（编译时自动从上游生成）",
        "=" * 56,
        "上游仓库: %s" % args.source,
        "上游提交: %s" % args.sha,
        "",
    ]
    if names:
        out += ["【机型表 / 权威】来自上游 boards.py 的 Board 定义："]
        out += ["  - " + n for n in names]
        out += [""]
    out += ["【上游 README 支持范围原文摘录】"]
    out += ["  " + s for s in excerpt]
    out += [""]
    out += ["【上游 README 中出现的型号/芯片索引（含测试机与明确不支持的型号，以原文摘录为准）】"]
    out += ["  " + ", ".join(models) if models else "  （未识别到型号，请直接查看上游 README）"]
    out += [""]
    out += ["说明：本文件每次编译都从本次源码重新生成；上游机型变动会同步体现在下一次 Release 中。"]

    dest = pathlib.Path(args.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("wrote", dest, "boards=", names, "models=", len(models), "excerpt=", len(excerpt))

    if args.summary_out:
        # 优先用上游 README 明确的支持范围声明，避免把"不支持/测试机"混进支持列表
        scope = [
            s for s in excerpt
            if re.search(r"专为|适用|仅限|机型表|不支持", s)
            and re.search(r"ZX2791|F\d{4}|G\d{4}|SG\d{3}", s)
            and len(s) < 400
        ]
        if names:
            summary = "机型表： " + " / ".join(names)
            if scope:
                summary += "\n" + scope[0][:260]
        elif scope:
            summary = scope[0][:300]
        elif models:
            summary = "上游文本型号索引（含原文提及的不支持/测试机，以文档内支持范围摘录为准）： " + " / ".join(models[:12])
        else:
            summary = "请查看附件 SUPPORTED-MODELS.txt"
        pathlib.Path(args.summary_out).write_text(summary + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
