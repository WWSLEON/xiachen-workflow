# -*- coding: utf-8 -*-
"""检验仿写候选：字数、韵、库外词、对原句/全库相似度。"""
import sys, json
sys.path.insert(0, "/workspace/leon/_task_work/merge568")
from common import nchars, norm, toks, oov, sim, tail, build_corpus, src_short
from difflib import SequenceMatcher

payload = build_corpus(force=False)
CORPUS, VOCAB = payload["corpus"], payload["vocab"]

def maxsim(t, exclude_exact=True, also_exclude=None):
    n = norm(t)
    ex = set()
    if also_exclude:
        ex.add(norm(also_exclude))
    best = (0.0, None)
    ln = len(n)
    for d in CORPUS:
        if exclude_exact and (d["n"] == n or d["n"] in ex):
            continue
        if abs(len(d["n"]) - ln) > max(8, int(ln * 0.6) + 2):
            continue
        sm = SequenceMatcher(None, n, d["n"])
        if sm.real_quick_ratio() <= best[0] or sm.quick_ratio() <= best[0]:
            continue
        r = sm.ratio()
        if r > best[0]:
            best = (r, d)
    return best

def check(orig, cand, zhe="言前"):
    cn, co = nchars(cand), nchars(orig)
    diff = cn - co
    ch, fin, zh = tail(cand)
    ov = oov(cand, VOCAB)
    s0 = sim(cand, orig)
    ms, md = maxsim(cand, also_exclude=orig)
    ok = (
        abs(diff) <= 2
        and zh == zhe
        and not ov
        and s0 < 0.5
        and ms < 0.5
        and norm(cand) != norm(orig)
    )
    hit = ""
    if md:
        hit = f"{md['text']}｜{md['title']}·{src_short(md['source'])}·L{md['line_no']}"
    return dict(ok=ok, cand=cand, orig=orig, n=f"{co}/{cn}/{diff:+d}",
                rhyme=f"{ch}/{fin}/{zh}", oov=ov, sim=round(s0,3),
                maxsim=round(ms,3), hit=hit)

def show(orig, cands, zhe="言前"):
    print(f"\n原「{orig}」{nchars(orig)}字 目标韵={zhe}")
    for c in cands:
        r = check(orig, c, zhe)
        mark = "OK" if r["ok"] else "NO"
        print(f"  [{mark}] {c}  {r['n']}  韵{r['rhyme']}  原sim={r['sim']} 库max={r['maxsim']} oov={r['oov'] or '-'}  {r['hit'][:60] if r['hit'] else ''}")

if __name__ == "__main__":
    # load cands from argv file or stdin json later
    pass
