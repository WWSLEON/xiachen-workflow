#!/usr/bin/env python3
"""Parse frozen library snapshot and build high-frequency vocab."""
import json, re, os
from collections import OrderedDict, defaultdict, Counter
from pathlib import Path

import jieba
import jieba.posseg as pseg

SNAP = Path("/tmp/zxc_lib_snapshot")
OUT = Path("/workspace/leon/_task_work")

# ---------- parse jsonl ----------
songs = OrderedDict()
with open(SNAP / "zhongxiacheng_lyrics_library.jsonl") as f:
    for line in f:
        o = json.loads(line)
        key = o["song"]  # "歌手 - 歌名"
        if key not in songs:
            # split "artist - title" — title may contain " - "? usually "artist - title"
            if " - " in key:
                artist, title = key.split(" - ", 1)
            else:
                artist, title = "", key
            songs[key] = {
                "key": key,
                "artist": artist,
                "title": title,
                "rank": o.get("rank"),
                "theme_tags": o.get("theme_tags"),
                "lines": [],
            }
        songs[key]["lines"].append({
            "section": o.get("section"),
            "line_no": o.get("line_no"),
            "text": o.get("text") or "",
            "rhyme": o.get("rhyme"),
            "link_to_prev": o.get("link_to_prev"),
        })

# ---------- parse md metadata ----------
md = (SNAP / "zhongxiacheng_lyrics_library.md").read_text()
# Split by song headings: ## <rank>. <title> — <artist>
parts = re.split(r"\n(?=## \d+\. )", md)
meta_by_rank = {}
for part in parts:
    m = re.match(r"## (\d+)\. (.+?) — (.+?)\n", part)
    if not m:
        continue
    rank = int(m.group(1))
    title = m.group(2).strip()
    artist = m.group(3).strip()
    fields = dict(re.findall(r"^- \*\*([^*]+)\*\*：\s*(.*)$", part, re.M))
    meta_by_rank[rank] = {
        "title": title,
        "artist": artist,
        "fields": fields,
        "raw_head": part[:800],
    }

# attach metadata by rank
for s in songs.values():
    meta = meta_by_rank.get(s["rank"], {})
    s["md_title"] = meta.get("title")
    s["md_artist"] = meta.get("artist")
    s["fields"] = meta.get("fields", {})

# formula mapping by theme / known examples
F1_KEYS = {"慌啥子嘛", "你呀你呀心放宽", "别急 慢慢来", "人生不必事事都强求"}
# also 山上的山花开? 啷个哩个啷? 人生路漫漫?
F2_KEYS = {"故乡的月", "月亮替我望故乡", "归途", "如果累了就回故乡", "茶花开了", "秋风一吹又老一岁", "故乡的炊烟", "托明月捎个话"}
F3_KEYS = {"你有没有真的爱过我", "我们什么身份", "你还是从前的你吗", "是你没选我啊", "他真的对你好吗", "情人不甘恋人不愿"}
F4_KEYS = {"说好再见却再也不见", "一夜寒风起 人间又一冬", "下辈子不一定还能遇见你", "好想再爱你", "等一分钟"}
F5_KEYS = {"合得来就合合不来就散", "爱情买卖", "病根", "我太笨", "各凭本事闯天地", "我怀疑大禹治水治没了我的薪水"}

def infer_formula(title, tags):
    t = title or ""
    # strip parenthetical version notes for matching
    t_core = re.sub(r"\s*[\(（].*$", "", t).strip()
    for keys, fid in ((F1_KEYS,"F1"),(F2_KEYS,"F2"),(F3_KEYS,"F3"),(F4_KEYS,"F4"),(F5_KEYS,"F5")):
        if any(k in t or t_core in k or k in t_core for k in keys):
            return fid
    tags = tags or ""
    if "口头禅" in tags or "劝慰" in tags or "看淡" in tags:
        return "F1(推断)"
    if "故乡" in tags or "思亲" in tags or "爹娘" in tags or "回乡" in tags or "打工" in tags:
        return "F2(推断)"
    if "提问" in tags or "名分" in tags or "质问" in tags:
        return "F3(推断)"
    if "催泪" in tags or "余生" in tags or "离别" in tags or "来生" in tags:
        return "F4(推断)"
    if "分手" in tags or "决断" in tags:
        return "F5(推断)"
    return "未归公式"

for s in songs.values():
    s["formula"] = infer_formula(s["title"], s["theme_tags"])

# ---------- jieba vocab ----------
# Add domain phrases so they are not over-split. These are attested as units in the corpus.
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

# Function-word POS-ish set (助词、语气、介词、连词、代词常见虚词)
FUNCTION_CHARS_AND_WORDS = set("""
的 了 着 过 吗 嘛 呢 啊 呀 吧 哇 哈 啦 哟 哦 噢 呀呀
在 是 就 都 也 还 又 再 才 却 但 而 并 或 和 与 跟 同 比
把 被 给 让 向 对 从 向 往 到 朝 沿 按 为 为了 因为 所以
如果 若 要是 的话 虽然 但是 然后 于是 以及
这 那 这个 那个 这样 那样 这么 那么
我 你 他 她 它 我们 你们 他们 她们 咱 咱们
什么 谁 哪 哪里 怎么 怎样 如何 多少
不 没 没有 别 莫 非
很 太 最 更 还 挺 非常 有点 有点儿
一 二 三 四 五 六 七 八 九 十 几 些 个
""".split())

