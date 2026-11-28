# -*- coding: utf-8 -*-
import sys
sys.path.insert(0, "/workspace/leon/_task_work/merge568")
from common import nchars, norm, toks, oov, sim, tail, lev, build_corpus, src_short
from difflib import SequenceMatcher

payload = build_corpus(force=False)
CORPUS, VOCAB = payload["corpus"], payload["vocab"]
EXACT = {}
for d in CORPUS:
    EXACT.setdefault(d["n"], []).append(d)

def maxsim_all(t):
    n = norm(t)
    best = (0.0, None)
    ln = len(n)
    for d in CORPUS:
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

def check(orig, cand, zhe="言前"):
    cn, co = nchars(cand), nchars(orig)
    diff = cn - co
    ch, fin, zh = tail(cand)
    ov = oov(cand, VOCAB)
    s0 = sim(cand, orig)
    ed = lev(norm(cand), norm(orig))
    ms, md = maxsim_all(cand)
    exact = EXACT.get(norm(cand), [])
    ok = (
        abs(diff) <= 2
        and zh == zhe
        and not ov
        and s0 < 0.5
        and ms < 0.5
        and ed > 2
        and not exact
        and norm(cand) != norm(orig)
    )
    hit = ""
    if md:
        hit = f"{md['text']}｜{md['title']}·{src_short(md['source'])}·L{md['line_no']}"
    return dict(ok=ok, n=f"{co}/{cn}/{diff:+d}", rhyme=f"{ch}/{fin}/{zh}",
                oov=ov, sim=round(s0,3), maxsim=round(ms,3), ed=ed,
                exact=len(exact), hit=hit)

def show(orig, cands, zhe="言前"):
    print(f"\n原「{orig}」{nchars(orig)}字")
    for c in cands:
        r = check(orig, c, zhe)
        mark = "OK" if r["ok"] else "NO"
        print(f"  [{mark}] {c}  {r['n']} ed={r['ed']} 韵{r['rhyme']} 原sim={r['sim']} 库max={r['maxsim']} exact={r['exact']} oov={r['oov'] or '-'}  {(r['hit'] or '')[:70]}")

# ===== unique originals =====
show("背起行囊告别家园", [
    "行囊一扛离家门前","行囊背上离开家园","把行囊背上离家园",
    "背上行囊离开家园","行囊一背就离家园",
])
show("正月离家泪流满面", [
    "正月要走泪湿了脸","正月出门泪湿了脸","正月一走泪洒满脸",
    "正月离家泪湿了脸","泪在正月离家时洒满脸",
])
show("在外风风雨雨一年又一年", [
    "在外吃了多少风雨几年","在外风里雨里过了几年",
    "在外边风里雨里过几年","在外熬过风里雨里几年",
])
show("一通电话捎来惦念", [
    "电话里句句是想念","一通电话送来挂念",
    "电话那头送来挂念","电话打来全是挂念",
])
show("腊月回家归心似箭", [
    "腊月我心先到门前","腊月一心往家里赶",
    "腊月里心先回到家园","一到腊月心已到家园",
])
show("走到这个年纪才怕父母老远", [
    "到了这年纪怕双亲远","人到这年纪才怕双亲远",
    "走到这岁数才怕爹娘远","到了这年纪才懂爹娘远",
    "这年纪才怕爹娘离得远","人到中年才怕双亲远",
    "到了这岁数才怕爹娘远","才怕双亲离得远",
    "人到这年纪怕父母远","走到这年纪才怕娘远",
])
show("趁着家人还在身边", [
    "趁家里人还在眼前","趁着亲人还在眼前",
    "趁亲人还守在身边","趁家里人还守在前",
    "趁着亲人还在面前","趁家人还陪在眼前",
    "趁还守着家里的人","趁亲人还在我眼前",
])
show("春去秋来一晃多少年", [
    "一晃就过了这么多年","春走秋来已过了多年",
    "秋来春去已过了多年","一晃之间过了多少年",
])
show("岁月偷偷苍老了容颜", [
    "容颜被岁月给改变","容颜被岁月悄悄改变",
    "岁月把容颜悄悄改变","容颜叫岁月给改换",
])
show("只怕对家人有亏欠", [
    "就怕把家里人亏欠","就怕亏欠家里的人",
    "生怕家里人被亏欠","只怕亏了家里的人",
    "就怕对亲人有亏欠","生怕对家里留下欠",
    "就怕把亲人给亏欠","怕把对家人的心亏欠",
])
show("陪伴父母安度晚年", [
    "陪着爹娘安过晚年","陪在爹娘身边过晚年",
    "守着双亲安过晚年","陪着双亲安过晚年",
    "陪爹娘把晚年过安","守在双亲身边过晚年",
    "把晚年陪着爹娘过","陪着爹娘把晚年过完",
])
