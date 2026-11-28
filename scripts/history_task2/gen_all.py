#!/usr/bin/env python3
"""Regenerate all 71 task2 markdown files + index with repetition tables."""
import json, re, sys
from pathlib import Path
from collections import Counter, defaultdict

sys.path.insert(0, "/workspace/leon/_task_work/task2")
from similarity import (
    load_library, pick_source_for_new_line, source_cell, classify
)

ROOT = Path("/workspace/leon")
WORK = ROOT / "_task_work/task2"
OUT = ROOT / "zhongxiacheng_task2_recombine"
LIB_JSONL = ROOT / "zhongxiacheng_lyrics_library.jsonl"
# Do not write LIB.

METHOD = """重复度算法（字符级，脚本统一计算）：先去掉空白与标点，再比较新句与其「来源原句」。
- **完全相同**：去空白标点后字符完全一致（此类已改写，不应出现）。
- **高（仅改≤2字）**：Levenshtein 编辑距离 ≤ 2。
- **中**：`difflib.SequenceMatcher` 字符相似度 ≥ 0.50，且编辑距离 > 2。
- **低**：相似度 < 0.50。
来源原句取该句出处注释里引用的库内原句中、与新句相似度最高的一句（按最严格口径统计）。"""

def slug(title: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "", title).strip()

def render_clean(lines):
    out, last = [], None
    for row in lines:
        if row["sec"] != last:
            if last is not None:
                out.append("")
            out.append(f"[{row['sec']}]")
            last = row["sec"]
        out.append(row["text"])
    return "\n".join(out)