# Tokenize: keep CJK words and common latin; drop punctuation-only tokens
PUNCT_RE = re.compile(r"^[\s\-—–…·.,，。！？、；：:“”\"'‘’（）()\[\]【】《》~～、/\\]+$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

def tokenize(text):
    text = text.strip()
    if not text:
        return []
    words = []
    for w, flag in pseg.cut(text):
        w = w.strip()
        if not w or PUNCT_RE.match(w):
            continue
        if not CJK_RE.search(w) and not w.isalnum():
            continue
        words.append((w, flag))
    return words

# Count: occurrences (line-level? or token-level?) — "出现次数" typically token occurrences
# and 出处歌曲数
word_occ = Counter()
word_songs = defaultdict(set)
word_pos = defaultdict(Counter)
word_examples = defaultdict(list)  # up to a few song keys

for key, s in songs.items():
    seen_in_song = set()
    for ln in s["lines"]:
        for w, flag in tokenize(ln["text"]):
            word_occ[w] += 1
            word_songs[w].add(key)
            word_pos[w][flag] += 1
            if len(word_examples[w]) < 8 and key not in [e[0] for e in word_examples[w]]:
                word_examples[w].append((key, ln["line_no"], ln["text"]))

# Threshold: appear in >= 3 songs (as suggested). Also report alternatives.
THRESH_SONGS = 3

def is_function(w, pos_counter):
    if w in FUNCTION_CHARS_AND_WORDS:
        return True
    # jieba flags: u 助词, y 语气, p 介词, c 连词, r 代词, d 副词?, e 叹词, xc?
    top = pos_counter.most_common(1)[0][0] if pos_counter else ""
    if top in {"u", "y", "p", "c", "r", "e", "xc", "zg", "ul", "uj", "ud", "ug", "uv", "uz"}:
        return True
    if len(w) == 1 and w in "的了着过吗嘛呢啊呀吧哇哈啦哟哦噢呀哇欸嘿哼哇":
        return True
    return False

vocab_all = []
for w, occ in word_occ.most_common():
    nsongs = len(word_songs[w])
    typ = "功能词" if is_function(w, word_pos[w]) else "实词"
    vocab_all.append({
        "word": w,
        "occ": occ,
        "n_songs": nsongs,
        "type": typ,
        "pos": ",".join(f"{k}:{v}" for k,v in word_pos[w].most_common(3)),
        "highfreq": nsongs >= THRESH_SONGS,
        "examples": word_examples[w][:5],
        "song_list": sorted(word_songs[w]),
    })

hf = [v for v in vocab_all if v["highfreq"]]
hf_content = [v for v in hf if v["type"] == "实词"]
hf_func = [v for v in hf if v["type"] == "功能词"]

# dump data
payload = {
    "snapshot": {
        "md_sha256": "c7cee17ba8a7ad3a0ad888fca3fa26d116fb9df446f2aa4500fb345eeefd3a01",
        "jsonl_sha256": "61a4733492d9bd2f9712971e78b497a373de2c63fc4b7cd29974318cab34ea81",
        "mtime": "2026-11-14 01:03:47 +0800",
        "n_songs": len(songs),
        "n_lines": sum(len(s["lines"]) for s in songs.values()),
    },
    "threshold": {"rule": "出处歌曲数 >= 3", "THRESH_SONGS": 3},
    "vocab_stats": {
        "unique_tokens": len(vocab_all),
        "highfreq_total": len(hf),
        "highfreq_content": len(hf_content),
        "highfreq_function": len(hf_func),
        "below_threshold": len(vocab_all) - len(hf),
    },
}

# compact songs for later
songs_out = []
for i, (key, s) in enumerate(songs.items(), 1):
    songs_out.append({
        "idx": i,
        "key": key,
        "artist": s["artist"],
        "title": s["title"],
        "rank": s["rank"],
        "theme_tags": s["theme_tags"],
        "formula": s["formula"],
        "position": s["fields"].get("位置"),
        "hook": s["fields"].get("常用词和口头禅"),
        "chorus_struct": s["fields"].get("副歌结构"),
        "emotion": s["fields"].get("情绪落点"),
        "opening": s["fields"].get("开头句式"),
        "n_lines": len(s["lines"]),
        "lines": s["lines"],
    })

with open(OUT / "songs.json", "w") as f:
    json.dump(songs_out, f, ensure_ascii=False, indent=2)

# vocab json (examples trimmed in a slimmer file too)
with open(OUT / "vocab_all.json", "w") as f:
    json.dump(vocab_all, f, ensure_ascii=False, indent=2)

hf_set = {v["word"]: {"occ": v["occ"], "n_songs": v["n_songs"], "type": v["type"]} for v in hf}
with open(OUT / "hf_set.json", "w") as f:
    json.dump(hf_set, f, ensure_ascii=False, indent=2)

print(json.dumps(payload, ensure_ascii=False, indent=2))
print("\n=== formula counts ===")
fc = Counter(s["formula"] for s in songs_out)
for k,v in fc.most_common():
    print(f"  {k}: {v}")
print("\n=== top 80 highfreq content ===")
for v in hf_content[:80]:
    print(f"  {v['word']:8s}  occ={v['occ']:4d}  songs={v['n_songs']:2d}  pos={v['pos']}")
print("\n=== all highfreq function words ===")
for v in sorted(hf_func, key=lambda x: (-x["n_songs"], -x["occ"])):
    print(f"  {v['word']:8s}  occ={v['occ']:4d}  songs={v['n_songs']:2d}  pos={v['pos']}")
print("\n=== content words at 2 songs (just below) sample ===")
below = [v for v in vocab_all if (not v["highfreq"]) and v["type"]=="实词" and v["n_songs"]==2]
print("count at 2 songs:", len(below))
for v in below[:40]:
    print(f"  {v['word']:8s}  occ={v['occ']:4d}")
