#!/usr/bin/env python3
"""Offline integration checks against isolated synthetic records, never the user's master."""
from pathlib import Path
import hashlib
import json
import tempfile

from kugou import initialize
from kugou_collect import save, parse_lrc
from kugou_merge import merge
from check_library import check


def main():
    passed = []
    clean = parse_lrc('[00:00.00]测试歌\n[00:00.10]作词：测试\n'
                      '[00:00.20]人声编辑Vocal Editing：测试\n'
                      '[00:00.30]王：\n[00:01.00]王：今晚的月光照在窗前\n'
                      '[00:02.00]我把旧事慢慢讲完\n[00:03.00]我把旧事慢慢讲完', '测试歌', '测试歌手')
    assert clean == ['王：今晚的月光照在窗前', '我把旧事慢慢讲完', '我把旧事慢慢讲完']
    passed.append('双语署名及片头清理，保留正文人声标签与重复行')
    with tempfile.TemporaryDirectory(prefix='kugou-toolkit-test-') as tmp:
        root = Path(tmp) / 'library'
        initialize(root)
        check(root)
        passed.append('空库初始化与校验')
        run = Path(tmp) / 'run'
        song = {'position': 1, 'mixsongid': 1, 'hash': 'A' * 32,
                'title': '测试歌', 'song': '测试歌手 - 测试歌',
                'artist': '测试歌手', 'authors': [{'author_id': 123, 'author_name': '测试歌手'}],
                'duration_ms': 60000}
        save(run / 'catalog.json', [song])
        save(run / 'catalog_summary.json', {'complete': True, 'unique_mixsongids': 1, 'artist': '测试歌手'})
        save(run / 'lyrics/1.json', {'status': 'ok', 'lines': clean})
        save(run / 'metrics.json', {'1': {'favorite_count': 500000, 'grade': 'A',
             'grade_status': 'graded', 'observed_at': '2026-11-25T00:00:00+08:00'}})
        preview = merge(root, run, '测试歌手')
        assert preview['added_songs'] == 1 and not preview['written']
        primary = root / 'data/library/zhongxiacheng_lyrics_library.jsonl'
        assert primary.read_bytes() == b''
        first = merge(root, run, '测试歌手', True)
        check(root)
        assert Path(first['backup']).is_dir()
        base = primary.read_bytes()
        again = merge(root, run, '测试歌手', True)
        assert again['added_lines'] == 0 and primary.read_bytes() == base
        passed.append('预览不写、真实写入备份、重复入库不追加')
        song2 = dict(song, mixsongid=2, position=2)
        save(run / 'catalog.json', [song, song2])
        save(run / 'catalog_summary.json', {'complete': True, 'unique_mixsongids': 2, 'artist': '测试歌手'})
        save(run / 'lyrics/2.json', {'status': 'ok', 'lines': ['另一版歌词写在这里', '这个版本另有结尾']})
        meta = json.loads((run / 'metrics.json').read_text())
        meta['2'] = {'favorite_count': 500001, 'grade': 'S', 'grade_status': 'graded'}
        save(run / 'metrics.json', meta)
        result = merge(root, run, '测试歌手', True)
        assert result['added_songs'] == 1 and primary.read_bytes().startswith(base)
        assert '[酷狗ID:2]' in primary.read_text()
        check(root)
        assert merge(root, run, '测试歌手', True)['added_lines'] == 0
        passed.append('同名异文保留独立版本，旧库字节不变，再次入库仍去重')
        before = primary.read_bytes()
        save(run / 'lyrics/2.json', {'status': 'ok', 'lines': ['同一录音ID的正文意外变了']})
        try:
            merge(root, run, '测试歌手', True)
        except ValueError:
            pass
        else:
            raise AssertionError('同ID异文应停止')
        assert primary.read_bytes() == before
        passed.append('同ID正文冲突停止，不损坏已入库数据')
        check(root)
        nonempty = Path(tmp) / 'nonempty'
        nonempty.mkdir()
        (nonempty / 'keep.txt').write_text('保留')
        try:
            initialize(nonempty)
        except RuntimeError:
            pass
        else:
            raise AssertionError('非空目录不应被自动初始化')
        assert (nonempty / 'keep.txt').read_text() == '保留'
        passed.append('拒绝初始化不明非空目录')
    print(json.dumps({'offline_checks': passed, 'passed': True,
                      'network_calls': 0, 'production_library_writes': 0}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
