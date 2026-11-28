# -*- coding: utf-8 -*-
"""基于 568 首合并库、jieba 默认词典（不加自定义词）重写高频词表。"""
import os, sys, time, json, re
from collections import Counter, defaultdict
from pathlib import Path
from datetime import datetime, timezone, timedelta

sys.path.insert(0, "/workspace/leon/_task_work/merge568")
from common import (
    LEON, JSONL, TK, load_rows, load_songs, file_sha, toks, nchars, split_song
)

OUT = LEON / "zhongxiacheng_highfreq_vocab.md"
THRESHOLD_SONGS = 3  # 与旧表同一口径：跨至少 3 首歌
FUNC_POS = set("r p c u uj ul uz ug ud y e d q m t".split())
# 与旧表一致的功能词补名单（虚词/助词，即使 jieba 标成 v 也归功能词）
FUNC_WORDS = set(
    "的了着过吗呢啊呀吧嘛嘛呢哇噢哦嗯呵哈呀啊么嘛呗喽咯啦啰"
    "不没没有就不也还都又再才却让把被给和与及对在从到向往于"
    "是有没有不是只有只是还是或或者而但但是如果虽虽然因为所以"
    "这那这个那个这些那些他她它我你您我们你们他们自己人家别人有人有些"
    "什么怎么为什么为何那么这样如何多么几多少每个各"
    "就也还都又再才却已已经曾经将要会能可可以应当该"
    "的话等比跟同当为为了替被把连"
    "太很更最非常十分"
    "啊呀吗呢吧了的得地着过嘛"
    "一个".split()
    if False else
    []
)
# explicit list (avoid the broken split above)
FUNC_WORDS = {
    "的","了","着","过","吗","呢","啊","呀","吧","嘛","哇","噢","哦","嗯",
    "不","没","没有","就","也","还","都","又","再","才","却",
    "让","把","被","给","和","与","及","对","在","从","到","向","往","于",
    "是","有","不是","只有","只是","还是","或","或者","而","但","但是",
    "如果","虽","虽然","因为","所以","因此","然后","于是",
    "这","那","这个","那个","这些","那些","此","其",
    "他","她","它","我","你","您","我们","你们","他们","她们","它们",
    "自己","人家","别人","有人","有些","谁","啥","啥子",
    "什么","怎么","怎样","怎么样","为什么","为何","那么","这样","那样",
    "如何","多么","几","多少","每","每个","各","各个",
    "已","已经","曾经","将","要","会","能","可","可以","应","应当","该",
    "的话","等","比","跟","同","当","为","为了","替","连",
    "太","很","更","最","非常","十分",
    "得","地","么","之","其","并","并且","而且","另","另外",
    "还要","还是","不是","只有","只是","总是","其实","原来",
    "一","个","也是","就是","但是","可是","然而","并且",
    "莫","别","勿","未","否",
}
# jieba flags typically functional
FUNC_FLAGS = set("r p c u uj ul uz ug ud y e d q m t rg df zg".split())

SPECIAL_CHECK = ["前世","欠","对方","完","孽缘","这段","缠"]

def classify(word, flag_counter):
    if word in FUNC_WORDS:
        return "功能词"
    # majority flag
    if flag_counter:
        flag = flag_counter.most_common(1)[0][0]
        if flag in FUNC_FLAGS and word not in {"爱","想","说","走","看","听","等","来","去","回","到","有"}:
            # 「等」「到」旧表归功能词；「爱」等实词即使被标 v 也要看
            if flag in {"r","p","c","u","uj","ul","uz","ug","ud","y","e","d","q","m","t","rg","df"}:
                return "功能词"
    return "实词"

