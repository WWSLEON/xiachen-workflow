"""Ingest classified chart recordings using explicit, scoped lyric sources and the shared master."""
from __future__ import annotations

import argparse
import base64
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import unicodedata
import urllib.request
import urllib.error
import urllib.parse
import time
from zoneinfo import ZoneInfo

from kugou_collect import parse_lrc, read, save, direct_hash_lyric
from kugou_client import Client, KugouError
from kugou_merge import build_increment, merge_catalog, normalized_name

ROOT = Path(__file__).resolve().parents[1]
SOURCE = '酷狗每日下沉榜单'
FIELDS = 'mixsongid hash title artist duration_ms chart_id chart_name period rank snapshot'.split()
COMPLETE = ('added', 'existing')
PUBLIC_SOURCE = {
    'provider': '酷狗', 'basis': '本项目指定的公开酷狗榜单取词及本机已有快照',
    'rights_holder_license_verified': False,
}


# Labels seen in chart LRCs. Do not remove arbitrary colon-containing dialogue.
EXTRA_CREDITS = re.compile(
    r'^\s*(?:版权(?:商务|运营|代理|管理|归属)|艺人团队|宣传(?:统筹|推广)?|执行制作|合声|联合推广|'
    r'笛子|琵琶|后期|A&R|[【（(]?本作品声明|音乐推广|总监制|商务统筹|总统筹)'
    r'(?:\s*[A-Za-z &/-]+)?\s*[：:]', re.I)


def normalized(text):
    return normalized_name(unicodedata.normalize('NFKC', text))


def person_set(artist):
    return {normalized(x) for x in re.split(r'[、,，/]|\s+&\s+', artist) if x.strip()}


def same_title_artist(first, second):
    return (normalized(first['title']) == normalized(second['title']) and
            person_set(first['artist']) == person_set(second['artist']))


def same_recording(first, second):
    if str(first.get('mixsongid')) != str(second.get('mixsongid')) or not same_title_artist(first, second):
        return False
    a, b = first.get('hash') or '', second.get('hash') or ''
    if a and b and a.upper() != b.upper():
        return False
    first_ms, second_ms = int(first.get('duration_ms') or 0), int(second.get('duration_ms') or 0)
    if first_ms and second_ms and abs(first_ms - second_ms) > 3000:
        return False
    return bool((a and b) or (first_ms and second_ms))


def configure_ca(root):
    cert = root / 'local_data/runtime/mac-ca.pem'
    if cert.is_file():
        os.environ.setdefault('SSL_CERT_FILE', str(cert))


def as_candidate(raw):
    row = {k: raw.get(k) for k in FIELDS}
    for key in ('mixsongid', 'chart_id', 'rank'):
        value = str(row[key])
        if not value.isascii() or not value.isdigit() or int(value) < 1:
            raise ValueError('无效候选字段 ' + key)
        row[key] = int(value)
    for key in ('artist', 'title', 'chart_name', 'snapshot'):
        if not isinstance(row[key], str) or not row[key].strip():
            raise ValueError('缺少候选字段 ' + key)
    if row['period'] is None or not str(row['period']).strip():
        raise ValueError('缺少榜期 period')
    row['period'] = str(row['period'])
    row['duration_ms'] = int(row['duration_ms'] or 0)
    row['hash'] = str(row['hash'] or '').upper()
    if row['duration_ms'] < 0 or (row['hash'] and not re.fullmatch(r'[0-9A-F]{32}', row['hash'])):
        raise ValueError('无效录音时长或哈希')
    return row


def rights_ok(rights):
    return (isinstance(rights, dict) and all(isinstance(rights.get(k), str) and rights[k].strip()
            for k in ('provider', 'evidence')) and rights.get('allow_library_storage') is True
            and rights.get('allow_creative_reference') is True)


def matches_scope(provider, row):
    ids = provider.get('recording_ids', [])
    artists = {normalized(x) for x in provider.get('artists', [])}
    return (provider.get('all_recordings') is True or str(row['mixsongid']) in set(map(str, ids))
            or (bool(artists) and person_set(row['artist']) <= artists))


