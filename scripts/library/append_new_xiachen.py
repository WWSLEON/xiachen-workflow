#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Clean lyrics, build breakdown, preview, and append new 中下沉 songs."""
from __future__ import annotations

import csv
import json
import re
import shutil
import statistics
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pypinyin import Style, lazy_pinyin

WORK = Path("/workspace/leon/_task_work/top500_20261116")
LEON = Path("/workspace/leon")
TZ = ZoneInfo("Asia/Shanghai")
SOURCE = "酷狗TOP500中下沉"

# Manual selections and tags (lyric-based, after reading official lyrics)
SELECTED = [
    {
        "rank": 205,
        "song": "窗外的泪光 (烟嗓版)",
        "artist": "烟嗓安野",
        "tags": "离别思念,催泪情歌,流浪",
        "position": "一般",
        "mood": "看透谎言后选择遗忘；独自流浪",
        "formula": "F4",
        "reason": "路灯走回家、窗外月亮是泪光，口语短钩反复「你却让我独自流浪／这次我选择了遗忘」，典型下沉伤感情歌。",
        "phrases": ["泪光", "流浪", "遗忘", "月亮", "路灯", "走回家", "看透", "说谎"],
    },
    {
        "rank": 352,
        "song": "明年会不会好",
        "artist": "金发发",
        "tags": "生活压力,打工还贷,口头禅",
        "position": "一般",
        "mood": "生活压力下的无奈苦熬；问明年会不会好",
        "formula": "",
        "reason": "写工资还贷、孩子花销、各行各业都难，副歌反复「你说明年会不会好／今年已经一地鸡毛」，口语直白，贴近库内生活压力类。",
        "phrases": ["明年会不会好", "一地鸡毛", "慢慢的熬", "还贷", "花销", "咬紧牙关", "挣钱", "自身难保"],
    },
    {
        "rank": 362,
        "song": "情根儿",
        "artist": "沈春阳",
        "tags": "乡野婚嫁,情感纠葛,东北口语",
        "position": "一般",
        "mood": "乡野婚约落空、缘分断根的苦命",
        "formula": "",
        "reason": "东北口语写村头、过门、粗茶淡饭和断了根的缘分，「混出个样儿来迎我过门儿／就想守着一扇挡风的门儿」，乡野婚嫁与情感纠葛非常典型。",
        "phrases": ["过门儿", "挡风的门儿", "粗茶淡饭", "成双对儿", "断了根儿", "知冷知热", "大胖孩子儿", "村头"],
    },
    {
        "rank": 363,
        "song": "相伴",
        "artist": "小钢刀",
        "tags": "相守余生,柴米油盐,陪伴",
        "position": "一般",
        "mood": "落到白头相守、一生相伴",
        "formula": "",
        "reason": "直写柴米油盐、粗茶淡饭、三餐四季和白头相守，句式简单、好跟唱，贴近库内相守余生一类。",
        "phrases": ["相伴", "柴米油盐", "粗茶淡饭", "三餐四季", "白发", "一生温暖", "岁岁平安", "此生无憾"],
    },
    {
        "rank": 449,
        "song": "不配说爱我 (R&B)",
        "artist": "落日微醺",
        "tags": "分手决断,口头禅钩子,情感纠葛",
        "position": "一般",
        "mood": "决断拒绝复合；让对方收起嘴脸",
        "formula": "F5",
        "reason": "口语短钩反复「不配再说你爱我／收好你的嘴脸」，分手决断清楚，接近库内合不来就散、口头禅钩子一类。",
        "phrases": ["不配说爱我", "收好你的嘴脸", "该死的承诺", "难以复合", "活该你难过", "跪到天亮"],
    },
    {
        "rank": 484,
        "song": "莫伤怀",
        "artist": "藏族次仁大叔",
        "tags": "口头禅劝慰,山野,看淡",
        "position": "一般",
        "mood": "劝人放下纠结，在山野里慢慢等待",
        "formula": "F1",
        "reason": "山花、清风、慢慢等待，口头禅钩子「莫伤怀／心自在」，与库内同歌手《你呀你呀心放宽》同一路劝慰公式。",
        "phrases": ["莫伤怀", "心自在", "山花", "慢慢等待", "清风", "山野", "你看那", "你听那"],
    },
]

