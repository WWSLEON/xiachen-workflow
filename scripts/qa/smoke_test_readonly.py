#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""最小离线只读冒烟测试。

只检查本包复制件与临时输出，不联网，不调用原抓榜/建库/生成/发布/统计脚本，
不改主库或任何原稿。可在解压后的包根目录运行：

    python3 scripts/qa/smoke_test_readonly.py

退出码 0 表示打包完整性检查通过，不是业务生产验收通过。
"""
from __future__ import annotations

import csv
import hashlib
import json
import py_compile
import sys
import tempfile
from collections import Counter
from pathlib import Path

REQUIRED_FIELDS = [
    "song", "rank", "section", "line_no", "text", "rhyme",
    "link_to_prev", "theme_tags", "source",
]
ALLOWED_SOURCES = {"酷狗TOP500中下沉", "沧桑小杰", "任夏"}
EXPECTED_SHA = "4245362fff852ba4785087fb98aba13181a0dbc4d9b6313bb4793ce65db1acc5"
EXPECTED_LINES = 61206
EXPECTED_SONGS = 1565
EXPECTED_BY_SOURCE_SONGS = {"酷狗TOP500中下沉": 77, "沧桑小杰": 497, "任夏": 991}
EXPECTED_BY_SOURCE_LINES = {"酷狗TOP500中下沉": 2928, "沧桑小杰": 17400, "任夏": 40878}

ENTRY_FILES = [
    "README.md",
    "CODEX_START_HERE.md",
    "完整工作流手册.md",
    "requirements.txt",
    "FILE_MANIFEST.txt",
    "docs/07_真实缺口.md",
    "data/library/zhongxiacheng_lyrics_library.jsonl",
    "data/SOURCE_HASHES.json",
    "skills/xiachen-lyric-alternate/SKILL.md",
    "skills/music-chart-to-original-song/SKILL.md",
    "scripts/qa/smoke_test_readonly.py",
]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pack_root() -> Path:
    # this file lives at scripts/qa/smoke_test_readonly.py
    return Path(__file__).resolve().parents[2]


def main() -> int:
    root = pack_root()
    errors = []
    notes = []

    for rel in ENTRY_FILES:
        p = root / rel
        if not p.is_file():
            errors.append(f"缺少入口文件: {rel}")
        elif p.stat().st_size == 0:
            errors.append(f"入口文件为空: {rel}")

    # no symlinks in package
    for p in root.rglob("*"):
        if p.is_symlink():
            errors.append(f"发现符号链接: {p.relative_to(root)}")

    lib = root / "data/library/zhongxiacheng_lyrics_library.jsonl"
    if lib.is_file():
        digest = sha256_file(lib)
        if digest != EXPECTED_SHA:
            errors.append(f"主库 SHA256 不符: {digest} != {EXPECTED_SHA}")
        meta_p = root / "data/SOURCE_HASHES.json"
        if meta_p.is_file():
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            if meta.get("source_library_sha256") != digest:
                errors.append("SOURCE_HASHES.json 与复制库哈希不一致")

        n = 0
        bad = 0
        songs = set()
        src_lines = Counter()
        src_songs = {}
        from collections import defaultdict
        src_songs = defaultdict(set)
        # write a tiny temp report only
        tmp = Path(tempfile.mkdtemp(prefix="xiachen_smoke_"))
        sample_out = tmp / "sample_records.jsonl"
        with lib.open(encoding="utf-8") as f, sample_out.open("w", encoding="utf-8") as out:
            for i, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    o = json.loads(line)
                except Exception:
                    bad += 1
                    continue
                missing = [k for k in REQUIRED_FIELDS if k not in o]
                if missing:
                    errors.append(f"第{i}行缺字段 {missing}")
                    break
                if o.get("source") not in ALLOWED_SOURCES:
                    errors.append(f"第{i}行 source 非法: {o.get('source')!r}")
                    break
                n += 1
                songs.add(o["song"])
                src_lines[o["source"]] += 1
                src_songs[o["source"]].add(o["song"])
                if n <= 3:
                    out.write(json.dumps(o, ensure_ascii=False) + "\n")
        notes.append(f"临时抽样写在 {sample_out}（不是源库）")
        if bad:
            errors.append(f"JSON 坏行 {bad}")
        if n != EXPECTED_LINES:
            errors.append(f"行数 {n} != {EXPECTED_LINES}")
        if len(songs) != EXPECTED_SONGS:
            errors.append(f"歌曲数 {len(songs)} != {EXPECTED_SONGS}")
        for src, exp in EXPECTED_BY_SOURCE_SONGS.items():
            got = len(src_songs.get(src, []))
            if got != exp:
                errors.append(f"{src} 歌曲数 {got} != {exp}")
        for src, exp in EXPECTED_BY_SOURCE_LINES.items():
            got = src_lines.get(src, 0)
            if got != exp:
                errors.append(f"{src} 行数 {got} != {exp}")
        # leak check: no 中上游 source
        if any("中上游" in s or "shangyou" in s.lower() for s in src_lines):
            errors.append("主库 source 出现上游标签")

    # compile copied scripts, do not execute
    script_root = root / "scripts"
    skip_execute_markers = set()
    compiled = 0
    for p in sorted(script_root.rglob("*.py")):
        if p.name.startswith("."):
            continue
        # compile to temp, not pyc in tree
        try:
            py_compile.compile(str(p), doraise=True, cfile=str(Path(tempfile.gettempdir()) / (p.name + ".pyc")))
            compiled += 1
        except py_compile.PyCompileError as e:
            errors.append(f"语法编译失败 {p.relative_to(root)}: {e}")

    # selection csv
    sel = root / "data/library/zhongxiacheng_selection.csv"
    if sel.is_file():
        rows = list(csv.DictReader(sel.open(encoding="utf-8-sig")))
        if len(rows) != 77:
            errors.append(f"selection 行数 {len(rows)} != 77")

    # skills readable
    skill = root / "skills/xiachen-lyric-alternate/SKILL.md"
    if skill.is_file():
        txt = skill.read_text(encoding="utf-8")
        if "前奏" not in txt or "最高相似度" not in txt:
            errors.append("xiachen-lyric-alternate 技能正文不完整")

    # charts identical current vs 20261116
    c1 = root / "data/charts/kugou_top500.csv"
    c2 = root / "data/charts/kugou_top500_20261116.csv"
    if c1.is_file() and c2.is_file() and sha256_file(c1) != sha256_file(c2):
        errors.append("kugou_top500.csv 与 20261116 快照哈希应相同")

    print("PACK_ROOT", root)
    print("COMPILED_PY", compiled)
    print("LIBRARY_SHA_EXPECTED", EXPECTED_SHA)
    for n in notes:
        print("NOTE", n)
    if errors:
        print("SMOKE_FAIL")
        for e in errors:
            print("ERROR", e)
        return 1
    print("SMOKE_OK 复制件完整性检查通过。这不是业务生产已全验收通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
