#!/usr/bin/env python3
"""Portable entry point for the existing Kugou collection and merge engines."""
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'scripts/engine'))
from kugou_client import Client
from kugou_collect import collect_catalog, collect_metrics, collect_lyric, read, save, now


def certificates():
    """Use trusted macOS certificates; never disable TLS verification."""
    if sys.platform != 'darwin' or os.environ.get('SSL_CERT_FILE'):
        return
    chunks = []
    for chain in ['/System/Library/Keychains/SystemRootCertificates.keychain',
                  '/Library/Keychains/System.keychain', None]:
        cmd = ['/usr/bin/security', 'find-certificate', '-a', '-p']
        if chain:
            cmd.append(chain)
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if b'BEGIN CERTIFICATE' in result.stdout:
            chunks.append(result.stdout)
    if not chunks:
        raise RuntimeError('未取得 Mac 可信证书；停止，不关闭 HTTPS 验证。')
    folder = Path.home() / 'Library/Caches/kugou-artist-library'
    folder.mkdir(parents=True, exist_ok=True)
    cert = folder / 'mac-ca.pem'
    cert.write_bytes(b'\n'.join(chunks))
    for key in ['SSL_CERT_FILE', 'PIP_CERT', 'REQUESTS_CA_BUNDLE']:
        os.environ[key] = str(cert)


def initialize(root):
    folder = root / 'data/library'
    targets = [folder / n for n in ['zhongxiacheng_lyrics_library.jsonl',
               'zhongxiacheng_lyrics_library.md', 'song_grades.jsonl', 'library_state.json']]
    if any(p.exists() for p in targets):
        if not all(p.is_file() for p in targets):
            raise RuntimeError('目标库文件不完整，未初始化或覆盖。')
        return
    if root.exists() and any(root.iterdir()):
        raise RuntimeError('新库目录不是空目录；请选新目录，或使用已有完整主库。')
    folder.mkdir(parents=True, exist_ok=True)
    empty = hashlib.sha256(b'').hexdigest()
    targets[0].write_bytes(b'')
    targets[1].write_text('# 酷狗歌词主库\n', encoding='utf-8')
    targets[2].write_bytes(b'')
    save(targets[3], {'sha256': empty, 'lines': 0, 'songs': 0,
                     'source_lines': {}, 'grades_sha256': empty,
                     'original_prefix_bytes': 0, 'original_prefix_sha256': empty})
    (root / 'FILE_MANIFEST.txt').write_text('', encoding='utf-8')


def search_page(client, artist, page, size):
    return client.get('https://songsearch.kugou.com/song_search_v2', {
        'keyword': artist, 'page': page, 'pagesize': size,
        'platform': 'WebFilter', 'format': 'json'})


def find_artist(artist, artist_id=None):
    if artist_id is None:
        result = search_page(Client(), artist, 1, 20)
        matches = {s['id'] for row in result['data'].get('lists', [])
                   for s in row.get('Singers', []) if s.get('name') == artist}
        if len(matches) != 1:
            raise RuntimeError('未得到唯一的精确同名歌手；请核实后指定 --artist-id，不猜测。')
        artist_id = next(iter(matches))
    identity = Client().get('https://mobileservice.kugou.com/api/v3/singer/info',
                            {'singerid': artist_id})
    if (identity.get('data') or {}).get('singername') != artist:
        raise RuntimeError('歌手姓名与 ID 不一致。')
    return artist_id, identity


def supplement_catalog(client, run, catalog, summary, artist, artist_id):
    rows, total, signatures, page = [], None, set(), 1
    while True:
        obj = search_page(client, artist, page, 30)
        save(run / 'search_pages' / f'{page:04}.json', obj)
        data = obj['data']
        part = data.get('lists', [])
        if total is not None and total != data['total']:
            raise RuntimeError('搜索分页总数变化，停止，改用新批次重新取一致快照。')
        total = data['total']
        signature = tuple(str(x['ID']) for x in part)
        if part and signature in signatures:
            raise RuntimeError('搜索重复页，不能标记全量。')
        signatures.add(signature)
        rows.extend(part)
        print(f'SEARCH page={page} rows={len(rows)} total={total}', flush=True)
        if len(rows) >= total or not part:
            break
        page += 1
        time.sleep(.2)
    if len(rows) != total:
        raise RuntimeError('搜索分页不完整。')
    ids = {str(x['mixsongid']) for x in catalog}
    extras = []
    for x in rows:
        if not any(s.get('name') == artist and str(s.get('id')) == str(artist_id)
                   for s in x.get('Singers', [])):
            continue
        mixid = str(x['ID'])
        if mixid in ids:
            continue
        ids.add(mixid)
        authors = [{'author_name': s['name'], 'author_id': s['id']} for s in x['Singers']]
        extras.append({'position': len(catalog) + len(extras) + 1,
            'mixsongid': int(mixid), 'audio_id': x.get('Audioid'),
            'hash': x['FileHash'].upper(), 'title': x['SongName'],
            'artist': '、'.join(a['author_name'] for a in authors), 'authors': authors,
            'duration_ms': x['Duration'] * 1000, 'publish_date': x.get('PublishDate'),
            'song': x['FileName'], 'catalog_origin': 'exact_artist_search_supplement'})
    save(run / 'catalog_artist_page.json', catalog)
    save(run / 'catalog_summary_artist_page.json', summary)
    save(run / 'search_supplement.json', extras)
    catalog = catalog + extras
    summary.update(unique_mixsongids=len(catalog), supplemental_search_records=len(extras),
                   search_total=total, search_pages=page, search_complete=True)
    save(run / 'catalog.json', catalog)
    save(run / 'catalog_summary.json', summary)
    return catalog


