#!/usr/bin/env python3
"""Fetch catalog, exact favorite counts, and public lyrics into a resumable staging run."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from kugou_client import Client, KugouError, grade

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo('Asia/Shanghai')


def now():
    return datetime.now(TZ).isoformat()


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')
    temp.replace(path)


def read(path):
    return json.loads(path.read_text())


def key(text):
    text = re.sub(r'[（(].*?[）)]', '', text or '')
    return re.sub(r'[^\w\u4e00-\u9fff]', '', text).casefold()


def parse_lrc(lrc, title, artist):
    """Keep lyric order and repeated lines; remove timestamps and explicit credit fields only."""
    lines = []
    credits = re.compile(r'^(?:作词|作曲|词曲|编曲|词|曲|制作人|监制|混音|录音|母带|和声|和音|吉他|贝斯|鼓|弦乐|钢琴|出品|发行|企划|统筹|原唱|演唱|配唱|推广|营销|OP|SP|OP/SP|Lyrics|Composer|Producer|Music|Arranger|Vocal|Guitar|Bass|Mixing|Mastering|Recording)[^：:]{0,100}[：:]', re.I)
    extra_credits = re.compile(r'^(?:歌名|业务支撑|特别鸣谢|联合宣推|艺人统筹|音乐总监|助理|制作|策划|音频制作|DJ|录混|音频编辑|宣发|厂牌|音乐制作人|音乐统筹|封面|编混|和声设计|人声|母带后期|视觉设计|项目|原曲|原版|音响总监|音乐混音|马头琴|打击乐|键盘|Program|合音|乐队|灯光设计|大提琴|改编|联合出品|采样自|八声录音棚|四重奏演奏|Strings|Mandolin|Drums|Recorded by|Mixed by|Master Engineer|演奏乐队|平面摄影|Composed by)[^：:]{0,100}[：:]', re.I)
    raw_lines = lrc.replace('\r', '').splitlines()
    for index, raw in enumerate(raw_lines):
        raw = raw.strip().lstrip('\ufeff')
        if re.match(r'^\[(?:ti|ar|al|by|offset|id|hash|sign|qq|total|length|la|re|ve):', raw, re.I):
            continue
        text = re.sub(r'\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\]', '', raw).strip()
        if re.fullmatch(r'[\w\s·./（）()&-]{1,60}[：:]\s*', text):
            continue
        if not text or credits.match(text) or extra_credits.match(text):
            continue
        if not lines and text == title and re.match(r'^\[00:00(?:[.:]0+)?\]', raw):
            following = [re.sub(r'\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\]', '', line).strip()
                         for line in raw_lines[index + 1:index + 4]]
            if any(credits.match(line) or extra_credits.match(line) for line in following):
                continue
        if any(mark in text for mark in ('未经著作权', '未经许可', '不得翻唱', '版权所有', '未经授权', '未经允许')):
            continue
        if not lines and (' - ' in text or '－' in text) and key(title) in key(text) and key(artist) in key(text):
            continue
        lines.append(text)
    return lines


def candidate_matches(candidate, song, artist):
    valid_artists = {artist, *[a.get('author_name') for a in song.get('authors', []) if a.get('author_name')]}
    if not any(name in (candidate.get('singer') or '') for name in valid_artists):
        return False
    wanted, returned = key(song['title']), key(candidate.get('song'))
    if not wanted or not returned or not (wanted in returned or returned in wanted):
        return False
    duration = candidate.get('duration') or 0
    expected = song.get('duration_ms') or 0
    if duration and expected and abs(duration - expected) > max(15000, expected * .2):
        return False
    return True


def direct_hash_lyric(run, song, artist):
    """Older public LRC endpoint; require embedded title/artist and plausible timing."""
    url = 'https://m.kugou.com/app/i/krc.php?' + urllib.parse.urlencode({
        'cmd': 100, 'hash': song['hash'], 'timelength': song['duration_ms']})
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://m.kugou.com/'})
    with urllib.request.urlopen(request, timeout=20) as response:
        lrc = response.read().decode('utf-8-sig')
    folder = run / 'krc_fallback'
    folder.mkdir(exist_ok=True)
    (folder / f"{song['mixsongid']}.txt").write_text(lrc)
    titles = re.findall(r'\[ti:([^\]]*)\]', lrc, re.I)
    artists = re.findall(r'\[ar:([^\]]*)\]', lrc, re.I)
    timestamps = [int(m) * 60000 + float(s) * 1000 for m, s in re.findall(r'\[(\d+):(\d+(?:\.\d+)?)\]', lrc)]
    candidate = {'song': titles[0] if titles else '', 'singer': artists[0] if artists else '', 'duration': 0}
    if not candidate_matches(candidate, song, artist):
        return None
    if not timestamps or max(timestamps) > song['duration_ms'] + 15000:
        return None
    lines = parse_lrc(lrc, song['title'], artist)
    minimum = 4 if 0 < song['duration_ms'] <= 60000 else 20
    if len(''.join(lines)) < minimum or any(p in ''.join(lines) for p in ('暂无歌词','歌词未提供','纯音乐，请欣赏')):
        return None
    return {'status':'ok', 'reason':None, 'lines':lines, 'lrc':lrc, 'candidate_id':'direct_hash',
            'candidate_song':candidate['song'], 'candidate_singer':candidate['singer'],
            'lrc_sha256':hashlib.sha256(lrc.encode()).hexdigest(),
            'source_url':'https://m.kugou.com/app/i/krc.php',
            'verification':'hash+embedded title+artist+plausible timestamps; public LRC'}


def normalize_song(raw, position):
    authors = [a.get('base', a) for a in raw.get('authors', [])]
    names = [a['author_name'] for a in authors if a.get('author_name')]
    artist = '、'.join(names) or raw.get('author_name', '')
    info = raw.get('audio_info', {})
    return {'position': position, 'mixsongid': raw['album_audio_id'],
            'audio_id': raw.get('audio_id'), 'hash': info.get('hash', '').upper(),
            'title': raw['audio_name'], 'artist': artist, 'authors': authors,
            'duration_ms': info.get('timelength', 0), 'publish_date': raw.get('publish_date'),
            'song': artist + ' - ' + raw['audio_name']}


def collect_catalog(client, run, artist_id, artist):
    identity = client.get('https://mobileservice.kugou.com/api/v3/singer/info', {'singerid': artist_id})
    if identity['data']['singername'] != artist:
        raise KugouError('歌手 id 与指定姓名不符')
    save(run / 'identity.json', identity)
    raw_songs = []
    page = 1
    page_signatures = set()
    total = None
    while True:
        obj = client.artist_page(artist_id, page, 100)
        save(run / 'catalog_pages' / f'{page:04}.json', obj)
        data = obj['data']
        rows = data.get('songs', [])
        if total is not None and total != data['total']:
            raise KugouError('分页期间目录总数变化，请重新获取一致快照')
        total = data['total']
        signature = tuple(s['album_audio_id'] for s in rows)
        if signature in page_signatures and rows:
            raise KugouError('接口重复返回同一页，停止以免误报全量')
        page_signatures.add(signature)
        raw_songs.extend(rows)
        print(f'CATALOG page={page} rows={len(rows)} collected={len(raw_songs)} total={total}', flush=True)
        if len(raw_songs) >= total or not rows:
            break
        page += 1
        time.sleep(.2)
    if len(raw_songs) != total:
        raise KugouError(f'目录不完整：{len(raw_songs)} / {total}')
    catalog = []
    seen = set()
    for index, raw in enumerate(raw_songs, 1):
        song = normalize_song(raw, index)
        if not any(str(a.get('author_id')) == str(artist_id) for a in song['authors']):
            raise KugouError('目录出现不属于目标歌手的作者记录')
        if song['mixsongid'] not in seen:
            catalog.append(song)
            seen.add(song['mixsongid'])
    save(run / 'catalog.json', catalog)
    save(run / 'catalog_summary.json', {'artist': artist, 'artist_id': artist_id,
        'fetched_at': now(), 'reported_total': total, 'raw_rows': len(raw_songs),
        'unique_mixsongids': len(catalog), 'pages': page, 'complete': True})
    return catalog


def collect_metrics(client, run, catalog):
    metrics = {}
    for start in range(0, len(catalog), 50):
        group = catalog[start:start + 50]
        stamp = now()
        try:
            raw = client.favorites([s['mixsongid'] for s in group])
            save(run / 'favorites_raw' / f'{start:04}.json', raw)
            rows = raw['data']['list']
            values = {str(r['mixsongid']): r['count'] for r in rows}
            error = None
        except Exception as exc:
            values, error = {}, f'{type(exc).__name__}: {exc}'
        for song in group:
            count = values.get(str(song['mixsongid']))
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                count = None
            metrics[str(song['mixsongid'])] = {
                'favorite_count': count, 'like_count': None, 'grade': grade(count),
                'grade_status': 'unknown' if count is None else ('graded' if grade(count) else 'below_10000'),
                'metric': 'kugou_song_favorite_count', 'observed_at': stamp,
                'endpoint': 'https://gateway.kugou.com/count/v1/audio/mget_collect',
                'status': 'ok' if count is not None else 'missing', 'error': error,
            }
        save(run / 'metrics.json', metrics)
        print(f'FAVORITES {min(start + 50, len(catalog))}/{len(catalog)}', flush=True)
        time.sleep(.2)
    return metrics


def collect_lyric(run, song, artist, refresh_missing=False):
    path = run / 'lyrics' / f"{song['mixsongid']}.json"
    if path.exists():
        cached = read(path)
        cached_valid = False
        if cached.get('status') == 'ok':
            if cached.get('candidate_id') == 'direct_hash':
                return cached
            for folder in ('lyric_search_raw', 'lyric_search_fallback_raw'):
                raw_path = run / folder / path.name
                if raw_path.exists():
                    cached_valid |= any(c['id'] == cached.get('candidate_id') and candidate_matches(c, song, artist)
                                        for c in read(raw_path).get('candidates', []))
        if cached_valid or (cached.get('status') != 'ok' and not refresh_missing):
            return cached
    client = Client(timeout=20)
    result = {'mixsongid': song['mixsongid'], 'song': song['song'], 'hash': song['hash'],
              'fetched_at': now(), 'status': 'missing', 'reason': None}
    candidates = []
    try:
        if not song['hash']:
            result['reason'] = 'catalog_has_no_hash'
            save(path, result)
            return result
        params = {'ver': '1', 'man': 'yes', 'client': 'pc', 'hash': song['hash'],
                  'keyword': song['song'], 'duration': song['duration_ms'],
                  'album_audio_id': song['mixsongid']}
        obj = client.get('https://krcs.kugou.com/search', params)
        save(run / 'lyric_search_raw' / f"{song['mixsongid']}.json", obj)
        candidates = obj.get('candidates', [])
        accepted = [c for c in candidates if candidate_matches(c, song, artist)]
        if not accepted:
            try:
                fallback = client.get('https://lyrics.kugou.com/v1/search', params)
                save(run / 'lyric_search_fallback_raw' / path.name, fallback)
                candidates += fallback.get('candidates', [])
                accepted = [c for c in candidates if candidate_matches(c, song, artist)]
            except Exception as exc:
                result['alternate_search_error'] = f'{type(exc).__name__}: {exc}'
        for candidate in accepted[:3]:
            raw = client.get('https://lyrics.kugou.com/download', {
                'ver': 1, 'client': 'pc', 'id': candidate['id'], 'accesskey': candidate['accesskey'],
                'fmt': 'lrc', 'charset': 'utf8'})
            lrc = base64.b64decode(raw.get('content') or '').decode('utf-8-sig')
            lines = parse_lrc(lrc, song['title'], artist)
            joined = ''.join(lines)
            minimum = 4 if 0 < song['duration_ms'] <= 60000 else 20
            if len(joined) < minimum or any(p in joined for p in ('暂无歌词', '歌词未提供', '纯音乐，请欣赏')):
                continue
            result.update(status='ok', reason=None, lines=lines, lrc=lrc,
                candidate_id=candidate['id'], candidate_song=candidate.get('song'),
                candidate_singer=candidate.get('singer'),
                candidate_duration_ms=candidate.get('duration'),
                lrc_sha256=hashlib.sha256(lrc.encode()).hexdigest(),
                source_url='https://lyrics.kugou.com/download',
                verification='hash+title+artist; public LRC, completeness not independently certified')
            break
        if result['status'] != 'ok':
            result['reason'] = ('no_candidates' if not candidates else
                                'candidate_identity_mismatch' if not accepted else 'empty_or_instrumental')
            try:
                direct = direct_hash_lyric(run, song, artist)
                if direct:
                    result.update(direct)
            except Exception as exc:
                result['direct_hash_error'] = f'{type(exc).__name__}: {exc}'
    except Exception as exc:
        result['status'] = 'error'
        result['reason'] = f'{type(exc).__name__}: {exc}'
    save(path, result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artist', required=True)
    parser.add_argument('--artist-id', type=int, required=True)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=5)
    parser.add_argument('--refresh-missing', action='store_true')
    args = parser.parse_args()
    args.run.mkdir(parents=True, exist_ok=True)
    client = Client()
    catalog_path = args.run / 'catalog.json'
    catalog = read(catalog_path) if catalog_path.exists() else collect_catalog(client, args.run, args.artist_id, args.artist)
    metrics = read(args.run / 'metrics.json') if (args.run / 'metrics.json').exists() else {}
    if len(metrics) != len(catalog):
        metrics = collect_metrics(client, args.run, catalog)
    outcomes = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks = [pool.submit(collect_lyric, args.run, song, args.artist, args.refresh_missing) for song in catalog]
        for task in as_completed(tasks):
            outcomes.append(task.result())
            if len(outcomes) % 25 == 0 or len(outcomes) == len(catalog):
                print('LYRICS', len(outcomes), '/', len(catalog), dict(Counter(o['status'] for o in outcomes)), flush=True)
    summary = {'artist': args.artist, 'artist_id': args.artist_id, 'finished_at': now(),
        'catalog_records': len(catalog), 'lyrics': dict(Counter(o['status'] for o in outcomes)),
        'missing_reasons': dict(Counter(o['reason'] for o in outcomes if o['reason'])),
        'favorites_available': sum(m['status'] == 'ok' for m in metrics.values()),
        'grades_catalog': dict(Counter(m['grade'] or m['grade_status'] for m in metrics.values()))}
    save(args.run / 'summary.json', summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
