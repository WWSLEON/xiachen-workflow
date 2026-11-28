# -*- coding: utf-8 -*-
"""基于 568 首新库重写展示版 md。保留原 71 首的拆解与旋律实测，新增沧桑小杰 497 首。"""
import re, statistics
from collections import Counter, OrderedDict
from pathlib import Path
import sys
sys.path.insert(0, "/workspace/leon/_task_work/merge568")
from common import LEON, JSONL, load_rows, load_songs, nchars, split_song, file_sha

OUT = LEON / "zhongxiacheng_lyrics_library.md"
OLD = LEON / "zhongxiacheng_lyrics_library.md.bak_before_568"

def esc(s):
    return (s or "").replace("|", "\\|")

def charlen_stats(texts):
    lens = [nchars(t) for t in texts]
    if not lens:
        return "无"
    mn, mx = min(lens), max(lens)
    mid = statistics.median(lens)
    avg = sum(lens) / len(lens)
    return f"全曲常见{mn}–{mx}字（中位{mid:.0f}，平均{avg:.1f}）"

def section_avg(lines, sec_prefix):
    xs = [nchars(r["text"]) for r in lines if (r.get("section") or "").startswith(sec_prefix)]
    if not xs:
        return None
    return sum(xs) / len(xs)

def gen_teardown(s):
    lines = s["lines"]
    texts = [r["text"] for r in lines]
    tags = s["theme_tags"]
    first = texts[0] if texts else ""
    # chorus
    chorus = [r["text"] for r in lines if r.get("section") == "Chorus"]
    hook = ""
    if chorus:
        c = Counter(chorus)
        hook, hcnt = c.most_common(1)[0]
    # repeats
    tc = Counter(texts)
    repeats = [(t, n) for t, n in tc.items() if n >= 2]
    repeats.sort(key=lambda x: (-x[1], x[0]))
    # rhymes
    rh = Counter((r.get("rhyme") or "?") for r in lines)
    rhyme_s = "、".join(f"{k}韵（{v}次）" for k, v in rh.most_common(3))
    # verse/chorus avg
    vavg = section_avg(lines, "Verse")
    cavg = section_avg(lines, "Chorus")
    rhythm = charlen_stats(texts)
    if vavg is not None:
        rhythm += f"，主歌平均{vavg:.1f}字"
    if cavg is not None:
        rhythm += f"，副歌平均{cavg:.1f}字"
    # frequent content words in this song (jieba default, skip 1-char particles roughly)
    import jieba, re
    jieba.setLogLevel(60)
    tk = jieba.Tokenizer()
    wc = Counter()
    for t in texts:
        for w in tk.cut(t):
            w = w.strip()
            if w and re.search(r"[\u4e00-\u9fff]", w) and len(w) >= 2:
                wc[w] += 1
    topw = [w for w, n in wc.most_common(8)]
    words = "、".join(topw) if topw else "（本首无明显反复实词）"

    out = ["", "### 拆解要点（均依据上面的词）", ""]
    out.append(f"- **题材分类**：{tags or '未标注'}")
    out.append(f"- **开头句式**：起句：「{first}」")
    if chorus:
        uniq_ch = list(OrderedDict.fromkeys(chorus))
        main = "／".join(uniq_ch[:4])
        if hook:
            out.append(f"- **副歌结构**：重复副歌，中心钩子「{hook}」出现{Counter(chorus)[hook]}次；副歌主要句子：{main}。")
        else:
            out.append(f"- **副歌结构**：{main}")
    else:
        out.append("- **副歌结构**：本首无 Chorus 段落标签。")
    if repeats:
        rs = "；".join(f"「{t}」（{n}次）" for t, n in repeats[:6])
        out.append(f"- **重复句式**：出现两次及以上的句子：{rs}")
    else:
        out.append("- **重复句式**：无整句重复。")
    out.append(f"- **押韵方式**：以{rhyme_s}为主。依据句末汉字拼音韵母统计（库内 `rhyme` 字段），不代表演唱时一定押准。")
    out.append(f"- **常用词和口头禅**：{words}")
    out.append(f"- **题材标签（不作额外情绪发挥）**：{tags or '未标注'}")
    out.append(f"- **句长节奏**：{rhythm}")
    out.append("")
    out.append("### 旋律／编曲")
    out.append("")
    out.append("- **音频**：本批沧桑小杰并入曲目未做酷狗音频实测，曲速／调性／旋律无法核实，不编造。")
    out.append("")
    return "\n".join(out)

