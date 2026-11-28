# -*- coding: utf-8 -*-
"""重写 v2 / alternate / demo，加字数栏并生成自检。"""
import sys
from pathlib import Path
sys.path.insert(0, "/workspace/leon/_task_work/merge568")
from check_cands import check, maxsim
 
from common import nchars, tail, oov, sim, build_corpus, src_short, title_core, toks

payload = build_corpus(force=False)
VOCAB = payload["vocab"]

LEON = Path("/workspace/leon")

def zinfo(orig, new, is_orig):
    if is_orig:
        return "—"
    co, cn = nchars(orig), nchars(new)
    d = cn - co
    return f"{co} / {cn} / {d:+d}"

def rhyme_cell(text):
    ch, fin, zh = tail(text)
    return f"{ch} / {fin}"

def verify(orig, new, zhe="言前", is_orig=False):
    if is_orig:
        return dict(ok=True, sim=1.0, maxsim=None, hit="", oov=[], rhyme=rhyme_cell(new), n=zinfo(orig,new,True))
    r = check(orig, new, zhe)
    return r

# ---------- rewrite_now_v2 / demo ----------
# rows: (draft_no, section, new, typ, trans, orig_or_none, is_orig)
RW_ORIG = {
    1: "遗憾月老牵错红线",
    2: "才有今生这段孽缘",
    3: "又是冬天想你的季节",
    4: "最爱的你却那么遥远",
    5: "或许前世彼此亏欠",
    6: "才有今生再次遇见",
    7: "寒风又吹起你不在身边",
    8: "入心的人余生惦念",
    9: "随风的誓言已飘远",
    10: "说好再见却再也不见",
    11: "我把自己留在了昨天",
    12: "回忆总是不肯翻篇",
    13: "其实最痛不是离别",
    14: "是爱过后无尽的思念",
    15: "我把心事锁在了心间",
    16: "一片痴心盼你归",
}
SRC = "《说好再见却再也不见 (催泪版)》·迟嘉良·酷狗TOP500中下沉·line_no"

