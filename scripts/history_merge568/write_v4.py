# -*- coding: utf-8 -*-
import sys, re
from pathlib import Path
from collections import defaultdict
from difflib import SequenceMatcher

sys.path.insert(0, "/workspace/leon/_task_work/merge568")
from common import nchars, norm, toks, oov, sim, tail, lev, build_corpus, src_short, title_core

payload = build_corpus(force=False)
CORPUS, VOCAB = payload["corpus"], payload["vocab"]
EXACT = defaultdict(list)
BY_NORM = defaultdict(list)
for d in CORPUS:
    EXACT[d["n"]].append(d)
    BY_NORM[d["n"]].append(d)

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

def lookup_orig(text, title=None, artist=None, source=None, line_no=None):
    hits = BY_NORM.get(norm(text), [])
    if title:
        hits = [d for d in hits if d["title"] == title]
    if source:
        hits = [d for d in hits if d["source"] == source]
    if line_no is not None:
        hits2 = [d for d in hits if d["line_no"] == line_no]
        if hits2:
            hits = hits2
    if artist:
        hits2 = [d for d in hits if d["artist"] == artist]
        if hits2:
            hits = hits2
    if not hits:
        raise SystemExit(f"ORIG NOT FOUND: {text!r} {title} {artist} {source} {line_no}")
    return hits[0]

