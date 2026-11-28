"""Join local lyric versions to their grades and recently observed Kugou chart positions."""
from collections import defaultdict
import csv
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re

from chart_daily import CHARTS, TZ
from chart_screen import artist_names, normalized

GRADES = ('S', 'A', 'B', 'C')


def _daily_charts(root):
    now = datetime.now(TZ)
    today = now.date()
    # The project fetches at 09:00 Shanghai time. Before that run, yesterday's
    # observation is still the scheduled reference unless a newer report exists.
    days = [today]
    if now.hour < 9:
        days.append(today - timedelta(days=1))
    last_run = now.replace(hour=9, minute=0, second=0, microsecond=0)
    if last_run > now:
        last_run -= timedelta(days=1)
    for day in days:
        path = root / 'local_data/chart_daily' / day.isoformat() / 'report.json'
        if not path.is_file():
            continue
        try:
            report = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return
        if not isinstance(report, dict) or report.get('date') != day.isoformat():
            return
        for chart in report.get('charts') or []:
            rid = chart.get('rank_id')
            if rid not in CHARTS or chart.get('complete') is not True:
                continue
            try:
                issue = date.fromisoformat(chart['issue_date'])
            except (TypeError, ValueError, KeyError):
                continue
            if issue < last_run.date():
                # An unchanged older issue can still be current. Replaying an
                # archived capture, however, only confirms its original date.
                raw_path = chart.get('raw_path')
                if not raw_path:
                    continue
                try:
                    capture = json.loads((Path(raw_path) / 'summary.json').read_text(encoding='utf-8'))
                    observed = datetime.fromisoformat(capture['fetched_at'])
                    if observed.tzinfo is None or not last_run <= observed <= now:
                        continue
                except (OSError, KeyError, TypeError, ValueError):
                    continue
            if issue <= day and chart.get('songs'):
                yield CHARTS[rid][0], issue.isoformat(), chart['songs']
        # A failed chart in the newest report has no verified current membership.
        return


def _identity(row, prefix=''):
    mix = str(row.get(prefix + 'mixsongid') or '').strip()
    return (mix if mix.isdigit() and int(mix) > 0 else '',
            str(row.get(prefix + 'hash') or '').strip().upper())


def _label(artists, title):
    return artist_names(artists), normalized(title)


def load_catalog(root):
    """Return {(source, song): {'grade': S/A/B/C or None, 'charts': [positions]}}."""
    root = Path(root)
    library = root / 'data/library'
    catalog = {}
    ids, hashes = defaultdict(set), defaultdict(set)
    with (library / 'zhongxiacheng_lyrics_library.jsonl').open(encoding='utf-8') as stream:
        for line in stream:
            row = json.loads(line)
            key = row['source'], row['song']
            if key not in catalog:
                grade = row.get('grade')
                catalog[key] = {'grade': grade if grade in GRADES else None, 'charts': []}
            if row.get('kugou_mixsongid') or row.get('kugou_hash'):
                mix, digest = _identity(row, 'kugou_')
                if mix:
                    ids[key].add(mix)
                if digest:
                    hashes[key].add(digest)

    grades = library / 'song_grades.jsonl'
    if grades.is_file():
        with grades.open(encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                key = row['source'], row['song']
                if key in catalog:
                    grade = row.get('grade')
                    catalog[key]['grade'] = grade if grade in GRADES else None
                    mix, digest = _identity(row)
                    if mix:
                        ids[key].add(mix)
                    if digest:
                        hashes[key].add(digest)

    appearances = defaultdict(list)
    for name, issue, songs in _daily_charts(root):
        for song in songs:
            label = _label(song.get('artist'), song.get('songname'))
            mix, digest = _identity(song)
            rank = song.get('rank')
            if all(label) and (mix or digest) and isinstance(rank, int) and rank > 0:
                appearances[label].append((mix, digest, {'name': name, 'issue_date': issue, 'rank': rank}))
    if not appearances:
        return catalog

    by_label = defaultdict(list)
    for key in catalog:
        artist, separator, title = key[1].partition(' - ')
        if separator:
            suffix = re.search(r'\s*\[酷狗ID:(\d+)\]$', title)
            if suffix:
                ids[key].add(suffix[1])
                title = title[:suffix.start()]
            by_label[_label(artist, title)].append(key)

    # These legacy additions recorded their audio hash in the import manifest.
    manifest = library / 'zhongxiacheng_added_songs.csv'
    if manifest.is_file():
        with manifest.open(encoding='utf-8-sig') as stream:
            for row in csv.DictReader(stream):
                if row.get('hash') and row.get('歌词是否取到') == 'yes':
                    for key in by_label.get(_label(row['singer'], row['title']), []):
                        if key[0] == '酷狗TOP500中下沉':
                            hashes[key].add(row['hash'].upper())

    for label, positions in appearances.items():
        keys = by_label.get(label, [])
        unique_recording = len({(mix, digest) for mix, digest, _ in positions}) == 1
        for key in keys:
            local_ids, local_hashes = ids[key], hashes[key]
            if len(local_ids) > 1 or len(local_hashes) > 1:
                continue
            for mix, digest, position in positions:
                if (mix and local_ids and mix not in local_ids
                        or digest and local_hashes and digest not in local_hashes):
                    continue
                if (mix in local_ids or digest in local_hashes or
                        (not local_ids and not local_hashes and len(keys) == 1 and unique_recording)):
                    catalog[key]['charts'].append(position)
    return catalog