CREDIT_RE = re.compile(
    r"^(?:"
    r"词|曲|词曲|作词|作曲|编曲|作詞|作曲|編曲|製作人|制作人|监制|監製|"
    r"混音|录音|錄音|和声|和音|吉他|贝斯|貝斯|鼓|弦乐|弦樂|钢琴|配唱|"
    r"出品|推广|推廣|特别鸣谢|特別鳴謝|母带|母帶|企划|企劃|原唱|演唱|合唱|"
    r"策划|统筹|出品人|发行|歌手|配唱制作人|项目总监|商务统筹|制作统筹|"
    r"录音棚|录音师|键盘|音频编辑|联合宣推|联合出品|唢呐|马头琴|二胡|"
    r"Lyricist|Composer|Arranger|Producer|Lyrics|Music|Directed|Mastered|"
    r"Recording|Mixing|Engineer|Studio|OP/SP|Op/Sp|OP／SP"
    r")",
    re.I,
)
COPYRIGHT_RE = re.compile(r"(未经著|不得翻唱|著作权人许可|本音乐作品已获得正版授权|本作品禁止用于人工智能)")
HEADER_SONG_RE = re.compile(r"^.+\s[-–—]\s+.+$")
META_TAG_RE = re.compile(r"^\[(id|hash|sign|qq|total|ti|ar|al|by|offset|la)[:：].*\]$", re.I)


def is_credit_line(t: str) -> bool:
    if META_TAG_RE.match(t) or COPYRIGHT_RE.search(t) or CREDIT_RE.search(t):
        return True
    if re.search(r"[：:]", t) and re.match(
        r"^(词|曲|编|制|混|录|母|出|吉|贝|弦|和|监|推|特|人声|音乐|项目|发行|营销|"
        r"策划|统筹|出品|唢呐|马头琴|二胡|键盘|后期|"
        r"Lyric|Comp|Arrang|Prod|Mix|Rec|Guitar|Bass|String|Vocal|Engineer|Studio|"
        r"OP/SP|Op/Sp|Presented|Written)",
        t,
        re.I,
    ):
        return True
    if t.count("@") >= 1 and re.search(r"(Studio|工作室|录音|混音|母带)", t, re.I):
        return True
    return False


def clean_lines(plain, title="", artist=""):
    out = []
    for line in plain or []:
        t = (line or "").strip().lstrip("\ufeff")
        t = re.sub(r"\s+", " ", t)
        if not t:
            continue
        if is_credit_line(t):
            continue
        # title-only or "title-artist" headers
        core = re.sub(r"\s*[\(（].*$", "", title).strip()
        # only treat "歌名-歌手" / exact title as a HEADER if we haven't started lyrics yet
        if not out:
            if t in {title, core, f"{title}-{artist}", f"{core}-{artist}", f"{title} - {artist}", f"{core} - {artist}"}:
                continue
            if t.endswith(f"-{artist}") or t.endswith(f"—{artist}"):
                continue
        t = re.sub(r"[ \t]*!$", "", t)
        out.append(t)
    if out and HEADER_SONG_RE.match(out[0]) and len(out[0]) <= 50:
        out = out[1:]
    # drop a bare title first line only (do not strip later hook repeats of the title)
    if out and title:
        c0 = re.sub(r"\s*[\(（].*$", "", out[0]).strip()
        ctitle = re.sub(r"\s*[\(（].*$", "", title).strip()
        if c0 in {ctitle, title, ctitle.rstrip("儿"), title.rstrip("儿")} and len(out[0]) <= 20:
            out = out[1:]
    # collapse LRC-style per-character spacing (e.g. "知冷 知热 的 人儿")
    # keep a single space when both sides are 2+ character chunks (e.g. "你看那 葱葱郁郁…")
    normed = []
    for ln in out:
        parts = ln.split(" ")
        parts = [p for p in parts if p]
        # 3+ tokens usually come from LRC word-level timestamps; join them
        if len(parts) >= 3:
            ln = "".join(parts)
        normed.append(ln)
    return normed


def rhyme_of(line: str) -> str:
    t = re.sub(r"[\s\.\,\!\?，。！？、~～…\"“”‘’'\(\)（）\[\]【】]+$", "", line or "")
    if not t:
        return ""
    hans = re.findall(r"[\u4e00-\u9fff]", t)
    if hans:
        fin = lazy_pinyin(hans[-1], style=Style.FINALS)
        return (fin[0] if fin else "") or ""
    return ""


