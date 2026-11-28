# -*- coding: utf-8 -*-
"""扫 /workspace/leon 下其他已有歌词稿：与库完全相同或相似度≥0.5。只列清单。"""
import re, json, sys
from pathlib import Path
from collections import defaultdict
from difflib import SequenceMatcher

sys.path.insert(0, "/workspace/leon/_task_work/merge568")
from common import LEON, nchars, norm, sim, build_corpus, src_short

payload = build_corpus(force=False)
CORPUS = payload["corpus"]
EXACT = defaultdict(list)
for d in CORPUS:
    EXACT[d["n"]].append(d)

SKIP_NAME = {
    "zhongxiacheng_lyrics_library.md",
    "zhongxiacheng_highfreq_vocab.md",
    "歌词高频词与句式规则库.md",
    "xiachen2_audit_fixlog.md",
    "xiachen2_lyric_audit.md",
    "zhongxiacheng_melody_method.md",
    "suno_prompt_templates.md",
    "zhongxiacheng_task2_rhyme_check.csv",
}
SKIP_SUBSTR = (".bak", "bak_before", "bak2", "bak3", "_bak_before", "style_", "exclude_",
               "fanqie", "qishui", "douyin", "upload_prep", "LEON_导出", "index.md")
# files we are rewriting this turn — still listed if scanning old copies; exclude new v3/v4 outputs
SKIP_NEW = {
    "zhongxiacheng_alternate_01_v3.md",
    "zhongxiacheng_rewrite_now_v3.md",
    "zhongxiacheng_recombine_now_v3.md",
    "lyrics_v4.txt",
    "lyrics_v4_字数对照.md",
}

# known lyric draft roots
GLOBS = [
    "zhongxiacheng_alternate_01.md",
    "zhongxiacheng_rewrite_now.md",
    "zhongxiacheng_rewrite_now_v2.md",
    "zhongxiacheng_recombine_now.md",
    "zhongxiacheng_recombine_now_v2.md",
    "zhongxiacheng_task1_rewrite.md",
    "zhongxiacheng_sample_lyrics_01.md",
    "zhongxiacheng_sample_lyrics_01_rewrite.md",
    "xiachen2_demo_568.md",
    "zhongxiacheng_task2_recombine/*.md",
    "suno_drafts/*",
    "suno_outputs/**/*.txt",
    "suno_outputs/**/*.md",
]

def is_skip(p: Path):
    name = p.name
    if name in SKIP_NAME or name in SKIP_NEW:
        return True
    s = str(p)
    if any(x in s for x in SKIP_SUBSTR):
        return True
    if name.startswith("style") or name.startswith("exclude"):
        return True
    return False

TAG_RE = re.compile(r"^\[(Intro|Verse|Chorus|Pre-Chorus|Build|Final Chorus|Outro|Interlude|Bridge)[^\]]*\]\s*:?\s*$", re.I)
ENG_LINE = re.compile(r"^[A-Za-z0-9 ,.'’\-–—/:&()]+$")

def extract_from_md(text):
    lines = []
    # tables: look for 新歌词 / 改写句 / 歌词 columns
    for raw in text.splitlines():
        if not raw.startswith("|"):
            continue
        cells = [c.strip() for c in raw.strip().strip("|").split("|")]
        if not cells or cells[0].startswith("---") or cells[0] in ("行号", ""):
            continue
        # skip section-only rows
        if all((c.startswith("**[") or c == "" or c.startswith("[")) for c in cells[1:3]):
            continue
        # guess lyric cell
        lyric = None
        # common layouts
        if len(cells) >= 3 and cells[0].replace(".", "").isdigit():
            # col1 may be 段落, col2 新歌词; or col1 改写句
            for c in cells[1:3]:
                if c and not c.startswith("原句") and not c.startswith("仿写") and not c.startswith("改写") and "line_no" not in c and "·" not in c[:2]:
                    # prefer CJK
                    if re.search(r"[\u4e00-\u9fff]", c):
                        lyric = c
                        break
            if lyric is None:
                for c in cells:
                    if re.search(r"[\u4e00-\u9fff]{4,}", c) and "line_no" not in c and not c.startswith("原句") and "相似度" not in c:
                        # skip source-like
                        if "·" in c and "line_no" in c:
                            continue
                        lyric = c
                        break
        if lyric:
            # strip markdown bold
            lyric = re.sub(r"\*\*", "", lyric).strip()
            if lyric and not lyric.startswith("["):
                lines.append(lyric)
    return lines

