#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Re-fetch 酷狗TOP500 (rankid 8888) from official public pages/endpoints, no login."""
from __future__ import annotations

import csv
import html as htmlmod
import json
import re
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
OUT_DIR = Path("/workspace/leon")
WORK = Path("/workspace/leon/_task_work/top500_20261116")
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
API_URL = "https://mobileservice.kugou.com/api/v3/rank/song"
HTML_TMPL = "https://www.kugou.com/yy/rank/home/{page}-8888.html?from=rank"


def now_sh() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def log(msg: str) -> None:
    print(msg, flush=True)


def http_get(url: str, params: dict | None = None, referer: str = "https://www.kugou.com/") -> tuple[int, bytes, str]:
    if params:
        from urllib.parse import urlencode
        url = url + ("&" if "?" in url else "?") + urlencode(params)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Referer": referer,
            "Accept": "application/json,text/html,text/javascript,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    )
    last_err = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.status, r.read(), r.geturl()
        except Exception as e:
            last_err = e
            time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"GET failed {url}: {last_err}")


def strip_kugou_wrap(text: str) -> str:
    text = re.sub(r"<!--KG_TAG_RES_START-->", "", text)
    text = re.sub(r"<!--KG_TAG_RES_END-->", "", text)
    return text.strip()


def fmt_duration(seconds) -> str:
    try:
        sec = int(seconds)
    except (TypeError, ValueError):
        return ""
    if sec <= 0:
        return ""
    m, s = divmod(sec, 60)
    return f"{m}:{s:02d}"


def fetch_api() -> tuple[list[dict], dict]:
    status, raw, final = http_get(
        API_URL,
        params={
            "rankid": 8888,
            "page": 1,
            "pagesize": 500,
            "area_code": 1,
            "plat": 0,
            "version": 9108,
        },
        referer="https://www.kugou.com/",
    )
    text = strip_kugou_wrap(raw.decode("utf-8", errors="replace"))
    payload = json.loads(text)
    info = (payload.get("data") or {}).get("info") or []
    total = (payload.get("data") or {}).get("total")
    log(f"API {final} status={status} bytes={len(raw)} count={len(info)} total={total}")
    if len(info) != 500:
        raise RuntimeError(f"酷狗接口未返回完整 500 首，实际 {len(info)}，total={total}")
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "kugou_top500_api.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    rows = []
    for i, item in enumerate(info, start=1):
        authors = item.get("authors") or []
        names = [a.get("author_name", "").strip() for a in authors if a.get("author_name")]
        artist = "、".join(names)
        if not artist:
            fn = item.get("filename") or ""
            if " - " in fn:
                artist = fn.split(" - ", 1)[0].strip()
        song = (item.get("songname") or "").strip()
        if not song and " - " in (item.get("filename") or ""):
            song = item["filename"].split(" - ", 1)[1].strip()
        rows.append({
            "rank": i,
            "song": song,
            "artist": artist,
            "hash": (item.get("hash") or "").strip().upper(),
            "duration": fmt_duration(item.get("duration")),
            "album_audio_id": item.get("album_audio_id") or "",
            "publish_date": item.get("rank_id_publish_date") or item.get("addtime") or "",
            "filename": item.get("filename") or "",
            "sort": item.get("sort"),
            "last_sort": item.get("last_sort"),
        })
    return rows, payload


def parse_html_page(text: str) -> list[dict]:
    rows = []
    # each <li ... title="artist - song" ... data-eid="xxx"> ... duration
    blocks = re.findall(
        r'<li[^>]*title="([^"]+)"[^>]*data-eid="([^"]+)"[^>]*>'
        r'(.*?)(?=</li>)',
        text,
        flags=re.S,
    )
    for title, eid, body in blocks:
        title = htmlmod.unescape(title).strip()
        if " - " in title:
            artist, song = title.split(" - ", 1)
        else:
            artist, song = "", title
        num_m = re.search(r'<strong>(\d+)</strong>|<span class="pc_temp_num">\s*(\d+)\s*</span>', body)
        rank = None
        if num_m:
            rank = int(num_m.group(1) or num_m.group(2))
        dur_m = re.search(r'<span class="pc_temp_time">\s*([0-9]+:[0-9]{2})\s*</span>', body)
        duration = dur_m.group(1) if dur_m else ""
        href_m = re.search(r'href="(https://www\.kugou\.com/mixsong/[^"]+)"', body)
        url = href_m.group(1) if href_m else f"https://www.kugou.com/mixsong/{eid}.html"
        rows.append({
            "rank": rank,
            "song": song.strip(),
            "artist": artist.strip(),
            "eid": eid.strip(),
            "duration": duration,
            "source_url": url,
        })
    return rows


