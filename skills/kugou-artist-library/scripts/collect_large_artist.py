#!/usr/bin/env python3
"""Resumable collector for artists exceeding Kugou's 5,000-item single-sort page cap (code=20010)."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import argparse
import json
from pathlib import Path
import sys
import time

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'scripts'))
sys.path.insert(0, str(BASE / 'scripts/engine'))

import kugou
from kugou_client import Client, KugouError
from kugou_collect import normalize_song, collect_metrics, collect_lyric, read, save, now


def collect_multi_sort_catalog(client, run, artist_id, artist):
    identity = client.get('https://mobileservice.kugou.com/api/v3/singer/info', {'singerid': artist_id})
    if identity['data']['singername'] != artist:
        raise KugouError('歌手 id 与指定姓名不符')
    save(run / 'identity.json', identity)
    save(run / 'identity_current_check.json', identity)

    catalog = []
    seen = set()
    reported_total = None
    sort_stats = {}

    for sort in (2, 1, 3):
        page = 1
        sort_rows = 0
        cap_hit = None
        while True:
            try:
                obj = client.gateway('/openapi/kmr/v2/audio_group/author', {
                    'author_id': artist_id, 'area_code': 'all', 'sort': sort, 'page': page,
                    'pagesize': 100, 'replace_api_version': 1, 'mvdata_need': 1,
                    'show_audio_honor': 1, 'show_audio_tag': 1, 'replace_need': 1,
                }, headers={'kg-tid': '36'})
            except KugouError as exc:
                if 'code=20010' in str(exc):
                    cap_hit = str(exc)
                    print(f'CATALOG sort={sort} hit API cap at page={page}: {exc}', flush=True)
                    break
                raise
            save(run / f'catalog_pages_sort{sort}' / f'{page:04}.json', obj)
            data = obj['data']
            rows = data.get('songs', [])
            reported_total = data.get('total', reported_total)
            if not rows:
                break
            for raw in rows:
                song = normalize_song(raw, len(catalog) + 1)
                if not any(str(a.get('author_id')) == str(artist_id) for a in song['authors']):
                    continue
                if song['mixsongid'] not in seen:
                    catalog.append(song)
                    seen.add(song['mixsongid'])
            sort_rows += len(rows)
            if page % 10 == 0 or len(rows) < 100:
                print(f'CATALOG sort={sort} page={page} sort_rows={sort_rows} unique={len(catalog)} total={reported_total}', flush=True)
            if len(rows) < 100 or sort_rows >= (reported_total or 0):
                break
            page += 1
            time.sleep(0.15)
        sort_stats[f'sort_{sort}'] = {'pages': page - (1 if cap_hit else 0), 'rows': sort_rows, 'cap_hit': cap_hit}
        if reported_total and len(catalog) >= reported_total:
            break

    complete = bool(reported_total and len(catalog) >= reported_total)
    summary = {
        'artist': artist,
        'artist_id': artist_id,
        'fetched_at': now(),
        'reported_total': reported_total,
        'unique_mixsongids': len(catalog),
        'sort_stats': sort_stats,
        'complete': complete,
        'api_capped_complete': not complete and len(catalog) > 0,
        'missing_due_to_api_cap': max(0, (reported_total or 0) - len(catalog)),
        'api_page_cap_note': 'Kugou author endpoint caps at 5000 per sort (code=20010); combined sort=2,1,3.',
    }
    save(run / 'catalog.json', catalog)
    save(run / 'catalog_summary.json', summary)
    return catalog, summary


def main():
    parser = argparse.ArgumentParser(description='针对超过5000首的酷狗歌手，联合多排序采集与增量合并。')
    parser.add_argument('--root', type=Path, required=True, help='主库根目录')
    parser.add_argument('artist', help='精确歌手姓名')
    parser.add_argument('--artist-id', type=int, help='已核实的酷狗 singerid')
    parser.add_argument('--run', type=Path, help='批次目录（默认写入 root/data/kugou_runs）')
    parser.add_argument('--workers', type=int, choices=range(1, 6), default=3)
    parser.add_argument('--refresh-missing', action='store_true')
    parser.add_argument('--write', action='store_true', help='采集完成后备份并增量入库')
    args = parser.parse_args()

    kugou.certificates()
    root = args.root.expanduser().resolve()
    kugou.initialize(root)
    from check_library import check
    check(root)

    artist_id, _ = kugou.find_artist(args.artist, args.artist_id)
    run = args.run.expanduser().resolve() if args.run else root / 'data/kugou_runs' / (
        now().replace(':', '').replace('+', '_') + '_' + ''.join(c for c in args.artist if c.isalnum()))
    run.mkdir(parents=True, exist_ok=True)

    client = Client()
    if (run / 'catalog.json').exists():
        catalog = read(run / 'catalog.json')
        summary = read(run / 'catalog_summary.json')
    else:
        catalog, summary = collect_multi_sort_catalog(client, run, artist_id, args.artist)

    if not summary.get('search_complete'):
        catalog = kugou.supplement_catalog(client, run, catalog, summary, args.artist, artist_id)

    metrics = read(run / 'metrics.json') if (run / 'metrics.json').exists() else {}
    if set(metrics) != {str(s['mixsongid']) for s in catalog}:
        metrics = collect_metrics(client, run, catalog)

    outcomes = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = [pool.submit(collect_lyric, run, song, args.artist, args.refresh_missing) for song in catalog]
        for future in as_completed(pending):
            outcomes.append(future.result())
            if len(outcomes) % 100 == 0 or len(outcomes) == len(catalog):
                print('LYRICS', len(outcomes), '/', len(catalog),
                      dict(Counter(x['status'] for x in outcomes)), flush=True)

    missing = [{k: x.get(k) for k in ['mixsongid', 'song', 'status', 'reason',
               'alternate_search_error', 'direct_hash_error']}
               for x in outcomes if x['status'] != 'ok']
    save(run / 'missing.json', missing)
    save(run / 'summary.json', {
        'artist': args.artist, 'artist_id': artist_id, 'finished_at': now(),
        'catalog_records': len(catalog),
        'reported_total': summary.get('reported_total'),
        'lyrics': dict(Counter(x['status'] for x in outcomes)),
        'favorites_available': sum(m.get('status') == 'ok' for m in metrics.values()),
        'missing_records': len(missing),
    })
    kugou.merge_run(root, run, args.artist, args.write)


if __name__ == '__main__':
    main()