def work_title(title):
    # Remove release/version descriptors only, retain meaningful parenthesized title words.
    title = re.sub(r'\s*\[酷狗ID:\d+\]$', '', unicodedata.normalize('NFKC', title))
    while True:
        shortened = re.sub(r'\s*\([^()]*(?:版|现场|片段|伴奏|翻唱|DJ|remix|cover|live|demo|acoustic)[^()]*\)\s*$',
                           '', title, flags=re.I)
        if shortened == title:
            return normalized(title)
        title = shortened


def body_key(lines):
    return tuple(''.join(c.casefold() for c in unicodedata.normalize('NFKC', line)
                         if not c.isspace() and not unicodedata.category(c).startswith('P')) for line in lines)


def body_hash(lines):
    return hashlib.sha256('\n'.join(lines).encode()).hexdigest()


def assess(row, payload, rights, source_ref):
    if rights is not PUBLIC_SOURCE and not rights_ok(rights):
        return {'status': 'pending_source', 'reason': '来源未声明可保存全文及用于本项目创作'}
    if not same_recording(row, payload):
        return {'status': 'identity_conflict', 'reason': '录音 ID、版本、歌手、哈希或时长无法对应'}
    raw = payload.get('lrc')
    if not raw:
        lines = payload.get('lines') or []
        if not isinstance(lines, list) or not all(isinstance(s, str) for s in lines):
            raise ValueError('来源正文格式无效')
        raw = '\n'.join(lines)
    if not isinstance(raw, str):
        raise ValueError('来源 LRC 格式无效')
    lines = [line for line in parse_lrc(raw, row['title'], row['artist'])
             if not EXTRA_CREDITS.match(line)]
    joined = ''.join(lines)
    if (len(joined) < (4 if 0 < row['duration_ms'] <= 60000 else 20) or
            any(s in joined for s in ('暂无歌词', '歌词未提供', '纯音乐，请欣赏', '纯音乐，请您欣赏')) or
            re.fullmatch(r"(?:this(?:track|song)(?:contains|has|is))?(?:nolyrics|withoutlyrics|instrumental)[.!。]*",
                         re.sub(r'\s', '', joined).casefold()) or
            re.fullmatch(r"(?:lyrics(?:are)?(?:notavailable|unavailable)|纯伴奏|纯音乐|暂无歌词)[.!。]*",
                         re.sub(r'\s', '', joined).casefold())):
        return {'status': 'missing_lyrics', 'reason': '正文缺失、占位或不足以核实'}
    return {'status': 'ok', 'lines': lines, 'body_sha256': body_hash(lines),
            'rights': dict(rights),
            'source_ref': source_ref, 'reason': ''}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_kugou(row, run):
    """One documented candidate search, then one matched download; propagate service denials."""
    rid = str(row['mixsongid'])
    hit = run / 'lyrics' / (rid + '.json')
    if hit.is_file():
        data = read(hit)
        if (data.get('status') == 'ok' or (data.get('status') == 'missing' and data.get('hash_lookup') and
                time.time() - hit.stat().st_mtime < 20 * 3600)):
            return data
    client = Client(timeout=12)
    resp = client.get('https://krcs.kugou.com/search', {
        'ver': 1, 'man': 'yes', 'client': 'pc', 'hash': row['hash'], 'album_audio_id': rid,
        'keyword': row['artist'] + ' - ' + row['title'], 'duration': row['duration_ms']})
    if resp.get('status') not in (1, 200) or resp.get('errcode') not in (None, 0, 200):
        raise KugouError('酷狗未准许候选查询')
    chosen = None
    for c in resp.get('candidates') or []:
        identity = dict(row, artist=c.get('singer') or '', title=c.get('song') or '',
                        duration_ms=c.get('duration') or 0, hash=c.get('hash') or '')
        if same_recording(row, identity) and c.get('accesskey') and c.get('id'):
            chosen = c
            break
    if chosen is None:
        run.mkdir(parents=True, exist_ok=True)
        catalog = dict(row, song=row['artist'] + ' - ' + row['title'],
                       authors=[{'author_name': a} for a in re.split(r'[、,，]', row['artist'])])
        direct = direct_hash_lyric(run, catalog, row['artist'])
        if direct and same_title_artist(row, {'title': direct['candidate_song'], 'artist': direct['candidate_singer']}):
            data = dict(direct, mixsongid=row['mixsongid'], hash=row['hash'])
        else:
            data = {'status': 'missing', 'reason': '候选和音频哈希 LRC 均未匹配到同一署名及版本',
                    'mixsongid': row['mixsongid'], 'hash': row['hash'], 'hash_lookup': True}
        store_response(hit, data)
        return data
    endpoint = 'https://lyrics.kugou.com/download'
    raw = client.get(endpoint, {'ver': 1, 'client': 'pc', 'id': chosen['id'],
                              'accesskey': chosen['accesskey'], 'fmt': 'lrc', 'charset': 'utf8'})
    if raw.get('status') not in (1, 200) or not raw.get('content'):
        return {'status': 'missing', 'reason': '酷狗未返回可用正文'}
    lrc = base64.b64decode(raw['content'], validate=True).decode('utf-8-sig')
    data = dict(mixsongid=row['mixsongid'], hash=row['hash'], candidate_singer=chosen['singer'],
                candidate_song=chosen['song'], candidate_duration_ms=chosen['duration'],
                candidate_id=chosen['id'], lrc=lrc, lrc_sha256=hashlib.sha256(lrc.encode()).hexdigest(),
                status='ok', source_url=endpoint)
    store_response(hit, data)
    return data