def collect(root, artist, artist_id, run, workers=5, refresh_missing=False):
    artist_id, identity = find_artist(artist, artist_id)
    run.mkdir(parents=True, exist_ok=True)
    save(run / 'identity_current_check.json', identity)
    client = Client()
    if (run / 'catalog.json').exists():
        summary = read(run / 'catalog_summary.json')
        if summary['artist'] != artist or str(summary['artist_id']) != str(artist_id):
            raise RuntimeError('批次属于另一位歌手，禁止复用。')
        if not summary.get('complete'):
            raise RuntimeError('批次目录未完整验收。')
        catalog = read(run / 'catalog.json')
    else:
        catalog = collect_catalog(client, run, artist_id, artist)
        summary = read(run / 'catalog_summary.json')
    if not summary.get('search_complete'):
        catalog = supplement_catalog(client, run, catalog, summary, artist, artist_id)
    metrics = read(run / 'metrics.json') if (run / 'metrics.json').exists() else {}
    if set(metrics) != {str(s['mixsongid']) for s in catalog}:
        metrics = collect_metrics(client, run, catalog)
    outcomes = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = [pool.submit(collect_lyric, run, song, artist, refresh_missing) for song in catalog]
        for future in as_completed(pending):
            outcomes.append(future.result())
            if len(outcomes) % 25 == 0 or len(outcomes) == len(catalog):
                print('LYRICS', len(outcomes), '/', len(catalog),
                      dict(Counter(x['status'] for x in outcomes)), flush=True)
    missing = [{k: x.get(k) for k in ['mixsongid', 'song', 'status', 'reason',
               'alternate_search_error', 'direct_hash_error']}
               for x in outcomes if x['status'] != 'ok']
    save(run / 'missing.json', missing)
    save(run / 'summary.json', {'artist': artist, 'artist_id': artist_id,
        'finished_at': now(), 'catalog_records': len(catalog),
        'lyrics': dict(Counter(x['status'] for x in outcomes)),
        'favorites_available': sum(m.get('status') == 'ok' for m in metrics.values()),
        'missing_records': len(missing)})
    return run


def merge_run(root, run, artist, write):
    from check_library import check
    from kugou_merge import merge
    check(root)
    summary = merge(root, run, artist, write)
    if write:
        check(root)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description='酷狗指定歌手：检索身份、采集歌词、备份增量入库。Mac/Linux，Python 3.10+。')
    parser.add_argument('--root', type=Path, default=BASE / 'workspace', help='目标主库根目录；默认新建包内 workspace')
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('init', help='初始化一个新的空主库，不覆盖已有文件')
    sub.add_parser('check', help='校验目标主库')
    find = sub.add_parser('find', help='核实歌手姓名与ID，不采集全目录')
    find.add_argument('artist')
    find.add_argument('--artist-id', type=int)
    col = sub.add_parser('collect', help='完整目录+搜索补漏+收藏数+歌词；默认仅暂存')
    col.add_argument('artist')
    col.add_argument('--artist-id', type=int)
    col.add_argument('--run', type=Path, help='复用同批次用于续采；新快照换新目录')
    col.add_argument('--workers', type=int, choices=range(1, 6), default=5)
    col.add_argument('--refresh-missing', action='store_true')
    col.add_argument('--write', action='store_true', help='采集完成后备份并增量入库')
    mer = sub.add_parser('merge', help='将已采集批次预览或入库，不联网')
    mer.add_argument('--run', type=Path, required=True)
    mer.add_argument('--write', action='store_true')
    args = parser.parse_args()
    certificates()
    root = args.root.expanduser().resolve()
    if args.action == 'find':
        aid, identity = find_artist(args.artist, args.artist_id)
        print(json.dumps({'artist': args.artist, 'artist_id': aid,
                          'verified_name': identity['data']['singername']}, ensure_ascii=False))
        return
    if args.action in ('init', 'collect'):
        initialize(root)
    elif not (root / 'data/library/library_state.json').is_file():
        raise RuntimeError('目标主库不存在；检查路径，不把空库当作已有库验收。')
    if args.action == 'init':
        print(root)
    elif args.action == 'check':
        from check_library import check
        check(root)
    elif args.action == 'collect':
        from check_library import check
        check(root)
        run = args.run.expanduser().resolve() if args.run else root / 'data/kugou_runs' / (
            now().replace(':', '').replace('+', '_') + '_' + ''.join(c for c in args.artist if c.isalnum()))
        collect(root, args.artist, args.artist_id, run, args.workers, args.refresh_missing)
        merge_run(root, run, args.artist, args.write)
    else:
        run = args.run.expanduser().resolve()
        summary = read(run / 'catalog_summary.json')
        merge_run(root, run, summary['artist'], args.write)


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, ValueError, OSError, KeyError) as exc:
        print('停止：' + str(exc), file=sys.stderr)
        raise SystemExit(1)
