#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bundle traceless/zte133-flash flash-script into one standalone Python file.

Usage:
  python3 scripts/bundle-bootweb.py --src <flash-script> --mtdrw <flash-script/mtdrw> --out <output.py>

The generated file keeps upstream source verbatim (line slices, comments intact),
deduplicates stdlib imports, inlines local modules in dependency order, embeds
the `mtdrw` device binary as base64 (extracted next to the script on first run),
and exposes the original bootweb_menu.py CLI.
"""

from __future__ import annotations

import argparse
import ast
import base64
import pathlib
import textwrap

LOCAL_MODULES = {
    "aes_ecb", "boards", "bootweb_env", "bootweb_kexec", "bootweb_menu",
    "bootweb_mtdrw", "tftp_server", "zteonu",
}
# Dependency order: leaves first, entrypoint last.
ORDER = [
    "aes_ecb.py",
    "boards.py",
    "bootweb_mtdrw.py",
    "bootweb_env.py",
    "bootweb_kexec.py",
    "bootweb_menu.py",
    "zteonu.py",
    "tftp_server.py",
]
ENTRY = "bootweb_menu.py"


def is_main_guard(node: ast.stmt) -> bool:
    if not isinstance(node, ast.If):
        return False
    test = node.test
    if not (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
            and test.left.id == "__name__" and len(test.ops) == 1
            and isinstance(test.ops[0], ast.Eq) and len(test.comparators) == 1):
        return False
    c = test.comparators[0]
    return isinstance(c, ast.Constant) and c.value == "__main__"


def is_main_func(node: ast.stmt) -> bool:
    return isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "main"


def collect_imports(tree: ast.Module) -> tuple[set[str], set[str]]:
    stdlib: set[str] = set()
    futures: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            futures.update(a.name for a in node.names)
        elif isinstance(node, ast.Import):
            for a in node.names:
                root = a.name.split(".")[0]
                if root not in LOCAL_MODULES:
                    stdlib.add("import " + a.name + (" as " + a.asname if a.asname else ""))
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in LOCAL_MODULES or node.level > 0:
                continue
            names = ", ".join(a.name + (" as " + a.asname if a.asname else "") for a in node.names)
            stdlib.add("from %s import %s" % (node.module, names))
    return stdlib, futures


def slices(path: pathlib.Path, tree: ast.Module, entry: bool) -> list[str]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    out: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)) or is_main_guard(node):
            continue
        if is_main_func(node) and not entry:
            continue
        start = node.lineno
        for dec in getattr(node, "decorator_list", []):
            start = min(start, dec.lineno)
        block = "\n".join(lines[start - 1:node.end_lineno])
        if entry:
            # Only two attribute references to the local `boards` module exist upstream.
            block = block.replace("boards.detect(", "detect(")
            block = block.replace("boards.is_known_base(", "is_known_base(")
        out.append(block)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="upstream flash-script directory")
    ap.add_argument("--mtdrw", required=True, help="upstream flash-script/mtdrw binary")
    ap.add_argument("--out", required=True, help="generated standalone .py")
    a = ap.parse_args()

    src = pathlib.Path(a.src)
    stdlib: set[str] = {"import base64", "import os", "import pathlib"}
    futures: set[str] = set()
    bodies: list[str] = []
    for name in ORDER:
        p = src / name
        tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
        s, f = collect_imports(tree)
        stdlib |= s
        futures |= f
        bodies.append("# " + "=" * 70)
        bodies.append("# inlined from upstream flash-script/%s" % name)
        bodies.append("# " + "=" * 70)
        bodies.extend(slices(p, tree, entry=(name == ENTRY)))

    payload = base64.b64encode(pathlib.Path(a.mtdrw).read_bytes()).decode("ascii")
    chunks = "\n".join('    "%s"' % payload[i:i + 96] for i in range(0, len(payload), 96))

    header = [
        "#!/usr/bin/env python3",
        "# -*- coding: utf-8 -*-",
        '"""Standalone F7005 / SG350H bootweb bootstrap (self-contained bundle).',
        "",
        "Generated from traceless/zte133-flash flash-script by scripts/bundle-bootweb.py.",
        "Contains bootweb_menu.py + all Python dependencies + the mtdrw device binary.",
        "Put the matching bootweb-f7005-*-ubi.img in the same folder and run:",
        "    python bootweb-menu-standalone.py",
        '"""',
        "",
        "from __future__ import " + ", ".join(sorted(futures)),
        "",
    ]
    header += sorted(stdlib)
    header += [
        "",
        "_MTDRW_B64 = (",
        chunks,
        ")",
        "",
        "",
        "def _extract_mtdrw():",
        '    """Materialize the embedded mtdrw binary next to this script if absent."""',
        '    target = pathlib.Path(__file__).resolve().parent / "mtdrw"',
        "    if target.exists() and target.stat().st_size > 0:",
        "        return",
        "    try:",
        "        target.write_bytes(base64.b64decode(_MTDRW_B64))",
        "        os.chmod(target, 0o755)",
        '        print("[ok] extracted embedded mtdrw ->", target)',
        "    except OSError as exc:",
        '        print("[warn] cannot extract embedded mtdrw:", exc)',
        "",
        "_extract_mtdrw()",
        "",
    ]

    footer = [
        "",
        "",
        'if __name__ == "__main__":',
        "    main()",
        "",
    ]
    text = "\n".join(header + bodies + footer)
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8", newline="\n")
    print("wrote %s (%d bytes)" % (out, out.stat().st_size))


if __name__ == "__main__":
    main()
