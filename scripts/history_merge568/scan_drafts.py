# -*- coding: utf-8 -*-
"""复扫已写稿：字数差、库外词、出处、高相似、歌名合规。只读合并库。"""
import sys, re, json, glob
from pathlib import Path
from collections import defaultdict, Counter
from difflib import SequenceMatcher

sys.path.insert(0, "/workspace/leon/_task_work/merge568")
from common import (
    LEON, WORK, nchars, norm, title_core, toks, oov, sim, tail, lev,
    load_rows, load_songs, split_song, src_short, build_corpus, PAREN_RE
)

# ---------- load corpus ----------
print("loading corpus...", flush=True)
payload = build_corpus(force=True)
CORPUS = payload["corpus"]
VOCAB = payload["vocab"]
print("corpus", len(CORPUS), "vocab", len(VOCAB), flush=True)

# indexes
by_song = defaultdict(list)          # song full string -> lines
by_title = defaultdict(list)         # title only -> lines
by_title_src = defaultdict(list)
for d in CORPUS:
    by_song[d["song"]].append(d)
    by_title[d["title"]].append(d)
    by_title_src[(d["title"], d.get("source"))].append(d)

LIB_TITLES = []  # list of dicts
seen = set()
for d in CORPUS:
    key = (d["source"], d["song"])
    if key in seen:
        continue
    seen.add(key)
    LIB_TITLES.append({
        "song": d["song"], "title": d["title"], "artist": d["artist"],
        "source": d["source"], "core": title_core(d["title"]),
        "n": nchars(title_core(d["title"])),
    })

def maxsim_line(t, exclude_exact=True):
    n = norm(t)
    best = (0.0, None)
    ln = len(n)
    for d in CORPUS:
        if exclude_exact and d["n"] == n:
            continue
        dn = d["n"]
        if abs(len(dn) - ln) > max(8, int(ln * 0.6) + 2):
            continue
        sm = SequenceMatcher(None, n, dn)
        if sm.real_quick_ratio() <= best[0] or sm.quick_ratio() <= best[0]:
            continue
        r = sm.ratio()
        if r > best[0]:
            best = (r, d)
    return best

def near_copy(t):
    """过于相似：完全相同，或有效字≥5 且 ed<=2 或 sim>=0.85。返回 hits (not counting exact? we flag exact too)."""
    n = norm(t)
    hits = []
    if not n:
        return hits
    for d in CORPUS:
        dn = d["n"]
        if abs(len(dn) - len(n)) > 4:
            continue
        sm = SequenceMatcher(None, n, dn)
        if sm.quick_ratio() < 0.8 and abs(len(dn)-len(n)) > 2:
            continue
        r = sm.ratio()
        e = lev(n, dn) if r >= 0.75 or abs(len(dn)-len(n)) <= 2 else 99
        bad = (n == dn) or (len(n) >= 5 and (e <= 2 or r >= 0.85))
        if bad:
            hits.append((r, e, d))
            if n == dn and r >= 0.999:
                # keep a few
                if len(hits) >= 3:
                    break
    hits.sort(key=lambda x: -x[0])
    return hits[:5]

# ---------- title helpers ----------
def extract_title_from_heading(text):
    first = text.splitlines()[0] if text else ""
    first = first.lstrip("# ").strip()
    # drop trailing annotations
    m = re.search(r"《([^》]+)》", first)
    if m:
        t = m.group(1)
        # task1 has 原题 in same heading sometimes inside same 《》? 
        return t, first
    # no brackets: take until space+fullwidth punct or （
    t = re.split(r"[（(]|v2|改写稿|（", first)[0]
    t = re.sub(r"(v2|（交替模式）|改写稿|重组版).*$", "", t).strip()
    t = re.sub(r"^(重组版|改写样稿|任务一改写|样稿歌词\s*\d+)\s*", "", t).strip()
    return t, first

def title_oov(title):
    # cut the core characters? better cut the readable title without version paren
    base = PAREN_RE.sub("", title)
    return oov(base, VOCAB)