rw_lines = [
    (None, "Verse 1", None, None, None, None, None),
    (1, "Verse 1", "就怪这红线牵错边", f"仿写；{SRC} 1；对应原文「遗憾月老牵错红线」",
     "把「遗憾月老牵错」改成「就怪红线」：责怪对象从月老转到红线，句尾落到「边」", "遗憾月老牵错红线", False),
    (2, "Verse 1", "才有今生这段孽缘", f"原句；{SRC} 2", "—（一字不改）", "才有今生这段孽缘", True),
    (3, "Verse 1", "寒冬夜里我想你惦念", f"仿写；{SRC} 3；对应原文「又是冬天想你的季节」",
     "拆成时间＋人物动作：「想你的季节」改为「我想你惦念」", "又是冬天想你的季节", False),
    (4, "Verse 1", "最爱的你却那么遥远", f"原句；{SRC} 4", "—（一字不改）", "最爱的你却那么遥远", True),
    (None, "Chorus", None, None, None, None, None),
    (5, "Chorus", "只因前世没还完", f"仿写；{SRC} 5；对应原文「或许前世彼此亏欠」",
     "「或许彼此亏欠」改为因果「只因…没还完」，保住前世亏欠，接下句「才有今生再次遇见」", "或许前世彼此亏欠", False),
    (6, "Chorus", "才有今生再次遇见", f"原句；{SRC} 6", "—（一字不改）", "才有今生再次遇见", True),
    (7, "Chorus", "寒风起再没你陪伴", f"仿写；{SRC} 7；对应原文「寒风又吹起你不在身边」",
     "压缩句式：保留「寒风起」，「你不在身边」改为「再没你陪伴」", "寒风又吹起你不在身边", False),
    (8, "Chorus", "入心的人余生惦念", f"原句；{SRC} 8", "—（一字不改）", "入心的人余生惦念", True),
    (9, "Chorus", "说过的誓言被吹散", f"仿写；{SRC} 9；对应原文「随风的誓言已飘远」",
     "偏正短语「随风的誓言」改为被字结构「誓言被吹散」", "随风的誓言已飘远", False),
    (10, "Chorus", "说好再见却再也不见", f"原句；{SRC} 10", "—（一字不改）", "说好再见却再也不见", True),
    (11, "Chorus", "时间往前我停在那天", f"仿写；{SRC} 11；对应原文「我把自己留在了昨天」",
     "把字句「把自己留在昨天」改为对比句「时间往前／我停在那天」", "我把自己留在了昨天", False),
    (12, "Chorus", "回忆总是不肯翻篇", f"原句；{SRC} 12", "—（一字不改）", "回忆总是不肯翻篇", True),
    (None, "Verse 2", None, None, None, None, None),
    (13, "Verse 2", "说完再见才更惦念", f"仿写；{SRC} 13；对应原文「其实最痛不是离别」",
     "先写「说完再见」再写「才更惦念」，对应原意：最痛不在离别当时，而在别后", "其实最痛不是离别", False),
    (14, "Verse 2", "是爱过后无尽的思念", f"原句；{SRC} 14", "—（一字不改）", "是爱过后无尽的思念", True),
    (15, "Verse 2", "这些心事不对谁言", f"仿写；{SRC} 15；对应原文「我把心事锁在了心间」",
     "把字句「锁在心间」改为否定句「不对谁言」，以不说出口写「锁」", "我把心事锁在了心间", False),
    (16, "Verse 2", "傻傻盼你回到前", f"仿写；{SRC} 16；对应原文「一片痴心盼你归」",
     "「一片痴心盼你归」压缩为「傻傻盼你回到前」，句尾入韵", "一片痴心盼你归", False),
]
# chorus/outro repeats
repeats = [
    (None, "Chorus", None, None, None, None, None),
    (17, "Chorus", "只因前世没还完", f"仿写；{SRC} 18（重复段）；对应原文「或许前世彼此亏欠」",
     "「或许彼此亏欠」改为因果「只因…没还完」，保住前世亏欠，接下句「才有今生再次遇见」", "或许前世彼此亏欠", False),
    (18, "Chorus", "才有今生再次遇见", f"原句；{SRC} 19（重复段）", "—（一字不改）", "才有今生再次遇见", True),
    (19, "Chorus", "寒风起再没你陪伴", f"仿写；{SRC} 20（重复段）；对应原文「寒风又吹起你不在身边」",
     "压缩句式：保留「寒风起」，「你不在身边」改为「再没你陪伴」", "寒风又吹起你不在身边", False),
    (20, "Chorus", "入心的人余生惦念", f"原句；{SRC} 21（重复段）", "—（一字不改）", "入心的人余生惦念", True),
    (21, "Chorus", "说过的誓言被吹散", f"仿写；{SRC} 22（重复段）；对应原文「随风的誓言已飘远」",
     "偏正短语「随风的誓言」改为被字结构「誓言被吹散」", "随风的誓言已飘远", False),
    (22, "Chorus", "说好再见却再也不见", f"原句；{SRC} 23（重复段）", "—（一字不改）", "说好再见却再也不见", True),
    (23, "Chorus", "时间往前我停在那天", f"仿写；{SRC} 24（重复段）；对应原文「我把自己留在了昨天」",
     "把字句「把自己留在昨天」改为对比句「时间往前／我停在那天」", "我把自己留在了昨天", False),
    (24, "Chorus", "回忆总是不肯翻篇", f"原句；{SRC} 25（重复段）", "—（一字不改）", "回忆总是不肯翻篇", True),
    (None, "Outro", None, None, None, None, None),
    (25, "Outro", "说完再见才更惦念", f"仿写；{SRC} 26（重复段）；对应原文「其实最痛不是离别」",
     "先写「说完再见」再写「才更惦念」，对应原意：最痛不在离别当时，而在别后", "其实最痛不是离别", False),
    (26, "Outro", "是爱过后无尽的思念", f"原句；{SRC} 27（重复段）", "—（一字不改）", "是爱过后无尽的思念", True),
    (27, "Outro", "这些心事不对谁言", f"仿写；{SRC} 28（重复段）；对应原文「我把心事锁在了心间」",
     "把字句「锁在心间」改为否定句「不对谁言」，以不说出口写「锁」", "我把心事锁在了心间", False),
    (28, "Outro", "傻傻盼你回到前", f"仿写；{SRC} 29（重复段）；对应原文「一片痴心盼你归」",
     "「一片痴心盼你归」压缩为「傻傻盼你回到前」，句尾入韵", "一片痴心盼你归", False),
]
rw_all = rw_lines + repeats

