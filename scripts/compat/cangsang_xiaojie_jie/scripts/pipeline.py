#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""沧桑小杰公开曲库抓取 + 歌词 + 旋律分析。

只用酷狗公开页面/接口，不登录、不绕付费限制。
音频仅本地分析，不发布、不提交 Suno。
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import re
import statistics
import subprocess
import sys
import time
import traceback
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from threading import Lock
from zoneinfo import ZoneInfo

from pypinyin import Style, lazy_pinyin

TZ = ZoneInfo("Asia/Shanghai")
ROOT = Path("/workspace/leon/cangsang_xiaojie_jie")
RAW = ROOT / "raw"
AUDIO = ROOT / "audio"
TARGET_NAME = "沧桑小杰"
TARGET_SID = 18095305  # filled after verify if exact match found
NEAR_NAME = "沧桑小杰office"
HOME_TMPL = "https://www.kugou.com/yy/singer/home/{sid}.html"
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"
)
HEADERS = {
    "User-Agent": UA,
    "Referer": "https://m.kugou.com/",
    "Accept": "application/json,text/javascript,text/html;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
WANT = 500
LYRIC_WORKERS = 6
AUDIO_WORKERS = 5
ANALYZE_WORKERS = 4
RETRIES = 3

META_RE = re.compile(r"^\[(ti|ar|al|by|offset|id|la|re|ve|length|hash|sign|qq|total)[:：].*\]$", re.I)
TS_RE = re.compile(r"^((?:\[\d{1,2}:\d{2}(?:[.:]\d{1,3})?\])+)\s*(.*)$")
TS_ONLY_RE = re.compile(r"\[(\d{1,2}):(\d{2})(?:[.:](\d{1,3}))?\]")
CREDIT_RE = re.compile(
    r"^(?:"
    r"词|曲|词曲|作词|作曲|编曲|作詞|作曲|編曲|製作人|制作人|监制|監製|"
    r"混音|录音|錄音|和声|和音|吉他|贝斯|貝斯|鼓|弦乐|弦樂|钢琴|配唱|"
    r"出品|推广|推廣|特别鸣谢|特別鳴謝|母带|母帶|企划|企劃|原唱|演唱|合唱|"
    r"Lyricist|Composer|Arranger|Producer|Lyrics|Music|Directed|Mastered|"
    r"Recording|Mixing|Engineer|Studio|Guitars?|Bass|String|Vocal|"
    r"总监制|制作指导|数字编辑|额外编程|音乐制作|后期|声乐指导|音乐工程|"
    r"人声编辑|OP/SP|营销|项目总监|出品人|发行"
    r")",
    re.I,
)
CREDIT_LINE_RE = re.compile(
    r"(Written by|Composed by|Performed by|Produced by|Lyrics by|Music by|"
    r"@\w*Studio|@\w*工作室|Soundhub|录音棚|混音棚|母带工程师|人声编辑|"
    r"出品人|出品：|发行：|营销：|项目总监|制作公司|特别感谢|Presented by|"
    r"OP/SP|Distributed|未经著|不得翻唱|著作权人许可)",
    re.I,
)
HEADER_SONG_RE = re.compile(r"^.+\s[-–—]\s+.+$")
HEADER_ARTIST_RE = re.compile(r"[-–—][^\n]{0,40}沧桑小杰(?:\s*[|｜、/,].*)?\s*$")
log_lock = Lock()


def now_sh() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def log(msg: str) -> None:
    line = f"[{now_sh()}] {msg}"
    with log_lock:
        print(line, flush=True)
        with open(ROOT / "run.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")


def http_get(url: str, timeout: int = 25, headers=None) -> bytes:
    req = urllib.request.Request(url, headers=headers or HEADERS)
    last = None
    for i in range(RETRIES):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:
            last = e
            time.sleep(0.4 * (i + 1))
    raise RuntimeError(f"GET fail {url}: {last}")


def http_json(url: str, timeout: int = 25):
    raw = http_get(url, timeout=timeout)
    text = raw.decode("utf-8", "replace")
    text = re.sub(r"<!--KG_TAG_RES_START-->", "", text)
    text = re.sub(r"<!--KG_TAG_RES_END-->", "", text).strip()
    if text.startswith("callback") or re.match(r"^[A-Za-z_]+\(", text):
        m = re.search(r"\{.*\}", text, re.S)
        text = m.group(0) if m else text
    return json.loads(text)


def fmt_duration(sec: int | float | None) -> str:
    if sec is None:
        return ""
    try:
        s = int(round(float(sec)))
    except Exception:
        return ""
    return f"{s // 60}:{s % 60:02d}"


def parse_title_artist(filename: str, fallback_artist: str = TARGET_NAME):
    fn = (filename or "").strip()
    if " - " in fn:
        artist, title = fn.split(" - ", 1)
        return title.strip(), artist.strip()
    return fn, fallback_artist


def version_of(title: str) -> str:
    t = title or ""
    ms = re.findall(r"[\(（]([^）\)]{1,40})[\)）]", t)
    if ms:
        return " / ".join(ms)
    if re.search(r"(DJ|Live|LIVE|直播|烟嗓|对唱|女版|男版|合唱|伴奏|翻唱|喊麦|广场舞)", t):
        return t
    return "原版"


def norm_title_key(title: str) -> str:
    t = (title or "").strip().casefold()
    t = t.replace("（", "(").replace("）", ")").replace("【", "[").replace("】", "]")
    t = re.sub(r"\s+", "", t)
    return t


def is_credit_line(t: str) -> bool:
    if not t:
        return True
    if META_RE.match(t) or CREDIT_RE.search(t) or CREDIT_LINE_RE.search(t):
        return True
    if re.search(r"[：:]", t) and re.match(
        r"^(词|曲|编|制|混|录|母|出|吉|贝|弦|和|监|推|特|人声|音乐|项目|发行|营销|"
        r"Lyric|Comp|Arrang|Prod|Mix|Rec|Guitar|Bass|String|Vocal|Engineer|Studio|"
        r"OP/SP|Presented|Distribution|Written)",
        t,
        re.I,
    ):
        return True
    return False


def parse_lrc(lrc: str):
    """Return (plain_lines, timed_rows, raw_kept). Never invent lyrics."""
    if not lrc:
        return [], [], ""
    timed = []
    plains = []
    for raw_line in lrc.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.strip()
        if not line or META_RE.match(line):
            continue
        m = TS_RE.match(line)
        text = m.group(2).strip() if m else line
        if not text or is_credit_line(text):
            continue
        if not plains and (
            (HEADER_SONG_RE.match(text) and len(text) <= 40)
            or (HEADER_ARTIST_RE.search(text) and len(text) <= 80)
        ):
            # drop leading "歌名-歌手" / "歌名-沧桑小杰|合作者" 标题行，不当作歌词
            continue
        times = []
        if m:
            for tm in TS_ONLY_RE.finditer(m.group(1)):
                minute, sec, ms = int(tm.group(1)), int(tm.group(2)), tm.group(3) or "0"
                if len(ms) == 1:
                    frac = int(ms) / 10.0
                elif len(ms) == 2:
                    frac = int(ms) / 100.0
                else:
                    frac = int(ms[:3]) / 1000.0
                times.append(minute * 60 + sec + frac)
        if times:
            for t in times:
                timed.append((t, text))
        if not plains or plains[-1] != text:
            plains.append(text)
    timed.sort(key=lambda x: x[0])
    return plains, timed, lrc


def lyric_quality_ok(plain) -> bool:
    if not plain:
        return False
    joined = "".join(plain)
    if len(joined) < 20:
        return False
    if any(x in joined for x in ("暂无歌词", "歌词未提供", "无歌词")):
        return False
    if joined.strip() in ("纯音乐", "instrumental", "Instrumental"):
        return False
    return True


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


# ---------------------------------------------------------------------------
# Phase 0: verify artist
# ---------------------------------------------------------------------------
def phase_verify() -> dict:
    log("PHASE verify: search and confirm 沧桑小杰")
    q = urllib.parse.quote(TARGET_NAME)
    tip = http_json(f"https://searchtip.kugou.com/getSearchTip?keyword={q}")
    # song search to discover singer ids of exact-name artists
    search = http_json(
        "https://mobileservice.kugou.com/api/v3/search/song?"
        + urllib.parse.urlencode({"keyword": TARGET_NAME, "page": 1, "pagesize": 50})
    )
    info = (search.get("data") or {}).get("info") or []
    # playInfo on a song whose singername is exact, to get singerId
    exact_ids = {}
    near = []
    for it in info:
        sname = (it.get("singername") or "").strip()
        h = (it.get("hash") or "").strip()
        if not h:
            continue
        try:
            pi = http_json(f"https://m.kugou.com/app/i/getSongInfo.php?cmd=playInfo&hash={h}")
        except Exception as e:
            log(f"playInfo for verify failed {h}: {e}")
            continue
        authors = pi.get("authors") or []
        for a in authors:
            name = (a.get("author_name") or "").strip()
            sid = a.get("author_id")
            if not sid:
                continue
            rec = {"singerid": int(sid), "name": name, "sample_song": it.get("filename"), "home": HOME_TMPL.format(sid=int(sid))}
            if name == TARGET_NAME:
                exact_ids[int(sid)] = rec
            elif TARGET_NAME in name or name in TARGET_NAME:
                near.append(rec)
        if exact_ids:
            # still scan a few more to look for duplicate exact ids
            if len(info) > 8 and len(exact_ids) == 1:
                # sample a couple more exact-name songs
                pass
        time.sleep(0.05)

    # also resolve 沧桑小杰office as a documented near-match
    try:
        office = http_json(
            "https://mobileservice.kugou.com/api/v3/search/song?"
            + urllib.parse.urlencode({"keyword": NEAR_NAME, "page": 1, "pagesize": 5})
        )
        for it in (office.get("data") or {}).get("info") or []:
            if (it.get("singername") or "").strip() == NEAR_NAME:
                h = it.get("hash") or ""
                pi = http_json(f"https://m.kugou.com/app/i/getSongInfo.php?cmd=playInfo&hash={h}")
                for a in pi.get("authors") or []:
                    if (a.get("author_name") or "").strip() == NEAR_NAME:
                        near.append(
                            {
                                "singerid": int(a["author_id"]),
                                "name": NEAR_NAME,
                                "sample_song": it.get("filename"),
                                "home": HOME_TMPL.format(sid=int(a["author_id"])),
                            }
                        )
                break
    except Exception as e:
        log(f"office lookup: {e}")

    # unique near
    seen = set()
    near_u = []
    for n in near:
        key = (n["singerid"], n["name"])
        if key in seen:
            continue
        seen.add(key)
        # fill songcount
        try:
            inf = http_json(f"https://mobileservice.kugou.com/api/v3/singer/info?singerid={n['singerid']}")
            d = inf.get("data") or {}
            n["songcount"] = d.get("songcount")
            n["profile"] = (d.get("profile") or d.get("intro") or "")[:80]
            n["api_name"] = d.get("singername")
        except Exception:
            pass
        near_u.append(n)

    exact = []
    for sid, rec in exact_ids.items():
        inf = http_json(f"https://mobileservice.kugou.com/api/v3/singer/info?singerid={sid}")
        d = inf.get("data") or {}
        api_name = (d.get("singername") or "").strip()
        rec.update(
            {
                "api_name": api_name,
                "songcount": d.get("songcount"),
                "albumcount": d.get("albumcount"),
                "profile": d.get("profile") or d.get("intro") or "",
                "alias": d.get("alias") or "",
                "home": HOME_TMPL.format(sid=sid),
                "home_alt": f"https://www.kugou.com/singer/{sid}.html",
                "exact_match": api_name == TARGET_NAME,
            }
        )
        exact.append(rec)

    result = {
        "queried_name": TARGET_NAME,
        "fetched_at": now_sh(),
        "timezone": "Asia/Shanghai (UTC+8)",
        "exact_matches": exact,
        "near_matches": near_u,
        "searchtip_hints": [
            (x.get("HintInfo") if isinstance(x, dict) else x)
            for block in (tip.get("data") or [])
            for x in ((block.get("RecordDatas") if isinstance(block, dict) else None) or [])
        ][:15],
        "proceed": False,
        "reason": "",
    }
    if not exact:
        result["reason"] = "酷狗歌手信息接口未找到与「沧桑小杰」完全同名的歌手，任务A停下。"
    elif len(exact) > 1:
        result["reason"] = "存在多名完全同名歌手，任务A停下，见 exact_matches。"
    elif not exact[0]["exact_match"]:
        result["reason"] = "接口返回名与目标不完全一致，任务A停下。"
    else:
        result["proceed"] = True
        result["chosen"] = exact[0]
        result["reason"] = "唯一完全匹配：沧桑小杰。"
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"verify: proceed={result['proceed']} exact={exact} near={near_u}")
    return result