def title_check(title):
    core = title_core(title)
    n = nchars(core)
    ov = title_oov(title)
    identical = [lt for lt in LIB_TITLES if lt["core"] == core and core]
    near = []
    for lt in LIB_TITLES:
        if not lt["core"]:
            continue
        d = abs(lt["n"] - n)
        if d <= 2 and lt["core"] != core:
            near.append((d, lt))
    near.sort(key=lambda x: (x[0], x[1]["title"]))
    # compliance for "could satisfy the new rule"
    ok = (not identical) and (len(near) > 0) and (not ov) and bool(core)
    reasons = []
    if not core:
        reasons.append("无法抽出歌名核心字")
    if identical:
        reasons.append("与库内歌名去括号后一模一样：" + "；".join(f"{x['title']}·{x['artist']}·{x['source']}" for x in identical[:3]))
    if not near:
        reasons.append("库内没有任何歌名（去括号、标点、空格后）字数差≤2且不相同")
    if ov:
        reasons.append("歌名含库外词：" + "、".join(ov))
    return {
        "title": title, "core": core, "n": n, "ok": ok,
        "identical": identical[:5],
        "near": near[:8],
        "oov": ov,
        "reasons": reasons,
    }

# ---------- parse tables ----------
ROW_RE = re.compile(r"^\|\s*(\d+)\s*\|(.*)$")

def split_row(line):
    # strip leading/trailing | and split, keep empty
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]

def extract_quoted(s):
    ms = re.findall(r"「([^」]+)」", s or "")
    return ms

def extract_lineno(s):
    # line_no 12 / 第12句 / L12
    ms = re.findall(r"line_no\s*(\d+)", s or "")
    if ms:
        return int(ms[-1])
    ms = re.findall(r"第\s*(\d+)\s*句", s or "")
    if ms:
        return int(ms[-1])
    return None

def extract_song_guess(src):
    """Try to get a song title mentioned in the source cell."""
    titles = re.findall(r"《([^》]+)》", src or "")
    if titles:
        return titles[0]
    # pattern 歌名·歌手 or 歌名·第N句
    # after 原文 or （
    return None

def looks_section(cells):
    joined = " ".join(cells)
    return bool(re.search(r"\*\*\[|^\s*$", joined)) or all(not c or c.startswith("**") or c in {"—", "-"} for c in cells[1:])

def parse_markdown_tables(path):
    """Return list of lyric row dicts from the primary comparison table."""
    text = Path(path).read_text(encoding="utf-8")
    lines = text.splitlines()
    # find header lines
    rows_out = []
    i = 0
    current_header = None
    kinds = []
    while i < len(lines):
        line = lines[i]
        if line.startswith("|") and i+1 < len(lines) and re.match(r"^\|[-:\s|]+$", lines[i+1].replace(" ","") if False else lines[i+1]):
            if re.match(r"^\|[\s:|-]+$", lines[i+1]):
                header = split_row(line)
                current_header = header
                kinds.append(header)
                i += 2
                while i < len(lines) and lines[i].startswith("|"):
                    cells = split_row(lines[i])
                    i += 1
                    # skip section rows: first cell empty
                    if not cells:
                        continue
                    if not cells[0] or not cells[0].isdigit():
                        continue
                    rec = {"_header": header, "_cells": cells, "line_no_draft": int(cells[0])}
                    rows_out.append(rec)
                continue
        i += 1
    return rows_out, kinds, text

