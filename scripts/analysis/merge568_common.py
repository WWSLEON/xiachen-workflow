# -*- coding: utf-8 -*-
"""合并库 568 共用工具：只读新 jsonl，jieba 默认词典，字数/歌名口径。"""
import json, re, hashlib, os, pickle
from collections import OrderedDict, defaultdict, Counter
from pathlib import Path
from difflib import SequenceMatcher

import jieba
from pypinyin import pinyin, Style

jieba.setLogLevel(60)
TK = jieba.Tokenizer()  # 默认词典，不加自定义词

LEON = Path("/workspace/leon")
JSONL = LEON / "zhongxiacheng_lyrics_library.jsonl"
WORK = LEON / "_task_work" / "merge568"
CACHE = WORK / "corpus.pkl"

NORM_RE = re.compile(r"[^\u4e00-\u9fff0-9A-Za-z]")
PAREN_RE = re.compile(r"[（(][^）)]*[）)]")

def norm(s):
    return NORM_RE.sub("", s or "")

def nchars(s):
    return len(norm(s))

def title_core(s):
    """去括号说明（含 DJ版/催泪版等）和标点空格后的歌名核心字。"""
    return norm(PAREN_RE.sub("", s or ""))

def split_song(song):
    if " - " in song:
        artist, title = song.split(" - ", 1)
    else:
        artist, title = "", song
    return artist, title

def src_short(source):
    if source == "酷狗TOP500中下沉":
        return "中下沉库"
    if source == "沧桑小杰":
        return "沧桑小杰库"
    if source == "任夏":
        return "任夏库"
    return source or ""

ZHE = {
    "发花": ["a", "ia", "ua"],
    "梭波": ["o", "uo", "e"],
    "乜斜": ["ie", "ve", "üe"],
    "衣期": ["i", "v", "ü", "er"],
    "姑苏": ["u"],
    "怀来": ["ai", "uai"],
    "灰堆": ["ei", "uei", "ui"],
    "遥条": ["ao", "iao"],
    "油求": ["ou", "iou", "iu"],
    "言前": ["an", "ian", "uan", "van", "üan"],
    "人辰": ["en", "in", "uen", "un", "vn", "ün"],
    "江阳": ["ang", "iang", "uang"],
    "中东": ["eng", "ing", "ong", "iong", "ueng"],
}
F2Z = {f: z for z, fs in ZHE.items() for f in fs}

def tail(t):
    c = [x for x in (t or "") if "\u4e00" <= x <= "\u9fff"]
    if not c:
        return "", "", "?"
    f = pinyin("".join(c), style=Style.FINALS, strict=True)[-1][0]
    f2 = f.replace("v", "ü")
    return c[-1], f2, F2Z.get(f, F2Z.get(f2, "?"))

def sim(a, b):
    return SequenceMatcher(None, norm(a), norm(b)).ratio()

def load_rows():
    rows = []
    with open(JSONL, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

def load_songs(rows=None):
    if rows is None:
        rows = load_rows()
    songs = OrderedDict()
    for r in rows:
        key = (r["source"], r["rank"], r["song"])
        if key not in songs:
            artist, title = split_song(r["song"])
            songs[key] = {
                "source": r["source"],
                "rank": r["rank"],
                "song": r["song"],
                "artist": artist,
                "title": title,
                "theme_tags": r.get("theme_tags") or "",
                "lines": [],
            }
        songs[key]["lines"].append(r)
    return songs

def file_sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()

def build_corpus(rows=None, force=False):
    if CACHE.exists() and not force:
        return pickle.loads(CACHE.read_bytes())
    if rows is None:
        rows = load_rows()
    corpus = []
    vocab = set()
    vocab_songs = defaultdict(set)  # word -> set of (source, song)
    vocab_src_count = defaultdict(lambda: Counter())  # word -> source -> occ
    vocab_src_songs = defaultdict(lambda: defaultdict(set))
    for r in rows:
        d = dict(r)
        d["n"] = norm(d.get("text") or "")
        d["lib"] = src_short(d.get("source"))
        artist, title = split_song(d["song"])
        d["artist"] = artist
        d["title"] = title
        corpus.append(d)
        sid = (d["source"], d["song"])
        for w in TK.cut(d.get("text") or ""):
            w = w.strip()
            if w and re.search(r"[\u4e00-\u9fff]", w):
                vocab.add(w)
                vocab_songs[w].add(sid)
                vocab_src_count[w][d["source"]] += 1
                vocab_src_songs[w][d["source"]].add(d["song"])
        # also cut on normed text to be consistent with oov() which cuts norm(t)
        for w in TK.cut(d["n"]):
            w = w.strip()
            if w and re.search(r"[\u4e00-\u9fff]", w):
                vocab.add(w)
                vocab_songs[w].add(sid)
                # don't double-count occ if same
    payload = {
        "corpus": corpus,
        "vocab": vocab,
        "vocab_songs": {k: list(v) for k, v in vocab_songs.items()},
        "vocab_src_count": {k: dict(v) for k, v in vocab_src_count.items()},
        "vocab_src_songs": {k: {s: list(ss) for s, ss in v.items()} for k, v in vocab_src_songs.items()},
    }
    CACHE.write_bytes(pickle.dumps(payload, protocol=4))
    return payload

def toks(t):
    return [w for w in (x.strip() for x in TK.cut(norm(t))) if w and re.search(r"[\u4e00-\u9fff]", w)]

def oov(t, vocab):
    return [w for w in toks(t) if w not in vocab]

def maxsim(t, corpus, exclude_exact=True, exclude_refs=None):
    n = norm(t)
    exclude_refs = exclude_refs or set()
    best = (0.0, None)
    for d in corpus:
        if exclude_exact and d["n"] == n:
            continue
        key = (d.get("source"), d.get("song"), d.get("line_no"), d.get("n"))
        if key in exclude_refs:
            continue
        sm = SequenceMatcher(None, n, d["n"])
        if sm.real_quick_ratio() <= best[0] or sm.quick_ratio() <= best[0]:
            continue
        r = sm.ratio()
        if r > best[0]:
            best = (r, d)
    return best

def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]