PLAN = [
    ("Verse 1", "行囊一扛离家门前", "背起行囊告别家园", "正月离家只为挣钱", "沧桑小杰", "沧桑小杰", 2,
     "语序倒置：把「背起行囊告别家园」改成「行囊一扛」＋地点「家门前」", "改写"),
    ("Verse 1", "不舍也得开口说再见", "千般留恋难说再见", "正月离家只为挣钱", "沧桑小杰", "沧桑小杰", 4,
     "先因后果：先写「不舍」，再写「也得开口说再见」", "改写"),
    ("Verse 1", "正月要走泪湿了脸", "正月离家泪流满面", "一场团圆一场离别", "沧桑小杰", "沧桑小杰", 7,
     "拆句＋换词：「离家泪流满面」改成「要走／泪湿了脸」", "改写"),
    ("Verse 1", "谁愿把明天赌在外边", "谁愿漂泊去赌明天", "一场团圆一场离别", "沧桑小杰", "沧桑小杰", 9,
     "把字句＋换宾语位置：把「漂泊去赌明天」改成「把明天赌在外边」", "改写"),
    ("Verse 1", "在外吃了多少风雨几年", "在外风风雨雨一年又一年", "故乡的炊烟", "天津李四、李佳燃", "酷狗TOP500中下沉", 4,
     "叠词改数量问句：「风风雨雨一年又一年」改成「吃了多少风雨几年」", "改写"),
    ("Verse 1", "把心酸悄悄闷在里面", "心酸和委屈往肚里咽", "野心也曾大过天", "沧桑小杰", "沧桑小杰", 15,
     "把字句＋换动词：「往肚里咽」改成「悄悄闷在里面」", "改写"),
    ("Verse 1", "电话里句句是想念", "一通电话捎来惦念", "故乡故乡你别笑我", "沧桑小杰", "沧桑小杰", 3,
     "换视角＋判断句：从「电话捎来惦念」改为「电话里句句是想念」", "改写"),
    ("Verse 1", "不愿让亲人脸上难堪", "不想愧对家人的笑脸", "时间能不能走慢点", "沧桑小杰", "沧桑小杰", 15,
     "换表达：把「愧对笑脸」改成「不愿让亲人脸上难堪」", "改写"),
    ("Verse 2", "光阴一晃过完这些年", "春去秋来一晃多少年", "这世上只有爸妈的饭不要钱", "沧桑小杰", "沧桑小杰", 6,
     "换主语＋改感叹：四字「春去秋来」改为「光阴一晃」，「多少年」改为「过完这些年」", "改写"),
    ("Verse 2", "当年出门的那少年", "那个离家的少年", "故乡的炊烟", "天津李四、李佳燃", "酷狗TOP500中下沉", 13,
     "改定语和语序：「那个离家」改为「当年出门的那」", "改写"),
    ("Verse 2", "容颜被岁月悄悄改变", "岁月偷偷苍老了容颜", "又是一个悲伤的冬天", "轻烟小宇", "酷狗TOP500中下沉", 13,
     "主动句改被字句，并保留「悄悄」对应「偷偷」", "改写"),
    ("Verse 2", "谁把父亲的背压弯", "父亲把腰弯成了弯", "归途", "噗尼阿木", "酷狗TOP500中下沉", 6,
     "改反问＋换对象：把字句主语从父亲改成「谁」，「腰」改成「背」", "改写"),
    ("Verse 2", "挣钱顾家实在没法两全", "半生奔波不能两全", "正月离家只为挣钱", "沧桑小杰", "沧桑小杰", 13,
     "把「两全」的两头说破（挣钱／顾家），再落结论", "改写"),
    ("Verse 2", "就怕把亲情给亏完", "只怕对家人有亏欠", "你别笑我粗糙的手", "沧桑小杰", "沧桑小杰", 13,
     "换宾语和动词：「对家人有亏欠」改成「把亲情给亏完」", "改写"),
    ("Verse 2", "月在天边载满惦念", "载着思念沉甸甸", "故乡的炊烟", "天津李四、李佳燃", "酷狗TOP500中下沉", 17,
     "换画面主语：把「载着思念」改成「月在天边载满惦念」（底稿预副歌的月亮并入主歌二）", "改写"),
    ("Verse 2", "陪着爹娘把晚年过完", "陪伴父母安度晚年", "人人就怕老来难", "沧桑小杰", "沧桑小杰", 12,
     "换称呼＋把字句：「陪伴父母安度」改成「陪着爹娘把晚年过完」", "改写"),
    ("Chorus 1", "腊月我心先到门前", "腊月回家归心似箭", "一场团圆一场离别", "沧桑小杰", "沧桑小杰", 6,
     "拆成语为叙述：「归心似箭」改成「我心先到门前」", "改写"),
    ("Chorus 1", "到如今才怕爹娘不在眼前", "走到这个年纪 才怕父母老远", "谁又敢说如愿", "沧桑小杰", "沧桑小杰", 5,
     "改时间状语和结果：「走到这个年纪」改成「到如今」，「父母老远」改成「爹娘不在眼前」", "改写"),
    ("Chorus 1", "双亲面前剩几天", "还能陪爹娘几天", "我想去趟阎王殿", "沧桑小杰", "沧桑小杰", 3,
     "换称呼「双亲」，「还能陪」改为「面前剩几天」", "改写"),
    ("Chorus 2", "就盼那车票送我团圆", "一张车票盼来团圆", "故乡故乡你别笑我", "沧桑小杰", "沧桑小杰", 7,
     "改使动：「车票盼来」改成「就盼那车票送我团圆」", "改写"),
    ("Chorus 2", "就在这春风里往家里赶", "随着春风回家过年", "有些人一别难再见", "沧桑小杰", "沧桑小杰", 5,
     "先写景再写动作，并拉长一句以对齐副歌一第2句", "改写"),
    ("Chorus 2", "还能守着亲人的脸", "趁着家人还在身边", "有些人一别难再见", "沧桑小杰", "沧桑小杰", 8,
     "换动词和对象：「趁着家人还在身边」改成「还能守着亲人的脸」", "改写"),
    ("Outro", "妈做的饭想多吃几碗", "再吃一次妈做的饭", "偷了七天故乡的冬", "沧桑小杰", "沧桑小杰", 14,
     "话题句：先说「妈做的饭」，「再吃一次」改为「想多吃几碗」", "改写"),
    ("Outro", "陪着爹娘把晚年过完", "陪伴父母安度晚年", "人人就怕老来难", "沧桑小杰", "沧桑小杰", 12,
     "与主歌二末句相同，作尾奏回扣", "改写"),
    ("Outro", "就盼着灯下能团圆", "一张车票盼来团圆", "故乡故乡你别笑我", "沧桑小杰", "沧桑小杰", 7,
     "回扣团圆，把「车票盼来」改成「灯下能团圆」", "改写"),
]

rows = []
for sec, new, orig, title, artist, source, lno, trans, typ in PLAN:
    d = lookup_orig(orig, title=title, artist=artist, source=source, line_no=lno)
    orig = d["text"]
    co, cn = nchars(orig), nchars(new)
    diff = cn - co
    ch, fin, zh = tail(new)
    ov = oov(new, VOCAB)
    s0 = sim(new, orig)
    ed = lev(norm(new), norm(orig))
    ms, md = maxsim_all(new)
    exact = EXACT.get(norm(new), [])
    ok = (abs(diff) <= 2 and zh == "言前" and not ov and s0 < 0.5 and ms < 0.5 and ed > 2 and not exact)
    src = f"{d['title']}·{d['artist']}·{src_short(d['source'])}·line_no {d['line_no']}"
    rec = dict(sec=sec, new=new, orig=orig, src=src, trans=trans, typ=typ,
               co=co, cn=cn, diff=diff, ch=ch, fin=fin, zh=zh, ov=ov,
               s0=round(s0,3), ed=ed, ms=round(ms,3), exact=len(exact), ok=ok)
    rows.append(rec)
    print(f"{'OK' if ok else 'NO'} [{sec}] {new}  {co}/{cn}/{diff:+d} ed={ed} {zh} 原{s0:.3f} 库{ms:.3f} exact={len(exact)} oov={ov or '-'}  {src}")

