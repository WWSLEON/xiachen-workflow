import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from chart_lyric_ingest import ingest, pending, review_material
from check_library import check
from kugou_merge import sha


class ChartIngestTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        lib = self.root / 'data/library'
        lib.mkdir(parents=True)
        (self.root/'FILE_MANIFEST.txt').write_text('')
        self.master = lib/'zhongxiacheng_lyrics_library.jsonl'
        self.master.write_bytes(b'')
        (lib/'zhongxiacheng_lyrics_library.md').write_text('')
        (lib/'song_grades.jsonl').write_bytes(b'')
        (lib/'library_state.json').write_text(json.dumps(
            dict(sha256=sha(b''), lines=0, songs=0, source_lines={}, grades_sha256=sha(b''),
                 original_prefix_bytes=0, original_prefix_sha256=sha(b''))))
        self.src = self.root/'local_data/chart_lyrics/authorized'
        self.src.mkdir(parents=True)
        self.row = dict(chart_id=6666, chart_name='飙升榜', period='测试01', rank=1, snapshot='榜期样例',
                        title='测试歌', artist='甲、乙', mixsongid=9, duration_ms=30000, hash='A'*32)
        self.lines = ['测试专用的唱词', '家里人等我回来', '测试专用的唱词']
        self.rights = dict(provider='测试权利方', evidence='合成样例', allow_library_storage=True,
                           allow_creative_reference=True)

    def add_source(self,row,lines=None):
        (self.src/f"{row['mixsongid']}.json").write_text(json.dumps(
            dict(row, rights=self.rights, lines=lines if lines is not None else self.lines)))

    def run_ingest(self, rows, write=True):
        return ingest(self.root,rows,write=write,fetch=False)

    def test_absent_source_retries_and_dual_chart_rank_shares_body(self):
        overlap = dict(self.row, chart_id=8888, chart_name='TOP500', rank=156)
        self.assertEqual(self.run_ingest([self.row,overlap])['results'][0]['status'],'pending_source')
        self.assertEqual(len(pending(self.root)),2)
        self.add_source(self.row)
        preview=self.run_ingest([self.row,overlap],False)
        self.assertEqual(preview['results'][0]['status'],'would_add')
        self.assertFalse(self.master.read_bytes())
        self.assertEqual(len(pending(self.root)),2)
        saved=self.run_ingest([self.row,overlap])
        self.assertEqual(saved['added_songs'],1)
        self.assertTrue(Path(saved['backup']).is_dir())
        row=json.loads(self.master.read_text().splitlines()[0])
        self.assertEqual(len(row['chart_observations']),2)
        self.assertEqual(row['lyrics_provenance']['rights']['provider'],'测试权利方')
        self.assertFalse(pending(self.root))
        self.assertFalse(self.run_ingest([self.row,overlap])['written'])
        check(self.root)

    def test_same_work_different_artist_alias_and_different_body(self):
        cover=dict(self.row,title='测试歌 (女声版)',artist='丙',mixsongid=10,hash='B'*32)
        self.add_source(self.row)
        self.add_source(cover,[' 测试专用的唱词！',*self.lines[1:]])
        saved=self.run_ingest([cover,self.row])
        self.assertEqual([r['status'] for r in saved['results']],['existing','added'])
        self.assertEqual(saved['results'][0]['library_song'],'甲、乙 - 测试歌')
        (self.src/'10.json').unlink()
        self.assertEqual(self.run_ingest([cover])['results'][0]['status'],'existing')
        new=dict(cover,mixsongid=11,hash='C'*32)
        self.add_source(new,['整段词都发生了变化','这一个录音需要保留'])
        self.assertEqual(self.run_ingest([new])['added_songs'],1)
        check(self.root)

    def test_missing_placeholder_mismatched_identity_and_local_review(self):
        self.add_source(dict(self.row, hash='F'*32))
        self.assertEqual(self.run_ingest([self.row])['results'][0]['status'],'identity_conflict')
        for text in ('This track contains no lyrics.','Instrumental','纯音乐，请欣赏'):
            self.add_source(self.row,[text])
            self.assertEqual(review_material(self.root,self.row)['status'],'missing_lyrics')
        self.add_source(self.row,['总统筹：甲','版权运营：乙',*self.lines])
        res=review_material(self.root,self.row)
        self.assertEqual(res['lines'],self.lines)
        self.assertFalse(self.master.read_bytes())

    def test_explicit_service_denial_stops_without_hash_fallback(self):
        from kugou_client import KugouError
        with patch('chart_lyric_ingest.Client.get',side_effect=KugouError('安全验证')), \
             patch('chart_lyric_ingest.direct_hash_lyric') as fallback:
            res=review_material(self.root,self.row,fetch=True)
        self.assertEqual(res['status'],'source_error')
        fallback.assert_not_called()