def table_rows(rows, with_section_col=False):
    out = []
    for rec in rows:
        no, sec, new, typ, trans, orig, is_orig = rec
        if no is None:
            if with_section_col:
                out.append(f"| | **[{sec}]** | | | | | |")
            else:
                out.append(f"| | **[{sec}]** | | | | |")
            continue
        zi = zinfo(orig, new, is_orig)
        rh = rhyme_cell(new)
        if with_section_col:
            out.append(f"| {no} | {sec} | {new} | {typ} | {trans} | {rh} | {zi} |")
        else:
            out.append(f"| {no} | {new} | {typ} | {trans} | {rh} | {zi} |")
    return "\n".join(out)

def selfcheck_table(rows, zhe="言前"):
    lines = ["| 行号 | 类型 | 新歌词 | 与对应原句相似度 | 与全库最接近一句相似度（该句出处） | 库外词 | 句尾辙 | 原句字数 / 改写字数 / 差值 |",
             "|---:|---|---|---:|---|---|---|---|"]
    fails = []
    for rec in rows:
        no, sec, new, typ, trans, orig, is_orig = rec
        if no is None:
            continue
        r = verify(orig, new, zhe, is_orig)
        if is_orig:
            lines.append(f"| {no} | 原句 | {new} | 1.00（原文一字不差：是） | — | 无 | {r['rhyme'].split(' / ')[-1] and '言前'} | — |")
            # fix rhyme label
            ch, fin, zh = tail(new)
            lines[-1] = f"| {no} | 原句 | {new} | 1.00（原文一字不差：是） | — | 无 | {zh} | — |"
        else:
            hit = r.get("hit") or ""
            ms = r["maxsim"]
            ov = "无" if not r["oov"] else "、".join(r["oov"])
            ch, fin, zh = tail(new)
            lines.append(f"| {no} | 仿写 | {new} | {r['sim']:.2f} | {ms:.2f}（「{hit.split('｜')[0]}」{hit.split('｜')[1] if '｜' in hit else ''}） | {ov} | {zh} | {r['n']} |")
            if not r["ok"]:
                fails.append((no, new, r))
    return "\n".join(lines), fails

# verify all rw 仿写 first
print("==== rewrite_now_v2 checks ====")
fails_rw = []
for rec in rw_all:
    no, sec, new, typ, trans, orig, is_orig = rec
    if no is None or is_orig:
        continue
    r = check(orig, new, "言前")
    print(f"  [{'OK' if r['ok'] else 'NO'}] L{no} {new} {r['n']} sim={r['sim']} max={r['maxsim']} oov={r['oov']} {r['rhyme']}")
    if not r["ok"]:
        fails_rw.append(rec)
print("fails", len(fails_rw))