def store_response(hit, data):
    # Independent workers may resolve the same recording; only publish a complete file.
    hit.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=hit.parent, encoding='utf-8', delete=False) as f:
        json.dump(data, f, ensure_ascii=False)
        temp = Path(f.name)
    try:
        os.replace(temp, hit)
    finally:
        temp.unlink(missing_ok=True)


def snapshot_providers(root, runtime, online):
    sources = []
    for catalog in sorted((root / 'data/kugou_runs').glob('*/catalog.json')):
        sources.append(dict(kind='kugou_cache', run=str(catalog.parent), rights=PUBLIC_SOURCE))
    sources.append(dict(kind='kugou_preview', run=str(runtime / 'kugou-preview'), rights=PUBLIC_SOURCE))
    if online:
        sources.append(dict(kind='kugou_client', run=str(runtime / 'kugou-preview'), rights=PUBLIC_SOURCE))
    return sources


def load_provider(provider, row, runtime, source_dir):
    kind, rid = provider['kind'], str(row['mixsongid'])
    rights = provider['rights']
    if kind == 'https_json':
        url = provider['url_template'].replace('{mixsongid}', rid)
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError('授权正文端点必须是 HTTPS，不在 URL 放凭证')
        headers = {'Accept': 'application/json'}
        if provider.get('token_env'):
            token = os.environ.get(provider['token_env'])
            if not token:
                raise ValueError('授权来源缺少配置的环境变量')
            headers['Authorization'] = 'Bearer ' + token
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=20) as resp:
            raw = resp.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError('来源返回的数据超出单首限制')
        return assess(row, json.loads(raw), rights, parsed._replace(query='', fragment='').geturl())
    if kind not in ('kugou_cache', 'kugou_preview', 'kugou_client'):
        raise ValueError('未知来源种类 ' + str(kind))
    if kind in ('kugou_cache', 'kugou_preview'):
        run = source_dir / provider['run']
        data_path = run / 'lyrics' / (rid + '.json')
        if not data_path.is_file():
            raise FileNotFoundError('批次无对应录音歌词')
        if kind == 'kugou_cache':
            catalog = next((s for s in read(run / 'catalog.json') if str(s['mixsongid']) == rid), None)
            if not catalog or not same_recording(row, catalog):
                return {'status': 'identity_conflict', 'reason': '批次目录与榜单录音不符'}
        data = read(data_path)
    else:
        if not row['hash'] or row['duration_ms'] <= 0:
            return {'status': 'identity_conflict', 'reason': '酷狗取词需录音哈希与时长'}
        run = Path(provider.get('run') or runtime / 'kugou-preview')
        data = fetch_kugou(row, run)
    if data.get('status') != 'ok':
        return {'status': 'source_error' if data.get('status') == 'error' else 'missing_lyrics',
                'reason': data.get('reason') or '授权来源未返回正文'}
    lrc = data.get('lrc') or ''
    if not data.get('lrc_sha256') or hashlib.sha256(lrc.encode()).hexdigest() != data['lrc_sha256']:
        return {'status': 'identity_conflict', 'reason': '缺少可核对的原始 LRC 或正文哈希不符'}
    source_url = data.get('source_url') or ''
    title = data.get('candidate_song') or next(iter(re.findall(r'\[ti:([^\]]+)\]', lrc, re.I)), '')
    artist = data.get('candidate_singer') or next(iter(re.findall(r'\[ar:([^\]]+)\]', lrc, re.I)), '')
    payload = {'artist': artist, 'title': title, 'duration_ms': data.get('candidate_duration_ms'),
               'hash': data.get('hash'), 'mixsongid': data.get('mixsongid'), 'lrc': lrc}
    checked = assess(row, payload, rights, source_url or str(run / 'lyrics' / (rid + '.json')))
    if checked['status'] == 'ok':
        checked['recording_evidence'] = {
            'candidate_id': data.get('candidate_id'), 'duration_ms': data.get('candidate_duration_ms'),
            'lrc_sha256': data['lrc_sha256'], 'raw_record': str(run / 'lyrics' / (rid + '.json'))}
    return checked


