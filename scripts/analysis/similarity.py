#!/usr/bin/env python3
"""Character-level repetition classification and source-line resolution."""
from __future__ import annotations
import json, re
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

WORK = Path("/workspace/leon/_task_work/task2")

def norm(s: str) -> str:
    s = (s or "").strip()
    s = re.sub(r"\s+", "", s)
    for a, b in {"，": ",", "。": "", "！": "", "？": "", "、": "",
                 "：": "", "；": "", "“": "", "”": "", "‘": "", "’": "",
                 "（": "", "）": "", "(": "", ")": "", "…": "", "—": "",
                 "～": "", "~": "", "「": "", "」": ""}.items():
        s = s.replace(a, b)
    return s

def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]

def ratio(a: str, b: str) -> float:
    a, b = norm(a), norm(b)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()

def classify(new: str, orig: str) -> tuple[str, float, int]:
    """Return (label, ratio, edit_distance). 高 = edit distance ≤ 2 after whitespace/punct strip."""
    a, b = norm(new), norm(orig)
    if not b:
        return "低", 0.0, -1
    d = levenshtein(a, b)
    r = SequenceMatcher(None, a, b).ratio()
    if a == b:
        return "完全相同", 1.0, 0
    if d <= 2:
        return "高（仅改≤2字）", r, d
    if r >= 0.50:
        return "中", r, d
    return "低", r, d

# ---------- library index (read-only) ----------
def load_library(jsonl_path: str):
    songs = []
    by_key = defaultdict(list)
    by_title = defaultdict(list)
    all_texts = defaultdict(list)  # norm text -> list of (key, title, artist, line_no, text, section)
    with open(jsonl_path) as f:
        for line in f:
            o = json.loads(line)
            key = o["song"]
            artist, title = (key.split(" - ", 1) + [""])[:2] if " - " in key else ("", key)
            rec = {
                "key": key, "artist": artist, "title": title,
                "line_no": o.get("line_no"), "text": o.get("text") or "",
                "section": o.get("section"), "rank": o.get("rank"),
                "theme": o.get("theme_tags"),
            }
            by_key[key].append(rec)
            by_title[title].append(rec)
            # also index short title without parenthetical
            core = re.sub(r"\s*[\(（].*$", "", title).strip()
            if core != title:
                by_title[core].append(rec)
            all_texts[norm(rec["text"])].append(rec)
    return by_key, by_title, all_texts

QUOTE_RE = re.compile(r"「([^」]+)」")
SONG_RE = re.compile(r"《([^》]+)》")

def _nearest_title(src: str, quote_start: int, blueprint_title: str) -> str:
    pre = src[max(0, quote_start - 100):quote_start]
    found = None
    for m in SONG_RE.finditer(pre):
        found = m.group(1)
    if found:
        return found
    if "同曲" in pre:
        return blueprint_title
    return blueprint_title

_SKIP_BEFORE = re.compile(r"(改成|改为|写成|采用|先用|改掉)[^「」]{0,12}$")

def extract_cited_strings(src: str, blueprint_title: str) -> list[tuple[str, str]]:
    """(song_title, cited_text) ; split ／-joined cites into separate texts.

    Quotes that follow 改成/改为/写成/采用 etc. are the *new* wording, not
    library originals, and are skipped so they cannot inflate similarity.
    """
    out = []
    src = src or ""
    for m in QUOTE_RE.finditer(src):
        pre = src[max(0, m.start()-16):m.start()]
        if _SKIP_BEFORE.search(pre):
            continue
        title = _nearest_title(src, m.start(), blueprint_title)
        raw = m.group(1).strip()
        parts = [p.strip() for p in re.split(r"[／/]", raw) if p.strip()]
        if not parts:
            parts = [raw]
        for p in parts:
            out.append((title, p))
    return out

def resolve_to_library(title: str, cited: str, by_title, blueprint_lines) -> dict | None:
    """Find the actual library line matching a cited string."""
    cands = list(by_title.get(title, []))
    # try core title
    core = re.sub(r"\s*[\(（].*$", "", title).strip()
    if core != title:
        cands = cands + list(by_title.get(core, []))
    if not cands and blueprint_lines:
        cands = blueprint_lines
    if not cands:
        return None
    # exact norm match first
    nc = norm(cited)
    for rec in cands:
        if norm(rec["text"]) == nc:
            return rec
    # cited is substring of a library line or vice versa, pick best ratio
    best, best_r = None, -1
    for rec in cands:
        r = ratio(cited, rec["text"])
        # bonus if cited is contained
        if nc and (nc in norm(rec["text"]) or norm(rec["text"]) in nc):
            r = max(r, 0.9)
        if r > best_r:
            best_r, best = r, rec
    if best and best_r >= 0.55:
        return best
    return best if best_r >= 0.4 else None

def pick_source_for_new_line(new_text: str, src_note: str, blueprint_title: str,
                             blueprint_artist: str, by_title, blueprint_lines) -> dict:
    """Choose the library original line this new line should be compared against.

    Prefer the cited original with the *highest* similarity to the new line
    (strictest / most honest repetition reading). Fall back to closest line
    in the blueprint song.
    """
    cites = extract_cited_strings(src_note, blueprint_title)
    resolved = []
    for title, cited in cites:
        rec = resolve_to_library(title, cited, by_title, blueprint_lines)
        if rec:
            resolved.append(rec)
        else:
            resolved.append({
                "key": f"{blueprint_artist} - {blueprint_title}",
                "artist": blueprint_artist, "title": title,
                "line_no": "?", "text": cited, "section": "",
            })
    pool = resolved
    if not pool:
        pool = list(blueprint_lines or [])
    best = None
    best_deg = "低"
    best_r, best_d = -1, -1
    for rec in pool:
        deg, r, d = classify(new_text, rec["text"])
        # pick highest similarity; if tie, prefer 完全相同/高
        score = r + (0.01 if deg == "完全相同" else 0)
        if score > best_r:
            best_r, best_d, best_deg, best = r, d, deg, rec
    if best is None:
        best = {
            "key": f"{blueprint_artist} - {blueprint_title}",
            "artist": blueprint_artist, "title": blueprint_title,
            "line_no": "?", "text": "", "section": "",
        }
        best_deg, best_r, best_d = "低", 0.0, -1
    return {
        "src_title": best.get("title") or blueprint_title,
        "src_artist": best.get("artist") or blueprint_artist,
        "src_key": best.get("key") or f"{blueprint_artist} - {blueprint_title}",
        "src_line_no": best.get("line_no"),
        "src_text": best.get("text") or "",
        "degree": best_deg,
        "ratio": round(best_r, 3),
        "edit_distance": best_d,
    }

def source_cell(info: dict) -> str:
    t = info["src_text"]
    no = info["src_line_no"]
    loc = f"L{no}" if no not in (None, "?", "") else ""
    song = f"{info['src_artist']}《{info['src_title']}》"
    if loc:
        return f"{song} {loc}「{t}」"
    return f"{song}「{t}」" if t else song
