#!/usr/bin/env python3
"""Backed-up, incremental merge of a staged artist run. No network calls."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from zoneinfo import ZoneInfo

from kugou_client import grade
from kugou_collect import read, save
from lyric_analysis import rhyme_of, detect_chorus, label_sections, link_to_prev, theme_tags

POLICY = {'metric': 'kugou_song_favorite_count', 'S': '>500000', 'A': '100000..500000',
          'B': '50000..99999', 'C': '10000..49999', 'below_10000': None,
          'missing': None, 'sum_likes_and_favorites': False}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normalized_name(name):
    return re.sub(r'\s+', '', name).replace('（', '(').replace('）', ')').casefold()


def jsonl(rows):
    return ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows).encode()


def build_increment(existing, catalog, lyrics, metrics, source):
    old_names = defaultdict(list)
    for row in existing:
        pair = (row['source'], row['song'])
        if pair not in old_names[normalized_name(row['song'])]:
            old_names[normalized_name(row['song'])].append(pair)
    added, mapping, duplicate_keys, used_names = [], [], {}, set(old_names)
    for song in catalog:
        mixid = str(song['mixsongid'])
        lyric = lyrics[mixid]
        item = {**song, **metrics.get(mixid, {}), 'lyric_status': lyric['status'],
                'lyric_reason': lyric.get('reason'), 'library_source': None, 'library_song': None}
        if lyric['status'] != 'ok':
            item['merge_status'] = 'no_lyrics'
            mapping.append(item)
            continue
        name = normalized_name(song['song'])
        if name in old_names:
            # Preserve existing approved rows; identity cannot be reconstructed from old records.
            item.update(merge_status='already_present', library_source=old_names[name][0][0],
                        library_song=old_names[name][0][1])
            mapping.append(item)
            continue
        lines = lyric['lines']
        digest = sha(jsonl(lines))
        duplicate_key = (name, digest)
        if duplicate_key in duplicate_keys:
            item.update(merge_status='duplicate_recording', library_source=source,
                        library_song=duplicate_keys[duplicate_key])
            mapping.append(item)
            continue
        library_name = song['song']
        if name in used_names:
            library_name += f" [酷狗ID:{mixid}]"
        used_names.add(normalized_name(library_name))
        duplicate_keys[duplicate_key] = library_name
        positions, info = detect_chorus(lines)
        labels = label_sections(lines, positions, info)
        tags = theme_tags(song['title'], lines)
        metric = metrics.get(mixid, {})
        for number, text in enumerate(lines, 1):
            added.append({'song': library_name, 'rank': song['position'], 'section': labels[number - 1],
                'line_no': number, 'text': text, 'rhyme': rhyme_of(text),
                'link_to_prev': link_to_prev(lines[number - 2] if number > 1 else None, text),
                'theme_tags': tags, 'source': source, 'kugou_mixsongid': song['mixsongid'],
                'kugou_hash': song['hash'], 'grade': metric.get('grade'),
                'favorite_count': metric.get('favorite_count'),
                'metric_observed_at': metric.get('observed_at'), 'annotation_method': 'heuristic'})
        item.update(merge_status='added', library_source=source, library_song=library_name)
        mapping.append(item)
    return added, mapping


def build_index(all_rows, mapping, previous=None):
    entries = {}
    old = {(x['source'], x['song']): x for x in (previous or [])}
    for row in all_rows:
        pair = row['source'], row['song']
        if pair not in entries:
            entries[pair] = {**old.get(pair, {}), 'song': row['song'], 'source': row['source'],
                'line_count': 0}
            entries[pair].setdefault('favorite_count', None)
            entries[pair].setdefault('grade', None)
            entries[pair].setdefault('grade_status', 'unknown')
        entries[pair]['line_count'] += 1
    # Choose one explicit recording per library entry; never add counts across versions.
    chosen = set()
    for item in mapping:
        pair = item['library_source'], item['library_song']
        if pair not in entries or pair in chosen or item.get('favorite_count') is None:
            continue
        chosen.add(pair)
        entries[pair].update({k: item.get(k) for k in ('favorite_count', 'like_count', 'grade',
            'grade_status', 'metric', 'observed_at', 'endpoint', 'mixsongid', 'hash')})
        entries[pair]['metric_mapping'] = 'exact_display_name' if item['merge_status'] == 'already_present' else 'catalog_mixsongid'
    return list(entries.values())


def merge(root, run, source, write=False):
    catalog = read(run / 'catalog.json')
    catalog_summary = read(run / 'catalog_summary.json')
    if not catalog_summary['complete'] or len(catalog) != catalog_summary['unique_mixsongids']:
        raise ValueError('目录未完整验收，禁止合并')
    if source != catalog_summary['artist']:
        raise ValueError('来源标签必须与已验证的歌手一致')
    metrics = read(run / 'metrics.json')
    lyrics = {str(song['mixsongid']): read(run / 'lyrics' / f"{song['mixsongid']}.json") for song in catalog}
    return merge_catalog(root, run, source, catalog, lyrics, metrics, write=write)


def merge_catalog(root, run, source, catalog, lyrics, metrics, *, write=False,
                  increment=build_increment, new_only=False):
    """Commit a verified collection using the shared library lock, backups and rollback."""
    library = root / 'data/library'
    primary = library / 'zhongxiacheng_lyrics_library.jsonl'
    display = library / 'zhongxiacheng_lyrics_library.md'
    with (library / '.write.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        base = primary.read_bytes()
        existing = [json.loads(line) for line in base.splitlines() if line.strip()]
        if new_only:
            state = read(library / 'library_state.json')
            if (sha(base) != state['sha256'] or
                    sha((library / 'song_grades.jsonl').read_bytes()) != state['grades_sha256']):
                raise ValueError('主库状态与现有文件不符，停止增量')
        added, mapping = increment(existing, catalog, lyrics, metrics, source)
        all_rows = existing + added
        index_path = library / 'song_grades.jsonl'
        previous = [json.loads(line) for line in index_path.read_text().splitlines()] if index_path.exists() else []
        index = build_index(all_rows, mapping, previous)
        index_by_pair = {(x['source'], x['song']): x for x in index}
        # Sidecar is authoritative; keep row-level grades consistent for newly added lines.
        for row in added:
            meta = index_by_pair[(row['source'], row['song'])]
            row.update(grade=meta['grade'], favorite_count=meta['favorite_count'],
                       metric_observed_at=meta.get('observed_at'))
        summary = {'source': source, 'catalog_records': len(catalog),
            'base_lines': len(existing), 'base_songs': len({r['song'] for r in existing}),
            'added_lines': len(added), 'added_songs': len({r['song'] for r in added}),
            'result_lines': len(all_rows), 'result_songs': len({r['song'] for r in all_rows}),
            'merge_status': dict(Counter(m['merge_status'] for m in mapping)),
            'grades_new_library_songs': dict(Counter(x['grade'] or x['grade_status'] for x in index if x['source'] == source)),
            'base_sha256': sha(base), 'policy': POLICY, 'written': False}
        save(run / 'merge_preview.json', summary)
        save(run / 'merge_mapping.json', mapping)
        if not write or (new_only and not added):
            return summary
        if base and not base.endswith(b'\n'):
            raise ValueError('主库末行缺少换行，需人工处理以保证原字节不变')
        output = base + jsonl(added)
        if primary.read_bytes() != base:
            raise ValueError('主库并发变化，禁止覆盖')
        # All outputs are prepared before any primary file is replaced.
        with tempfile.TemporaryDirectory(prefix='xiachen_merge_') as temp:
            stage = Path(temp)
            (stage / primary.name).write_bytes(output)
            md = display.read_text()
            if added:
                stamp = datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
                md += f'\n\n# {source}增量入库 · {stamp}\n\n新增长期保留的逐句数据见主库；原有记录保留。分级以 song_grades.jsonl 为准。\n'
                groups = defaultdict(list)
                for row in added:
                    groups[row['song']].append(row)
                for name, rows in groups.items():
                    meta = index_by_pair[(source, name)]
                    md += f"\n## {name}\n\n来源：{source}；收藏数：{meta['favorite_count']}；等级：{meta['grade'] or meta['grade_status']}。段落为算法推断。\n\n|行号|段落|歌词|韵母|衔接|\n|---|---|---|---|---|\n"
                    for row in rows:
                        text = row['text'].replace('|', '\\|')
                        md += f"|{row['line_no']}|{row['section']}|{text}|{row['rhyme']}|{row['link_to_prev']}|\n"
            (stage / display.name).write_text(md)
            (stage / index_path.name).write_bytes(jsonl(index))
            source_counts = Counter(r['source'] for r in all_rows)
            state = {'sha256': sha(output), 'lines': len(all_rows), 'songs': len({r['song'] for r in all_rows}),
                     'source_lines': dict(source_counts), 'grades_sha256': sha(jsonl(index)),
                     'run': str(run), 'policy': POLICY, 'original_prefix_bytes': len(base),
                     'original_prefix_sha256': sha(base)}
            save(stage / 'library_state.json', state)
            backup_root = root / 'backups'
            backup_root.mkdir(exist_ok=True)
            backup = Path(tempfile.mkdtemp(prefix=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S_'), dir=backup_root))
            targets = [primary, display, index_path, library / 'library_state.json']
            present = set()
            for target in targets:
                if target.exists():
                    shutil.copy2(target, backup / target.name)
                    present.add(target.name)
            save(backup / 'backup_manifest.json', {'files': {name: sha((backup / name).read_bytes()) for name in present}})
            try:
                for target in targets:
                    temporary = target.with_name(target.name + '.pending')
                    shutil.copyfile(stage / target.name, temporary)
                    os.replace(temporary, target)
                assert sha(primary.read_bytes()) == state['sha256']
                assert sha(primary.read_bytes()[:len(base)]) == sha(base)
            except BaseException:
                for target in targets:
                    if target.name in present:
                        shutil.copy2(backup / target.name, target)
                    elif target.exists():
                        target.unlink()
                raise
            summary.update(written=True, backup=str(backup), result_sha256=state['sha256'])
            save(run / 'merge_result.json', summary)
        return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    print(json.dumps(merge(args.root, args.run, args.source, args.write), ensure_ascii=False, indent=2))