def get_lyric(row, source_dir, providers, runtime):
    record = source_dir / (str(row['mixsongid']) + '.json')
    found = {'status': 'pending_source', 'reason': '尚无覆盖该录音及项目用途的已授权歌词来源'}
    if record.is_file():
        try:
            data = read(record)
            found = assess(row, data, data.get('rights'), str(record))
            if found['status'] == 'ok':
                return found
        except (ValueError, TypeError, OSError, KeyError) as exc:
            found = {'status': 'source_error', 'reason': '本机正文记录无法解析：' + type(exc).__name__}
    for provider in providers:
        if provider.get('rights') is not PUBLIC_SOURCE and (not rights_ok(provider.get('rights')) or not matches_scope(provider, row)):
            continue
        try:
            found = load_provider(provider, row, runtime, source_dir)
            if found['status'] == 'ok':
                return found
        except FileNotFoundError:
            continue
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403, 429):
                return {'status': 'source_error', 'reason': '正文服务限制访问：HTTP ' + str(exc.code)}
            status = 'missing_lyrics' if exc.code == 404 else 'source_error'
            found = {'status': status, 'reason': '授权源未返回可用正文（' + type(exc).__name__ + '）'}
        except KugouError:
            return {'status': 'source_error', 'reason': '酷狗拒绝响应或需要验证，已停止本次取词'}
        except (ValueError, KeyError, OSError, TypeError) as exc:
            found = {'status': 'source_error', 'reason': '来源读取或解析失败（' + type(exc).__name__ + '）'}
    return found


def make_index(existing):
    groups = defaultdict(list)
    ids = defaultdict(set)
    for r in existing:
        pair = r['source'], r['song']
        groups[pair].append(r['text'])
        if r.get('kugou_mixsongid'):
            ids[str(r['kugou_mixsongid'])].add((pair, (r.get('kugou_hash') or '').upper()))
    names = defaultdict(list)
    for pair in groups:
        label = re.sub(r'\s*\[酷狗ID:\d+\]$', '', pair[1])
        artist, sep, title = label.partition(' - ')
        if sep:
            names[(frozenset(person_set(artist)), normalized(title))].append(pair)
    return groups, ids, names


def lookup(row, index, known):
    groups, ids, names = index
    rid = str(row['mixsongid'])
    pairs = names.get((frozenset(person_set(row['artist'])), normalized(row['title'])), [])
    for pair, filehash in ids.get(rid, set()):
        if pair in pairs and not (filehash and row['hash'] and filehash != row['hash']):
            return {'status': 'existing', 'reason': '主库录音 ID 和歌手版本已匹配',
                    'library_source': pair[0], 'library_song': pair[1], 'body_sha256': body_hash(groups[pair])}
    prev = known.get(rid)
    if prev and same_recording(row, prev):
        pair = prev['library_source'], prev['library_song']
        if pair in groups and work_title(pair[1].partition(' - ')[2]) == work_title(row['title']) and (
                prev.get('library_body_sha256', prev.get('body_sha256')) == body_hash(groups[pair])):
            return {**{k: prev[k] for k in ('library_source','library_song','body_sha256',
                    'library_body_sha256','source_ref','recording_evidence','rights') if k in prev},
                    'status': 'existing', 'reason': '已核录音映射与当前主库正文一致'}
    if rid in ids:
        return {'status': 'identity_conflict', 'reason': '主库相同录音 ID 的哈希或歌手版本不同'}
    return None


