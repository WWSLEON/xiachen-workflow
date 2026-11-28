"""Pure analysis helpers copied from the user-provided pipeline. Labels are heuristic."""

import re

from collections import Counter, defaultdict

from pypinyin import Style, lazy_pinyin

def rhyme_of(line: str) -> str:
    t = re.sub(r"[\s\.\,\!\?，。！？、~～…\"“”‘’'\(\)（）\[\]【】]+$", "", line or "")
    if not t:
        return ""
    hans = re.findall(r"[\u4e00-\u9fff]", t)
    if hans:
        fin = lazy_pinyin(hans[-1], style=Style.FINALS)
        return (fin[0] if fin else "") or ""
    words = re.findall(r"[A-Za-z']+", t)
    if words:
        w = words[-1].lower()
        m = re.search(r"([aeiouy]+[^aeiouy]*)$", w)
        return m.group(1) if m else w[-3:]
    return ""

def detect_chorus(lines):
    n = len(lines)
    if n < 4:
        return [], {}
    best = None
    for L in (4, 3, 2):
        seen = defaultdict(list)
        for i in range(0, n - L + 1):
            block = tuple(lines[i : i + L])
            if sum(len(x) for x in block) < 8:
                continue
            seen[block].append(i)
        for block, idxs in seen.items():
            used = []
            for i in idxs:
                if used and i < used[-1] + L:
                    continue
                used.append(i)
            if len(used) >= 2:
                score = len(used) * L * 10 + sum(len(x) for x in block)
                if best is None or score > best[0]:
                    best = (score, used, L, block)
    if not best:
        c = Counter(lines)
        cand = [(cnt, ln) for ln, cnt in c.items() if cnt >= 2 and 4 <= len(ln) <= 30]
        if cand:
            cand.sort(reverse=True)
            ln = cand[0][1]
            idxs = [i for i, x in enumerate(lines) if x == ln]
            return idxs, {"type": "重复钩句", "block": [ln], "times": len(idxs), "len": 1}
        return [], {}
    _, idxs, L, block = best
    return idxs, {"type": "重复段落", "block": list(block), "times": len(idxs), "len": L}

def label_sections(lines, chorus_idxs, chorus_info):
    L = chorus_info.get("len") or (1 if chorus_info else 0)
    chorus_set = set()
    for i in chorus_idxs:
        for k in range(L or 1):
            if i + k < len(lines):
                chorus_set.add(i + k)
    if chorus_info.get("type") == "重复钩句" and chorus_info.get("block"):
        hook = chorus_info["block"][0]
        chorus_set = {i for i, x in enumerate(lines) if x == hook}
    labels = []
    seen_chorus = False
    for i, _ln in enumerate(lines):
        if i in chorus_set:
            labels.append("Chorus")
            seen_chorus = True
        else:
            if not seen_chorus:
                labels.append("Verse 1")
            else:
                later_chorus = any(j in chorus_set for j in range(i + 1, len(lines)))
                if not later_chorus and i >= len(lines) - 3:
                    labels.append("Outro")
                elif not later_chorus:
                    labels.append("Bridge")
                else:
                    labels.append("Verse 2")
    return labels

def link_to_prev(prev, cur) -> str:
    if prev is None:
        return "起句"
    if cur == prev:
        return "重复"
    if re.search(r"^(如果|若|要是|假如|倘若)", cur):
        return "假设"
    if re.search(r"^(但|却|可是|然而|而我|而你|不过)", cur):
        return "转折"
    if re.search(r"(所以|于是|因为|原来|才发现)", cur):
        return "因果"
    if re.search(r"[?？]$", prev) or (re.search(r"[?？]", prev) and not re.search(r"[?？]$", cur)):
        return "问答"
    scene = r"(风|雨|雪|夜|酒|路|门|窗|月|花|街|城|村|家|车站|火车|烟)"
    emotion = r"(想|爱|痛|泪|心|恨|悔|念|孤独|难过|开心|苦)"
    if re.search(scene, prev) and re.search(emotion, cur) and not re.search(emotion, prev):
        return "场景→情绪"
    if re.search(r"^(还有|再|更|也|又|甚至)", cur):
        return "递进"
    if (prev[:1] == cur[:1] and prev[:1] in "我你他她它那这") or (
        abs(len(prev) - len(cur)) <= 2 and 4 <= len(cur) <= 12
    ):
        return "对仗"
    return "顺承"

THEME_RULES = [
    ("佛前祈愿", r"(佛前|求佛|长跪|求了千|香火|庙)"),
    ("离别分手", r"(分手|离开|再见|再也不见|放手|走了|散了|结束)"),
    ("思念挽留", r"(想你|思念|忘不|不要走|回来|等你|挽留)"),
    ("誓言承诺", r"(誓言|答应|余生|一辈子|守护|护你|一世)"),
    ("遗憾错过", r"(遗憾|错过|来不及|当初|如果当时)"),
    ("酒与深夜", r"(喝酒|醉|酒杯|今夜|深夜|失眠|睡不着)"),
    ("故乡亲情", r"(故乡|家乡|爹娘|父母|回家|村口|老家)"),
    ("爱情纠葛", r"(爱你|爱上|情人|恋人|喜欢你|心动|心动)"),
    ("人生劝慰", r"(人生|普通|坚强|看开|放下|向前走|日子)"),
    ("冬天岁月", r"(冬天|雪花|寒风|岁月|一年|老了)"),
]

def theme_tags(title: str, lines) -> str:
    text = (title or "") + "\n" + "\n".join(lines or [])
    hits = [name for name, pat in THEME_RULES if re.search(pat, text)]
    return ",".join(hits[:4]) if hits else "情感叙事"
