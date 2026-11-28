#!/usr/bin/env python3
"""Deployment entry point: read-only access, no legacy-script imports."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / 'data/library/zhongxiacheng_lyrics_library.jsonl'


def records():
    with LIBRARY.open(encoding='utf-8') as stream:
        for line in stream:
            if line.strip():
                yield json.loads(line)


def positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError('must be >= 1')
    return number


def main():
    parser = argparse.ArgumentParser(description='下沉工作流云端只读入口')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('status', help='检查当前歌词库规模、来源和哈希')
    commands.add_parser('check', help='检查当前主库完整性和原文件保留情况')
    commands.add_parser('charts', help='读取酷狗榜单目录')
    lyric_check = commands.add_parser('lyric-check', help='快写检查：整首对单曲最高相似度及统一韵部，允许原句复用')
    lyric_check.add_argument('draft', type=Path, help='含 Verse 1/2、Chorus 1/2 的 JSON 草稿')
    lyric_check.add_argument('--rhyme', default='言前')
    lyric_check.add_argument('--report', type=Path)
    chart = commands.add_parser('chart', help='分页抓取指定酷狗榜单到独立快照')
    chart.add_argument('rank_id', type=positive_int)
    search = commands.add_parser('search', help='按歌名、歌词或来源检索')
    search.add_argument('query')
    search.add_argument('--limit', type=positive_int, default=20)
    search.add_argument('--grade', choices=['S','A','B','C'], help='按酷狗收藏数等级过滤')
    song = commands.add_parser('song', help='按完整 song 字段输出整首原文及行号')
    song.add_argument('name')
    song.add_argument('--source', help='限定来源，区分同名记录')
    args = parser.parse_args()

    if args.command == 'lyric-check':
        from lyric_fast import check_draft
        result = check_draft(args.draft, args.rhyme)
        output = json.dumps(result, ensure_ascii=False, indent=2)
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(output + '\n')
        print(json.dumps({k:v for k,v in result.items() if k != 'rhymes'}, ensure_ascii=False, indent=2))
        return 0 if result['text_checks_ok'] else 1

    if args.command == 'check':
        if (ROOT / 'data/library/library_state.json').exists():
            from check_library import check
            return check(ROOT)
        return subprocess.call([sys.executable, str(ROOT / 'scripts/qa/smoke_test_readonly.py')])

    if args.command == 'charts':
        from kugou_chart import list_charts
        print(json.dumps(list_charts(), ensure_ascii=False, indent=2))
        return 0
    if args.command == 'chart':
        from kugou_chart import fetch_chart
        from datetime import datetime
        from zoneinfo import ZoneInfo
        import tempfile
        snapshots = ROOT / 'data/charts/snapshots'
        snapshots.mkdir(parents=True, exist_ok=True)
        destination = Path(tempfile.mkdtemp(prefix=f'{args.rank_id}_' + datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S_'), dir=snapshots))
        print(json.dumps({**fetch_chart(args.rank_id, destination), 'path': str(destination)}, ensure_ascii=False, indent=2))
        return 0

    index_path = ROOT / 'data/library/song_grades.jsonl'
    grades = {}
    if index_path.exists():
        grades = {(r['source'], r['song']): r for r in map(json.loads, index_path.read_text().splitlines())}

    if args.command == 'status':
        sources = defaultdict(set)
        counts = Counter()
        songs = set()
        for row in records():
            songs.add(row['song'])
            sources[row['source']].add(row['song'])
            counts[row['source']] += 1
        report = {
            'root': str(ROOT),
            'library': str(LIBRARY),
            'sha256': hashlib.sha256(LIBRARY.read_bytes()).hexdigest(),
            'songs': len(songs),
            'lines': sum(counts.values()),
            'sources': {key: {'songs': len(sources[key]), 'lines': counts[key]} for key in counts},
            'mode': 'library_read_only_queries_and_explicit_chart_snapshots',
            'legacy_scripts': 'archived; paths not migrated; not invoked by this entry point',
            'grades': dict(Counter(r['grade'] or r['grade_status'] for r in grades.values())),
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    found = 0
    for row in records():
        if args.command == 'search':
            if args.grade and grades.get((row['source'], row['song']), {}).get('grade') != args.grade:
                continue
            if not any(args.query.casefold() in str(row[key]).casefold() for key in ('song', 'text', 'source')):
                continue
        elif row['song'] != args.name or (args.source and row['source'] != args.source):
            continue
        metric = grades.get((row['source'], row['song']))
        if metric:
            row = {**row, 'grade': metric['grade'], 'favorite_count': metric['favorite_count'],
                   'grade_status': metric['grade_status'], 'metric_mixsongid': metric.get('mixsongid')}
        print(json.dumps(row, ensure_ascii=False))
        found += 1
        if args.command == 'search' and found >= args.limit:
            break
    if not found:
        print('未找到匹配记录', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
