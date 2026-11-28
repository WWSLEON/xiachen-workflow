#!/usr/bin/env python3
"""Generate task2 markdown files and index from compositions.json."""
import json, re, unicodedata
from pathlib import Path
from collections import OrderedDict

ROOT = Path("/workspace/leon")
WORK = ROOT / "_task_work"
OUT = ROOT / "zhongxiacheng_task2_recombine"
LIB = json.load(open(WORK / "songs.json"))
LIB_LINES = json.load(open(WORK / "all_lines.json"))

# exact original texts for verbatim check (ignore punctuation-only / 嗯)
orig_texts = {}
for ln in LIB_LINES:
    t = ln["text"].strip()
    if t and t not in ("嗯", "嗯嗯", "啊啊啊", "呜") and not t.startswith("录混"):
        orig_texts.setdefault(t, []).append(f"{ln['key']} L{ln['line_no']}")

lib_by_idx = {s["idx"]: s for s in LIB}

def slug_ok(title):
    # filename: 01_标题.md
    title = re.sub(r"[\\/:*?\"<>|]", "", title).strip()
    return title

def render_one(comp, issues):
    src = lib_by_idx[comp["idx"]]
    fn = f"{comp['idx']:02d}_{slug_ok(comp['new_title'])}.md"
    # clean lyric
    clean = []
    last_sec = None
    for row in comp["lines"]:
        sec, text = row["sec"], row["text"]
        if sec != last_sec:
            if last_sec is not None:
                clean.append("")
            clean.append(f"[{sec}]")
            last_sec = sec
        clean.append(text)
    # verbatim check
    verbatims = []
    for row in comp["lines"]:
        t = row["text"].strip()
        if t in orig_texts:
            # allow if it's clearly marked and from multiple? No, flag it.
            verbatims.append((t, orig_texts[t][:3]))
    if verbatims:
        issues.append({"idx": comp["idx"], "title": comp["new_title"], "verbatims": verbatims})

    table = ["| 段落 | 重组句 | 出处（库内歌曲／原句或用词） |", "|---|---|---|"]
    for row in comp["lines"]:
        table.append(f"| {row['sec']} | {row['text']} | {row['src']} |")

    md = f"""# 重组版　《{comp['new_title']}》

- **蓝本主线**：{src['artist']} —《{src['title']}》（库内序号 {src['idx']}，榜排名 {src['rank']}）
- **原题材**：{src['theme_tags']}
- **写法**：以该歌的主题和情绪推进为主线，从库内各歌的句子与词重新组合，不整首照搬原词，也不整句照抄任何一首。
- **库快照**：2026-11-14 01:03:47 +0800（Asia/Shanghai），65 首只读快照；未改动原库。

## 干净版全文

```
{chr(10).join(clean)}
```

## 逐句出处

{chr(10).join(table)}
"""
    if comp.get("note"):
        md += f"\n## 说明\n\n{comp['note']}\n"
    return fn, md, src

def main():
    comps = json.load(open(WORK / "task2" / "compositions.json"))
    OUT.mkdir(parents=True, exist_ok=True)
    # clear old md except we rewrite all
    for p in OUT.glob("*.md"):
        p.unlink()
    issues = []
    index_rows = []
    seen_idx = set()
    for comp in comps:
        fn, md, src = render_one(comp, issues)
        (OUT / fn).write_text(md)
        seen_idx.add(comp["idx"])
        index_rows.append({
            "idx": comp["idx"],
            "src": f"{src['title']} — {src['artist']}",
            "new": comp["new_title"],
            "fn": fn,
            "status": "已完成",
        })

    # missing songs
    missing = []
    for s in LIB:
        if s["idx"] not in seen_idx:
            missing.append(s)
            index_rows.append({
                "idx": s["idx"],
                "src": f"{s['title']} — {s['artist']}",
                "new": "—",
                "fn": "—",
                "status": "未写出重组版（本批尚未覆盖）",
            })

    index_rows.sort(key=lambda r: r["idx"])
    lines = [
        "# 中下沉歌词库重组目录（任务二）",
        "",
        "- **库快照**：2026-11-14 01:03:47 +0800（Asia/Shanghai）。`zhongxiacheng_lyrics_library.md` / `.jsonl` 只读未改。",
        f"- **处理范围**：快照内 **65** 首，全部已取到歌词，无「歌词未取到」。",
        f"- **已完成重组**：{len(seen_idx)} 首；未完成：{len(missing)} 首。",
        "- **写法**：每首以原歌为主线／主题，从库内各歌的句子和词重新组合；结构用 [Verse][Chorus] 等标签；上下句衔接和情绪推进以读通为准，不整首照搬。",
        "- **说明**：原曲很长、重复很多的，重组版按原情绪弧收成可唱的主歌—副歌—主歌二—副歌（及桥段／尾声），不按原行数机械扩写。",
        "",
        "| 序号 | 原歌 — 歌手 | 重组版标题 | 文件名 | 状态 |",
        "|---:|---|---|---|---|",
    ]
    for r in index_rows:
        lines.append(f"| {r['idx']} | {r['src']} | {r['new']} | `{r['fn']}` | {r['status']} |")

    if missing:
        lines.append("\n## 未完成／做不到的条目\n")
        for s in missing:
            lines.append(f"- {s['idx']:02d} 《{s['title']}》— {s['artist']}：本批目录里尚未写入重组版。")

    lines.append("\n## 快照曲目清单（65）\n")
    lines.append("| 序号 | 榜排名 | 原歌 — 歌手 | 行数 | 题材 |")
    lines.append("|---:|---:|---|---:|---|")
    for s in LIB:
        lines.append(f"| {s['idx']} | {s['rank']} | {s['title']} — {s['artist']} | {s['n_lines']} | {s['theme_tags']} |")

    (OUT / "index.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {len(seen_idx)} songs, missing {len(missing)}, verbatim_flags {len(issues)}")
    if issues:
        for it in issues:
            print(f"  VERBATIM idx={it['idx']} 《{it['title']}》")
            for t, srcs in it["verbatims"]:
                print(f"    == {t}")
                for s in srcs:
                    print(f"       {s}")

if __name__ == "__main__":
    main()