def lyric_table(lines):
    rows = ["| 行号 | 段落 | 上句→本句 | 韵母 | 歌词 |", "|---:|---|---|---|---|"]
    for r in lines:
        rows.append(
            f"| {r['line_no']} | {esc(r.get('section') or '')} | {esc(r.get('link_to_prev') or '')} | {esc(r.get('rhyme') or '')} | {esc(r.get('text') or '')} |"
        )
    return "\n".join(rows)

def song_section_cangsang(s):
    rank = s["rank"]
    title, artist = s["title"], s["artist"]
    aid = f"cangsang-r{rank}"
    parts = [
        f'<a id="{aid}"></a>',
        f"## 沧桑小杰 {rank}. {title} — {artist}",
        "",
        f"- **来源**：沧桑小杰（并入中下沉合并库；库内 rank {rank}）",
        f"- **歌名**：{title}",
        f"- **歌手**：{artist}",
        f"- **题材标签**：{s['theme_tags'] or '未标注'}",
        f"- **行数**：{len(s['lines'])}（`line_no` 为本首歌内编号，从 1 起）",
        "",
        "### 完整歌词（已去时间轴与署名行，按演唱顺序编号）",
        "",
        lyric_table(s["lines"]),
        gen_teardown(s),
    ]
    return "\n".join(parts)

def update_preamble(preamble, n_kugou, n_cangsang, n_lines_k, n_lines_c):
    notice = f"""# 中下层／下沉市场歌词资料库

> **库版本（2026-11-14，Asia/Shanghai）**：jsonl 已扩容为 **{n_kugou + n_cangsang} 首、{n_lines_k + n_lines_c} 行**。
> - 前 {n_kugou} 首（{n_lines_k} 行）：来源字段 `酷狗TOP500中下沉`，正文与扩容前一致，只补了 `source` 字段。
> - 后 {n_cangsang} 首（{n_lines_c} 行）：来源字段 `沧桑小杰`，由 `/workspace/leon/cangsang_xiaojie_jie/lyrics_library.jsonl` 并入。
> - **`line_no` 是每首歌内从 1 起的编号**，不是全局编号；两套来源的 `rank` 各自独立，引用时须带上 `source`（或库名）以免混淆。
> - 旧库备份：`zhongxiacheng_lyrics_library.jsonl.bak_before_cangsang_20261114_133617`。
> - 本展示版按 `source` 分成上下两篇；上篇 71 首保留原拆解与旋律实测，下篇 497 首据 jsonl 新编歌词表与拆解（含「上句→本句」衔接），不做未实测的旋律编造。
> - jsonl SHA256：`{file_sha(JSONL)}`；生成所用备份：`zhongxiacheng_lyrics_library.md.bak_before_568`。

"""
    # drop old H1, keep the rest
    rest = re.sub(r"^# 中下层／下沉市场歌词资料库\s*", "", preamble, count=1)
    # lightly annotate 入选 count context if the old 71 sentence remains — keep it, it describes Kugou selection
    insert = (
        "- **合并库规模（2026-11-14）**：展示版覆盖 jsonl 全部 **568** 首、**20115** 行。"
        "下列「入选 71 首」仅指酷狗TOP500中下沉的筛选结果，口径不变；沧桑小杰 497 首为整库并入，未再按榜单筛选。\n"
    )
    # put insert at start of 概览 list if possible
    rest2, n = re.subn(
        r"(## 概览\n\n)",
        r"\1" + insert,
        rest,
        count=1,
    )
    if n == 0:
        rest2 = insert + rest
    return notice + rest2