def ledger_entries(runtime, pending_only=False):
    path = runtime / 'ledger.sqlite'
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='observations'").fetchone():
            return []
        sql = 'SELECT payload FROM observations'
        if pending_only:
            sql += " WHERE status NOT IN ('added', 'existing')"
        return [json.loads(r[0]) for r in db.execute(sql)]


def pending(root=ROOT):
    return [{k: r[k] for k in FIELDS} for r in ledger_entries(Path(root) / 'local_data/chart_lyrics', True)]


def remember(runtime, rows):
    with closing(sqlite3.connect(runtime / 'ledger.sqlite', timeout=30)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS observations(chart_id INTEGER, period TEXT, mixsongid INTEGER,
                  status TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(chart_id,period,mixsongid))''')
        db.executemany('''INSERT INTO observations VALUES(?,?,?,?,?) ON CONFLICT(chart_id,period,mixsongid)
                          DO UPDATE SET status=excluded.status, payload=excluded.payload''', [
            (r['chart_id'], r['period'], r['mixsongid'], r['status'], json.dumps(r, ensure_ascii=False)) for r in rows])


@lru_cache(maxsize=2)
def _review_index(master, fingerprint):
    with master.open() as stream:
        return make_index(map(json.loads, stream))


def review_material(root, candidate, *, source_dir=None, fetch=False):
    """Read text for classification; optional public retrieval writes only a recording cache."""
    root = Path(root).resolve()
    configure_ca(root)
    row = as_candidate(candidate)
    runtime = root / 'local_data/chart_lyrics'
    source_dir = Path(source_dir).resolve() if source_dir else runtime / 'authorized'
    master = root / 'data/library/zhongxiacheng_lyrics_library.jsonl'
    stat = master.stat()
    index = _review_index(master, (stat.st_ino, stat.st_size, stat.st_mtime_ns))
    prior = lookup(row, index, {})
    if prior:
        if prior['status'] != 'existing':
            return prior
        pair = prior['library_source'], prior['library_song']
        return {'status': 'ok', 'lines': index[0][pair], 'source_ref': str(master),
                'library_source': pair[0], 'library_song': pair[1], 'evidence': prior['reason']}
    config = source_dir / 'sources.json'
    providers = read(config)['providers'] if config.exists() else []
    if not fetch:
        providers = [p for p in providers if p.get('kind') == 'kugou_cache']
    found = get_lyric(row, source_dir, providers + snapshot_providers(root, runtime, fetch), runtime)
    if found['status'] == 'ok':
        found['evidence'] = found['rights'].get('evidence') or found['rights'].get('basis')
    return found


def ingest(root, candidates, *, write=False, source_dir=None, fetch=True):
    root = Path(root).resolve()
    configure_ca(root)
    runtime = root / 'local_data/chart_lyrics'
    source_dir = Path(source_dir).resolve() if source_dir else runtime / 'authorized'
    rows = [as_candidate(r) for r in candidates]
    if not rows:
        return {'results': [], 'added_songs': 0, 'added_lines': 0, 'written': False}
    grouped = defaultdict(list)
    for row in rows:
        grouped[str(row['mixsongid'])].append(row)
    known = {str(r['mixsongid']): r for r in ledger_entries(runtime) if r['status'] in COMPLETE}
    config = source_dir / 'sources.json'
    providers = read(config)['providers'] if config.exists() else []
    if not fetch:
        providers = [p for p in providers if p.get('kind') == 'kugou_cache']
    providers += snapshot_providers(root, runtime, fetch)
    master = root / 'data/library/zhongxiacheng_lyrics_library.jsonl'
    with master.open() as stream:
        index = make_index(map(json.loads, stream))
    bodies = {}
    with tempfile.TemporaryDirectory(prefix='chart-lyric-preview-') as tmp:
        for rid, occurrences in grouped.items():
            first = occurrences[0]
            if any(not same_recording(first, row) for row in occurrences[1:]):
                bodies[rid] = {'status': 'identity_conflict', 'reason': '两条榜单记录的录音信息矛盾'}
            elif lookup(first, index, known) is None:
                bodies[rid] = get_lyric(first, source_dir, providers, runtime if write else Path(tmp))
        outcomes = {}

        def build(existing, catalog, lyrics, metrics, source):
            index = make_index(existing)
            groups, ids, names = index
            used_names = {normalized_name(song) for _, song in groups}
            by_work = defaultdict(list)
            for p in groups:
                by_work[work_title(p[1].partition(' - ')[2])].append(p)
            new_items, notes, added = [], [], []
            for item in sorted(catalog, key=lambda x: normalized(x['title']) != work_title(x['title'])):
                rid = str(item['mixsongid'])
                row = grouped[rid][0]
                body = bodies.get(rid, {})
                result = lookup(row, index, known)
                if body.get('status') == 'identity_conflict' or result is None:
                    result = {k: v for k, v in body.items() if k != 'lines'}
                if not result:
                    result = {'status': 'source_error', 'reason': '建库期间来源或主库变化，请重试'}
                pair = result.get('library_source'), result.get('library_song')
                if result['status'] == 'ok':
                    key = frozenset(person_set(row['artist'])), normalized(row['title'])
                    work = work_title(row['title'])
                    body_signature = body_key(body['lines'])
                    options = sorted(by_work[work], key=lambda p: (
                        normalized(p[1].partition(' - ')[2]) != work, p not in names[key]))
                    pair = next((p for p in options if body_key(groups[p]) == body_signature), None)
                    if pair:
                        result = dict(result, status='existing', reason='同作品名、完整正文逐行一致，关联主版本',
                                      library_body_sha256=body_hash(groups[pair]))
                    else:
                        name = item['song']
                        if normalized_name(name) in used_names:
                            name += f' [酷狗ID:{rid}]'
                        if normalized_name(name) in used_names:
                            result = dict(result, status='identity_conflict', reason='同一录音的已存正文不同')
                            pair = (None, None)
                        else:
                            pair = source, name
                            used_names.add(normalized_name(name))
                            groups[pair] = body['lines']
                            names[key].append(pair)
                            by_work[work].append(pair)
                            new_items.append(dict(item, song=name))
                            result = dict(result, status='added', reason='正文及对应录音版本已核对')
                result.update(library_source=pair[0], library_song=pair[1])
                outcomes[rid] = result
                notes.append(dict(item, merge_status=result['status'], **result))
            if new_items:
                added, _ = build_increment([], new_items, lyrics, {}, source)
                for line in added:
                    rid = str(line['kugou_mixsongid'])
                    line['chart_observations'] = [{k: r[k] for k in ('chart_id','chart_name','period','rank','snapshot')}
                                                  for r in grouped[rid]]
                    line['lyrics_provenance'] = {k: outcomes[rid][k] for k in
                        ('source_ref','rights','body_sha256','recording_evidence') if k in outcomes[rid]}
            return added, notes

        catalog = [dict(group[0], song=group[0]['artist']+' - '+group[0]['title'], position=group[0]['rank'])
                   for group in grouped.values()]
        if write:
            runs = runtime / 'runs'
            runs.mkdir(parents=True, exist_ok=True)
            run = Path(tempfile.mkdtemp(prefix=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S_'), dir=runs))
        else:
            run = Path(tmp)
        result = merge_catalog(root, run, SOURCE, catalog, bodies, {}, write=write, increment=build, new_only=True)
        responses = [dict(r, **outcomes[str(r['mixsongid'])]) for r in rows]
        if write:
            save(run / 'observations.json', responses)
            remember(runtime, responses)
        else:
            for r in responses:
                if r['status'] == 'added':
                    r['status'] = 'would_add'
        return {'results': responses, 'added_songs': result['added_songs'], 'added_lines': result['added_lines'],
                'written': result['written'], 'backup': result.get('backup'), 'receipt': str(run) if write else None}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('candidates', nargs='?', type=Path, help='JSON 数组或带 candidates 列表的对象')
    group.add_argument('--pending', action='store_true', help='输出尚待解决的候选列表')
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--write', action='store_true')
    p.add_argument('--local-only', action='store_true')
    p.add_argument('--source-dir', type=Path)
    args = p.parse_args()
    if args.pending:
        output = pending(args.root)
    else:
        rows = read(args.candidates)
        output = ingest(args.root, rows['candidates'] if isinstance(rows, dict) else rows,
                        write=args.write, source_dir=args.source_dir, fetch=not args.local_only)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
