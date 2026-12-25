#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bundle traceless/zte133-flash flash-script into one standalone Python file.

Usage:
  python3 scripts/bundle-bootweb.py \
      --src <flash-script> --mtdrw <flash-script/mtdrw> \
      --kexec-kit <flash-script/kexec-kit> --out <output.py>

The generated file keeps upstream source verbatim (line slices, comments intact),
deduplicates stdlib imports, inlines local modules in dependency order, embeds
the `mtdrw` device binary and (optionally) the whole `kexec-kit/` directory in a
compressed zip as base64 (extracted next to the script on first run), and exposes
the original bootweb_menu.py CLI.
"""

from __future__ import annotations

import argparse
import ast
import base64
import io
import os
import pathlib
import zipfile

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

KIT_REQUIRED = (
    "kexec-kit/kexec",
    "kexec-kit/lib/libz.so.1",
    "kexec-kit/lib/liblzma.so.5",
    "kexec-kit/Image-diag",
    "kexec-kit/Image-diag-sg350h",
    "kexec-kit/initramfs-5p-root/init",
    "kexec-kit/initramfs-5p-root/mtdrw",
    "kexec-kit/initramfs-sg350h-root/init",
    "kexec-kit/initramfs-sg350h-root/mtdrw",
    "kexec-kit/sha256sums-kit",
)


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


def zip_add(z: zipfile.ZipFile, rel: str, data: bytes, executable: bool = False) -> None:
    zi = zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0))
    zi.create_system = 3  # Unix, so external_attr carries POSIX permission bits
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.external_attr = ((0o100755 if executable else 0o100644) << 16)
    z.writestr(zi, data)


def build_embedded_zip(mtdrw: pathlib.Path, kit: pathlib.Path | None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        zip_add(z, "mtdrw", mtdrw.read_bytes(), executable=True)
        if kit is not None:
            if not kit.is_dir():
                raise SystemExit("kexec-kit directory not found: %s" % kit)
            for p in sorted(kit.rglob("*")):
                if not p.is_file():
                    continue
                rel = "kexec-kit/" + p.relative_to(kit).as_posix()
                exec_bit = os.access(p, os.X_OK) or p.name in ("kexec", "init", "mtdrw") \
                    or p.suffix == ".sh"
                zip_add(z, rel, p.read_bytes(), executable=exec_bit)
    return buf.getvalue()


def extract_helper(with_kit: bool) -> list[str]:
    required = ["mtdrw"] + (list(KIT_REQUIRED) if with_kit else [])
    req = "\n".join('        "%s",' % r for r in required)
    return [
        "_BUNDLE_B64 = (",
        '    ""  # replaced below',
        ")",
        "",
        "_REQUIRED = (",
        req,
        ")",
        "",
        "",
        "def _extract_bundle():",
        '    """Materialize embedded binaries next to this script only when missing."""',
        "    import io",
        "    import zipfile",
        "    base = pathlib.Path(__file__).resolve().parent",
        "    if all((base / rel).is_file() and (base / rel).stat().st_size > 0",
        "           for rel in _REQUIRED):",
        "        return",
        "    with zipfile.ZipFile(io.BytesIO(base64.b64decode(_BUNDLE_B64))) as zf:",
        "        for info in zf.infolist():",
        "            if info.is_dir():",
        "                continue",
        "            target = base / info.filename",
        "            if target.exists() and target.stat().st_size > 0:",
        "                continue",
        "            target.parent.mkdir(parents=True, exist_ok=True)",
        "            target.write_bytes(zf.read(info))",
        "            mode = info.external_attr >> 16",
        "            if mode & 0o111:",
        "                try:",
        "                    os.chmod(target, mode & 0o777)",
        "                except OSError:",
        "                    pass",
        '        print("[ok] extracted embedded mtdrw' + (' + kexec-kit' if with_kit else '') + ' ->", base)',
        "",
        "_extract_bundle()",
        "",
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="upstream flash-script directory")
    ap.add_argument("--mtdrw", required=True, help="upstream flash-script/mtdrw binary")
    ap.add_argument("--kexec-kit", help="optional upstream flash-script/kexec-kit directory")
    ap.add_argument("--out", required=True, help="generated standalone .py")
    a = ap.parse_args()

    src = pathlib.Path(a.src)
    kit = pathlib.Path(a.kexec_kit) if a.kexec_kit else None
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

    blob = build_embedded_zip(pathlib.Path(a.mtdrw), kit)
    payload = base64.b64encode(blob).decode("ascii")

    desc = "Contains bootweb_menu.py + all Python dependencies + the mtdrw device binary"
    if kit is not None:
        desc += " + the complete kexec-kit/ directory (Image-diag, kexec, initramfs templates)"
    header = [
        "#!/usr/bin/env python3",
        "# -*- coding: utf-8 -*-",
        '"""Standalone F7005 / SG350H bootweb bootstrap (self-contained bundle).',
        "",
        "Generated from traceless/zte133-flash flash-script by scripts/bundle-bootweb.py.",
        desc + ".",
        "Embedded binaries are extracted next to this script on first run.",
        "Put the matching bootweb-f7005-*-ubi.img in the same folder and run:",
        "    python bootweb-menu-standalone.py",
        '"""',
        "",
        "from __future__ import " + ", ".join(sorted(futures)),
        "",
    ]
    header += sorted(stdlib)
    helper = extract_helper(kit is not None)
    idx = helper.index('    ""  # replaced below')
    helper[idx:idx + 1] = ['    "%s"' % payload[i:i + 4096]
                           for i in range(0, len(payload), 4096)]
    header += helper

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
    print("wrote %s (%d bytes, embedded zip %d bytes)" % (out, out.stat().st_size, len(blob)))


if __name__ == "__main__":
    main()