def add_kugou_source_and_anchors(body):
    def repl(m):
        rank = m.group(1)
        head = m.group(0)
        return f'<a id="kugou-r{rank}"></a>\n{head}'
    body = re.sub(r"^## (\d+)\. .+$", repl, body, flags=re.M)
    # add 来源 bullet after heading block's first metadata line if missing
    # insert after the heading line (which now has anchor before it)
    def add_src(m):
        block = m.group(0)
        if "**来源**" in block:
            return block
        return block + "\n- **来源**：酷狗TOP500中下沉"
    # after each kugou heading, before first ###
    body = re.sub(
        r"(<a id=\"kugou-r\d+\"></a>\n## \d+\. [^\n]+)",
        lambda m: m.group(1) + "\n\n- **来源**：酷狗TOP500中下沉",
        body,
    )
    return body

def build_toc(kugou_songs, cangsang_songs):
    lines = ["## 目录", "", f"### 上篇　酷狗TOP500中下沉（{len(kugou_songs)} 首，{sum(len(s['lines']) for s in kugou_songs)} 行）", ""]
    lines.append("| 榜排名 | 歌名 | 歌手 | 行数 |")
    lines.append("|---:|---|---|---:|")
    for s in kugou_songs:
        lines.append(f"| {s['rank']} | [{esc(s['title'])}](#kugou-r{s['rank']}) | {esc(s['artist'])} | {len(s['lines'])} |")
    lines += ["", f"### 下篇　沧桑小杰（{len(cangsang_songs)} 首，{sum(len(s['lines']) for s in cangsang_songs)} 行）", ""]
    lines.append("| 库内序号 | 歌名 | 歌手 | 行数 |")
    lines.append("|---:|---|---|---:|")
    for s in cangsang_songs:
        lines.append(f"| {s['rank']} | [{esc(s['title'])}](#cangsang-r{s['rank']}) | {esc(s['artist'])} | {len(s['lines'])} |")
    lines.append("")
    return "\n".join(lines)

def main():
    rows = load_rows()
    songs = load_songs(rows)
    kugou, cangsang = [], []
    for s in songs.values():
        if s["source"] == "酷狗TOP500中下沉":
            kugou.append(s)
        else:
            cangsang.append(s)
    assert len(kugou) == 71 and len(cangsang) == 497, (len(kugou), len(cangsang))
    old = OLD.read_text(encoding="utf-8")
    # split preamble vs first song heading
    m = re.search(r"^## \d+\. ", old, flags=re.M)
    if not m:
        raise SystemExit("cannot find first song heading")
    preamble, body = old[: m.start()], old[m.start():]
    preamble = update_preamble(preamble, 71, 497, sum(len(s["lines"]) for s in kugou), sum(len(s["lines"]) for s in cangsang))
    body = add_kugou_source_and_anchors(body)
    toc = build_toc(kugou, cangsang)
    # insert TOC just before first song (after preamble, which should end with formulas)
    parts = [preamble.rstrip(), "", toc, "", "---", "", "# 上篇　酷狗TOP500中下沉（71 首）", "", body.rstrip(), "", "---", "", "# 下篇　沧桑小杰（497 首）", ""]
    # generate cangsang in chunks to keep memory ok
    cangsang_md = []
    for i, s in enumerate(cangsang, 1):
        cangsang_md.append(song_section_cangsang(s))
        if i % 100 == 0:
            print(f"cangsang sections {i}/{len(cangsang)}", flush=True)
    parts.append("\n---\n\n".join(cangsang_md))
    parts.append("")
    text = "\n".join(parts)
    if not text.endswith("\n"):
        text += "\n"
    OUT.write_text(text, encoding="utf-8")
    print("wrote", OUT, "bytes", OUT.stat().st_size, "chars", len(text), "lines", text.count("\n"))

if __name__ == "__main__":
    main()