def classify_and_fill(path, rec):
    header = rec["_header"]
    cells = rec["_cells"]
    h = "｜".join(header)
    # map columns by header keywords
    def col(*cands):
        for i, name in enumerate(header):
            for c in cands:
                if c in name:
                    return cells[i] if i < len(cells) else ""
        return ""

    new = col("新歌词", "改写", "重组后")
    typ = col("类型与来源", "原句来源", "原文")
    trans = col("变换方式")
    rhyme_cell = col("句尾字")
    section = col("段落")
    # sample has 原文 in 3rd
    if not typ:
        typ = col("原文（", "原文")

    # determine kind
    is_orig = False
    is_imitation = False
    if typ.startswith("原句") or typ.startswith("—（一字不改）") or "一字不改" in typ:
        is_orig = True
    if typ.startswith("仿写") or "仿写" in typ[:6]:
        is_imitation = True
    # recombine_now: all original (重组后 equals quoted original)
    quotes = extract_quoted(typ)
    # rewrite_now / task1 / task2 / sample: typ is 原文…
    # If header has 改写 and 原文, treat as rewrite (not 原句) unless texts equal
    if any("改写" in x for x in header) and not typ.startswith("原句") and not typ.startswith("仿写"):
        is_imitation = True
        is_orig = False
    if any("重组后" in x for x in header) and "原句来源" in h:
        # recombine_now: lines are original quotes
        if quotes and norm(new) == norm(quotes[0]):
            is_orig = True
            is_imitation = False
        elif typ.startswith("原句"):
            is_orig = True
        elif typ.startswith("仿写"):
            is_imitation = True

    # original text
    orig_text = None
    if quotes:
        # prefer 对应原文「」 or last quote
        orig_text = quotes[-1]
    else:
        # task1/rewrite_now: 遗憾月老牵错红线（第1句）
        # task2: 别急 慢慢来（别急 慢慢来 (风吹花会开)·石敢当·第1句）
        # sample: 掌声响起后 泪滴突然情不自禁（病根·第1句）
        m = re.match(r"^(.+?)（", typ)
        if m:
            orig_text = m.group(1).strip()
        elif typ and typ not in {"—", "-"} and "原句" not in typ[:2]:
            # leftover
            orig_text = typ
    if is_orig and not orig_text:
        orig_text = new

    # if 原句, orig is the new text (verbatim)
    if typ.startswith("原句"):
        is_orig, is_imitation = True, False
        orig_text = new
    if typ.startswith("仿写"):
        is_orig, is_imitation = False, True

    cited_no = extract_lineno(typ)
    cited_song = None
    ms = re.findall(r"《([^》]+)》", typ)
    if ms:
        cited_song = ms[0]
    else:
        # 歌名·第N句 or 歌名·歌手·第N句 inside parens at end
        # e.g. （病根·第1句） or （慌啥子嘛·第2句） or （别急 慢慢来 (风吹花会开)·石敢当·第1句）
        m = re.search(r"（([^（）]*?)(?:·[^·（）]*)*·第\s*\d+\s*句）", typ)
        # simpler: take text between last （ and ·第 or between （ and ·
        m2 = re.findall(r"（([^）]+)）", typ)
        if m2:
            inside = m2[-1]
            # remove trailing ·第N句 and artist
            inside2 = re.sub(r"·第\s*\d+\s*句$", "", inside)
            # if form 歌名·歌手, split from the right once if no nested
            # keep as is for lookup by title start
            cited_song = inside2
            # if "歌名·歌手", the title is the first segment but title may contain ·? rare
            # actually 别急 慢慢来 (风吹花会开)·石敢当
            if "·" in inside2:
                # title may itself contain parens already in inside2
                # split last · as artist
                cited_song = inside2.rsplit("·", 1)[0]

    rec.update(dict(
        new=new, typ=typ, trans=trans, rhyme_cell=rhyme_cell, section=section,
        is_orig=is_orig, is_imitation=is_imitation,
        orig_text=orig_text, cited_no=cited_no, cited_song=cited_song,
    ))
    return rec

def lookup_source(cited_song, cited_no, orig_text):
    """Find matching library lines. Return (hits, note)."""
    if not cited_song and cited_no is None and not orig_text:
        return [], "无出处信息"
    cands = []
    if cited_song:
        # exact title
        cands = list(by_title.get(cited_song, []))
        if not cands:
            # title may include artist leftovers; try startswith / contains
            # also try stripping version
            core = title_core(cited_song)
            for t, ls in by_title.items():
                if t == cited_song or t.startswith(cited_song) or cited_song in t or title_core(t) == core:
                    cands.extend(ls)
        if not cands:
            # search in full song string
            for s, ls in by_song.items():
                if cited_song in s or cited_song in (ls[0]["title"] if ls else ""):
                    cands.extend(ls)
    hits = cands
    if cited_no is not None:
        hits = [d for d in hits if d["line_no"] == cited_no]
    if orig_text and is_useful(orig_text):
        n = norm(orig_text)
        exact = [d for d in (hits or CORPUS) if d["n"] == n]
        if exact:
            # if we had song+line filter empty but exact text exists
            if not hits or all(d["n"] != n for d in hits):
                return exact[:5], "原文在库中找到，但与标注的歌名/行号不完全一致" if (cited_song or cited_no) else "仅按原文定位"
            hits = [d for d in hits if d["n"] == n]
            return hits, "ok"
        # text mismatch on the cited line
        if hits:
            return hits, "行号/歌名能对上，但原文与库内该句不完全一致"
        # no hits
        return [], "标注的歌名/行号/原文在新库中对不上"
    if hits:
        return hits, "ok（未附原文或未核字面）" if not orig_text else "ok"
    return [], "查不到出处"