def detect_chorus(lines):
    n = len(lines)
    if n < 4:
        return [], {}
    best = None
    for L in (4, 3, 2):
        seen = {}
        for i in range(0, n - L + 1):
            block = tuple(lines[i : i + L])
            if sum(len(x) for x in block) < 8:
                continue
            seen.setdefault(block, []).append(i)
        for block, idxs in seen.items():
            used = []
            for i in idxs:
                if used and i < used[-1] + L:
                    continue
                used.append(i)
            if len(used) >= 2:
                score = len(used) * L * 10 + sum(len(x) for x in block)
                if best is None or score > best[0]:
                    best = (score, used, L, block)
    if not best:
        c = Counter(lines)
        cand = [(cnt, ln) for ln, cnt in c.items() if cnt >= 2 and 4 <= len(ln) <= 40]
        if cand:
            cand.sort(reverse=True)
            ln = cand[0][1]
            idxs = [i for i, x in enumerate(lines) if x == ln]
            return idxs, {"type": "重复钩句", "block": [ln], "times": len(idxs), "len": 1}
        return [], {}
    _, idxs, L, block = best
    return idxs, {"type": "重复段落", "block": list(block), "times": len(idxs), "len": L}


def label_sections(lines, chorus_idxs, chorus_info):
    L = chorus_info.get("len") or (1 if chorus_info else 0)
    chorus_set = set()
    for i in chorus_idxs:
        for k in range(L or 1):
            if i + k < len(lines):
                chorus_set.add(i + k)
    if chorus_info.get("type") == "重复钩句" and chorus_info.get("block"):
        hook = chorus_info["block"][0]
        chorus_set = {i for i, x in enumerate(lines) if x == hook}
    labels = []
    seen_chorus = False
    for i, _ln in enumerate(lines):
        if i in chorus_set:
            labels.append("Chorus")
            seen_chorus = True
        else:
            if not seen_chorus:
                labels.append("Verse 1")
            else:
                later_chorus = any(j in chorus_set for j in range(i + 1, len(lines)))
                if not later_chorus and i >= len(lines) - 3:
                    labels.append("Outro")
                elif not later_chorus:
                    labels.append("Bridge")
                else:
                    labels.append("Verse 2")
    return labels


def link_to_prev(prev, cur) -> str:
    if prev is None:
        return "起句"
    if cur == prev:
        return "重复"
    if re.search(r"^(如果|若|要是|假如|倘若)", cur):
        return "假设"
    if re.search(r"^(但|却|可是|然而|而我|而你|不过)", cur):
        return "转折"
    if re.search(r"(所以|于是|因为|原来|才发现)", cur):
        return "因果"
    if re.search(r"[?？]$", prev) or (re.search(r"[?？]", prev) and not re.search(r"[?？]$", cur)):
        return "问答"
    if re.search(r"^(还有|再|更|也|又|甚至)", cur):
        return "递进"
    if (prev[:1] == cur[:1] and prev[:1] in "我你他她它那这") or (
        abs(len(prev) - len(cur)) <= 2 and 4 <= len(re.sub(r"\s+", "", cur)) <= 12
    ):
        return "对仗"
    return "顺承"


def opening_pattern(lines):
    if not lines:
        return "无法判断", ""
    first = lines[0]
    second = lines[1] if len(lines) > 1 else ""
    if re.search(r"[?？]", first):
        return "疑问起句", first
    if re.match(r"^(你说|你看|你听|你)", first):
        if second and len(re.sub(r"\s+", "", first)) <= 12 and len(re.sub(r"\s+", "", second)) <= 16:
            return "短句对起", f"{first}／{second}"
        return "第二人称直接对话/陈述起句", first
    if re.search(r"(路灯|街上|窗外|村头|月亮|风)", first):
        return "场景/地点起兴", first
    if re.match(r"^(我|我们)", first):
        return "第一人称陈述起句", first
    if second and char_len(first) <= 9 and char_len(second) <= 9 and abs(char_len(first) - char_len(second)) <= 3:
        return "短句对起", f"{first}／{second}"
    return "陈述起句", first


