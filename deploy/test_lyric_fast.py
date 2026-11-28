import json
from pathlib import Path
import tempfile
import unittest
from lyric_fast import check_draft

class FastCheckTests(unittest.TestCase):
    def test_sleep_complement_and_aspect_particle_have_different_finals(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            library = root / 'data/library/zhongxiacheng_lyrics_library.jsonl'
            library.parent.mkdir(parents=True)
            library.write_text(json.dumps({'source': 'fixture', 'song': '测试', 'text': '灯火'}), encoding='utf-8')
            draft = root / 'draft.json'
            lines = ['每天想你想得睡不着。', '桌上的灯还亮着']
            draft.write_text(json.dumps({'Verse 1': lines}), encoding='utf-8')
            result = check_draft(draft, '遥条', root)
            self.assertEqual([(r['final'], r['ok']) for r in result['rhymes']], [('ao', True), ('e', False)])

    def test_exact_reuse_cache_and_invalidation(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); lib=root/'data/library/zhongxiacheng_lyrics_library.jsonl';lib.parent.mkdir(parents=True)
            lines=['晨光照在远山','晚风拂过河边']
            records=[{'source':'fixture','song':'测试曲','text':t} for t in lines*4]
            lib.write_text('\n'.join(json.dumps(r,ensure_ascii=False) for r in records)+'\n')
            draft=root/'draft.json';draft.write_text(json.dumps({'Verse 1':lines,'Chorus 1':lines},ensure_ascii=False))
            first=check_draft(draft,root=root)
            self.assertEqual(first['whole_song_highest_similarity']['ratio'],1)
            self.assertFalse(first['whole_song_below_half'])
            self.assertTrue(first['rhyme_ok'])
            self.assertTrue(check_draft(draft,root=root)['score_cache_hit'])
            records.append({'source':'fixture','song':'测试曲','text':'月色照在窗前'})
            lib.write_text('\n'.join(json.dumps(r,ensure_ascii=False) for r in records)+'\n')
            changed=check_draft(draft,root=root)
            self.assertNotEqual(first['library_sha256'],changed['library_sha256'])
            self.assertFalse(changed['score_cache_hit'])
            draft.write_text(json.dumps({'Verse 1':['晨光照向大海']},ensure_ascii=False))
            self.assertFalse(check_draft(draft,root=root)['rhyme_ok'])

if __name__=='__main__':unittest.main()