# ---------- recombine_now_v2 ----------
RC = [
    (None, "Verse 1", None, None, None, None, None),
    (1, "Verse 1", "行囊一扛离家门前",
     "仿写；《正月离家只为挣钱》·沧桑小杰·沧桑小杰·line_no 2；对应原文「背起行囊告别家园」",
     "语序调整：「背起行囊告别家园」改成「行囊一扛」＋地点「家门前」", "背起行囊告别家园", False),
    (2, "Verse 1", "千般留恋难说再见",
     "原句；《正月离家只为挣钱》·沧桑小杰·沧桑小杰·line_no 4", "—（一字不改）", "千般留恋难说再见", True),
    (3, "Verse 1", "正月要走泪湿了脸",
     "仿写；《一场团圆一场离别》·沧桑小杰·沧桑小杰·line_no 7；对应原文「正月离家泪流满面」",
     "拆成「要走／泪湿了脸」两个短句，「泪流满面」改为「泪湿了脸」", "正月离家泪流满面", False),
    (4, "Verse 1", "谁愿漂泊去赌明天",
     "原句；《一场团圆一场离别》·沧桑小杰·沧桑小杰·line_no 9", "—（一字不改）", "谁愿漂泊去赌明天", True),
    (5, "Verse 1", "在外吃了多少风雨几年",
     "仿写；《故乡的炊烟》·天津李四、李佳燃·酷狗TOP500中下沉·line_no 4；对应原文「在外风风雨雨一年又一年」",
     "叠词「风风雨雨一年又一年」改为「吃了多少风雨几年」", "在外风风雨雨一年又一年", False),
    (6, "Verse 1", "心酸和委屈往肚里咽",
     "原句；《野心也曾大过天》·沧桑小杰·沧桑小杰·line_no 15", "—（一字不改）", "心酸和委屈往肚里咽", True),
    (None, "Pre-Chorus", None, None, None, None, None),
    (7, "Pre-Chorus", "电话里句句是想念",
     "仿写；《故乡故乡你别笑我》·沧桑小杰·沧桑小杰·line_no 3；对应原文「一通电话捎来惦念」",
     "换视角＋判断句：从「电话捎来惦念」改为「电话里句句是想念」", "一通电话捎来惦念", False),
    (8, "Pre-Chorus", "不想愧对家人的笑脸",
     "原句；《时间能不能走慢点》·沧桑小杰·沧桑小杰·line_no 15", "—（一字不改）", "不想愧对家人的笑脸", True),
    (9, "Pre-Chorus", "月挂在天边",
     "仿写；《盼情郎 (我望残阳一地秋黄)》·秦婉风·酷狗TOP500中下沉·line_no 18；对应原文「月儿圆了又圆」",
     "叠词「圆了又圆」改为画面「月挂在天边」", "月儿圆了又圆", False),
    (10, "Pre-Chorus", "载着思念沉甸甸",
     "原句；《故乡的炊烟》·天津李四、李佳燃·酷狗TOP500中下沉·line_no 17", "—（一字不改）", "载着思念沉甸甸", True),
    (None, "Chorus", None, None, None, None, None),
    (11, "Chorus", "腊月我心先到门前",
     "仿写；《一场团圆一场离别》·沧桑小杰·沧桑小杰·line_no 6；对应原文「腊月回家归心似箭」",
     "成语「归心似箭」拆成叙述「我心先到门前」", "腊月回家归心似箭", False),
    (12, "Chorus", "走到这个年纪 才怕父母老远",
     "原句；《谁又敢说如愿》·沧桑小杰·沧桑小杰·line_no 5", "—（一字不改）", "走到这个年纪 才怕父母老远", True),
    (13, "Chorus", "双亲面前剩几天",
     "仿写；《我想去趟阎王殿》·沧桑小杰·沧桑小杰·line_no 3；对应原文「还能陪爹娘几天」",
     "换称呼「双亲」，「还能陪」改为「面前剩几天」", "还能陪爹娘几天", False),
    (14, "Chorus", "一张车票盼来团圆",
     "原句；《故乡故乡你别笑我》·沧桑小杰·沧桑小杰·line_no 7", "—（一字不改）", "一张车票盼来团圆", True),
    (15, "Chorus", "春风里我往家里赶",
     "仿写；《有些人一别难再见》·沧桑小杰·沧桑小杰·line_no 5；对应原文「随着春风回家过年」",
     "先写景再写动作：「随着春风回家过年」改为「春风里我往家里赶」", "随着春风回家过年", False),
    (16, "Chorus", "趁着家人还在身边",
     "原句；《有些人一别难再见》·沧桑小杰·沧桑小杰·line_no 8", "—（一字不改）", "趁着家人还在身边", True),
    (None, "Verse 2", None, None, None, None, None),
    (17, "Verse 2", "一晃就过了这么多年",
     "仿写；《这世上只有爸妈的饭不要钱》·沧桑小杰·沧桑小杰·line_no 6；对应原文「春去秋来一晃多少年」",
     "问句「多少年」改为感叹「这么多年」，去掉四字「春去秋来」", "春去秋来一晃多少年", False),
    (18, "Verse 2", "那个离家的少年",
     "原句；《故乡的炊烟》·天津李四、李佳燃·酷狗TOP500中下沉·line_no 13", "—（一字不改）", "那个离家的少年", True),
    (19, "Verse 2", "容颜被岁月给改变",
     "仿写；《又是一个悲伤的冬天》·轻烟小宇·酷狗TOP500中下沉·line_no 13；对应原文「岁月偷偷苍老了容颜」",
     "主动句改为被字句「容颜被岁月给改变」", "岁月偷偷苍老了容颜", False),
    (20, "Verse 2", "父亲把腰弯成了弯",
     "原句；《归途》·噗尼阿木·酷狗TOP500中下沉·line_no 6", "—（一字不改）", "父亲把腰弯成了弯", True),
    (21, "Verse 2", "挣钱顾家没法两全",
     "仿写；《正月离家只为挣钱》·沧桑小杰·沧桑小杰·line_no 13；对应原文「半生奔波不能两全」",
     "把「两全」的两头说破（挣钱／顾家），再落结论", "半生奔波不能两全", False),
    (22, "Verse 2", "只怕对家人有亏欠",
     "原句；《你别笑我粗糙的手》·沧桑小杰·沧桑小杰·line_no 13", "—（一字不改）", "只怕对家人有亏欠", True),
    (None, "Chorus", None, None, None, None, None),
    (23, "Chorus", "腊月我心先到门前",
     "仿写；《一场团圆一场离别》·沧桑小杰·沧桑小杰·line_no 6（重复段）；对应原文「腊月回家归心似箭」",
     "成语「归心似箭」拆成叙述「我心先到门前」", "腊月回家归心似箭", False),
    (24, "Chorus", "走到这个年纪 才怕父母老远",
     "原句；《谁又敢说如愿》·沧桑小杰·沧桑小杰·line_no 5（重复段）", "—（一字不改）", "走到这个年纪 才怕父母老远", True),
    (25, "Chorus", "双亲面前剩几天",
     "仿写；《我想去趟阎王殿》·沧桑小杰·沧桑小杰·line_no 3（重复段）；对应原文「还能陪爹娘几天」",
     "换称呼「双亲」，「还能陪」改为「面前剩几天」", "还能陪爹娘几天", False),
    (26, "Chorus", "一张车票盼来团圆",
     "原句；《故乡故乡你别笑我》·沧桑小杰·沧桑小杰·line_no 7（重复段）", "—（一字不改）", "一张车票盼来团圆", True),
    (27, "Chorus", "春风里我往家里赶",
     "仿写；《有些人一别难再见》·沧桑小杰·沧桑小杰·line_no 5（重复段）；对应原文「随着春风回家过年」",
     "先写景再写动作：「随着春风回家过年」改为「春风里我往家里赶」", "随着春风回家过年", False),
    (28, "Chorus", "趁着家人还在身边",
     "原句；《有些人一别难再见》·沧桑小杰·沧桑小杰·line_no 8（重复段）", "—（一字不改）", "趁着家人还在身边", True),
    (None, "Outro", None, None, None, None, None),
    (29, "Outro", "妈做的饭想多吃几碗",
     "仿写；《偷了七天故乡的冬》·沧桑小杰·沧桑小杰·line_no 14；对应原文「再吃一次妈做的饭」",
     "话题句：先说「妈做的饭」，「再吃一次」改为「想多吃几碗」", "再吃一次妈做的饭", False),
    (30, "Outro", "陪伴父母安度晚年",
     "原句；《人人就怕老来难》·沧桑小杰·沧桑小杰·line_no 12", "—（一字不改）", "陪伴父母安度晚年", True),
    (31, "Outro", "就盼着灯下能团圆",
     "仿写；《故乡故乡你别笑我》·沧桑小杰·沧桑小杰·line_no 7；对应原文「一张车票盼来团圆」",
     "回扣团圆，把「车票盼来」改成「灯下能团圆」，不把句子写长", "一张车票盼来团圆", False),
]