def fetch_html() -> list[dict]:
    all_rows: list[dict] = []
    for page in range(1, 31):
        url = HTML_TMPL.format(page=page)
        status, raw, final = http_get(url, referer="https://www.kugou.com/yy/rank/home/1-8888.html")
        text = raw.decode("utf-8", errors="replace")
        (WORK / f"rank_page_{page:02d}.html").write_text(text, encoding="utf-8")
        rows = parse_html_page(text)
        log(f"HTML page {page} status={status} songs={len(rows)} url={final}")
        if not rows:
            break
        all_rows.extend(rows)
        if len(rows) < 16 and page > 1:
            break
        time.sleep(0.25)
    if len(all_rows) != 500:
        raise RuntimeError(f"酷狗公开榜单页未解析到 500 首，实际 {len(all_rows)}")
    # fill rank by order if missing
    for i, r in enumerate(all_rows, start=1):
        if r["rank"] is None:
            r["rank"] = i
        elif r["rank"] != i:
            log(f"WARN HTML rank field {r['rank']} != list order {i} for {r['artist']} - {r['song']}")
    return all_rows


def merge(api_rows: list[dict], html_rows: list[dict], fetched_at: str) -> list[dict]:
    if len(api_rows) != len(html_rows):
        raise RuntimeError(f"接口与公开页数量不一致: api={len(api_rows)} html={len(html_rows)}")
    merged = []
    mismatches = []
    for a, h in zip(api_rows, html_rows):
        # normalize for compare: song titles should match; artist punctuation may differ
        if a["song"].strip() != h["song"].strip():
            mismatches.append((a["rank"], a["song"], h["song"], a["artist"], h["artist"]))
        duration = a["duration"] or h["duration"]
        if a["duration"] and h["duration"] and a["duration"] != h["duration"]:
            log(f"WARN duration mismatch rank={a['rank']} api={a['duration']} html={h['duration']} {a['song']}")
        merged.append({
            "rank": a["rank"],
            "song": a["song"] or h["song"],
            "artist": a["artist"] or h["artist"],
            "hash": a["hash"],
            "duration": duration,
            "source_url": h["source_url"],
            "fetched_at": fetched_at,
            "publish_date": a["publish_date"],
            "eid": h["eid"],
            "last_sort": a.get("last_sort"),
        })
    if mismatches:
        log(f"ERROR title mismatches: {len(mismatches)}")
        for m in mismatches[:15]:
            log(f"  rank={m[0]} api=[{m[1]}] html=[{m[2]}] artists api={m[3]} html={m[4]}")
        raise RuntimeError("接口与公开页歌名对不齐，停止写入，以免污染快照")
    missing_hash = [r for r in merged if not re.fullmatch(r"[0-9A-F]{32}", r["hash"] or "")]
    if missing_hash:
        raise RuntimeError(f"{len(missing_hash)} 首缺少有效 hash，例如 rank={missing_hash[0]['rank']}")
    missing_url = [r for r in merged if "mixsong" not in (r["source_url"] or "")]
    if missing_url:
        raise RuntimeError(f"{len(missing_url)} 首缺少 mixsong 链接")
    return merged


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = ["rank", "song", "artist", "hash", "duration", "source_url", "fetched_at"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in fields})
    log(f"wrote {path} ({len(rows)} rows)")


def norm_key(song: str, artist: str) -> tuple[str, str]:
    def n(s: str) -> str:
        s = (s or "").strip().lower()
        s = re.sub(r"\s+", "", s)
        s = s.replace("，", ",").replace("、", ",").replace("/", ",")
        return s
    return n(song), n(artist)


