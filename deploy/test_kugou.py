import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from kugou_client import grade, Client, KugouError
from kugou_collect import parse_lrc, candidate_matches, save
from kugou_merge import merge


class GradeTests(unittest.TestCase):
    def test_all_threshold_boundaries_and_unknowns(self):
        for number, expected in [(None,None),(0,None),(9999,None),(10000,'C'),
            (49999,'C'),(50000,'B'),(99999,'B'),(100000,'A'),(500000,'A'),(500001,'S')]:
            with self.subTest(number=number):
                self.assertEqual(grade(number), expected)
        for bad in [-1,True,1.5,'10万']:
            with self.assertRaises(ValueError):
                grade(bad)

    def test_lyric_status_200_is_success_but_gateway_200_is_error(self):
        class Response:
            headers = {}
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def read(self): return b'{"status":200,"errcode":200,"candidates":[]}'
        with patch('urllib.request.urlopen', return_value=Response()):
            self.assertEqual(Client().get('https://krcs.kugou.com/search')['status'], 200)
            with self.assertRaises(KugouError):
                Client().get('https://gateway.kugou.com/example')


class LyricTests(unittest.TestCase):
    def test_credits_removed_and_repetitions_preserved(self):
        lrc = '[ti:测试曲]\n[00:00.00]测试曲 - 测试歌手\n[00:01.00]作词：测试\n[00:02.00]这里是测试句\n[00:03.00]这里是测试句\n'
        self.assertEqual(parse_lrc(lrc, '测试曲', '测试歌手'), ['这里是测试句','这里是测试句'])

    def test_candidate_identity_and_clip_duration(self):
        song = {'title':'测试曲 (片段)', 'duration_ms':20000, 'authors':[{'author_name':'合作者'}]}
        self.assertTrue(candidate_matches({'song':'测试曲','singer':'合作者','duration':21000},song,'测试歌手'))
        self.assertFalse(candidate_matches({'song':'测试曲','singer':'其他歌手','duration':21000},song,'测试歌手'))
        self.assertFalse(candidate_matches({'song':'测试曲','singer':'测试歌手','duration':200000},song,'测试歌手'))


class MergeTests(unittest.TestCase):
    def fixture(self, root):
        library = root/'data/library'
        library.mkdir(parents=True)
        base = (json.dumps({'song':'旧歌手 - 旧测试曲','rank':1,'section':'Verse 1','line_no':1,
            'text':'测试原始记录','rhyme':'u','link_to_prev':'起句','theme_tags':'测试','source':'原库'},ensure_ascii=False)+'\n').encode()
        (library/'zhongxiacheng_lyrics_library.jsonl').write_bytes(base)
        (library/'zhongxiacheng_lyrics_library.md').write_text('原展示版\n')
        run = root/'run'
        save(run/'catalog_summary.json', {'complete':True,'unique_mixsongids':2,'artist':'测试歌手'})
        song = {'song':'测试歌手 - 新测试曲','title':'新测试曲','artist':'测试歌手', 'position':1,'hash':'ABC','mixsongid':1}
        save(run/'catalog.json',[song,{**song,'mixsongid':2,'position':2}])
        for i in (1,2):
            save(run/'lyrics'/f'{i}.json', {'status':'ok','lines':['这是测试用的第一句','这是测试用的第二句']})
        save(run/'metrics.json',{str(i):{'favorite_count':500001,'grade':'S','grade_status':'graded','observed_at':'test','mixsongid':i} for i in (1,2)})
        return library,run,base

    def test_incremental_merge_backup_idempotence_and_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); library,run,base=self.fixture(root)
            preview=merge(root,run,'测试歌手',False)
            self.assertEqual(preview['added_songs'],1)
            self.assertEqual((library/'zhongxiacheng_lyrics_library.jsonl').read_bytes(),base)
            result=merge(root,run,'测试歌手',True)
            self.assertEqual(result['added_lines'],2)
            self.assertEqual((Path(result['backup'])/'zhongxiacheng_lyrics_library.jsonl').read_bytes(),base)
            content=(library/'zhongxiacheng_lyrics_library.jsonl').read_bytes()
            self.assertTrue(content.startswith(base))
            self.assertEqual(merge(root,run,'测试歌手',True)['added_lines'],0)
            self.assertEqual((library/'zhongxiacheng_lyrics_library.jsonl').read_bytes(),content)
            index=[json.loads(line) for line in (library/'song_grades.jsonl').read_text().splitlines()]
            self.assertEqual(next(x for x in index if x['source']=='测试歌手')['grade'],'S')

    def test_failed_multi_file_commit_restores_originals(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); library,run,base=self.fixture(root)
            import os
            real_replace=os.replace
            def fail_index(src,dst):
                if str(dst).endswith('/song_grades.jsonl'):
                    raise OSError('simulated interrupted commit')
                return real_replace(src,dst)
            with patch('kugou_merge.os.replace',side_effect=fail_index):
                with self.assertRaises(OSError):
                    merge(root,run,'测试歌手',True)
            self.assertEqual((library/'zhongxiacheng_lyrics_library.jsonl').read_bytes(),base)
            self.assertEqual((library/'zhongxiacheng_lyrics_library.md').read_text(),'原展示版\n')
            self.assertFalse((library/'song_grades.jsonl').exists())


if __name__=='__main__':
    unittest.main()
