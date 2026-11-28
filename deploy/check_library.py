"""Validate the active, incrementally updated library and preserved package assets."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

from kugou_client import grade


def check(root):
    folder = root / 'data/library'
    state = json.loads((folder / 'library_state.json').read_text())
    raw = (folder / 'zhongxiacheng_lyrics_library.jsonl').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == state['sha256'], '主库哈希不符'
    prefix = raw[:state['original_prefix_bytes']]
    assert hashlib.sha256(prefix).hexdigest() == state['original_prefix_sha256'], '合并前原始行被修改'
    rows = [json.loads(line) for line in raw.splitlines()]
    assert len(rows) == state['lines']
    assert len({r['song'] for r in rows}) == state['songs']
    assert dict(Counter(r['source'] for r in rows)) == state['source_lines']
    required = {'song','rank','section','line_no','text','rhyme','link_to_prev','theme_tags','source'}
    pairs = Counter()
    for row in rows:
        assert required <= row.keys(), '缺少必要字段'
        assert row['source'] in state['source_lines'], '未知来源'
        assert 'shangyou' not in row['source'].lower() and '中上游' not in row['source']
        pairs[(row['source'], row['song'])] += 1
    grades_raw = (folder / 'song_grades.jsonl').read_bytes()
    assert hashlib.sha256(grades_raw).hexdigest() == state['grades_sha256']
    index = [json.loads(line) for line in grades_raw.splitlines()]
    assert len(index) == len(pairs)
    for row in index:
        assert row['line_count'] == pairs[(row['source'], row['song'])]
        assert row['grade'] == grade(row['favorite_count'])
    preserved = 0
    for line in (root / 'FILE_MANIFEST.txt').read_text().splitlines():
        match = re.fullmatch(r'(\d+)\s+([0-9a-f]{64})\s+(.+)', line)
        if not match:
            continue
        _, expected, relative = match.groups()
        if relative in ('data/library/zhongxiacheng_lyrics_library.jsonl', 'data/library/zhongxiacheng_lyrics_library.md'):
            continue
        assert hashlib.sha256((root / relative).read_bytes()).hexdigest() == expected, relative
        preserved += 1
    print(f"CHECK_OK songs={state['songs']} lines={state['lines']} preserved_original_files={preserved}")
    return 0