print("==== recombine_now_v2 checks ====")
fails_rc = []
for rec in RC:
    no, sec, new, typ, trans, orig, is_orig = rec
    if no is None or is_orig:
        continue
    r = check(orig, new, "言前")
    print(f"  [{'OK' if r['ok'] else 'NO'}] L{no} {new} {r['n']} sim={r['sim']} max={r['maxsim']} oov={r['oov']} {r['rhyme']}")
    if not r["ok"]:
        fails_rc.append((no, new, r))
print("fails", len(fails_rc))

# ---------- alternate (only replace over-length 仿写; keep others) ----------
# I'll rebuild from existing + replacements
ALT_FIX = {
    2: ("不舍也得开口说再见", "千般留恋难说再见",
        "仿写；对应《正月离家只为挣钱》·沧桑小杰·沧桑小杰·line_no 4：「千般留恋难说再见」",
        "先因后果：先写「不舍」，再写「也得开口说再见」"),
    10: ("就盼着灯下能团圆", "一张车票盼来团圆",
         "仿写；对应《故乡故乡你别笑我》·沧桑小杰·沧桑小杰·line_no 7：「一张车票盼来团圆」",
         "把「车票盼来团圆」改成「灯下能团圆」，保留盼和团圆，不把句子写长"),
    12: ("双亲面前剩几天", "还能陪爹娘几天",
         "仿写；对应《我想去趟阎王殿》·沧桑小杰·沧桑小杰·line_no 3：「还能陪爹娘几天」",
         "换称呼「双亲」，「还能陪」改为「面前剩几天」"),
    18: ("父亲的背早已压弯", "父亲把腰弯成了弯",
         "仿写；对应《归途》·噗尼阿木·酷狗TOP500中下沉·line_no 6：「父亲把腰弯成了弯」",
         "把字句改成「背早已压弯」"),
    20: ("为家吃苦我愿承担", "再多的苦我也甘愿",
         "仿写；对应《你别笑我粗糙的手》·沧桑小杰·沧桑小杰·line_no 17：「再多的苦我也甘愿」",
         "「甘愿」改成「愿承担」，并点明「为家」"),
    22: ("就盼着灯下能团圆", "一张车票盼来团圆",
         "仿写；对应《故乡故乡你别笑我》·沧桑小杰·沧桑小杰·line_no 7：「一张车票盼来团圆」（副歌重复）",
         "把「车票盼来团圆」改成「灯下能团圆」，保留盼和团圆，不把句子写长"),
    24: ("双亲面前剩几天", "还能陪爹娘几天",
         "仿写；对应《我想去趟阎王殿》·沧桑小杰·沧桑小杰·line_no 3：「还能陪爹娘几天」（副歌重复）",
         "换称呼「双亲」，「还能陪」改为「面前剩几天」"),
    28: ("一家人相伴是心愿", "只求儿孙能常相伴",
         "仿写；对应《人人就怕老来难》·沧桑小杰·沧桑小杰·line_no 16：「只求儿孙能常相伴」",
         "「只求儿孙能常相伴」改为判断句「一家人相伴是心愿」"),
}