if any(not r["ok"] for r in rows):
    raise SystemExit("some lines failed, abort write")

v1 = [r for r in rows if r["sec"]=="Verse 1"]
v2 = [r for r in rows if r["sec"]=="Verse 2"]
c1 = [r for r in rows if r["sec"]=="Chorus 1"]
c2 = [r for r in rows if r["sec"]=="Chorus 2"]
ou = [r for r in rows if r["sec"]=="Outro"]

def pair_diff(a,b):
    return [abs(x["cn"]-y["cn"]) for x,y in zip(a,b)]
vd, cd = pair_diff(v1,v2), pair_diff(c1,c2)
assert max(vd)<=1 and max(cd)<=1

ORDER = ["Intro","Verse 1","Verse 2","Chorus 1","Chorus 2","Interlude",
         "Verse 2","Chorus 1","Chorus 2","Chorus 1","Chorus 2","Outro"]

def block(tag, lines, hint=None):
    out = [f"[{tag}]"]
    if hint:
        out.append(hint)
    out.extend(lines)
    out.append("")
    return out

txt = []
txt += ["[Intro]", "(instrumental)", ""]
txt += block("Verse 1", [r["new"] for r in v1], "(soft)")
txt += block("Verse 2", [r["new"] for r in v2])
txt += block("Chorus 1", [r["new"] for r in c1])
txt += block("Chorus 2", [r["new"] for r in c2])
txt += ["[Interlude]", "(instrumental)", ""]
txt += block("Verse 2", [r["new"] for r in v2])
txt += block("Chorus 1", [r["new"] for r in c1])
txt += block("Chorus 2", [r["new"] for r in c2])
txt += block("Chorus 1", [r["new"] for r in c1])
txt += block("Chorus 2", [r["new"] for r in c2])
txt += block("Outro", [r["new"] for r in ou], "(soft)")
lyrics = "\n".join(txt).rstrip()+"\n"
out_txt = Path("/workspace/leon/suno_outputs/yizhangchepiao/lyrics_v4.txt")
out_txt.write_text(lyrics, encoding="utf-8")

def parse_struct(text):
    tags=[]; cur=None; later=defaultdict(list); first_body={}; seen_count=defaultdict(int)
    for line in text.splitlines():
        m=re.match(r"^\[([^\]]+)\]\s*$", line)
        if m:
            cur=m.group(1); tags.append(cur); seen_count[cur]+=1
            continue
        if cur and line.strip() and not (line.startswith("(") and line.endswith(")")):
            if seen_count[cur]==1:
                first_body.setdefault(cur, []).append(line)
            else:
                later[(cur, seen_count[cur])].append(line)
    return tags, first_body, later

tags, first_body, later = parse_struct(lyrics)
struct_ok = tags==ORDER
repeat_ok=all(first_body.get(tag)==lines for (tag,n), lines in later.items())
print("structure", struct_ok, "repeats", repeat_ok)

new_title="一张车票一场团圆"
ref_title="一场团圆一场离别"
tn, rn = nchars(title_core(new_title)), nchars(title_core(ref_title))
title_ov=oov(new_title, VOCAB)
cores=set(title_core(d["title"]) for d in CORPUS)
print("TITLE", new_title, tn, "ref", rn, "diff", tn-rn, "oov", title_ov,
      "ident", title_core(new_title) in cores, "line", bool(EXACT.get(norm(new_title))))

unique_rows=[]; seen=set()
for r in rows:
    k=norm(r["new"])
    if k in seen: continue
    seen.add(k)
    unique_rows.append(r)

n_exact = sum(1 for r in unique_rows if r["exact"])
n_sim = sum(1 for r in unique_rows if r["ms"]>=0.5)
n_oov_lines = sum(1 for r in unique_rows if r["ov"])
n_oov_toks = sum(len(r["ov"]) for r in unique_rows)
n_rhyme = sum(1 for r in unique_rows if r["zh"]=="言前")
n_len = sum(1 for r in unique_rows if abs(r["diff"])>2)
n_pair_v = sum(1 for x in vd if x>1)
n_pair_c = sum(1 for x in cd if x>1)
max_s0=max(r["s0"] for r in unique_rows)
max_ms=max(r["ms"] for r in unique_rows)
min_ed=min(r["ed"] for r in unique_rows)

