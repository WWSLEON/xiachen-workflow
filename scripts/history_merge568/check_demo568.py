# -*- coding: utf-8 -*-
"""自检 xiachen2_demo_568.md：超字数、高重复、出处、库外词、押韵。"""
import re, sys
from pathlib import Path
sys.path.insert(0, "/workspace/leon/_task_work/merge568")
from common import nchars, lev, norm, oov, tail, build_corpus
from check_cands import check

payload=build_corpus(force=False)
VOCAB,CORPUS=payload["vocab"],payload["corpus"]
text=Path("/workspace/leon/xiachen2_demo_568.md").read_text(encoding="utf-8")
# parse 对照 table
rows=[]
in_t=False
for line in text.splitlines():
    if line.startswith("| 行号 | 改写句"):
        in_t=True
        continue
    if in_t and line.startswith("|---"):
        continue
    if in_t:
        if not line.startswith("|"):
            break
        cells=[c.strip() for c in line.strip().strip("|").split("|")]
        if not cells or not cells[0].isdigit():
            continue
        no=int(cells[0]); new,orig,src=cells[1],cells[2],cells[3]
        rows.append((no,new,orig,src))

def parse_src(src):
    # 歌名·歌手·source·line_no N
    m=re.search(r"line_no\s*(\d+)", src)
    ln=int(m.group(1)) if m else None
    parts=src.split("·")
    title=parts[0] if parts else ""
    return title, ln

n_len=n_high=n_src=n_oov=n_rhyme=0
for no,new,orig,src in rows:
    if abs(nchars(new)-nchars(orig))>2: n_len+=1
    ed=lev(norm(new),norm(orig))
    if norm(new)==norm(orig) or (len(norm(new))>=5 and ed<=2): n_high+=1
    title,ln=parse_src(src)
    hits=[d for d in CORPUS if d["title"]==title and d["line_no"]==ln and d["text"]==orig]
    if not hits: n_src+=1
    if oov(new,VOCAB): n_oov+=1
    if tail(new)[2]=="江阳": n_rhyme+=1
print(f"句数 {len(rows)} 超字数 {n_len} 高重复 {n_high} 无出处 {n_src} 库外词句 {n_oov} 押江阳 {n_rhyme}/{len(rows)}")
if n_len or n_high or n_src:
    sys.exit(1)