def main():
    import jieba.posseg as pseg
    # Isolated tokenizer via pseg default (also default dict, no user words)
    rows = load_rows()
    songs = load_songs(rows)
    sha = file_sha(JSONL)
    mtime = datetime.fromtimestamp(JSONL.stat().st_mtime, timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S %z") + "（Asia/Shanghai）"
    now = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S %z") + "（Asia/Shanghai）"

    # word stats
    # occ total, occ by source, songs total, songs by source, flags, examples
    occ = Counter()
    occ_src = defaultdict(Counter)
    songs_of = defaultdict(set)
    songs_src = defaultdict(lambda: defaultdict(set))
    flags = defaultdict(Counter)
    examples = defaultdict(list)  # word -> list of "title L#（source short）"

    src_line = Counter()
    src_song = Counter()
    for s in songs.values():
        src_song[s["source"]] += 1
        seen_in_song = set()
        for r in s["lines"]:
            src_line[s["source"]] += 1
            text = r.get("text") or ""
            # posseg on original text; count tokens that contain CJK
            pairs = list(pseg.cut(text))
            for w, f in pairs:
                w = w.strip()
                if not w or not re.search(r"[\u4e00-\u9fff]", w):
                    continue
                occ[w] += 1
                occ_src[w][s["source"]] += 1
                flags[w][f] += 1
                if w not in seen_in_song:
                    songs_of[w].add(s["song"])
                    songs_src[w][s["source"]].add(s["song"])
                    seen_in_song.add(w)
                    if len(examples[w]) < 3:
                        title = s["title"]
                        examples[w].append(f"{title} L{r['line_no']}（{s['source']}）")

    def n_songs(w):
        return len(songs_of[w])

    all_words = sorted(occ.keys(), key=lambda w: (-n_songs(w), -occ[w], w))
    classified = {w: classify(w, flags[w]) for w in all_words}
    high = [w for w in all_words if n_songs(w) >= THRESHOLD_SONGS]
    high_func = [w for w in high if classified[w] == "功能词"]
    high_real = [w for w in high if classified[w] == "实词"]
    low = [w for w in all_words if n_songs(w) < THRESHOLD_SONGS]

    def src_cols(w):
        k_occ = occ_src[w].get("酷狗TOP500中下沉", 0)
        c_occ = occ_src[w].get("沧桑小杰", 0)
        k_s = len(songs_src[w].get("酷狗TOP500中下沉", set()))
        c_s = len(songs_src[w].get("沧桑小杰", set()))
        return k_occ, k_s, c_occ, c_s

    def flag_s(w):
        return ",".join(f"{f}:{n}" for f, n in flags[w].most_common(3))

    def table(words):
        rows_out = [
            "| 词 | 出现次数 | 出处歌曲数 | 酷狗次数 | 酷狗歌曲数 | 沧桑次数 | 沧桑歌曲数 | 类别 | 词性(jieba) | 出处举例（至多3处） |",
            "|---|---:|---:|---:|---:|---:|---:|---|---|---|",
        ]
        for w in words:
            k_occ, k_s, c_occ, c_s = src_cols(w)
            rows_out.append(
                f"| {w} | {occ[w]} | {n_songs(w)} | {k_occ} | {k_s} | {c_occ} | {c_s} | {classified[w]} | {flag_s(w)} | {'；'.join(examples[w])} |"
            )
        return "\n".join(rows_out)

    # special words report
    special_lines = [
        "| 词 | 是否在库内（默认分词） | 出现次数 | 出处歌曲数 | 是否达到高频（≥3首） | 酷狗次数/歌曲数 | 沧桑次数/歌曲数 | 出处举例 |",
        "|---|---|---:|---:|---|---|---|---|",
    ]
    special_note = {}
    for w in SPECIAL_CHECK:
        in_vocab = w in occ
        k_occ, k_s, c_occ, c_s = src_cols(w) if in_vocab else (0,0,0,0)
        is_high = in_vocab and n_songs(w) >= THRESHOLD_SONGS
        special_note[w] = dict(in_vocab=in_vocab, occ=occ.get(w,0), songs=n_songs(w) if in_vocab else 0, high=is_high)
        special_lines.append(
            f"| {w} | {'是' if in_vocab else '否'} | {occ.get(w,0)} | {n_songs(w) if in_vocab else 0} | {'是' if is_high else '否'} | {k_occ}/{k_s} | {c_occ}/{c_s} | {'；'.join(examples.get(w, []))} |"
        )

    # also check if they appear as substring even if not a jieba token — mention in text
    sub_note = []
    for w in SPECIAL_CHECK:
        if w not in occ:
            # search raw
            hit = 0
            hsongs = set()
            for r in rows:
                if w in (r.get("text") or ""):
                    hit += 1
                    hsongs.add(r["song"])
            sub_note.append((w, hit, len(hsongs)))

    md = []
    md.append("# 中下沉歌词库高频词表（568 首合并库）")
    md.append("")
    md.append(f"- **生成时间**：{now}")
    md.append("- **库快照**：以开始处理时的合并库为准，只读、未改动原库。")
    md.append(f"  - `/workspace/leon/zhongxiacheng_lyrics_library.jsonl`　SHA256 `{sha}`　mtime {mtime}")
    md.append(f"  - 规模：**568** 首、**{len(rows)}** 行（酷狗TOP500中下沉 {src_song['酷狗TOP500中下沉']} 首 / {src_line['酷狗TOP500中下沉']} 行；沧桑小杰 {src_song['沧桑小杰']} 首 / {src_line['沧桑小杰']} 行）。")
    md.append("- **旧表备份**：`zhongxiacheng_highfreq_vocab.md.bak_before_568`（旧口径为当时 65 首快照＋自定义词典）。")
    md.append("")
    md.append("## 统计方法")
    md.append("")
    md.append("1. 语料：合并库 jsonl 中全部 20115 行歌词正文，按演唱文本统计；标点与纯符号不计入词。")
    md.append("2. 分词：**jieba 0.42.1 默认词典**（`jieba.posseg`），**不加任何自定义词**。旧表曾把「故乡」「余生」等固定搭配加入自定义词典，本表不再使用，以免未在语料中按默认切分出现的词被算进词表。")
    md.append("3. 出现次数：该词在 20115 行里被默认分词切出的总次数（一行内出现多次计多次）。")
    md.append("4. 出处歌曲数：568 首里至少出现一次该词的歌曲数。分来源的歌曲数／次数另列。")
    md.append(f"5. **高频阈值**：出处歌曲数 **≥ {THRESHOLD_SONGS}**（与旧表同一口径：跨至少三首歌反复出现，避免一首里刷词造成的虚高频）。达到阈值的词进入下表，供改写参考。仿写的硬性底线仍是「词必须在库内正文的默认分词结果里出现过」；是否高频是另行标注，不是库外词判定。")
    md.append("6. 类别：功能词＝代词、助词、语气词、介词、连词及常见虚词／助词（按词表与 jieba 词性归类）；其余为实词。虚词同样列入本表，改写时可以使用。")
    md.append("7. 各 source 词频：同一词分别统计在「酷狗TOP500中下沉」「沧桑小杰」中的出现次数与歌曲数，便于看清词主要来自哪一边。")
    md.append("")
    md.append("## 规模一览")
    md.append("")
    md.append("| 项目 | 数量 |")
    md.append("|---|---:|")
    md.append(f"| 库内不重复词条（默认分词） | {len(all_words)} |")
    md.append(f"| 达到高频阈值（≥{THRESHOLD_SONGS}首歌） | **{len(high)}** |")
    md.append(f"| 其中实词 | {len(high_real)} |")
    md.append(f"| 其中功能词 | {len(high_func)} |")
    md.append(f"| 未达阈值 | {len(low)} |")
    md.append(f"| 仅在酷狗TOP500中下沉出现的词条 | {sum(1 for w in all_words if occ_src[w].get('酷狗TOP500中下沉') and not occ_src[w].get('沧桑小杰'))} |")
    md.append(f"| 仅在沧桑小杰出现的词条 | {sum(1 for w in all_words if occ_src[w].get('沧桑小杰') and not occ_src[w].get('酷狗TOP500中下沉'))} |")
    md.append(f"| 两个来源都出现的词条 | {sum(1 for w in all_words if occ_src[w].get('沧桑小杰') and occ_src[w].get('酷狗TOP500中下沉'))} |")
    md.append("")
    md.append("## 任务一关注词（「孽缘」「前世亏欠」相关）")
    md.append("")
    md.append("下列词在上一轮整改里被用作保住原意的库内非高频词。下表按**本合并库＋默认分词＋≥3 首**重新判定是否高频。")
    md.append("")
    md.append("\n".join(special_lines))
    md.append("")
    if sub_note:
        md.append("其中未作为默认分词词条出现、但作为连续字面出现在歌词正文里的：")
        for w, hit, hs in sub_note:
            md.append(f"- 「{w}」：字面出现 {hit} 行 / {hs} 首，但默认分词未切出该词条，故**不算库内词、更不算高频**（自定义词典才可能切出，本表不用）。")
        md.append("")
    md.append(f"## 一、功能词（{len(high_func)}）")
    md.append("")
    md.append(table(high_func))
    md.append("")
    md.append(f"## 二、实词（{len(high_real)}，按出处歌曲数、出现次数排序）")
    md.append("")
    md.append(table(high_real))
    md.append("")
    md.append("## 附录：本快照处理的 568 首")
    md.append("")
    md.append("### 酷狗TOP500中下沉（71 首）")
    md.append("")
    md.append("| rank | 歌名 | 歌手 | 行数 |")
    md.append("|---:|---|---|---:|")
    for s in songs.values():
        if s["source"] != "酷狗TOP500中下沉":
            continue
        md.append(f"| {s['rank']} | {s['title']} | {s['artist']} | {len(s['lines'])} |")
    md.append("")
    md.append("### 沧桑小杰（497 首）")
    md.append("")
    md.append("| rank | 歌名 | 歌手 | 行数 |")
    md.append("|---:|---|---|---:|")
    for s in songs.values():
        if s["source"] != "沧桑小杰":
            continue
        md.append(f"| {s['rank']} | {s['title']} | {s['artist']} | {len(s['lines'])} |")
    md.append("")
    text = "\n".join(md)
    OUT.write_text(text, encoding="utf-8")
    # dump machine readable special + high set
    dump = {
        "threshold": THRESHOLD_SONGS,
        "n_words": len(all_words),
        "n_high": len(high),
        "n_high_real": len(high_real),
        "n_high_func": len(high_func),
        "special": special_note,
        "high_set": high,
    }
    Path("/workspace/leon/_task_work/merge568/highfreq_meta.json").write_text(
        json.dumps(dump, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("wrote", OUT, "bytes", OUT.stat().st_size, "high", len(high), "func", len(high_func), "real", len(high_real))
    print("SPECIAL", json.dumps(special_note, ensure_ascii=False))

if __name__ == "__main__":
    main()