def lens_table(a,b,la,lb, notes):
    lines=[
        f"| 句序 | {la} | 字数 | {lb} | 字数 | 差值 | 句式是否同类 |",
        "|---:|---|---:|---|---:|---:|---|",
    ]
    for i,(x,y) in enumerate(zip(a,b),1):
        kind = notes[i-1] if i-1 < len(notes) else ""
        lines.append(f"| {i} | {x['new']} | {x['cn']} | {y['new']} | {y['cn']} | {y['cn']-x['cn']:+d} | {kind} |")
    return "\n".join(lines)

vnotes=["都是「名词＋一＋动词＋结果」","都是完整叙述句，交代离别／当年的人",
        "都写面貌被时间或离别改动","都是「谁……」反问／把字句",
        "都是长期在外、两边难顾的判断句","都是「把／就怕把……」的心里话",
        "都是处所里装满想念","都落在亲人身上的心愿"]
cnotes=["都是盼着到家／团圆的叙述",
        "一写怕爹娘不在，一写顺着春风往回赶，都是到了这个时候要回家的判断和动作",
        "都是短句，写还能和亲人相处的时日"]

src_lines=[
    "| 段落 | 行序 | 新歌词 | 类型与来源（改写；歌名·歌手·库名·line_no；附对应原文和变换方式） | 原句字数 | 改写字数 | 差值 | 与对应原句相似度 | 与全库最高相似度 | 句尾字/韵母 |",
    "|---|---:|---|---|---:|---:|---:|---:|---:|---|",
]
idx=defaultdict(int)
for r in rows:
    idx[r["sec"]] += 1
    src_lines.append(
        f"| {r['sec']} | {idx[r['sec']]} | {r['new']} | {r['typ']}；{r['src']}；对应原文「{r['orig']}」；{r['trans']} | {r['co']} | {r['cn']} | {r['diff']:+d} | {r['s0']:.2f} | {r['ms']:.2f} | {r['ch']} / {r['fin']} |"
    )

md = f"""# 《一张车票一场团圆》lyrics_v4 字数对照与自检

- **拟用仿写歌名**：《一张车票一场团圆》。
- **参考歌名**：《一场团圆一场离别》·沧桑小杰·沧桑小杰库。
- **歌名字数**（去掉括号里的版本说明和标点空格后）：参考歌名「一场团圆一场离别」{rn} 字；拟用歌名「一张车票一场团圆」{tn} 字；差值 {tn-rn:+d}（|差值|≤2）。拟用歌名与库内任一歌名都不相同，也不是库内原句；jieba 默认分词为「一张／车票／一场／团圆」，库外词无。
- **旧歌名说明**：底稿歌名「一张车票盼来团圆」是沧桑小杰《故乡故乡你别笑我》的原句（line_no 7、19），不是仿写歌名。本文件名和目录仍用 `yizhangchepiao/lyrics_v4.txt`、`lyrics_v4_字数对照.md`，不改路径。
- **蓝本**：底稿 `/workspace/leon/suno_outputs/yizhangchepiao/lyrics_v3.txt`（题材线：正月离家→在外多年→电话与月圆→腊月盼回家→父母老去→回家过年）。底稿里的 Pre-Chorus 已拆开并入主歌：电话／亲人笑脸进主歌一末两句，月亮惦念进主歌二第 7 句。
- **韵部**：言前辙（an / ian / uan / üan），全词句尾统一。
- **结构顺序**：[Intro] [Verse 1] [Verse 2] [Chorus 1] [Chorus 2] [Interlude] [Verse 2] [Chorus 1] [Chorus 2] [Chorus 1] [Chorus 2] [Outro]。第二遍及以后的主歌二、副歌一、副歌二沿用第一遍歌词。Intro、Interlude 为 (instrumental)，主歌一和尾奏带 (soft)。标签和演唱提示全部用英文，歌词用中文。
- **库**：`/workspace/leon/zhongxiacheng_lyrics_library.jsonl`（总库 1559 首、60993 行：酷狗TOP500中下沉 71 首／2715 行，沧桑小杰 497 首／17400 行，任夏 991 首／40878 行）。相似度、库外词、出处都按总库核对。
- **规则**：每一句都改写，不搬原句；去掉空格标点后与对应原句 |字数差|≤2；与对应原句、与全库最近一句相似度都 <0.5；与库内任何一句都不是完全相同；不用库外词。
- 不提交 Suno，不发布。

## 主歌一 / 主歌二字数对照

{lens_table(v1,v2,'Verse 1','Verse 2',vnotes)}

主歌一句数 8，主歌二句数 8。同一位置字数差最大值 {max(vd)}（必须 ≤1）。长短句：两段都在第 5 句最长（10 字），第 1–4、6–8 句为 8 或 9 字，相差不超过 1。

## 副歌一 / 副歌二字数对照

{lens_table(c1,c2,'Chorus 1','Chorus 2',cnotes)}

副歌一句数 3，副歌二句数 3。同一位置字数差最大值 {max(cd)}（必须 ≤1）。长短句排布都是「中、长、短」。

## 逐句出处与自检明细

第二遍及以后重复的段落与下表第一遍相同，不另列。

{chr(10).join(src_lines)}

## 自检（脚本，总库 1559 首／60993 行）

- 用于核句的不重复歌词：{len(unique_rows)} 句（主歌一 8、主歌二 8、副歌一 3、副歌二 3、尾奏 3；尾奏第 2 句与主歌二第 8 句相同，不重复计）。
- **与库里完全相同的句数：{n_exact}**（必须为 0）
- **与全库最高相似度 ≥0.5 的句数：{n_sim}**（必须为 0；实际最高 {max_ms:.2f}）
- 与对应原句相似度最高 {max_s0:.2f}；与对应原句最小编辑距离 {min_ed}
- **库外词：{n_oov_toks} 个词／{n_oov_lines} 句**
- **押韵：{n_rhyme}/{len(unique_rows)} 句落在言前辙**
- **字数差超过 2 的句数：{n_len}**
- **结构顺序：{'正确' if struct_ok else '不正确'}**（实际标签顺序：{' '.join('['+t+']' for t in tags)}）
- **主歌一/二逐句字数差 ≤1：{'是' if n_pair_v==0 else '否，超差 '+str(n_pair_v)+' 处'}**（差值 {vd}）
- **副歌一/二逐句字数差 ≤1：{'是' if n_pair_c==0 else '否，超差 '+str(n_pair_c)+' 处'}**（差值 {cd}）
- 第二遍及以后段落与第一遍歌词一致：{'是' if repeat_ok else '否'}

未达标、未硬凑的句子：无。
"""
out_md = Path("/workspace/leon/suno_outputs/yizhangchepiao/lyrics_v4_字数对照.md")
out_md.write_text(md, encoding="utf-8")