print("==== alternate fixes ====")
for no, (new, orig, typ, trans) in ALT_FIX.items():
    r = check(orig, new, "言前")
    print(f"  [{'OK' if r['ok'] else 'NO'}] L{no} {new} {r['n']} sim={r['sim']} max={r['maxsim']} oov={r['oov']}")

# If any fail, abort writes
if fails_rw or fails_rc:
    print("ABORT: some v2 lines failed")
    sys.exit(1)

# ---------- write rewrite_now_v2 ----------
sc_rw, f2 = selfcheck_table(rw_all)
hdr = """# 《一句再见成了永远》v2（交替模式，字数对齐修订）

- **蓝本**：迟嘉良《说好再见却再也不见 (催泪版)》，来源字段 `酷狗TOP500中下沉`（排名 8）；公式 F4 催泪对比翻篇。原句只从蓝本里取。
- **选定韵部**：言前辙（an / ian / uan / üan），全词句尾都押此韵。
- **写法**：交替模式（技能 `xiachen-lyric-alternate`）：原句一字不改，与仿写交替；主歌一、副歌开头两句不全是原句；同一段内不连用两句原句。
- **仿写标准**：改句式和语序（不只换同义词）；与对应原句、与合并库（568首）最接近的一句，相似度都 < 0.5。
- **字数硬规则**（2026-11-14）：去掉空格和标点后，仿写句与对应原句字数差 |差值| ≤ 2。对照表末栏为「原句字数 / 改写字数 / 差值」；原句行写 —。
- **用词**：jieba 默认词典分词（不加自定义词），每个词都在合并库正文出现过。
- **行号**：合并库 jsonl 的 `line_no`，是**每首歌内**从 1 起的编号，不是全局编号。引用时带上来源字段，以免与沧桑小杰的 rank 混淆。
- **库**：`/workspace/leon/zhongxiacheng_lyrics_library.jsonl`（568 首、20115 行）。不提交 Suno，不发布。
- **蓝本句可用性**：蓝本 line_no 3、13、16 句尾不押言前辙，不当原句用，只作仿写底本。所以 Verse 2 第 15、16 句是两句仿写相连。拟声 line_no 17「呜」不押韵，删去。
- **语义**：「孽缘」直接用原句 line_no 2；「前世亏欠」仿写为「只因前世没还完」，保住前世和亏欠（没还完），并接「才有今生再次遇见」。
- **本版修订**：按字数硬规则缩短全部仿写句；改前备份 `zhongxiacheng_rewrite_now_v2.md.bak_before_len568`。

## 选定韵部：言前辙（an / ian / uan / üan）

| 行号 | 新歌词 | 类型与来源（原句/仿写；歌名·歌手·来源·line_no；仿写句附对应原文） | 变换方式 | 句尾字/韵母 | 原句字数 / 改写字数 / 差值 |
|---:|---|---|---|---|---|
"""
body = table_rows(rw_all)
tailmd = f"""

## 自检

{sc_rw}

说明：自检用语料为合并库 568 首（只读一份 jsonl，不再把沧桑小杰库重复加一遍）。仿写句与对应原句、与全库最近句相似度均 < 0.5；库外词 0；字数差均 |差值| ≤ 2；全句押言前辙。
"""
(LEON/"zhongxiacheng_rewrite_now_v2.md").write_text(hdr+body+tailmd, encoding="utf-8")
print("wrote rewrite_now_v2")

