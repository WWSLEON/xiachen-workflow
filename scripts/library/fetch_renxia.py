#!/usr/bin/env python3
"""任夏 歌词抓取（复用 cangsang pipeline 的接口与解析口径，只做歌词）。"""
import sys, json, re, csv, time, urllib.parse
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock
sys.path.insert(0, '/workspace/leon/cangsang_xiaojie_jie/scripts')
import pipeline as P
import opencc
T2S = opencc.OpenCC('t2s')
ROOT = Path('/workspace/leon/renxia'); RAW = ROOT / 'raw'; LRC = ROOT / 'lrc'
P.ROOT = ROOT; P.RAW = RAW
P.TARGET_NAME = '任夏'
P.HEADER_ARTIST_RE = re.compile(r"[-–—][^\n]{0,40}任夏(?:\s*[|｜、/,].*)?\s*$")
SID = 859630
VER_WORDS = r"(DJ[\w\s]*版?|[Ll]ive|LIVE|直播|现场|伴奏|纯音乐|片段|女版|男版|对唱版?|合唱版?|烟嗓版?|慢摇版?|加快版?|降调版?|升调版?|0\.\d+x|\d\.\d+x|Remix|remix|抖音版|完整版|正式版|热搜版|治愈版|伤感版|催泪版|版)$"

def norm(s):
    s = T2S.convert(s or '').casefold()
    s = re.sub(r"[\(（\[【《<][^\)）\]】》>]*[\)）\]】》>]", "", s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"[^\w\u4e00-\u9fff]", "", s)
    return s

def base_title(t):
    t = re.sub(r"[\(（\[【][^\)）\]】]*[\)）\]】]", "", t or "")
    t = re.split(r"\s+[-–—]\s+", t)[0]
    t = t.strip()
    prev = None
    while prev != t:
        prev = t
        t = re.sub(r"[\s\-_·]*" + VER_WORDS, "", t).strip()
    return t or (t_orig := t)

def is_instrumental(title):
    return bool(re.search(r"(伴奏|纯音乐|[Ii]nstrumental|消音|BGM)", title))

def main():
    RAW.mkdir(parents=True, exist_ok=True); LRC.mkdir(exist_ok=True)
    items, total = P.fetch_singer_songs(SID, 100000)
    (RAW / 'songs_raw.json').write_text(json.dumps({'total': total, 'items': items}, ensure_ascii=False), encoding='utf-8')
    P.log(f'catalog total={total} fetched={len(items)}')
    songs = []
    seen_hash = set()
    for i, it in enumerate(items, 1):
        h = (it.get('hash') or '').strip().upper()
        title, artist = P.parse_title_artist(it.get('filename') or '', '任夏')
        rec = {'raw_rank': i, 'title': title, 'singer': artist, 'hash': h,
               'duration_sec': it.get('duration') or 0, 'album': (it.get('album_name') or '').strip(),
               'album_audio_id': it.get('album_audio_id') or '', 'publish_date': it.get('publish_date') or '',
               'filename': it.get('filename') or '', 'version': P.version_of(title),
               'base': base_title(title), 'source_url': f'https://www.kugou.com/song/#hash={h}'}
        rec['key'] = norm(rec['base'])
        rec['dup_hash'] = h in seen_hash
        seen_hash.add(h)
        songs.append(rec)
    (RAW / 'songs_all.json').write_text(json.dumps(songs, ensure_ascii=False, indent=0), encoding='utf-8')
    # lyrics for every non-instrumental entry (to pick the most complete version)
    cache_p = RAW / 'lyrics_cache.jsonl'
    cache = {}
    if cache_p.exists():
        for ln in cache_p.read_text(encoding='utf-8').splitlines():
            if ln.strip():
                o = json.loads(ln); cache[o['hash']] = o
    todo = [s for s in songs if not s['dup_hash'] and not is_instrumental(s['title']) and s['hash'] not in cache]
    P.log(f'lyrics pending {len(todo)} cache {len(cache)}')
    lock = Lock(); done = 0
    def work(s):
        r = P.fetch_one_lyric({**s, 'rank': s['raw_rank']})
        with lock:
            with open(cache_p, 'a', encoding='utf-8') as f:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
        return r
    with ThreadPoolExecutor(8) as ex:
        for fut in as_completed([ex.submit(work, s) for s in todo]):
            r = fut.result(); cache[r['hash']] = r; done += 1
            if done % 100 == 0: P.log(f'lyrics {done}/{len(todo)}')
    P.log('lyrics fetched')

if __name__ == '__main__':
    main()