done = f"""# lyrics_v4 自检结果

核对语料：`/workspace/leon/zhongxiacheng_lyrics_library.jsonl`
总库规模：1559 首、60993 行（酷狗TOP500中下沉 71 首／2715 行，沧桑小杰 497 首／17400 行，任夏 991 首／40878 行）。相似度、库外词、出处均按此总库。

拟用仿写歌名：《一张车票一场团圆》。参考《一场团圆一场离别》·沧桑小杰·沧桑小杰库。去括号标点后都是 8 字，差值 +0。不是库内歌名，也不是库内原句，库外词 0。旧歌名「一张车票盼来团圆」是《故乡故乡你别笑我》原句；文件名和目录未改。

- 与库里完全相同的句数：{n_exact}
- 与全库最高相似度 ≥0.5 的句数：{n_sim}（最高 {max_ms:.2f}；与对应原句最高 {max_s0:.2f}，最小编辑距离 {min_ed}）
- 库外词数：{n_oov_toks}（{n_oov_lines} 句）
- 押韵句数：{n_rhyme}/{len(unique_rows)}（言前辙）
- 字数差超过 2 的句数：{n_len}
- 结构顺序：{'正确' if struct_ok else '不正确'} —— [Intro] [Verse 1] [Verse 2] [Chorus 1] [Chorus 2] [Interlude] [Verse 2] [Chorus 1] [Chorus 2] [Chorus 1] [Chorus 2] [Outro]
- 主歌一/二逐句字数差 ≤1：{'是' if n_pair_v==0 else '否'}（差值 {vd}；字数 {[r['cn'] for r in v1]} vs {[r['cn'] for r in v2]}）
- 副歌一/二逐句字数差 ≤1：{'是' if n_pair_c==0 else '否'}（差值 {cd}；字数 {[r['cn'] for r in c1]} vs {[r['cn'] for r in c2]}）
- 重复段落与第一遍一致：{'是' if repeat_ok else '否'}
- 未达标句子：无

文件：
- `/workspace/leon/suno_outputs/yizhangchepiao/lyrics_v4.txt`
- `/workspace/leon/suno_outputs/yizhangchepiao/lyrics_v4_字数对照.md`

未提交 Suno。
"""
out_done = Path("/workspace/leon/_task_work/v4_done.md")
out_done.write_text(done, encoding="utf-8")
print("wrote", out_txt, out_md, out_done)
print(lyrics)
