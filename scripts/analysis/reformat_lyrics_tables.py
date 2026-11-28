#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Reformat delivered rewrite comparison tables to two-column layout.
Only changes layout; does not change lyric wording.
"""
from __future__ import annotations

import json
import re
import shutil
from collections import defaultdict
from pathlib import Path

ZXC_JSONL = Path("/workspace/leon/zhongxiacheng_lyrics_library.jsonl")
CSX_JSONL = Path("/workspace/leon/cangsang_xiaojie_jie/lyrics_library.jsonl")
ZXC_LABEL = "酷狗TOP500中下沉库（`/workspace/leon/zhongxiacheng_lyrics_library.jsonl`）"
CSX_LABEL = "沧桑小杰库（`/workspace/leon/cangsang_xiaojie_jie/lyrics_library.jsonl`）"

TASK1 = Path("/workspace/leon/zhongxiacheng_task1_rewrite.md")
SAMPLE = Path("/workspace/leon/zhongxiacheng_sample_lyrics_01_rewrite.md")
TASK2_DIR = Path("/workspace/leon/zhongxiacheng_task2_recombine")
INDEX = TASK2_DIR / "index.md"

SRC_RE = re.compile(
    r"^(?P<singer>.+?)《(?P<title>.+?)》(?:\s*L(?P<ln>\d+))?「(?P<text>.+)」$"
)
REP_RE = re.compile(
    r"^(?P<grade>完全相同|高|中|低)（相似度\s*(?P<sim>[0-9.]+)，改\s*(?P<n>\d+)\s*字）$"
)
BLUEPRINT_RE_EMDASH = re.compile(
    r"\*\*蓝本(?:主线)?\*\*：\s*(?P<singer>.+?)\s*[—–-]\s*《(?P<title>.+?)》"
)
BLUEPRINT_RE_TITLE_FIRST = re.compile(
    r"\*\*蓝本(?:主线)?\*\*：\s*《(?P<title>.+?)》\s*[—–-]\s*(?P<singer>.+?)(?:（|$)"
)


def norm(s: str) -> str:
    if s is None:
        return ""
    s = (
        s.replace("（", "(")
        .replace("）", ")")
        .replace("，", ",")
        .replace("：", ":")
        .replace("—", "-")
        .replace("–", "-")
    )
    s = re.sub(r"\s+", "", s)
    return s


def esc_cell(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", "<br>")


def backup(path: Path) -> Path:
    bak = path.with_name(path.name + ".bak")
    if bak.exists():
        bak = path.with_name(path.name + ".bak2")
    shutil.copy2(path, bak)
    return bak


def load_lib(path: Path, lib_id: str):
    songs = defaultdict(list)
    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            rec["_lib"] = lib_id
            rec["_key"] = rec["song"]
            songs[rec["song"]].append(rec)
    return songs


def index_songs(all_songs):
    by_singer_title = {}
    by_title = defaultdict(list)
    text_index = defaultdict(list)  # exact text -> list of recs
    for key, rows in all_songs.items():
        if " - " in key:
            singer, title = key.split(" - ", 1)
        else:
            singer, title = "", key
        by_singer_title[(norm(singer), norm(title))] = key
        by_title[norm(title)].append(key)
        for r in rows:
            text_index[r["text"]].append(r)
    return by_singer_title, by_title, text_index


def split_key(key: str):
    if " - " in key:
        return key.split(" - ", 1)
    return "", key


# Merge libraries: zhongxiacheng first, then cangsang (separate maps)
zxc_songs = load_lib(ZXC_JSONL, "zxc")
csx_songs = load_lib(CSX_JSONL, "csx")
# Combined for lookup: prefer zxc on exact key collision
all_songs = {}
all_songs.update(csx_songs)
all_songs.update(zxc_songs)  # zxc wins on same key
by_singer_title, by_title, text_index = index_songs(all_songs)
# also separate text indexes
zxc_text = defaultdict(list)
for k, rows in zxc_songs.items():
    for r in rows:
        zxc_text[r["text"]].append(r)
csx_text = defaultdict(list)
for k, rows in csx_songs.items():
    for r in rows:
        csx_text[r["text"]].append(r)


def find_song_key(singer: str, title: str):
    k = by_singer_title.get((norm(singer), norm(title)))
    if k:
        return k
    cands = by_title.get(norm(title), [])
    if len(cands) == 1:
        return cands[0]
    # singer-only loose: if one cand shares singer
    if singer and cands:
        sc = [c for c in cands if norm(split_key(c)[0]) == norm(singer)]
        if len(sc) == 1:
            return sc[0]
    return None


def locate(singer: str, title: str, text: str, ln=None, prefer_lib="zxc"):
    """Return (rec, status, note).
    status: ok | relocated | unlocated
    """
    key = find_song_key(singer, title) if (singer or title) else None
    if key and text:
        rows = all_songs[key]
        if ln is not None:
            rec_L = None
            for r in rows:
                if int(r["line_no"]) == int(ln):
                    rec_L = r
                    break
            if rec_L and rec_L["text"] == text:
                return rec_L, "ok", ""
            hits = [r for r in rows if r["text"] == text]
            if hits:
                # prefer cited L if it were a later occurrence; already not matching
                return hits[0], "relocated", f"引用L{ln}与原文不符，改用库内第{hits[0]['line_no']}句"
        hits = [r for r in rows if r["text"] == text]
        if hits:
            return hits[0], "ok", ""
    # exact text in preferred lib, then the other
    if text:
        hits = zxc_text.get(text) or []
        if hits:
            return hits[0], "relocated", f"引用出处与库不一致，按库内原文定位到 {hits[0]['_key']} 第{hits[0]['line_no']}句"
        hits = csx_text.get(text) or []
        if hits:
            return hits[0], "relocated", f"在沧桑小杰库定位到 {hits[0]['_key']} 第{hits[0]['line_no']}句"
    return None, "unlocated", "库中无对应全句"


def parse_blueprint(text: str):
    m = BLUEPRINT_RE_EMDASH.search(text)
    if m:
        return m.group("singer").strip(), m.group("title").strip()
    m = BLUEPRINT_RE_TITLE_FIRST.search(text)
    if m:
        singer = m.group("singer").strip()
        # strip trailing comments
        singer = re.split(r"[（(]", singer, 1)[0].strip()
        return singer, m.group("title").strip()
    return "", ""


def is_blueprint(bp_singer, bp_title, rec):
    if not rec:
        return False
    singer, title = split_key(rec["_key"])
    return norm(title) == norm(bp_title)


def format_yuanwen(rec, bp_singer, bp_title):
    singer, title = split_key(rec["_key"])
    n = int(rec["line_no"])
    text = rec["text"]
    if is_blueprint(bp_singer, bp_title, rec):
        cite = f"{title}·第{n}句"
    else:
        cite = f"{title}·{singer}·第{n}句"
    return f"{text}（{cite}）"


def format_rep(rep: str) -> str:
    m = REP_RE.match(rep.strip())
    if not m:
        return rep.strip()
    return f"{m.group('grade')} {m.group('sim')}（改 {m.group('n')} 字）"


def source_note(used_libs):
    parts = []
    if "zxc" in used_libs or not used_libs:
        parts.append(ZXC_LABEL)
    if "csx" in used_libs:
        parts.append(CSX_LABEL)
    body = "；".join(parts)
    return f"出处：{body}。原文行号按库内去掉空行和标签行后的原始歌词行序。"


# --------------- reporting ---------------
report = {
    "files": [],
    "unlocated": [],
    "relocated": [],
    "total_rows": 0,
}

# --------------- task2 ---------------
def process_task2(path: Path, dry=False):
    raw = path.read_text(encoding="utf-8")
    bp_singer, bp_title = parse_blueprint(raw)
    lines = raw.splitlines(keepends=True)
    # find table
    start = None
    header_i = None
    sep_i = None
    end = None  # exclusive, first non-table line after rows
    for i, line in enumerate(lines):
        if line.startswith("| 段落 |") and "新句" in line:
            header_i = i
            continue
        if header_i is not None and sep_i is None and line.startswith("|---"):
            sep_i = i
            continue
        if header_i is not None and sep_i is not None:
            if line.startswith("|"):
                end = i + 1
            else:
                break
    if header_i is None:
        return {"file": str(path), "error": "no table"}

    # insert source note immediately above the table header.
    # keep any blank line; put note just before header.
    pre = lines[:header_i]
    rows_raw = lines[sep_i + 1 : end]
    post = lines[end:]

    new_rows = []
    used_libs = set()
    file_unlocated = []
    file_relocated = []
    rowno = 0
    for rl in rows_raw:
        cells = [c.strip() for c in rl.strip().strip("|").split("|")]
        if len(cells) != 4:
            # keep as-is if unexpected
            new_rows.append(rl if rl.endswith("\n") else rl + "\n")
            continue
        _para, src, new, rep = cells
        rowno += 1
        m = SRC_RE.match(src)
        if not m:
            rec, status, note = None, "unlocated", "无法解析来源单元格"
            singer = title = text = ""
            ln = None
        else:
            singer, title, ln, text = (
                m.group("singer"),
                m.group("title"),
                m.group("ln"),
                m.group("text"),
            )
            rec, status, note = locate(singer, title, text, int(ln) if ln else None)
        if status == "ok" and rec:
            yuan = format_yuanwen(rec, bp_singer, bp_title)
            used_libs.add(rec["_lib"])
        elif status == "relocated" and rec:
            yuan = format_yuanwen(rec, bp_singer, bp_title)
            used_libs.add(rec["_lib"])
            file_relocated.append(
                {
                    "file": path.name,
                    "row": rowno,
                    "rewrite": new,
                    "old_src": src,
                    "note": note,
                    "new_cite": yuan,
                }
            )
        else:
            yuan = "未定位"
            file_unlocated.append(
                {
                    "file": path.name,
                    "row": rowno,
                    "rewrite": new,
                    "old_src": src,
                    "note": note,
                }
            )
        rep_out = format_rep(rep)
        new_rows.append(
            f"| {rowno} | {esc_cell(new)} | {esc_cell(yuan)} | {esc_cell(rep_out)} |\n"
        )

    note_line = source_note(used_libs or {"zxc"}) + "\n"
    # Avoid duplicating if rerun
    if pre and "出处：" in pre[-1]:
        pre = pre[:-1]
        if pre and pre[-1].strip() == "":
            pass
    new_header = "| 行号 | 改写 | 原文（歌名·第N句） | 重复度 |\n"
    new_sep = "|---:|---|---|---|\n"
    # ensure a blank line before the note if previous isn't blank
    if pre and pre[-1].strip() != "" and "出处：" not in pre[-1]:
        pre.append("\n")
    out = "".join(pre) + note_line + "\n" + new_header + new_sep + "".join(new_rows) + "".join(post)
    if not dry:
        path.write_text(out, encoding="utf-8")
    info = {
        "file": str(path),
        "rows": rowno,
        "unlocated": len(file_unlocated),
        "relocated": len(file_relocated),
        "blueprint": f"{bp_singer}《{bp_title}》",
    }
    report["files"].append(info)
    report["unlocated"].extend(file_unlocated)
    report["relocated"].extend(file_relocated)
    report["total_rows"] += rowno
    return info


def process_task1(path: Path, dry=False):
    raw = path.read_text(encoding="utf-8")
    bp_singer, bp_title = parse_blueprint(raw)
    lines = raw.splitlines(keepends=True)
    header_i = sep_i = end = None
    for i, line in enumerate(lines):
        if line.startswith("| 序号 |") and "改写句" in line:
            header_i = i
            continue
        if header_i is not None and sep_i is None and line.startswith("|---"):
            sep_i = i
            continue
        if header_i is not None and sep_i is not None:
            if line.startswith("|"):
                end = i + 1
            else:
                break
    if header_i is None:
        return {"file": str(path), "error": "no table"}
    pre = lines[:header_i]
    rows_raw = lines[sep_i + 1 : end]
    post = lines[end:]
    new_rows = []
    used_libs = set()
    file_unlocated = []
    file_relocated = []
    rowno = 0
    for rl in rows_raw:
        cells = [c.strip() for c in rl.strip().strip("|").split("|")]
        # 序号 段落 原句 改写句 分词 逐词高频依据 说明
        if len(cells) != 7:
            new_rows.append(rl if rl.endswith("\n") else rl + "\n")
            continue
        seq, para, orig, new, segs, evidence, note = cells
        rowno += 1
        rec, status, locnote = locate(bp_singer, bp_title, orig, None)
        if status in ("ok", "relocated") and rec:
            yuan = format_yuanwen(rec, bp_singer, bp_title)
            used_libs.add(rec["_lib"])
            if status == "relocated":
                file_relocated.append(
                    {"file": path.name, "row": rowno, "rewrite": new, "old_src": orig, "note": locnote, "new_cite": yuan}
                )
        else:
            yuan = "未定位"
            file_unlocated.append(
                {"file": path.name, "row": rowno, "rewrite": new, "old_src": orig, "note": locnote}
            )
        new_rows.append(
            f"| {rowno} | {esc_cell(new)} | {esc_cell(yuan)} | {esc_cell(segs)} | {esc_cell(evidence)} | {esc_cell(note)} |\n"
        )
    note_line = source_note(used_libs or {"zxc"}) + "\n"
    if pre and pre[-1].strip() != "" and "出处：" not in pre[-1]:
        pre.append("\n")
    new_header = "| 行号 | 改写 | 原文（歌名·第N句） | 分词 | 逐词高频依据 | 说明 |\n"
    new_sep = "|---:|---|---|---|---|---|\n"
    out = "".join(pre) + note_line + "\n" + new_header + new_sep + "".join(new_rows) + "".join(post)
    if not dry:
        path.write_text(out, encoding="utf-8")
    info = {"file": str(path), "rows": rowno, "unlocated": len(file_unlocated), "relocated": len(file_relocated), "blueprint": f"{bp_singer}《{bp_title}》"}
    report["files"].append(info)
    report["unlocated"].extend(file_unlocated)
    report["relocated"].extend(file_relocated)
    report["total_rows"] += rowno
    return info


def process_sample(path: Path, dry=False):
    raw = path.read_text(encoding="utf-8")
    bp_singer, bp_title = parse_blueprint(raw)
    lines = raw.splitlines(keepends=True)
    header_i = sep_i = end = None
    for i, line in enumerate(lines):
        if line.startswith("| 蓝本段落 |") and "改写句" in line:
            header_i = i
            continue
        if header_i is not None and sep_i is None and line.startswith("|---"):
            sep_i = i
            continue
        if header_i is not None and sep_i is not None:
            if line.startswith("|"):
                end = i + 1
            else:
                break
    if header_i is None:
        return {"file": str(path), "error": "no table"}
    pre = lines[:header_i]
    rows_raw = lines[sep_i + 1 : end]
    post = lines[end:]

    # Identify meta vs real rows; keep meta as notes after table
    new_rows = []
    meta_notes = []
    used_libs = set()
    file_unlocated = []
    file_relocated = []
    rowno = 0
    # We'll need C-1 rewrite/orig for the "同 C-1" row
    c1_orig = c1_new = None
    pending_real = []
    for rl in rows_raw:
        cells = [c.strip() for c in rl.strip().strip("|").split("|")]
        if len(cells) != 4:
            meta_notes.append(rl.strip())
            continue
        para, orig, new, link = cells
        is_meta = (
            orig.startswith("（")
            or orig.startswith("原词")
            or "反复副歌" in orig
            or "重复 V1" in orig
            or "主歌二重复" in orig
        )
        pending_real.append((para, orig, new, link, is_meta))
        if para.startswith("C-1") and not is_meta:
            c1_orig, c1_new = orig, new

    for para, orig, new, link, is_meta in pending_real:
        if is_meta and ("主歌二" in orig or "反复副歌" in orig or "后段" in para):
            meta_notes.append(f"- {para}：{orig} → {new}（{link}）")
            continue
        # C-5 （同 C-1）: use actual texts, locate the next occurrence of C-1 orig
        if is_meta and "同 C-1" in orig:
            orig_text = c1_orig
            new_text = c1_new
            # locate second occurrence (L13) if possible
            recs = zxc_text.get(orig_text) or []
            # filter to blueprint song
            recs = [r for r in recs if is_blueprint(bp_singer, bp_title, r)]
            rec = None
            if len(recs) >= 2:
                rec = recs[1]  # second occurrence = chorus repeat
            elif recs:
                rec = recs[0]
            rowno += 1
            if rec:
                yuan = format_yuanwen(rec, bp_singer, bp_title)
                used_libs.add(rec["_lib"])
            else:
                yuan = "未定位"
                file_unlocated.append(
                    {"file": path.name, "row": rowno, "rewrite": new_text or new, "old_src": orig, "note": "同C-1未在库中定位"}
                )
            link_out = f"{link}（同 C-1）"
            new_rows.append(
                f"| {rowno} | {esc_cell(new_text)} | {esc_cell(yuan)} | {esc_cell(link_out)} |\n"
            )
            continue
        # real row
        rowno += 1
        rec, status, locnote = locate(bp_singer, bp_title, orig, None)
        if status in ("ok", "relocated") and rec:
            yuan = format_yuanwen(rec, bp_singer, bp_title)
            used_libs.add(rec["_lib"])
            if status == "relocated":
                file_relocated.append(
                    {"file": path.name, "row": rowno, "rewrite": new, "old_src": orig, "note": locnote, "new_cite": yuan}
                )
        else:
            yuan = "未定位"
            file_unlocated.append(
                {"file": path.name, "row": rowno, "rewrite": new, "old_src": orig, "note": locnote}
            )
        new_rows.append(
            f"| {rowno} | {esc_cell(new)} | {esc_cell(yuan)} | {esc_cell(link)} |\n"
        )

    note_line = source_note(used_libs or {"zxc"}) + "\n"
    if pre and pre[-1].strip() != "" and "出处：" not in pre[-1]:
        pre.append("\n")
    new_header = "| 行号 | 改写 | 原文（歌名·第N句） | 上句→本句 |\n"
    new_sep = "|---:|---|---|---|\n"
    meta_block = ""
    if meta_notes:
        meta_block = "\n以下原表中的结构复述（非逐句原文）改放在表下，内容未改：\n\n" + "\n".join(meta_notes) + "\n"
        # if post starts with blank then content, insert meta after a blank
    out = (
        "".join(pre)
        + note_line
        + "\n"
        + new_header
        + new_sep
        + "".join(new_rows)
        + meta_block
        + "".join(post)
    )
    if not dry:
        path.write_text(out, encoding="utf-8")
    info = {"file": str(path), "rows": rowno, "unlocated": len(file_unlocated), "relocated": len(file_relocated), "blueprint": f"{bp_singer}《{bp_title}》"}
    report["files"].append(info)
    report["unlocated"].extend(file_unlocated)
    report["relocated"].extend(file_relocated)
    report["total_rows"] += rowno
    return info


def process_index(path: Path, dry=False):
    raw = path.read_text(encoding="utf-8")
    old = "- **对照表**：每个单曲 md 均有「来源原句（原文+歌名）↔ 新句」对照，并标注重复度。"
    new = (
        "- **对照表**：每个单曲 md 均有左右两栏逐句对照表"
        "（| 行号 | 改写 | 原文（歌名·第N句） | 重复度 |）。"
        "出处：酷狗TOP500中下沉库（`/workspace/leon/zhongxiacheng_lyrics_library.jsonl`）。"
        "原文行号按库内去掉空行和标签行后的原始歌词行序。"
    )
    if old not in raw:
        return {"file": str(path), "error": "对照表 bullet not found or already changed", "rows": 0}
    out = raw.replace(old, new, 1)
    if not dry:
        path.write_text(out, encoding="utf-8")
    info = {"file": str(path), "rows": 0, "unlocated": 0, "relocated": 0, "note": "仅更新对照表格式说明，无逐句对照表"}
    report["files"].append(info)
    return info


def main():
    # backups first
    targets = [TASK1, SAMPLE, INDEX] + sorted(TASK2_DIR.glob("[0-9]*.md"))
    bak_list = []
    for p in targets:
        bak = backup(p)
        bak_list.append((str(p), str(bak)))

    infos = []
    infos.append(process_task1(TASK1))
    infos.append(process_sample(SAMPLE))
    for p in sorted(TASK2_DIR.glob("[0-9]*.md")):
        infos.append(process_task2(p))
    infos.append(process_index(INDEX))

    report["backups"] = bak_list
    outp = Path("/tmp/reformat_report/report.json")
    outp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FILES", len(report["files"]))
    print("TOTAL_ROWS", report["total_rows"])
    print("UNLOCATED", len(report["unlocated"]))
    for u in report["unlocated"]:
        print("  UNLOCATED", u)
    print("RELOCATED", len(report["relocated"]))
    for r in report["relocated"]:
        print("  RELOCATED", r)
    print("REPORT", outp)


if __name__ == "__main__":
    main()