def extract_from_txt(text):
    lines = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or TAG_RE.match(s) or s.startswith("["):
            continue
        if ENG_LINE.match(s) and not re.search(r"[\u4e00-\u9fff]", s):
            continue
        if re.search(r"[\u4e00-\u9fff]", s):
            lines.append(s)
    return lines

def maxsim_ge(t, thresh=0.5):
    n = norm(t)
    if not n:
        return []
    hits = []
    ln = len(n)
    exact = EXACT.get(n, [])
    for d in exact:
        hits.append((1.0, d, True))
    best = (0.0, None)
    for d in CORPUS:
        dn = d["n"]
        if dn == n:
            continue
        if abs(len(dn) - ln) > max(8, int(ln * 0.6) + 2):
            continue
        sm = SequenceMatcher(None, n, dn)
        if sm.real_quick_ratio() < thresh or sm.quick_ratio() < thresh:
            continue
        r = sm.ratio()
        if r >= thresh:
            hits.append((r, d, False))
        if r > best[0]:
            best = (r, d)
    # if no hit >= thresh, we don't record
    return hits

def unique_lines(seq):
    seen = set(); out = []
    for x in seq:
        k = norm(x)
        if k in seen:
            continue
        seen.add(k)
        out.append(x)
    return out

files = []
for g in GLOBS:
    files.extend(sorted(LEON.glob(g)))
# unique
files = [p for p in dict.fromkeys(files) if p.is_file() and not is_skip(p)]

rows = []
file_stats = []
for p in files:
    text = p.read_text(encoding="utf-8", errors="ignore")
    if p.suffix.lower() == ".txt":
        lyrics = extract_from_txt(text)
    else:
        lyrics = extract_from_md(text)
        if not lyrics:
            lyrics = extract_from_txt(text)
    lyrics_u = unique_lines(lyrics)
    exact_n = 0
    mid_n = 0
    recs = []
    for ly in lyrics_u:
        hits = maxsim_ge(ly, 0.5)
        if not hits:
            continue
        # pick worst: exact first, else highest sim
        exacts = [h for h in hits if h[2]]
        if exacts:
            r, d, _ = exacts[0]
            exact_n += 1
            kind = "完全相同"
        else:
            r, d, _ = max(hits, key=lambda x: x[0])
            mid_n += 1
            kind = "相似≥0.5"
        recs.append({
            "file": str(p.relative_to(LEON)),
            "line": ly,
            "kind": kind,
            "sim": round(r, 3),
            "hit": d["text"],
            "src": f"{d['title']}·{d['artist']}·{src_short(d['source'])}·line_no {d['line_no']}",
        })
    file_stats.append({
        "file": str(p.relative_to(LEON)),
        "unique_lines": len(lyrics_u),
        "exact": exact_n,
        "sim_ge_0_5": mid_n,
        "flagged": exact_n + mid_n,
    })
    rows.extend(recs)
    print(f"{p.relative_to(LEON)}  unique={len(lyrics_u)} exact={exact_n} sim>=0.5={mid_n}", flush=True)

out = {
    "files_scanned": len(files),
    "file_stats": file_stats,
    "hits": rows,
    "sum_exact": sum(s["exact"] for s in file_stats),
    "sum_sim": sum(s["sim_ge_0_5"] for s in file_stats),
}
dest = Path("/workspace/leon/_task_work/merge568/scan_other_drafts.json")
dest.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE", dest, "files", len(files), "exact", out["sum_exact"], "sim", out["sum_sim"])