# ---------- recombine ----------
sc_rc, _ = selfcheck_table(RC)
hdr2 = """# 《一张车票盼来团圆》v2（交替模式，字数对齐修订）

- **原稿**：`zhongxiacheng_recombine_now.md`（全原句拼接）。本版约一半句子为仿写，题材线不变：正月离家→在外多年→电话与月圆→腊月盼回家→父母老去→回家过年。
- **使用的库**：合并库 568 首（来源字段 `酷狗TOP500中下沉` / `沧桑小杰`）。公式 F2 他乡托月望故乡。
- **选定韵部**：言前辙（an / ian / uan / üan），全词句尾都押此韵。
- **写法**：交替模式：原句一字不改，与仿写交替；主歌一、副歌开头两句不全是原句；同一段内不连用两句原句。
- **仿写标准**：改句式和语序；与对应原句、与合并库最接近的一句，相似度都 < 0.5。
- **字数硬规则**：去掉空格和标点后，仿写句与对应原句字数差 |差值| ≤ 2。对照表末栏为「原句字数 / 改写字数 / 差值」；原句行写 —。
- **用词**：jieba 默认词典分词（不加自定义词），每个词都在合并库正文出现过。
- **行号**：jsonl 的 `line_no`（每首歌内编号）。副歌重复段沿用第一次出现时的出处和 line_no。
- **本版修订**：按字数硬规则缩短全部仿写句；原稿里「就让秋风带走我的思念」季节不合，仍不采用。改前备份 `zhongxiacheng_recombine_now_v2.md.bak_before_len568`。不提交 Suno，不发布。

## 选定韵部：言前辙（an / ian / uan / üan）

| 行号 | 新歌词 | 类型与来源（原句/仿写；歌名·歌手·来源·line_no；仿写句附对应原文） | 变换方式 | 句尾字/韵母 | 原句字数 / 改写字数 / 差值 |
|---:|---|---|---|---|---|
"""
(LEON/"zhongxiacheng_recombine_now_v2.md").write_text(hdr2+table_rows(RC)+f"\n\n## 自检\n\n{sc_rc}\n", encoding="utf-8")
print("wrote recombine_now_v2")

# ---------- demo ----------
# title check
title = "一句再见成了永远"
ref_title = "说好再见却再也不见 (催泪版)"
ref_artist = "迟嘉良"
ref_src = "酷狗TOP500中下沉"
tn, rn = nchars(title_core(title)), nchars(title_core(ref_title))
title_ov = [w for w in toks(title) if w not in VOCAB]
demo_head = f"""# 示范稿　《{title}》（568 首合并库标准）

- **参考歌名**：{ref_title}·{ref_artist}·{ref_src}
- **歌名字数**（去掉括号里的版本说明和标点空格后）：参考歌名「{title_core(ref_title)}」{rn} 字；本稿歌名「{title_core(title)}」{tn} 字；差值 {tn-rn:+d}（|差值|≤2）。
- **歌名规则**：仿写库内已有歌名（可从 568 首中任选，本稿选蓝本歌名）；不能一模一样；不用库外词。本稿歌名与参考去括号后并不相同；分词 {toks(title)}；库外词：{'无' if not title_ov else '、'.join(title_ov)}。
- 正文与 `zhongxiacheng_rewrite_now_v2.md` 为同一首字数对齐修订稿（交替模式、言前辙、|字数差|≤2、相似<0.5、无库外词）。蓝本、出处、自检见下，不另写第二套词。
- 不提交 Suno，不发布。

"""
# reuse rewrite body without the first H1
demo = demo_head + hdr.split("\n",1)[1] + body + tailmd
(LEON/"xiachen2_demo_568.md").write_text(demo, encoding="utf-8")
print("wrote demo", "title oov", title_ov, "title n", tn, rn, tn-rn)

print("DONE priority files")