def char_len(s: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", s))


def common_phrases(lines, top=8):
    c = Counter(lines)
    repeated = [ln for ln, n in c.items() if n >= 2]
    base = repeated if repeated else lines[:8]
    text = "".join(re.sub(r"\s+", "", ln) for ln in base)
    grams = []
    for i in range(len(text) - 2):
        g = text[i : i + 3]
        if re.fullmatch(r"[\u4e00-\u9fff]{3}", g):
            grams.append(g)
    cnt = Counter(grams)
    # prefer grams that appear in hook lines
    out = []
    for g, n in cnt.most_common(30):
        if g not in out:
            out.append(g)
        if len(out) >= top:
            break
    return out


def analyze(meta, lines):
    chorus_idxs, chorus_info = detect_chorus(lines)
    sections = label_sections(lines, chorus_idxs, chorus_info) if lines else []
    rhymes = [rhyme_of(l) for l in lines]
    links = []
    prev = None
    for ln in lines:
        links.append(link_to_prev(prev, ln))
        prev = ln
    opening, opening_line = opening_pattern(lines)
    c = Counter(lines)
    repeats = [(ln, n) for ln, n in c.most_common() if n >= 2 and char_len(ln) >= 2]
    rhyme_c = Counter(r for r in rhymes if r)
    top_rhyme = "、".join(f"{k}韵（{v}次）" for k, v in rhyme_c.most_common(3)) if rhyme_c else "不明显"
    phrases = meta.get('phrases') or common_phrases(lines)

    # chorus description in 酷狗 voice
    if chorus_info:
        block = chorus_info.get("block") or []
        hook = block[0] if block else ""
        times = chorus_info.get("times") or 0
        main = "／".join(block[:4])
        chorus_desc = (
            f"重复副歌，中心钩子「{hook}」出现{times}次；副歌主要句子：{main}。"
            if hook
            else "重复副歌。"
        )
    else:
        chorus_desc = "未稳定检测到重复副歌块，以通篇叙述或钩句点缀为主。"

    if repeats:
        rep_desc = "；".join(f"「{ln}」（{n}次）" for ln, n in repeats[:5])
        rep_desc = "出现两次及以上的句子：" + rep_desc
    else:
        rep_desc = "未见整句两次及以上的重复。"

    lens = [char_len(l) for l in lines]
    def avg_of(label):
        xs = [char_len(l) for l, s in zip(lines, sections) if s.startswith(label)]
        return round(sum(xs) / len(xs), 1) if xs else None
    med = statistics.median(lens) if lens else 0
    avg = round(sum(lens) / len(lens), 1) if lens else 0
    vmin, vmax = (min(lens), max(lens)) if lens else (0, 0)
    v1 = avg_of("Verse")
    ch = avg_of("Chorus")
    rhythm = f"全曲常见{vmin}–{vmax}字（中位{med}，平均{avg}）"
    if v1:
        rhythm += f"，主歌平均{v1}字"
    if ch:
        rhythm += f"，副歌平均{ch}字"

    return {
        "lines": lines,
        "sections": sections,
        "rhymes": rhymes,
        "links": links,
        "opening": opening,
        "opening_line": opening_line,
        "chorus_desc": chorus_desc,
        "rep_desc": rep_desc,
        "top_rhyme": top_rhyme,
        "phrases": phrases,
        "rhythm": rhythm,
    }


def md_escape(s: str) -> str:
    return (s or "").replace("|", "\\|")


def render_md(meta, an):
    title, artist, rank = meta["song"], meta["artist"], meta["rank"]
    tags = meta["tags"]
    lines = an["lines"]
    rows = []
    for i, (ln, sec, rh, lk) in enumerate(zip(lines, an["sections"], an["rhymes"], an["links"]), 1):
        rows.append(f"| {i} | {sec} | {lk} | {rh} | {md_escape(ln)} |")
    table = "\n".join(
        ["| 行号 | 段落 | 上句→本句 | 韵母 | 歌词 |", "|---:|---|---|---|---|"] + rows
    )
    phrases = "、".join(an["phrases"]) if an["phrases"] else "（ hook 句已写入重复句式）"
    opening_ex = an["opening_line"]
    if "／" in opening_ex:
        opening_s = f"{an['opening']}：「{opening_ex.replace('／', '」／「')}」"
    else:
        opening_s = f"{an['opening']}：「{opening_ex}」"
    formula_line = ""
    if meta.get("formula"):
        formula_line = f"\n- **所属公式（按库内公式归类，非音频结论）**：{meta['formula']}"
    return f"""## {rank}. {title} — {artist}

- **来源**：酷狗TOP500中下沉

- **榜排名**：{rank}（酷狗TOP500）
- **歌名**：{title}
- **歌手**：{artist}
- **题材标签**：{tags}
- **位置**：{meta['position']}

### 完整歌词（已去时间轴与署名行，按演唱顺序编号）

{table}

### 拆解要点（均依据上面的词）

- **题材分类**：{tags}
- **开头句式**：{opening_s}
- **副歌结构**：{an['chorus_desc']}
- **重复句式**：{an['rep_desc']}
- **押韵方式**：以{an['top_rhyme']}为主。依据句末汉字拼音韵母统计，不代表演唱时一定押准。
- **常用词和口头禅**：{phrases}
- **情绪落点**：{meta['mood']}
- **句长节奏**：{an['rhythm']}

### 旋律／编曲

- **音频**：本次巡检未做音频实测（例程为低成本抓榜与歌词分析）。
- **曲速 BPM／调性／旋律**：无法核实（无本次音频分析）。{formula_line}

---
"""


def jsonl_rows(meta, an):
    rows = []
    key = f"{meta['artist']} - {meta['song']}"
    for i, (ln, sec, rh, lk) in enumerate(zip(an["lines"], an["sections"], an["rhymes"], an["links"]), 1):
        rows.append({
            "song": key,
            "rank": int(meta["rank"]),
            "section": sec,
            "line_no": i,
            "text": ln,
            "rhyme": rh,
            "link_to_prev": lk,
            "theme_tags": meta["tags"],
            "source": SOURCE,
        })
    return rows


def load_chart_meta():
    by = {}
    with (LEON / "kugou_top500_20261116.csv").open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            by[(r["song"], r["artist"])] = r
    return by


def main(write: bool):
    raw = json.loads((WORK / "lyrics_candidates.json").read_text())
    raw_by = {(x["song"], x["artist"]): x for x in raw}
    chart = load_chart_meta()
    built = []
    for meta in SELECTED:
        key = (meta["song"], meta["artist"])
        item = raw_by[key]
        lines = clean_lines(item["lyrics"], title=meta["song"], artist=meta["artist"])
        if len(lines) < 8:
            raise RuntimeError(f"cleaned lyrics too short: {key} -> {len(lines)} {lines}")
        meta = dict(meta)
        cr = chart.get(key) or {}
        meta["hash"] = item["hash"] or cr.get("hash", "")
        meta["duration"] = item.get("duration") or cr.get("duration", "")
        meta["source_url"] = item.get("source_url") or cr.get("source_url", "")
        an = analyze(meta, lines)
        md = render_md(meta, an)
        jl = jsonl_rows(meta, an)
        built.append({"meta": meta, "an": an, "md": md, "jsonl": jl})

    preview = WORK / "append_preview.md"
    parts = []
    for b in built:
        m, an = b["meta"], b["an"]
        parts.append(f"# PREVIEW {m['rank']} {m['artist']} - {m['song']} ({len(an['lines'])} lines)\n")
        parts.append(b["md"])
        parts.append("\n")
    preview.write_text("".join(parts), encoding="utf-8")
    (WORK / "append_payload.json").write_text(
        json.dumps(
            [
                {
                    "meta": b["meta"],
                    "n_lines": len(b["an"]["lines"]),
                    "lines": b["an"]["lines"],
                    "sections": b["an"]["sections"],
                }
                for b in built
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"preview -> {preview}")
    for b in built:
        m = b["meta"]
        print(f"  #{m['rank']} {m['artist']} - {m['song']}: {len(b['an']['lines'])} lines, jsonl {len(b['jsonl'])}")

    if not write:
        print("dry-run only, not writing library")
        return

    ts = datetime.now(TZ).strftime("%Y%m%d_%H%M%S")
    bak_dir = WORK / "backups"
    bak_dir.mkdir(exist_ok=True)
    for name in [
        "zhongxiacheng_lyrics_library.jsonl",
        "zhongxiacheng_lyrics_library.md",
        "zhongxiacheng_selection.csv",
        "zhongxiacheng_added_songs.csv",
    ]:
        src = LEON / name
        if src.exists():
            shutil.copy2(src, bak_dir / f"{name}.bak_{ts}")
            print(f"backup {name}")

    # --- jsonl: insert after last 酷狗 block (first 2715 lines historically; find dynamically)
    jl_path = LEON / "zhongxiacheng_lyrics_library.jsonl"
    existing = jl_path.read_text(encoding="utf-8").splitlines(True)
    insert_at = 0
    for i, line in enumerate(existing):
        if not line.strip():
            continue
        o = json.loads(line)
        if o.get("source") == SOURCE:
            insert_at = i + 1
    new_lines = []
    for b in built:
        for row in b["jsonl"]:
            new_lines.append(json.dumps(row, ensure_ascii=False) + "\n")
    out_lines = existing[:insert_at] + new_lines + existing[insert_at:]
    tmp = WORK / "zhongxiacheng_lyrics_library.jsonl.tmp"
    tmp.write_text("".join(out_lines), encoding="utf-8")
    shutil.move(str(tmp), str(jl_path))
    print(f"jsonl inserted {len(new_lines)} lines at offset {insert_at}, total {len(out_lines)}")

    # --- md: insert before 下篇
    md_path = LEON / "zhongxiacheng_lyrics_library.md"
    md_text = md_path.read_text(encoding="utf-8")
    marker = "# 下篇　沧桑小杰"
    idx = md_text.find(marker)
    if idx < 0:
        raise RuntimeError("cannot find 下篇 marker in library md")
    addition = "\n".join(b["md"] for b in built) + "\n"
    # ensure previous entry already ends with ---
    md_new = md_text[:idx] + addition + md_text[idx:]
    # light overview note: do not rewrite stale 568/任夏 numbers; append a dated note after 概览 header
    note = (
        f"\n- **2026-11-16 榜单巡检（Asia/Shanghai）**：酷狗TOP500 接口发布时间为 **2026-11-15 08:30:00**，"
        f"本次从新进榜歌曲中再入选 **{len(built)}** 首（累计酷狗中下沉 {71 + len(built)} 首），"
        f"歌词均取自酷狗公开歌词接口，未编造；旋律未做本次音频实测，标为无法核实。"
        f"同词翻唱已在库中的未重复入库。\n"
    )
    # insert after '## 概览' block's first bullet section — after the line starting with '- **合并库规模'
    # Safer: insert right after '## 概览\n'
    md_new = md_new.replace("## 概览\n", "## 概览\n" + note, 1)
    tmp = WORK / "zhongxiacheng_lyrics_library.md.tmp"
    tmp.write_text(md_new, encoding="utf-8")
    shutil.move(str(tmp), str(md_path))
    print("md updated")

    # --- selection csv
    sel_path = LEON / "zhongxiacheng_selection.csv"
    with sel_path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
        fieldnames = ["rank", "title", "singer", "tags", "lyrics_ok"]
    for b in built:
        m = b["meta"]
        rows.append({
            "rank": str(m["rank"]),
            "title": m["song"],
            "singer": m["artist"],
            "tags": m["tags"],
            "lyrics_ok": "yes",
        })
    with sel_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, r.get("title", "")) if k != "title" else r.get("title") or r.get("song", "") for k in fieldnames})
            # fix: use consistent keys
        # rewrite properly below
    # rewrite cleanly
    with sel_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in rows:
            w.writerow({
                "rank": r.get("rank", ""),
                "title": r.get("title") or r.get("song") or "",
                "singer": r.get("singer") or r.get("artist") or "",
                "tags": r.get("tags", ""),
                "lyrics_ok": r.get("lyrics_ok", "yes"),
            })
    print(f"selection now {len(rows)} rows")

    # --- added_songs log (same fields as existing file)
    add_path = LEON / "zhongxiacheng_added_songs.csv"
    with add_path.open(encoding="utf-8-sig", newline="") as f:
        add_rows = list(csv.DictReader(f))
        add_fields = ["rank", "title", "singer", "hash", "歌词是否取到", "入选理由"]
    for b in built:
        m = b["meta"]
        add_rows.append({
            "rank": str(m["rank"]),
            "title": m["song"],
            "singer": m["artist"],
            "hash": m["hash"],
            "歌词是否取到": "yes",
            "入选理由": m["reason"],
        })
    with add_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=add_fields)
        w.writeheader()
        for r in add_rows:
            w.writerow({k: r.get(k, "") for k in add_fields})
    print(f"added_songs now {len(add_rows)} rows")


if __name__ == "__main__":
    import sys
    main(write=("--write" in sys.argv))
