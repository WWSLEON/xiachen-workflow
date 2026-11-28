#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打包验收：目录或 ZIP。不运行业务脚本，不改库。"""
from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

SENSITIVE = re.compile(
    r"BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY"
    r"|-----BEGIN CERTIFICATE-----"
    r"|(?:api[_-]?key|secret[_-]?key|access[_-]?token)\s*[:=]\s*['\"][^'\"]{8,}"
    r"|password\s*[:=]\s*['\"][^'\"]+"
    r"|身份证号?",
    re.I,
)
# skip huge lyric corpora and reports that may quote the word 密码 in lyrics/research
SKIP_SCAN_SUFFIX = {".jsonl", ".mp3", ".wav", ".png", ".pdf", ".npz", ".mid", ".pkl"}
SKIP_SCAN_NAMES = {
    "zhongxiacheng_lyrics_library.md",
    "lyrics_library.md",
    "zhongxiacheng_highfreq_vocab.md",
    "media_not_packed.csv",
    "FILE_MANIFEST.txt",
}

def scan_text(path: Path, rel: str, errors: list):
    if path.suffix.lower() in SKIP_SCAN_SUFFIX or path.name in SKIP_SCAN_NAMES:
        return
    if path.name == "verify_package.py":
        return  # 模式字面量会自命中
    if path.stat().st_size > 8_000_000:
        return
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return
    if SENSITIVE.search(text):
        # allow discussion of passwords in security/privacy docs
        if "禁止" in text and ("password" in rel.lower() or "隐私" in text or "cookie" in text.lower()):
            return
        errors.append(f"敏感模式命中: {rel}")


def verify_dir(root: Path) -> list[str]:
    errors = []
    for p in root.rglob("*"):
        rel = str(p.relative_to(root))
        if p.is_symlink():
            errors.append(f"符号链接: {rel}")
            continue
        if not p.is_file():
            continue
        if ".." in Path(rel).parts:
            errors.append(f"路径穿越: {rel}")
        if rel.startswith("/") or (len(rel) > 1 and rel[1] == ":"):
            errors.append(f"绝对路径条目: {rel}")
        scan_text(p, rel, errors)
    lib = root / "data/library/zhongxiacheng_lyrics_library.jsonl"
    if not lib.is_file():
        errors.append("缺少主库")
    return errors


def verify_zip(zpath: Path) -> list[str]:
    errors = []
    if not zipfile.is_zipfile(zpath):
        return [f"不是合法 zip: {zpath}"]
    with zipfile.ZipFile(zpath) as z:
        bad = z.testzip()
        if bad:
            errors.append(f"testzip 损坏: {bad}")
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or name.startswith("\\") or re.match(r"^[A-Za-z]:", name):
                errors.append(f"ZIP 绝对路径: {name}")
            if ".." in Path(name).parts:
                errors.append(f"ZIP 路径穿越: {name}")
            if info.external_attr >> 28 == 0xA:  # rough symlink on unix sometimes
                pass
            # symlink bit in unix: (external_attr >> 16) & 0o170000 == 0o120000
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                errors.append(f"ZIP 符号链接: {name}")
    return errors


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print("用法: python3 verify_package.py <包目录> [zip路径]")
        return 2
    errors = []
    errors.extend(verify_dir(Path(args[0])))
    if len(args) > 1:
        errors.extend(verify_zip(Path(args[1])))
    if errors:
        print("VERIFY_FAIL")
        for e in errors:
            print("ERROR", e)
        return 1
    print("VERIFY_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