def is_useful(s):
    return bool(s and norm(s))

# ---------- files to scan ----------
FILES = []
def add(p, group):
    p = Path(p)
    if p.exists():
        FILES.append((str(p), group, p.name))

add(LEON/"zhongxiacheng_task1_rewrite.md", "task1")
add(LEON/"zhongxiacheng_rewrite_now.md", "rewrite_now")
add(LEON/"zhongxiacheng_rewrite_now_v2.md", "rewrite_now_v2")
add(LEON/"zhongxiacheng_recombine_now.md", "recombine_now")
add(LEON/"zhongxiacheng_recombine_now_v2.md", "recombine_now_v2")
add(LEON/"zhongxiacheng_alternate_01.md", "alternate_01")
add(LEON/"zhongxiacheng_sample_lyrics_01_rewrite.md", "sample_rewrite")
add(LEON/"zhongxiacheng_sample_lyrics_01.md", "sample_01")
for p in sorted((LEON/"zhongxiacheng_task2_recombine").glob("[0-9][0-9]_*.md")):
    if p.name.endswith(".bak") or ".bak" in p.name:
        continue
    add(p, "task2")

# also index? skip

results = []  # per file

for path, group, name in FILES:
    text = Path(path).read_text(encoding="utf-8")
    title, heading = extract_title_from_heading(text)
    tcheck = title_check(title)
    parsed, headers, _ = parse_markdown_tables(path)
    # Use the first table that looks like a lyric comparison (has 改写/新歌词/重组后)
    # If multiple (e.g. 自检 table), prefer the one with 原文/类型与来源
    groups = defaultdict(list)
    for rec in parsed:
        key = tuple(rec["_header"])
        groups[key].append(rec)
    chosen = None
    for key, recs in groups.items():
        hs = " ".join(key)
        if any(k in hs for k in ("新歌词", "改写", "重组后")) and any(k in hs for k in ("原文", "来源", "类型")):
            chosen = recs
            break
    if chosen is None:
        # take longest
        if groups:
            chosen = max(groups.values(), key=len)
        else:
            chosen = []
    lines = []
    for rec in chosen:
        classify_and_fill(path, rec)
        new, orig = rec["new"], rec["orig_text"]
        cn, co = nchars(new), nchars(orig) if orig else None
        diff = (cn - co) if co is not None else None
        length_ok = True
        if rec["is_imitation"] and diff is not None:
            length_ok = abs(diff) <= 2
        elif rec["is_orig"]:
            length_ok = True
        ov = oov(new, VOCAB) if new else []
        s_orig = sim(new, orig) if orig and new else None
        # maxsim / near only for imitations or when needed
        ms_r, ms_d = (None, None)
        near_hits = []
        if rec["is_imitation"]:
            ms_r, ms_d = maxsim_line(new, exclude_exact=True)
            # overly similar to library (exact or ed<=2 / sim>=0.85)
            near_hits = near_copy(new)
            # for imitations, exact copy of ANY library line is bad
        elif rec["is_orig"]:
            # orig should exist exactly
            pass
        hits, note = lookup_source(rec["cited_song"], rec["cited_no"], orig if not rec["is_orig"] else new)
        # for 原句, must exist exact
        source_ok = True
        if rec["is_orig"]:
            exact = [d for d in CORPUS if d["n"] == norm(new)]
            source_ok = bool(exact)
            if not source_ok:
                note = "原句在新库中找不到一字不差的对应"
            elif rec["cited_song"] or rec["cited_no"] is not None:
                # verify citation
                if note.startswith("查不到") or "不完全一致" in note:
                    source_ok = False
                else:
                    source_ok = True
        else:
            source_ok = not note.startswith("查不到") and "对不上" not in note and "不完全一致" not in (note or "")

        sim_ok = True
        if rec["is_imitation"]:
            if s_orig is not None and s_orig >= 0.5:
                sim_ok = False
            if ms_r is not None and ms_r >= 0.5:
                sim_ok = False

        # near-copy for imitations (audit threshold)
        audit_near = False
        if rec["is_imitation"]:
            for r, e, d in near_hits:
                if norm(d["n"]) != norm(orig or ""):  # match to its own source at 1.0 is expected? no, imitation shouldn't be exact
                    if r >= 0.85 or (e <= 2 and len(norm(new)) >= 5) or r >= 0.999:
                        audit_near = True
                        break
            # even vs its orig, ed<=2 or >=0.85 is bad
            if orig and len(norm(new)) >= 5:
                e0 = lev(norm(new), norm(orig))
                if e0 <= 2 or (s_orig or 0) >= 0.85:
                    audit_near = True

        lines.append({
            "draft_no": rec["line_no_draft"],
            "new": new,
            "orig": orig,
            "is_orig": rec["is_orig"],
            "is_imitation": rec["is_imitation"],
            "cited_song": rec["cited_song"],
            "cited_no": rec["cited_no"],
            "n_new": cn,
            "n_orig": co,
            "diff": diff,
            "length_ok": length_ok,
            "oov": ov,
            "sim_orig": None if s_orig is None else round(s_orig, 3),
            "maxsim": None if ms_r is None else round(ms_r, 3),
            "maxsim_hit": None if not ms_d else f"{ms_d['text']}｜{ms_d['title']}·{src_short(ms_d['source'])}·L{ms_d['line_no']}",
            "source_ok": source_ok,
            "source_note": note,
            "sim_ok": sim_ok,
            "audit_near": audit_near,
            "typ": rec["typ"][:120],
        })
    results.append({
        "path": path,
        "group": group,
        "name": name,
        "title": title,
        "heading": heading,
        "title_check": {
            "title": tcheck["title"],
            "core": tcheck["core"],
            "n": tcheck["n"],
            "ok": tcheck["ok"],
            "oov": tcheck["oov"],
            "reasons": tcheck["reasons"],
            "identical": [f"{x['title']}·{x['artist']}·{x['source']}" for x in tcheck["identical"]],
            "near": [f"差{d}：{lt['title']}·{lt['artist']}·{lt['source']}（{lt['n']}字）" for d, lt in tcheck["near"][:5]],
        },
        "n_lines": len(lines),
        "n_imitation": sum(1 for x in lines if x["is_imitation"]),
        "n_orig": sum(1 for x in lines if x["is_orig"]),
        "n_len_bad": sum(1 for x in lines if x["is_imitation"] and not x["length_ok"]),
        "n_oov": sum(1 for x in lines if x["oov"]),
        "n_src_bad": sum(1 for x in lines if not x["source_ok"]),
        "n_sim_bad": sum(1 for x in lines if x["is_imitation"] and not x["sim_ok"]),
        "n_audit_near": sum(1 for x in lines if x["audit_near"]),
        "lines": lines,
    })
    print(f"scanned {name}: lines={len(lines)} imit={results[-1]['n_imitation']} len_bad={results[-1]['n_len_bad']} oov={results[-1]['n_oov']} src_bad={results[-1]['n_src_bad']} sim_bad={results[-1]['n_sim_bad']} title_ok={tcheck['ok']}", flush=True)