def load_prev(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    fetched_at = now_sh()
    today = datetime.now(TZ).strftime("%Y%m%d")
    log(f"fetch start {fetched_at}")
    api_rows, payload = fetch_api()
    publish = api_rows[0].get("publish_date") if api_rows else ""
    log(f"rank_id_publish_date={publish}")
    html_rows = fetch_html()
    merged = merge(api_rows, html_rows, fetched_at)

    dated = OUT_DIR / f"kugou_top500_{today}.csv"
    current = OUT_DIR / "kugou_top500.csv"
    write_csv(dated, merged)
    write_csv(current, merged)
    extra = [{
        "rank": r["rank"],
        "song": r["song"],
        "artist": r["artist"],
        "hash": r["hash"],
        "duration": r["duration"],
        "source_url": r["source_url"],
        "fetched_at": r["fetched_at"],
        "publish_date": r["publish_date"],
        "eid": r["eid"],
        "last_sort": r.get("last_sort") or "",
    } for r in merged]
    with (WORK / "today_full.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(extra[0].keys()))
        w.writeheader()
        w.writerows(extra)

    prev_path = OUT_DIR / "kugou_top500_20261114.csv"
    if not prev_path.exists():
        # fallback: any older dated snapshot
        dated_files = sorted(OUT_DIR.glob("kugou_top500_[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9].csv"))
        dated_files = [p for p in dated_files if p.name != dated.name]
        prev_path = dated_files[-1] if dated_files else None
    if not prev_path or not prev_path.exists():
        log("No previous snapshot found")
        new_songs = merged
        gone = []
        same = 0
    else:
        prev = load_prev(prev_path)
        prev_hash = {r["hash"].strip().upper() for r in prev}
        prev_keys = {norm_key(r["song"], r["artist"]) for r in prev}
        prev_map = {norm_key(r["song"], r["artist"]): r for r in prev}
        new_songs = []
        same = 0
        for r in merged:
            k = norm_key(r["song"], r["artist"])
            if r["hash"] in prev_hash or k in prev_keys:
                same += 1
            else:
                new_songs.append(r)
        gone = []
        today_keys = {norm_key(r["song"], r["artist"]) for r in merged}
        today_hash = {r["hash"] for r in merged}
        for r in prev:
            k = norm_key(r["song"], r["artist"])
            if r["hash"].strip().upper() not in today_hash and k not in today_keys:
                gone.append(r)
        log(f"previous snapshot: {prev_path} ({len(prev)} rows)")

    sel_path = OUT_DIR / "zhongxiacheng_selection.csv"
    selected = list(csv.DictReader(sel_path.open(encoding="utf-8-sig")))
    sel_keys = {norm_key(r["title"], r["singer"]) for r in selected}

    report = {
        "fetched_at": fetched_at,
        "publish_date": publish,
        "today_count": len(merged),
        "same_as_prev": same,
        "new_count": len(new_songs),
        "left_count": len(gone),
        "new_songs": [
            {
                "rank": r["rank"],
                "song": r["song"],
                "artist": r["artist"],
                "hash": r["hash"],
                "duration": r["duration"],
                "source_url": r["source_url"],
                "already_in_selection": norm_key(r["song"], r["artist"]) in sel_keys,
            }
            for r in new_songs
        ],
        "left_songs": [
            {"rank": r["rank"], "song": r["song"], "artist": r["artist"], "hash": r["hash"]}
            for r in gone
        ],
        "top5": [{"rank": r["rank"], "song": r["song"], "artist": r["artist"]} for r in merged[:5]],
    }
    (WORK / "diff_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log(f"DIFF new={len(new_songs)} left={len(gone)} stayed={same}")
    for r in new_songs:
        flag = " [already in selection]" if norm_key(r["song"], r["artist"]) in sel_keys else ""
        log(f"  NEW #{r['rank']} {r['artist']} - {r['song']}{flag}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(f"FETCH FAILED: {type(e).__name__}: {e}")
        (WORK / "fetch_error.txt").write_text(f"{type(e).__name__}: {e}\n", encoding="utf-8")
        sys.exit(1)
