#!/usr/bin/env python3
"""Shared tokenizer + HF validator (same rules as parse_and_vocab.py)."""
import json, re, sys
from pathlib import Path
import jieba
import jieba.posseg as pseg

ROOT = Path("/workspace/leon/_task_work")
hf = json.load(open(ROOT / "hf_set.json"))
allv = {v["word"]: v for v in json.load(open(ROOT / "vocab_all.json"))}

DOMAIN = [
    "慢慢来","心放宽","慌啥子嘛","故乡","爹娘","余生","来生","下辈子",
    "安稳","碎银","车票","行囊","炊烟","秋风","寒风","花会开","风会吹",
    "强求","看淡","放手","纠缠","名分","恋人","朋友","路人","陌生人",
    "加班","薪水","积蓄","年终","负担","平凡","普通人","苦撑","硬撑",
    "买卖","合得来","合不来","趁早","了断","本事","安然无恙","风霜",
    "村口","老路","叮咛","他乡","家乡","老家","归途","归期","归程",
    "月亮","明月","星光","夕阳","残阳","人间","一生","这一生",
    "离别","思念","想念","牵挂","遗憾","错过","分开","分手",
    "真心","爱情","缘分","姻缘","宿命","命运","过错",
    "不必","不用","不要","不再","不是","不能","不会","不想",
    "给不了","对不起","放不下","忘不了","看不见","听不到",
    "慢慢走","慢慢享","慢慢吹","慢慢离开",
    "口头禅","怎么办","为什么","有没有","是不是",
    "菩萨","问签","求佛","良心",
    "柴米","油盐","风霜","行囊","口袋",
]
for w in DOMAIN:
    jieba.add_word(w, freq=10000)

PUNCT_RE = re.compile(r"^[\s\-—–…·.,，。！？、；：:“”\"'‘’（）()\[\]【】《》~～、/\\]+$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

def tokenize(text):
    words = []
    for w, flag in pseg.cut(text.strip()):
        w = w.strip()
        if not w or PUNCT_RE.match(w):
            continue
        if not CJK_RE.search(w) and not w.isalnum():
            continue
        words.append((w, flag))
    return words

def check(text):
    toks = tokenize(text)
    bad = []
    ok = []
    for w, flag in toks:
        info = hf.get(w)
        if info:
            ok.append((w, info["occ"], info["n_songs"], info["type"]))
        else:
            v = allv.get(w)
            if v:
                bad.append((w, v["occ"], v["n_songs"], "LOW", flag))
            else:
                bad.append((w, 0, 0, "MISS", flag))
    return toks, ok, bad

if __name__ == "__main__":
    lines = sys.stdin.read().splitlines()
    for i, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("[") or line.startswith("#"):
            print(f"{i:02d}  {line}")
            continue
        toks, ok, bad = check(line)
        status = "OK" if not bad else "FAIL"
        print(f"{i:02d} [{status}] {line}")
        print("     toks:", " / ".join(t[0] for t in toks))
        if bad:
            for w, occ, ns, typ, flag in bad:
                print(f"     !! {w}  {typ} occ={occ} songs={ns} pos={flag}")