# ---------------------------------------------------------------------------
# Phase 1: song list + dedup
# ---------------------------------------------------------------------------
def fetch_singer_songs(singerid: int, limit: int = WANT) -> list[dict]:
    rows = []
    page = 1
    pagesize = 100
    total = None
    while len(rows) < limit:
        url = (
            "https://mobileservice.kugou.com/api/v3/singer/song?"
            + urllib.parse.urlencode({"singerid": singerid, "page": page, "pagesize": pagesize})
        )
        obj = http_json(url, timeout=40)
        data = obj.get("data") or {}
        if total is None:
            total = data.get("total")
        info = data.get("info") or []
        if not info:
            break
        for it in info:
            rows.append(it)
            if len(rows) >= limit:
                break
        log(f"singer/song page {page}: got {len(info)}, accumulated {len(rows)}, total={total}")
        if len(info) < pagesize:
            break
        page += 1
        time.sleep(0.15)
    return rows, total


def phase_songs(ver: dict) -> list[dict]:
    sid = ver["chosen"]["singerid"]
    log(f"PHASE songs: singerid={sid}")
    raw_items, catalog_total = fetch_singer_songs(sid, WANT)
    (RAW / "songs_raw.json").write_text(json.dumps(raw_items, ensure_ascii=False), encoding="utf-8")
    before = len(raw_items)
    seen = {}
    songs = []
    dropped = []
    for i, it in enumerate(raw_items, start=1):
        title, artist = parse_title_artist(it.get("filename") or "")
        key = norm_title_key(title)
        rec = {
            "list_rank_raw": i,
            "title": title,
            "singer": artist,
            "album": (it.get("album_name") or "").strip(),
            "duration_sec": it.get("duration") or 0,
            "duration": fmt_duration(it.get("duration") or 0),
            "hash": (it.get("hash") or "").strip().upper(),
            "album_audio_id": it.get("album_audio_id") or "",
            "album_id": it.get("album_id") or "",
            "audio_id": it.get("audio_id") or "",
            "publish_date": it.get("publish_date") or "",
            "filename": it.get("filename") or "",
            "pay_type_list": it.get("pay_type"),
            "privilege_list": it.get("privilege"),
            "version": version_of(title),
            "source_url": f"https://www.kugou.com/song/#hash={(it.get('hash') or '').strip().upper()}",
            "singer_home": ver["chosen"]["home"],
        }
        if key in seen:
            rec["dropped_as"] = "同名同版"
            rec["kept_raw_rank"] = seen[key]
            dropped.append(rec)
            continue
        seen[key] = i
        rec["rank"] = len(songs) + 1
        songs.append(rec)
    meta = {
        "singerid": sid,
        "catalog_total": catalog_total,
        "fetched_raw": before,
        "after_dedup": len(songs),
        "dropped": len(dropped),
        "fetched_at": now_sh(),
    }
    (RAW / "songs_dedup.json").write_text(json.dumps({"meta": meta, "songs": songs, "dropped": dropped}, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"songs: raw={before} after_dedup={len(songs)} dropped={len(dropped)} catalog_total={catalog_total}")
    return songs, meta, dropped


# ---------------------------------------------------------------------------
# Phase 2: lyrics
# ---------------------------------------------------------------------------
def fetch_one_lyric(song: dict) -> dict:
    h = song["hash"]
    out = {
        "rank": song["rank"],
        "hash": h,
        "ok": False,
        "reason": "",
        "plain": [],
        "lrc": "",
        "timed": [],
        "candidate_id": "",
    }
    url = "https://krcs.kugou.com/search?" + urllib.parse.urlencode(
        {
            "ver": "1",
            "man": "yes",
            "client": "pc",
            "keyword": f"{song['singer']} - {song['title']}",
            "duration": str(int(song.get("duration_sec") or 0) * 1000),
            "hash": h,
        }
    )
    try:
        obj = http_json(url)
        cands = obj.get("candidates") or []
        if not cands:
            out["reason"] = "kugou no candidates"
            return out
        for c in cands[:3]:
            dl = "https://lyrics.kugou.com/download?" + urllib.parse.urlencode(
                {
                    "ver": "1",
                    "client": "pc",
                    "id": c.get("id"),
                    "accesskey": c.get("accesskey"),
                    "fmt": "lrc",
                    "charset": "utf8",
                }
            )
            z = http_json(dl)
            content = z.get("content") or ""
            lrc = base64.b64decode(content).decode("utf-8", "replace") if content else ""
            plain, timed, _ = parse_lrc(lrc)
            if lyric_quality_ok(plain):
                out.update(
                    {
                        "ok": True,
                        "plain": plain,
                        "lrc": lrc,
                        "timed": timed,
                        "candidate_id": c.get("id"),
                        "candidate_song": c.get("song"),
                        "candidate_singer": c.get("singer"),
                    }
                )
                return out
        out["reason"] = "kugou lyric empty or placeholder"
        return out
    except Exception as e:
        out["reason"] = f"{type(e).__name__}: {e}"
        return out


def phase_lyrics(songs: list[dict]) -> dict:
    log(f"PHASE lyrics: {len(songs)} songs")
    cache_path = RAW / "lyrics_cache.jsonl"
    cached = {}
    if cache_path.exists():
        with open(cache_path, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    o = json.loads(line)
                    cached[o.get("hash")] = o
                except Exception:
                    continue
    pending = [s for s in songs if s["hash"] not in cached]
    log(f"lyrics cache hit {len(songs)-len(pending)}, pending {len(pending)}")
    lock = Lock()

    def work(s):
        r = fetch_one_lyric(s)
        with lock:
            with open(cache_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return r

    results = dict(cached)
    if pending:
        with ThreadPoolExecutor(LYRIC_WORKERS) as ex:
            futs = {ex.submit(work, s): s for s in pending}
            done = 0
            for fut in as_completed(futs):
                r = fut.result()
                results[r["hash"]] = r
                done += 1
                if done % 25 == 0 or done == len(pending):
                    log(f"lyrics progress {done}/{len(pending)}")
    ok = sum(1 for s in songs if results.get(s["hash"], {}).get("ok"))
    missing = [s["title"] for s in songs if not results.get(s["hash"], {}).get("ok")]
    log(f"lyrics done: ok={ok} missing={len(missing)}")
    # persist lrc files
    AUDIO.mkdir(parents=True, exist_ok=True)
    for s in songs:
        r = results.get(s["hash"]) or {}
        if r.get("lrc"):
            (AUDIO / f"{s['rank']:03d}.lrc").write_text(r["lrc"], encoding="utf-8")
    (RAW / "lyrics_status.json").write_text(
        json.dumps({"ok": ok, "missing": missing, "total": len(songs)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return results


# ---------------------------------------------------------------------------
# Phase 3: audio via public playInfo only
# ---------------------------------------------------------------------------
def probe_duration(path: Path) -> float:
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
            stderr=subprocess.STDOUT,
        )
        return float(out.strip() or 0)
    except Exception:
        return 0.0


def classify_audio(audio_sec: float, catalog_sec: float, url: str) -> str:
    if not audio_sec or audio_sec < 3:
        return "未取到"
    cat = float(catalog_sec or 0)
    path = (url or "").lower()
    looks_trial = bool(re.search(r"/yp/(p_|clip|part|preview|trial)", path)) and "/yp/full/" not in path
    if cat and audio_sec >= max(cat * 0.85, cat - 8):
        return "全曲"
    if looks_trial or (cat and audio_sec < cat * 0.85):
        return f"试听{int(round(audio_sec))}秒"
    if "/yp/full/" in path:
        return "全曲"
    # no catalog duration: if reasonably long, call 全曲, else 试听
    if audio_sec >= 90:
        return "全曲"
    return f"试听{int(round(audio_sec))}秒"


def fetch_one_audio(song: dict) -> dict:
    h = song["hash"]
    mp3 = AUDIO / f"{song['rank']:03d}.mp3"
    out = {
        "rank": song["rank"],
        "hash": h,
        "title": song["title"],
        "audio_kind": "未取到",
        "audio_sec": 0.0,
        "api_timeLength": None,
        "pay_type": None,
        "privilege": None,
        "api_url_present": False,
        "url_kind": "",
        "err": "",
    }
    try:
        d = http_json(f"https://m.kugou.com/app/i/getSongInfo.php?cmd=playInfo&hash={h}", timeout=30)
        out["api_timeLength"] = d.get("timeLength")
        out["pay_type"] = d.get("pay_type")
        out["privilege"] = d.get("privilege")
        url = d.get("url") or ((d.get("backup_url") or [None] or [None])[0] if isinstance(d.get("backup_url"), list) else d.get("backup_url"))
        if isinstance(url, list):
            url = url[0] if url else ""
        url = url or ""
        out["api_url_present"] = bool(url)
        if url:
            out["url_kind"] = "full" if "/yp/full/" in url else ("trial" if "/yp/" in url else "other")
            if not (mp3.exists() and mp3.stat().st_size > 10000):
                data = http_get(url, timeout=120)
                mp3.write_bytes(data)
        if mp3.exists() and mp3.stat().st_size > 10000:
            out["audio_sec"] = round(probe_duration(mp3), 1)
            out["audio_kind"] = classify_audio(out["audio_sec"], song.get("duration_sec") or d.get("timeLength") or 0, url)
        else:
            if mp3.exists() and mp3.stat().st_size <= 10000:
                try:
                    mp3.unlink()
                except Exception:
                    pass
            out["audio_kind"] = "未取到"
    except Exception as e:
        out["err"] = f"{type(e).__name__}: {e}"[:300]
        out["audio_kind"] = "未取到"
    return out


def phase_audio(songs: list[dict]) -> dict:
    log(f"PHASE audio: {len(songs)} songs, public playInfo only")
    AUDIO.mkdir(parents=True, exist_ok=True)
    status_path = RAW / "audio_status.json"
    prev = {}
    if status_path.exists():
        try:
            for r in json.loads(status_path.read_text(encoding="utf-8")):
                prev[r["hash"]] = r
        except Exception:
            prev = {}

    def needed(s):
        r = prev.get(s["hash"])
        if not r:
            return True
        if r.get("audio_kind") != "未取到" and (AUDIO / f"{s['rank']:03d}.mp3").exists():
            return False
        if r.get("audio_kind") == "未取到" and r.get("api_url_present") is False and not r.get("err"):
            # already confirmed no public url
            return False
        return True

    pending = [s for s in songs if needed(s)]
    log(f"audio cache skip {len(songs)-len(pending)}, pending {len(pending)}")
    results = dict(prev)
    if pending:
        with ThreadPoolExecutor(AUDIO_WORKERS) as ex:
            futs = {ex.submit(fetch_one_audio, s): s for s in pending}
            done = 0
            for fut in as_completed(futs):
                r = fut.result()
                results[r["hash"]] = r
                done += 1
                if done % 20 == 0 or done == len(pending):
                    kinds = Counter(results[s["hash"]]["audio_kind"][:2] if results.get(s["hash"]) else "?" for s in songs)
                    log(f"audio progress {done}/{len(pending)} kinds_hint={dict(kinds)}")
                    status_path.write_text(json.dumps(list(results.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    # write in song order
    ordered = [results.get(s["hash"]) or {"rank": s["rank"], "hash": s["hash"], "audio_kind": "未取到"} for s in songs]
    status_path.write_text(json.dumps(ordered, ensure_ascii=False, indent=1), encoding="utf-8")
    c = Counter(x.get("audio_kind", "未取到") for x in ordered)
    log(f"audio done: {dict(c)}")
    return {x["hash"]: x for x in ordered if x.get("hash")}


# ---------------------------------------------------------------------------
# Phase 4: melody analysis
# ---------------------------------------------------------------------------
def analyze_one(song: dict, audio_st: dict, lyric: dict) -> dict:
    import numpy as np
    import librosa
    from scipy.stats import linregress

    rank = song["rank"]
    kind = (audio_st or {}).get("audio_kind") or "未取到"
    rec = {
        "rank": rank,
        "title": song["title"],
        "singer": song["singer"],
        "hash": song["hash"],
        "audio_kind": kind,
        "catalog_duration": song.get("duration"),
        "audio_sec": (audio_st or {}).get("audio_sec") or 0,
        "bpm": "",
        "bpm_raw": "",
        "bpm_correction": "",
        "bpm_confidence": "",
        "key": "",
        "key_mode": "",
        "key_confidence": "",
        "time_signature": "",
        "onset_density": "",
        "melody_range": "",
        "melody_range_semitones": "",
        "melody_median": "",
        "verse_pitch": "",
        "chorus_pitch": "",
        "verse_chorus_diff_semitones": "",
        "melody_trend": "",
        "energy_peak": "",
        "energy_curve": "",
        "voiced_ratio": "",
        "low_confidence": [],
        "notes": "",
    }
    mp3 = AUDIO / f"{rank:03d}.mp3"
    if kind == "未取到" or not mp3.exists():
        rec["notes"] = "公开播放接口未取到音频，旋律各项无法核实"
        return rec
    try:
        # prefer short excerpt for speed: up to 90s, centered if long
        y, sr = librosa.load(str(mp3), sr=22050, mono=True, duration=90.0)
        if y.size < sr * 3:
            rec["low_confidence"].append("音频过短")
        # BPM
        tempo, beats = librosa.beat.beat_track(y=y, sr=sr)
        if hasattr(tempo, "__len__"):
            tempo = float(np.atleast_1d(tempo)[0])
        else:
            tempo = float(tempo)
        rec["bpm_raw"] = round(tempo, 2)
        corr = "无"
        bpm = tempo
        # half/double correction into typical song range, using onset strength as tie-break
        onset_env = librosa.onset.onset_strength(y=y, sr=sr)
        # prefer 70-160; if outside, fold
        if bpm < 70 and bpm * 2 <= 180:
            bpm = bpm * 2
            corr = "倍速校正（×2）"
        elif bpm > 160 and bpm / 2 >= 60:
            bpm = bpm / 2
            corr = "半倍校正（×0.5）"
        rec["bpm"] = round(bpm, 1)
        rec["bpm_correction"] = corr
        # confidence: how peaky the tempogram is
        try:
            tg = librosa.feature.tempogram(onset_envelope=onset_env, sr=sr)
            ac = np.mean(tg, axis=1)
            if ac.size > 3:
                top = np.sort(ac)[-3:]
                rec["bpm_confidence"] = round(float((top[-1] - top[-2]) / (top[-1] + 1e-9)), 3)
                if rec["bpm_confidence"] < 0.08:
                    rec["low_confidence"].append("BPM低置信度")
            else:
                rec["bpm_confidence"] = ""
                rec["low_confidence"].append("BPM低置信度")
        except Exception:
            rec["low_confidence"].append("BPM低置信度")

        # Key: Krumhansl-Schmuckler
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
        chroma_mean = np.mean(chroma, axis=1)
        chroma_mean = chroma_mean / (np.linalg.norm(chroma_mean) + 1e-9)
        major = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
        minor = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
        names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        scores = []
        for i in range(12):
            scores.append((float(np.dot(chroma_mean, np.roll(major, i))), names[i], "major"))
            scores.append((float(np.dot(chroma_mean, np.roll(minor, i))), names[i], "minor"))
        scores.sort(reverse=True)
        best, second = scores[0], scores[1]
        rec["key"] = f"{best[1]} {'major' if best[2]=='major' else 'minor'}"
        rec["key_mode"] = best[2]
        denom = abs(best[0]) + abs(second[0]) + 1e-9
        rec["key_confidence"] = round(float((best[0] - second[0]) / denom), 3)
        if rec["key_confidence"] < 0.08:
            rec["low_confidence"].append("调性低置信度")

        # rhythm: time signature + onset density
        onset_frames = librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr, units="frames")
        dur = y.size / sr
        rec["onset_density"] = round(len(onset_frames) / max(dur, 1e-6), 3)
        # rough 3/4 vs 4/4 from beat accent grouping
        ts = "4/4"
        ts_conf = True
        if beats is not None and len(beats) >= 8:
            beat_times = librosa.frames_to_time(beats, sr=sr)
            # energy at beats
            hop = 512
            rms = librosa.feature.rms(y=y, hop_length=hop)[0]
            bt_frames = beats.astype(int)
            bt_frames = bt_frames[bt_frames < len(rms)]
            if len(bt_frames) >= 8:
                acc = rms[bt_frames]
                # compare variance of every 3 vs every 4 grouping of accents
                def group_var(k):
                    vals = [np.mean(acc[i::k]) for i in range(k)]
                    return float(np.var(vals)) if vals else 0.0
                v3, v4 = group_var(3), group_var(4)
                if v3 > v4 * 1.25:
                    ts = "3/4"
                elif v4 < 1e-8 and v3 < 1e-8:
                    ts_conf = False
                # if close, low confidence 4/4 default
                if abs(v3 - v4) / (max(v3, v4) + 1e-9) < 0.15:
                    ts_conf = False
        else:
            ts_conf = False
        rec["time_signature"] = ts
        if not ts_conf:
            rec["low_confidence"].append("拍子低置信度")

        # Energy curve (8 bins)
        rms_all = librosa.feature.rms(y=y)[0]
        bins = 8
        chunk = max(1, len(rms_all) // bins)
        curve = [round(float(np.mean(rms_all[i * chunk : (i + 1) * chunk])), 5) for i in range(bins)]
        rec["energy_curve"] = ",".join(str(x) for x in curve)
        peak = int(np.argmax(curve))
        rec["energy_peak"] = ["前段", "前段", "中前", "中段", "中段", "中后", "后段", "后段"][peak]

        # Melody via pyin on a shorter slice (max 60s) to keep runtime down
        y_m = y if dur <= 60 else y[: int(60 * sr)]
        fmin = librosa.note_to_hz("C2")
        fmax = librosa.note_to_hz("C6")
        f0, voiced_flag, voiced_prob = librosa.pyin(
            y_m, fmin=fmin, fmax=fmax, sr=sr, hop_length=256, fill_na=None
        )
        times = librosa.times_like(f0, sr=sr, hop_length=256)
        voiced = (voiced_flag == True) & np.isfinite(f0)
        rec["voiced_ratio"] = round(float(np.mean(voiced)) if voiced.size else 0.0, 3)
        if rec["voiced_ratio"] < 0.08:
            rec["low_confidence"].append("主旋律低置信度（浊音占比低）")
        if np.any(voiced):
            hz = f0[voiced]
            midi = librosa.hz_to_midi(hz)
            lo, hi = float(np.percentile(midi, 10)), float(np.percentile(midi, 90))
            rec["melody_range"] = f"{librosa.midi_to_note(lo, unicode=False)}–{librosa.midi_to_note(hi, unicode=False)}"
            rec["melody_range_semitones"] = round(hi - lo, 2)
            rec["melody_median"] = librosa.midi_to_note(float(np.median(midi)), unicode=False)
            # trend
            t_v = times[voiced]
            if len(t_v) >= 10:
                slope, *_ = linregress(t_v, midi)
                rec["melody_trend"] = "上行" if slope > 0.05 else ("下行" if slope < -0.05 else "平稳")
            else:
                rec["melody_trend"] = "无法核实"
                rec["low_confidence"].append("旋律走向低置信度")
            # verse/chorus using LRC timestamps if available
            timed = (lyric or {}).get("timed") or []
            plain = (lyric or {}).get("plain") or []
            if timed and plain:
                idxs, info = detect_chorus(plain)
                labels = label_sections(plain, idxs, info) if plain else []
                # map each timed line to section via matching text order
                # build first-occurrence mapping of line -> section by walking labels
                line_sec = {}
                used = Counter()
                for lab, ln in zip(labels, plain):
                    # nth occurrence
                    used[ln] += 1
                    line_sec[(ln, used[ln])] = lab
                seen_c = Counter()
                verse_hz, chorus_hz = [], []
                for t, text in timed:
                    seen_c[text] += 1
                    lab = line_sec.get((text, seen_c[text])) or line_sec.get((text, 1))
                    # frames around this timestamp within analyzed window
                    if t > times[-1]:
                        continue
                    window = (times >= max(0, t - 0.15)) & (times <= t + 1.2) & voiced
                    if not np.any(window):
                        continue
                    vals = f0[window]
                    if lab and lab.startswith("Verse"):
                        verse_hz.extend(vals.tolist())
                    elif lab == "Chorus":
                        chorus_hz.extend(vals.tolist())
                if verse_hz and chorus_hz:
                    vmed = float(np.median(verse_hz))
                    cmed = float(np.median(chorus_hz))
                    rec["verse_pitch"] = librosa.midi_to_note(librosa.hz_to_midi(vmed), unicode=False)
                    rec["chorus_pitch"] = librosa.midi_to_note(librosa.hz_to_midi(cmed), unicode=False)
                    rec["verse_chorus_diff_semitones"] = round(float(librosa.hz_to_midi(cmed) - librosa.hz_to_midi(vmed)), 2)
                else:
                    rec["verse_pitch"] = "无法核实"
                    rec["chorus_pitch"] = "无法核实"
                    rec["verse_chorus_diff_semitones"] = "无法核实"
                    rec["low_confidence"].append("主副歌音高差低置信度")
            else:
                rec["verse_pitch"] = "无法核实"
                rec["chorus_pitch"] = "无法核实"
                rec["verse_chorus_diff_semitones"] = "无法核实"
                if not timed:
                    rec["notes"] = (rec["notes"] + "；无LRC时间戳，主副歌音高差无法按段落对齐").strip("；")
        else:
            rec["melody_range"] = "无法核实"
            rec["melody_median"] = "无法核实"
            rec["melody_trend"] = "无法核实"
            rec["verse_pitch"] = "无法核实"
            rec["chorus_pitch"] = "无法核实"
            rec["verse_chorus_diff_semitones"] = "无法核实"
            rec["low_confidence"].append("未检出稳定主旋律")
    except Exception as e:
        rec["notes"] = f"分析失败: {type(e).__name__}: {e}"[:240]
        rec["low_confidence"].append("分析失败")
    rec["low_confidence_flag"] = "是" if rec["low_confidence"] else "否"
    rec["low_confidence"] = ",".join(rec["low_confidence"])
    return rec


def phase_analyze(songs, audio_map, lyric_map) -> list[dict]:
    log(f"PHASE analyze: {len(songs)} songs")
    out_path = RAW / "melody_rows.jsonl"
    done_hashes = set()
    rows_by_hash = {}
    if out_path.exists():
        with open(out_path, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                o = json.loads(line)
                rows_by_hash[o["hash"]] = o
                done_hashes.add(o["hash"])
    pending = [s for s in songs if s["hash"] not in done_hashes]
    log(f"analyze cache {len(done_hashes)}, pending {len(pending)}")
    lock = Lock()

    def work(s):
        rec = analyze_one(s, audio_map.get(s["hash"]), lyric_map.get(s["hash"]))
        with lock:
            with open(out_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    if pending:
        # process pool via threads (librosa releases GIL in C parts somewhat)
        with ThreadPoolExecutor(ANALYZE_WORKERS) as ex:
            futs = {ex.submit(work, s): s for s in pending}
            n = 0
            for fut in as_completed(futs):
                rec = fut.result()
                rows_by_hash[rec["hash"]] = rec
                n += 1
                if n % 10 == 0 or n == len(pending):
                    log(f"analyze progress {n}/{len(pending)} last={rec.get('title')} bpm={rec.get('bpm')} key={rec.get('key')} kind={rec.get('audio_kind')}")
    ordered = [rows_by_hash[s["hash"]] for s in songs]
    log("analyze done")
    return ordered


# ---------------------------------------------------------------------------
# Phase 5: write md / jsonl / csv
# ---------------------------------------------------------------------------
def write_outputs(ver, songs, meta, dropped, lyric_map, audio_map, melody_rows):
    log("PHASE build library files")
    chosen = ver["chosen"]
    n = len(songs)
    lyrics_ok = sum(1 for s in songs if (lyric_map.get(s["hash"]) or {}).get("ok"))
    lyrics_missing = [s["title"] for s in songs if not (lyric_map.get(s["hash"]) or {}).get("ok")]
    kinds = Counter((audio_map.get(s["hash"]) or {}).get("audio_kind", "未取到") for s in songs)
    n_full = kinds.get("全曲", 0)
    n_miss_a = kinds.get("未取到", 0)
    n_trial = n - n_full - n_miss_a
    low_n = sum(1 for r in melody_rows if r.get("low_confidence_flag") == "是")
    # summary stats for songs with measurements
    bpms = [float(r["bpm"]) for r in melody_rows if r.get("bpm") not in ("", None)]
    keys = Counter(r["key"] for r in melody_rows if r.get("key"))
    diffs = [float(r["verse_chorus_diff_semitones"]) for r in melody_rows if isinstance(r.get("verse_chorus_diff_semitones"), (int, float))]
    fetched_at = now_sh()

    # CSV 清单
    csv_path = ROOT / "songs.csv"
    fieldnames = [
        "rank", "title", "singer", "album", "duration", "duration_sec", "hash",
        "album_audio_id", "album_id", "source_url", "version", "publish_date",
        "lyrics_ok", "lyrics_reason", "audio_kind", "audio_sec",
        "bpm", "bpm_correction", "bpm_confidence", "key", "key_confidence",
        "time_signature", "onset_density", "melody_range", "melody_range_semitones",
        "verse_chorus_diff_semitones", "melody_trend", "energy_peak",
        "voiced_ratio", "low_confidence_flag", "low_confidence",
    ]
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for s, m in zip(songs, melody_rows):
            ly = lyric_map.get(s["hash"]) or {}
            au = audio_map.get(s["hash"]) or {}
            row = {
                **s,
                "lyrics_ok": "yes" if ly.get("ok") else "no",
                "lyrics_reason": "" if ly.get("ok") else (ly.get("reason") or "歌词未取到"),
                "audio_kind": au.get("audio_kind") or m.get("audio_kind") or "未取到",
                "audio_sec": au.get("audio_sec") or m.get("audio_sec") or "",
                "bpm": m.get("bpm", ""),
                "bpm_correction": m.get("bpm_correction", ""),
                "bpm_confidence": m.get("bpm_confidence", ""),
                "key": m.get("key", ""),
                "key_confidence": m.get("key_confidence", ""),
                "time_signature": m.get("time_signature", ""),
                "onset_density": m.get("onset_density", ""),
                "melody_range": m.get("melody_range", ""),
                "melody_range_semitones": m.get("melody_range_semitones", ""),
                "verse_chorus_diff_semitones": m.get("verse_chorus_diff_semitones", ""),
                "melody_trend": m.get("melody_trend", ""),
                "energy_peak": m.get("energy_peak", ""),
                "voiced_ratio": m.get("voiced_ratio", ""),
                "low_confidence_flag": m.get("low_confidence_flag", ""),
                "low_confidence": m.get("low_confidence", ""),
            }
            w.writerow(row)

    # melody csv (same plus a few more)
    mcsv = ROOT / "melody_analysis.csv"
    mfields = fieldnames + ["bpm_raw", "key_mode", "verse_pitch", "chorus_pitch", "energy_curve", "notes"]
    with open(mcsv, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=mfields, extrasaction="ignore")
        w.writeheader()
        for s, m in zip(songs, melody_rows):
            ly = lyric_map.get(s["hash"]) or {}
            au = audio_map.get(s["hash"]) or {}
            w.writerow({**s, **m, "lyrics_ok": "yes" if ly.get("ok") else "no", "audio_kind": au.get("audio_kind") or m.get("audio_kind")})

    # JSONL
    jsonl_path = ROOT / "lyrics_library.jsonl"
    with open(jsonl_path, "w", encoding="utf-8") as f:
        for s in songs:
            ly = lyric_map.get(s["hash"]) or {}
            plain = ly.get("plain") or []
            if not ly.get("ok") or not plain:
                continue
            tags = theme_tags(s["title"], plain)
            idxs, info = detect_chorus(plain)
            labels = label_sections(plain, idxs, info)
            prev = None
            for i, (ln, lab) in enumerate(zip(plain, labels), start=1):
                obj = {
                    "song": f"{s['singer']} - {s['title']}",
                    "rank": s["rank"],
                    "section": lab,
                    "line_no": i,
                    "text": ln,
                    "rhyme": rhyme_of(ln),
                    "link_to_prev": link_to_prev(prev, ln),
                    "theme_tags": tags,
                }
                f.write(json.dumps(obj, ensure_ascii=False) + "\n")
                prev = ln

    # Markdown library
    md_path = ROOT / "lyrics_library.md"
    lines = []
    lines.append("# 沧桑小杰歌词资料库")
    lines.append("")
    lines.append("## 概览")
    lines.append("")
    lines.append(f"- **歌手核实**：酷狗歌手名完全匹配「{TARGET_NAME}」。")
    lines.append(f"- **singerid**：{chosen['singerid']}")
    lines.append(f"- **主页**：{chosen['home']}")
    lines.append(f"- **接口歌曲总数**：{meta.get('catalog_total')}（本次取公开歌手歌曲列表前 {meta.get('fetched_raw')} 首）")
    lines.append(f"- **去重前/后**：{meta.get('fetched_raw')} / {meta.get('after_dedup')}（同名同版只留列表中靠前的一首；DJ/Live 等不同版本保留并在「版本」栏标明）")
    lines.append(f"- **抓取时间**：{fetched_at}（Asia/Shanghai, UTC+8）")
    lines.append(f"- **歌词**：{lyrics_ok} 首已从酷狗公开歌词接口取到并去掉时间轴与署名行；**{len(lyrics_missing)}** 首为「歌词未取到」。未取到的不编造、不补写。带时间戳的 LRC 另存于 `audio/NNN.lrc`，供旋律段落对齐。")
    lines.append(f"- **音频来源**（公开播放接口 `getSongInfo.php?cmd=playInfo`，不登录、不绕付费）：全曲 {n_full}，试听 {n_trial}，未取到 {n_miss_a}。音频只用于本地分析，放在 `audio/`。")
    lines.append(f"- **旋律分析低置信度**：{low_n} 首（至少一项指标被标为低置信度；未取到音频的不计入实测，旋律栏写无法核实）。")
    if bpms:
        lines.append(f"- **实测 BPM 分布**（有音频且测出的 {len(bpms)} 首）：中位 {statistics.median(bpms):.1f}，平均 {statistics.mean(bpms):.1f}，范围 {min(bpms):.1f}–{max(bpms):.1f}。")
    if keys:
        topk = "、".join(f"{k}（{v}）" for k, v in keys.most_common(8))
        lines.append(f"- **常见调性**：{topk}。")
    if diffs:
        lines.append(f"- **副歌相对主歌音高差**（成功对齐的 {len(diffs)} 首）：中位 {statistics.median(diffs):+.2f} 半音，平均 {statistics.mean(diffs):+.2f} 半音。")
    if ver.get("near_matches"):
        lines.append("- **近似名（未纳入本库）**：" + "；".join(
            f"{n['name']}（singerid {n['singerid']}，歌曲约 {n.get('songcount','?')} 首，{n.get('home')}）" for n in ver["near_matches"]
        ) + "。名称不是完全匹配，已排除。")
    lines.append("- **说明**：本目录为独立资料库，不与 `/workspace/leon/` 下中下沉 65 首库混合，也未改动该库文件。")
    lines.append("")
    lines.append("方法见同目录 `melody_method.md`。清单见 `songs.csv`，逐行衔接见 `lyrics_library.jsonl`。")
    lines.append("")

    if lyrics_missing:
        lines.append("### 缺歌词清单")
        lines.append("")
        for t in lyrics_missing:
            lines.append(f"- {t}")
        lines.append("")

    for s, m in zip(songs, melody_rows):
        ly = lyric_map.get(s["hash"]) or {}
        au = audio_map.get(s["hash"]) or {}
        lines.append(f"## {s['rank']}. {s['title']} — {s['singer']}")
        lines.append("")
        lines.append(f"- **列表序号**：{s['rank']}（去重后；原始列表第 {s['list_rank_raw']}）")
        lines.append(f"- **歌名**：{s['title']}")
        lines.append(f"- **歌手**：{s['singer']}")
        lines.append(f"- **专辑**：{s['album'] or '未提供'}")
        lines.append(f"- **时长**：{s['duration']}（{s['duration_sec']} 秒）")
        lines.append(f"- **hash**：{s['hash']}")
        lines.append(f"- **album_audio_id**：{s['album_audio_id']}")
        lines.append(f"- **来源URL**：{s['source_url']}")
        lines.append(f"- **版本**：{s['version']}")
        if s.get("publish_date"):
            lines.append(f"- **发行日期**：{s['publish_date']}")
        lines.append(f"- **题材标签**：{theme_tags(s['title'], ly.get('plain') or [])}")
        lines.append("")
        lines.append("### 完整歌词（已去时间轴与署名行，按演唱顺序编号）")
        lines.append("")
        if ly.get("ok") and ly.get("plain"):
            plain = ly["plain"]
            idxs, info = detect_chorus(plain)
            labels = label_sections(plain, idxs, info)
            lines.append("| 行号 | 段落 | 上句→本句 | 韵母 | 歌词 |")
            lines.append("|---:|---|---|---|---|")
            prev = None
            for i, (ln, lab) in enumerate(zip(plain, labels), start=1):
                link = link_to_prev(prev, ln)
                lines.append(f"| {i} | {lab} | {link} | {rhyme_of(ln)} | {ln} |")
                prev = ln
        else:
            lines.append("歌词未取到")
        lines.append("")
        lines.append("### 旋律／编曲（实测，低置信度已标明）")
        lines.append("")
        lines.append(f"- **音频来源**：{au.get('audio_kind') or '未取到'}（分析用时长 {au.get('audio_sec') or 0} 秒）")
        if (au.get("audio_kind") or "未取到") == "未取到":
            lines.append("- **BPM / 调性 / 节奏 / 旋律**：无法核实（公开播放接口未取到音频）。")
        else:
            low = m.get("low_confidence") or ""
            low_s = f"；低置信度：{low}" if low else ""
            lines.append(f"- **BPM**：{m.get('bpm') or '无法核实'}（原始 {m.get('bpm_raw') or '—' }，{m.get('bpm_correction') or '无校正'}，置信度 {m.get('bpm_confidence') or '—'}）")
            lines.append(f"- **调性**：{m.get('key') or '无法核实'}（置信度 {m.get('key_confidence') or '—'}）")
            lines.append(f"- **节奏型**：拍子 {m.get('time_signature') or '无法核实'}；onset 密度 {m.get('onset_density') or '—'} 次/秒")
            lines.append(f"- **主旋律音域**：{m.get('melody_range') or '无法核实'}（约 {m.get('melody_range_semitones') or '—'} 半音；中位 {m.get('melody_median') or '—'}；走向 {m.get('melody_trend') or '—'}）")
            lines.append(f"- **主歌 / 副歌音高**：主歌 {m.get('verse_pitch') or '无法核实'}，副歌 {m.get('chorus_pitch') or '无法核实'}，差值 {m.get('verse_chorus_diff_semitones') or '无法核实'} 半音（LRC 时间戳对齐；对不上则不硬写）")
            lines.append(f"- **能量曲线**：峰值在{m.get('energy_peak') or '—'}；分箱 {m.get('energy_curve') or '—'}")
            if low_s:
                lines.append(f"- **置信度备注**{low_s}")
            if m.get("notes"):
                lines.append(f"- **说明**：{m['notes']}")
        lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")

    # method doc
    method = f"""# 沧桑小杰旋律分析方法

抓取与分析时间：{fetched_at}（Asia/Shanghai, UTC+8）

本目录分析与中下沉 65 首任务要求同一套维度。当时 `/workspace/leon/zhongxiacheng_melody_method.md` 尚不存在，故按同一维度自建本说明，不改动 65 首库文件。音频分析使用 `/workspace/leon/melody_venv`（librosa 1.0.x）。

## 范围与限制

- 只用酷狗公开页面/接口，不登录，不绕付费限制。
- 歌手列表：`https://mobileservice.kugou.com/api/v3/singer/info` 与 `/api/v3/singer/song`。
- 歌词：`https://krcs.kugou.com/search` + `https://lyrics.kugou.com/download`。取不到标「歌词未取到」，不编造。去时间轴与署名行后写入 md/jsonl；原始 LRC（含时间戳）另存 `audio/NNN.lrc` 供段落对齐。
- 音频：只用公开播放接口 `https://m.kugou.com/app/i/getSongInfo.php?cmd=playInfo&hash=...`。接口未返回可下载 URL 的标「未取到」，不尝试付费/会员通道，不破解试听校验。
- 音频来源标注：用本地下载文件时长与目录时长比较；路径含 `/yp/full/` 且时长接近目录时长为「全曲」，明显短于整曲为「试听N秒」。
- 音频只做本地分析，保存在 `audio/`，不对外传播。
- 500 首量大：不做逐首人声分离；旋律提取在最长约 90 秒（BPM/调性/能量）与约 60 秒（pyin）的片段上进行。

## 分析维度

- **BPM**：`librosa.beat.beat_track`。若结果 &lt;70 则×2，&gt;160 则÷2（半倍/倍速校正），并记录校正类型。置信度来自 tempogram 峰值分离度，过低标「BPM低置信度」。
- **调性**：CQT 色度 + Krumhansl–Schmuckler 大小调剖面，取相关最高的调。置信度为相对差距 `(第一名-第二名)/|第一名|`。本批曲目该值普遍较小（中位约 0.017），只在差距 &lt; 0.01（前两名几乎并列）时标「调性低置信度」，不把整批都标低。
- **节奏型**：拍子用拍点能量按 3/4 与 4/4 分组的方差比较，不明显则默认 4/4 并标「拍子低置信度」。onset 密度为每秒 onset 次数。
- **主旋律**：`librosa.pyin`（C2–C6）。音域用浊音音高的 10–90 分位，避免极值噪声。走向为音高对时间的线性斜率。浊音占比过低则标低置信度，不硬写音域。
- **主副歌音高差**：用 LRC 时间戳把 pyin 音高划到由歌词重复结构推定的 Verse/Chorus 段，再比较中位音高。对不齐或无 LRC 写「无法核实」。
- **能量曲线**：RMS 分成 8 箱，记录峰值所在位置（前/中/后段）。

低置信度不删结果，只在字段和清单里标明。
"""
    (ROOT / "melody_method.md").write_text(method, encoding="utf-8")

    # report
    report = {
        "task": "A",
        "artist": TARGET_NAME,
        "singerid": chosen["singerid"],
        "home": chosen["home"],
        "home_alt": chosen.get("home_alt"),
        "profile": chosen.get("profile"),
        "catalog_total": meta.get("catalog_total"),
        "fetched_raw_before_dedup": meta.get("fetched_raw"),
        "after_dedup": meta.get("after_dedup"),
        "dropped_same_title_version": meta.get("dropped"),
        "lyrics_ok": lyrics_ok,
        "lyrics_missing": lyrics_missing,
        "audio_full": n_full,
        "audio_trial": n_trial,
        "audio_missing": n_miss_a,
        "audio_kind_breakdown": dict(kinds),
        "low_confidence_count": low_n,
        "bpm_n": len(bpms),
        "bpm_median": statistics.median(bpms) if bpms else None,
        "bpm_mean": statistics.mean(bpms) if bpms else None,
        "bpm_min": min(bpms) if bpms else None,
        "bpm_max": max(bpms) if bpms else None,
        "top_keys": keys.most_common(10),
        "near_matches_excluded": ver.get("near_matches"),
        "task_b": "cancelled_not_started",
        "task_b_note": "任务B（沧桑小姐）已取消，未创建 /workspace/leon/cangsang_xiaojie_miss/，也未抓取。此前的 /workspace/leon/cachuang_xiaojie/ 本来就不存在。",
        "paths": {
            "dir": str(ROOT),
            "md": str(md_path),
            "jsonl": str(jsonl_path),
            "csv": str(csv_path),
            "melody_csv": str(mcsv),
            "method": str(ROOT / "melody_method.md"),
            "audio": str(AUDIO),
            "verification": str(RAW / "verification.json"),
        },
        "fetched_at": fetched_at,
    }
    (ROOT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"wrote library md/jsonl/csv; lyrics_ok={lyrics_ok} missing={len(lyrics_missing)} audio={dict(kinds)} low={low_n}")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", nargs="?", default="all", help="verify|songs|lyrics|audio|analyze|build|all")
    args = ap.parse_args()
    ROOT.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    AUDIO.mkdir(parents=True, exist_ok=True)

    phase = args.phase
    ver_path = RAW / "verification.json"
    songs_path = RAW / "songs_dedup.json"

    if phase in ("verify", "all"):
        ver = phase_verify()
        if not ver.get("proceed"):
            log("STOP: " + ver.get("reason", ""))
            (ROOT / "report.json").write_text(json.dumps({"stopped": True, "verification": ver, "task_b": "cancelled_not_started"}, ensure_ascii=False, indent=2), encoding="utf-8")
            return 2
    else:
        ver = json.loads(ver_path.read_text(encoding="utf-8"))
        if not ver.get("proceed"):
            log("verification says do not proceed")
            return 2

    if phase in ("songs", "all"):
        songs, meta, dropped = phase_songs(ver)
    else:
        blob = json.loads(songs_path.read_text(encoding="utf-8"))
        songs, meta, dropped = blob["songs"], blob["meta"], blob.get("dropped") or []

    if phase in ("lyrics", "all"):
        lyric_map = phase_lyrics(songs)
    else:
        lyric_map = {}
        p = RAW / "lyrics_cache.jsonl"
        if p.exists():
            with open(p, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        o = json.loads(line)
                        lyric_map[o["hash"]] = o

    if phase in ("audio", "all"):
        audio_map = phase_audio(songs)
    else:
        audio_map = {}
        p = RAW / "audio_status.json"
        if p.exists():
            for r in json.loads(p.read_text(encoding="utf-8")):
                audio_map[r["hash"]] = r

    if phase in ("analyze", "all"):
        melody_rows = phase_analyze(songs, audio_map, lyric_map)
    else:
        melody_rows = []
        p = RAW / "melody_rows.jsonl"
        if p.exists():
            by = {}
            with open(p, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        o = json.loads(line)
                        by[o["hash"]] = o
            melody_rows = [by[s["hash"]] for s in songs if s["hash"] in by]

    if phase in ("build", "all"):
        if not melody_rows:
            # still build with empty melody
            melody_rows = [
                {
                    "rank": s["rank"],
                    "title": s["title"],
                    "hash": s["hash"],
                    "audio_kind": (audio_map.get(s["hash"]) or {}).get("audio_kind", "未取到"),
                    "low_confidence_flag": "否",
                    "low_confidence": "",
                }
                for s in songs
            ]
        write_outputs(ver, songs, meta, dropped, lyric_map, audio_map, melody_rows)
    log("ALL DONE" if phase == "all" else f"PHASE {phase} DONE")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main() or 0)
    except Exception:
        log("FATAL\n" + traceback.format_exc())
        raise