def main():
    by_key, by_title, _ = load_library(str(LIB_JSONL))
    old = {s["idx"]: s for s in json.load(open("/workspace/leon/_task_work/songs.json"))}
    added = {s["title"]: s for s in json.load(open(WORK / "added6.json"))}
    comps = json.load(open(WORK / "compositions.json"))

    # clear old mds
    OUT.mkdir(parents=True, exist_ok=True)
    for p in OUT.glob("*.md"):
        p.unlink()

    index_rows = []
    all_deg = Counter()

    for c in comps:
        idx = c["idx"]
        if idx <= 65:
            meta = old[idx]
            bt, ba, key = meta["title"], meta["artist"], meta["key"]
            rank, theme, n_orig = meta["rank"], meta["theme_tags"], meta["n_lines"]
        else:
            bt, ba = c["src_title"], c["src_artist"]
            key = f"{ba} - {bt}"
            srcm = added.get(bt) or next((s for s in added.values() if s["title"].startswith(bt) or bt in s["title"]), {})
            rank = srcm.get("rank", "")
            theme = c.get("theme_tags") or srcm.get("theme", "")
            n_orig = len(srcm.get("lines") or [])
        blines = by_title.get(bt) or by_key.get(key, [])

        infos = []
        deg_c = Counter()
        for row in c["lines"]:
            info = pick_source_for_new_line(
                row["text"], row.get("src", ""), bt, ba, by_title, blines
            )
            info["sec"] = row["sec"]
            info["new"] = row["text"]
            info["note"] = row.get("src", "")
            infos.append(info)
            deg_c[info["degree"]] += 1
            all_deg[info["degree"]] += 1

        high_n = deg_c["完全相同"] + deg_c["高（仅改≤2字）"]
        fn = f"{idx:02d}_{slug(c['new_title'])}.md"

        table = [
            "| 段落 | 来源原句（原文+歌名） | 新句 | 重复度 |",
            "|---|---|---|---|",
        ]
        for info in infos:
            cell = source_cell(info)
            deg = info["degree"]
            extra = f"（相似度 {info['ratio']:.2f}，改 {info['edit_distance']} 字）" if info["edit_distance"] not in (None, -1) else ""
            table.append(f"| {info['sec']} | {cell} | {info['new']} | {deg}{extra} |")

        note_src = c.get("note") or ""
        md = f"""# 重组版　《{c['new_title']}》

- **蓝本主线**：{ba} —《{bt}》（库内序号 {idx}，榜排名 {rank}）
- **原题材**：{theme}
- **写法**：以该歌的主题和情绪推进为主线，从库内各歌的句子与词重新组合；不整首照搬，也不整句照抄任何一首。
- **库文件**：只读，未改动。
- **重复度摘要**：完全相同 {deg_c['完全相同']} 句；高（仅改≤2字） {deg_c['高（仅改≤2字）']} 句；中 {deg_c['中']} 句；低 {deg_c['低']} 句。**高重复句数（完全相同+高）= {high_n}。**

## 干净版全文

```
{render_clean(c["lines"])}
```

## 原歌词 ↔ 新歌词对照（含重复度）

{METHOD}

{chr(10).join(table)}
"""
        if note_src:
            md += f"\n## 说明\n\n{note_src}\n"

        (OUT / fn).write_text(md)
        index_rows.append({
            "idx": idx,
            "src": f"{bt} — {ba}",
            "new": c["new_title"],
            "fn": fn,
            "high": high_n,
            "exact": deg_c["完全相同"],
            "hi": deg_c["高（仅改≤2字）"],
            "mid": deg_c["中"],
            "low": deg_c["低"],
            "n": len(c["lines"]),
        })

    index_rows.sort(key=lambda r: r["idx"])
    lines = [
        "# 中下沉歌词库重组目录（任务二）",
        "",
        "- **库文件只读未改。** 前 65 首按 2026-11-14 01:03:47 +0800（Asia/Shanghai）快照；第 66–71 首按后补清单 `/workspace/leon/zhongxiacheng_added_songs.csv` 与当时库末尾已入库存词（只读）。",
        f"- **处理范围**：共 **71** 首，全部已取到歌词，无「歌词未取到」。已完成重组 71 首。",
        "- **写法**：每首以原歌为主线／主题，从库内各歌的句子和词重新组合；结构用 [Verse][Chorus] 等标签。原曲很长、重复很多的，按原情绪弧收成可唱结构，不按原行数机械扩写。",
        "- **对照表**：每个单曲 md 均有「来源原句（原文+歌名）↔ 新句」对照，并标注重复度。",
        "",
        METHOD,
        "",
        f"- **全部 71 首合计**：完全相同 {all_deg['完全相同']}；高（仅改≤2字） {all_deg['高（仅改≤2字）']}；中 {all_deg['中']}；低 {all_deg['低']}。高重复句合计 **{all_deg['完全相同']+all_deg['高（仅改≤2字）']}**。",
        "",
        "| 序号 | 原歌 — 歌手 | 重组版标题 | 文件名 | 高重复句数（完全相同+高） | 完全相同 | 高 | 中 | 低 | 重组句数 | 状态 |",
        "|---:|---|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in index_rows:
        lines.append(
            f"| {r['idx']} | {r['src']} | {r['new']} | `{r['fn']}` | {r['high']} | {r['exact']} | {r['hi']} | {r['mid']} | {r['low']} | {r['n']} | 已完成 |"
        )

    lines += [
        "",
        "## 做不到或需如实说明的地方",
        "",
        "- 71 首全部已取到歌词，无「歌词未取到」。",
        "- 《十七十八花正发》库内有「录混：积木音乐」制作人员行及部分对白，重组只用可唱主题句，不采用、不编造。",
        "- 无实义衬词／拟声（「嗯」「啦啦啦」「啊啊啊」「呜」及《爱情太美又太伤》的叠字衬词）不保留、不另造。",
        "- 原曲极长、重复极多的，按情绪弧收成可唱结构，不按原行数逐行扩写。",
        "- 蓝本很短的歌，重组版也较短，不硬凑行数。",
        "- 开始后库由 65 首增至 71 首；第 66–71 首已按后补清单补做。此后若库再增，需另作一轮。",
        "",
    ]
    (OUT / "index.md").write_text("\n".join(lines))
    print(f"wrote {len(index_rows)} songs; degree {dict(all_deg)}; files {len(list(OUT.glob('*.md')))}")

if __name__ == "__main__":
    main()