# write json (maybe large) 
outj = WORK / "scan_results.json"
# compact
outj.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote", outj, "files", len(results))

# summary
print("\n======= TITLE LIST =======")
for r in results:
    tc = r["title_check"]
    flag = "合规候选" if tc["ok"] else "不合规"
    print(f"{flag}\t{r['group']}\t《{tc['title']}》\t{tc['n']}字\t{'; '.join(tc['reasons']) or '可对上：'+(tc['near'][0] if tc['near'] else '')}")

print("\n======= COUNTS BY FILE (len/oov/src/sim) =======")
for r in results:
    print(f"{r['name']}\tL={r['n_lines']}\t仿={r['n_imitation']}\t原={r['n_orig']}\t超长={r['n_len_bad']}\t库外={r['n_oov']}\t出处={r['n_src_bad']}\t相似={r['n_sim_bad']}\t高相似审计={r['n_audit_near']}")

# group totals
print("\n======= GROUP TOTALS =======")
from collections import OrderedDict
gt = OrderedDict()
for r in results:
    g = r["group"] if r["group"] != "task2" else "task2"
    if g not in gt:
        gt[g] = Counter()
        gt[g]["files"] = 0
    gt[g]["files"] += 1
    for k in ("n_lines","n_imitation","n_orig","n_len_bad","n_oov","n_src_bad","n_sim_bad","n_audit_near"):
        gt[g][k] += r[k]
for g,c in gt.items():
    print(g, dict(c))
