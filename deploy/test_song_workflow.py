"""Regression checks for remote-create idempotence and lyric-lock preservation."""
from concurrent.futures import ThreadPoolExecutor
import json
import io
from pathlib import Path
from subprocess import CompletedProcess
import tempfile
import threading
import unittest
from unittest.mock import patch
import wave

from song_workflow import (archive, execute_job, ledger, prepare, read_json, recover_ids,
                           validate_draft, write_json)


class Runner:
    def __init__(self):
        self.creates = 0
        self.collects = 0
        self.fail_create = False
        self.fail_collect = False
        self.mutex = threading.Lock()

    def generate(self, root, job):
        with self.mutex:
            self.creates += 1
        if self.fail_create:
            raise TimeoutError('模拟提交结果不明')
        return {'status': 'submitted', 'suno_ids': ['test-audio-id']}

    def collect(self, root, job):
        with self.mutex:
            self.collects += 1
        if self.fail_collect:
            raise TimeoutError('模拟查询超时')
        # Legacy runners may omit IDs when reporting completed results.
        return {'status': 'complete', 'audio_urls': ['https://example.invalid/audio.mp3']}


class WritingModeTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        row = {'song': '测试歌', 'source': '测试库', 'line_no': 1, 'text': '一直到老', 'section': 'Chorus'}
        library = self.root / 'data/library/zhongxiacheng_lyrics_library.jsonl'
        library.parent.mkdir(parents=True)
        library.write_text(json.dumps(row, ensure_ascii=False) + '\n', encoding='utf-8')
        self.brief = {'rhyme': '遥条', 'passages': [dict(source=row['source'], song=row['song'], rows=[row])],
                      'fixed_lines': [{'section': 'Chorus 2', 'line_no': 3, 'text': '要用几辈子忘掉'},
                                      {'section': 'Chorus 2', 'line_no': 4, 'text': '你给过的好'}]}
        self.draft = {'Verse 1': ['等到老'], 'Verse 2': ['等到老'], 'Chorus 1': ['等到老'],
                      'Chorus 2': ['等到老', '等到老', '要用几辈子忘掉', '你给过的好'],
                      'title': '等到老', 'style_en': 'Mandarin pop', 'style_reason_zh': '尾字留长音',
                      'review': '副歌由久等转入回忆。两句连起来才说清舍不得什么。掉、好同韵。',
                      'source_notes': [dict(source=row['source'], song=row['song'], line_no=1,
                                            original=row['text'], meaning='等待直至年老', lyric='等到老')]}

    def test_legacy_mix_preserves_explicit_lines_and_accepts_other_changes(self):
        report = validate_draft(self.draft, self.brief, self.root)
        self.assertEqual(report['writing_mode'], '曲库组合改编')
        for new_lines in (['等到老', '等到老', '要用几辈子忘掉', '你给过的好。'],
                          ['等到老', '要用几辈子忘掉', '你给过的好', '等到老']):
            with self.subTest(new_lines=new_lines), self.assertRaisesRegex(ValueError, '锁定'):
                validate_draft(dict(self.draft, **{'Chorus 2': new_lines}), self.brief, self.root)
        with self.assertRaisesRegex(ValueError, '曲库来源'):
            validate_draft(dict(self.draft, source_notes=[]), self.brief, self.root)

    def test_pending_legacy_brief_keeps_untargeted_lock_and_inspiration_note(self):
        brief = dict(self.brief, writing_mode='取材后新写', fixed_lines=['你给过的好'])
        self.draft['source_notes'][0]['lyric'] = ''
        result = validate_draft(self.draft, brief, self.root)
        self.assertEqual(result['locked_line_count'], 1)
        self.draft['Chorus 2'][-1] = '梦醒太早'
        with self.assertRaisesRegex(ValueError, '保留锁句'):
            validate_draft(self.draft, brief, self.root)

    def test_only_locked_occurrence_is_exempt_from_rhyme_gate(self):
        brief = dict(self.brief, fixed_sections={'Verse 1': ['那年冬天']})
        self.draft['Verse 1'] = ['那年冬天']
        report = validate_draft(self.draft, brief, self.root)
        self.assertFalse(report['rhyme_ok'])
        self.assertEqual([(r['section'], r['line_no']) for r in report['locked_rhyme_issues']], [('Verse 1', 1)])
        self.draft['Verse 2'] = ['那年冬天']
        with self.assertRaisesRegex(ValueError, 'Verse 2 第1行'):
            validate_draft(self.draft, brief, self.root)

    def test_written_from_material_can_have_no_linewise_citations(self):
        brief = dict(self.brief, writing_mode='取材后新写')
        report = validate_draft(dict(self.draft, source_notes=[]), brief, self.root)
        self.assertTrue(report['rhyme_ok'])
        self.draft['source_notes'][0]['line_no'] = 2
        with self.assertRaisesRegex(ValueError, '核对'):
            validate_draft(self.draft, brief, self.root)

    def test_strict_uses_given_original_and_requires_paraphrase_for_each_editable_line(self):
        brief = dict(self.brief, writing_mode='严格保意仿写', source_text=['我一直等到老'])
        with self.assertRaisesRegex(ValueError, '核对'):
            validate_draft(self.draft, brief, self.root)
        self.draft['source_notes'] = [dict(source='用户原稿', song='用户原稿', line_no=1, original='我一直等到老',
                                           meaning='我等到了年老', lyric='等到老')]
        self.assertTrue(validate_draft(self.draft, brief, self.root)['rhyme_ok'])
        self.draft['Verse 2'] = ['街角有只猫']
        with self.assertRaisesRegex(ValueError, '缺少可改行'):
            validate_draft(self.draft, brief, self.root)
        self.draft['Verse 2'] = ['我一直等到老！']
        self.draft['source_notes'].append(dict(self.draft['source_notes'][0], lyric='我一直等到老！'))
        with self.assertRaisesRegex(ValueError, '换一种表达'):
            validate_draft(self.draft, brief, self.root)

    def test_prepare_strict_user_text_needs_no_retrieval_hit_and_includes_shared_skill(self):
        for relpath, content in [('skills/xiachen-local-core/SKILL.md', '共同写词技能'),
                                 ('skills/xiachen-local-core/references/batch_prompt.md', '批量交稿要求')]:
            path = self.root / relpath
            path.parent.mkdir(parents=True)
            path.write_text(content, encoding='utf-8')
        brief = dict(id='s1', theme='木偶', writing_mode='严格保意仿写', source_text=['我一直等到老'], rhyme='遥条')
        output = self.root / 'prepared'
        prepare([brief], output, self.root)
        self.assertEqual(read_json(output / 'briefs.json')['tasks'][0]['source_contexts'], [])
        prompt = (output / 'agent_prompt.md').read_text(encoding='utf-8')
        for fragment in ('共同写词技能', '批量交稿要求', '我一直等到老'):
            self.assertIn(fragment, prompt)

    def test_prepare_scoped_materials_keeps_chart_evidence_and_verifiable_source_rows(self):
        brief = dict(id='s1', theme='老去', rhyme='遥条', artists=['甲'], songs=['测试歌'], grade='B')
        strict = dict(id='s2', theme='锁句', rhyme='遥条', writing_mode='严格保意仿写', source_text=['原稿'])
        hit = dict(source='测试库', song='测试歌', section='Chorus', first=1, last=1,
                   text='一直到老', score=.8, grade='B', role='分级取材兼当期榜单参照',
                   charts=[dict(name='测试榜', issue_date='2026-11-26', rank=9)])
        output = self.root / 'prepared'
        response = CompletedProcess([], 0, json.dumps([[hit]]), '')
        with patch('song_workflow.subprocess.run', return_value=response) as query, \
                patch('song_workflow.batch_writing_rules', return_value='写词规则'):
            prepare([brief, strict], output, self.root)
        requests = json.loads(query.call_args.kwargs['input'])
        self.assertEqual(requests, [dict(theme='老去', limit=8, artists=['甲'], songs=['测试歌'], grade='B')])
        task, original = read_json(output / 'briefs.json')['tasks']
        result, = task['passages']
        self.assertEqual(result['rows'], task['source_contexts'][0]['rows'])
        self.assertEqual(result['last_line_final'], 'ao')
        self.assertEqual(result['charts'], hit['charts'])
        self.assertEqual(original['passages'], [])

    def test_prepare_fresh_with_no_material_in_requested_artist_fails_before_writing(self):
        brief = dict(id='s1', theme='老去', rhyme='遥条', artists=['某歌手'], writing_mode='取材后新写')
        output = self.root / 'prepared'
        with patch('song_workflow.batch_materials', return_value={'s1': []}), \
                self.assertRaisesRegex(ValueError, '没有检索到素材'):
            prepare([brief], output, self.root)
        self.assertFalse(output.exists())


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.runner = Runner()
        self.job = {'id': 'pilot', 'title': '测试', 'lyrics': '测试歌词', 'style_en': 'Mandarin pop'}

    def call(self, job=None, collect_only=False):
        db = ledger(self.root)
        try:
            return execute_job(db, self.runner, job or self.job, collect_only, self.root)
        finally:
            db.close()

    def test_resume_and_new_batch_reuse(self):
        self.call()
        result = self.call(dict(self.job, id='another-batch'))
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(result['suno_ids'], ['test-audio-id'])
        self.call()
        self.assertEqual(self.runner.creates, 1)
        self.assertEqual(self.runner.collects, 1)

    def test_lost_response_never_creates_again(self):
        self.runner.fail_create = True
        self.assertIn('error', self.call())
        self.runner.fail_create = False
        self.assertEqual(self.call()['status'], 'unknown')
        self.assertEqual(self.runner.creates, 1)
        recover_ids('pilot', ['recovered-audio-id'], self.root)
        self.assertEqual(self.call()['status'], 'complete')
        self.assertEqual(self.runner.creates, 1)

    def test_collect_error_retains_ids(self):
        self.call()
        self.runner.fail_collect = True
        self.assertIn('error', self.call())
        self.runner.fail_collect = False
        self.assertEqual(self.call()['status'], 'complete')
        self.assertEqual(self.runner.creates, 1)

    def test_concurrent_submit_creates_once(self):
        ledger(self.root).close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: self.call(), range(2)))
        self.assertEqual(self.runner.creates, 1)

    def test_same_id_with_changed_payload_is_rejected(self):
        self.call()
        with self.assertRaises(ValueError):
            self.call(dict(self.job, lyrics='修改的歌词'))
        self.assertEqual(self.runner.creates, 1)

    def test_collect_cannot_create(self):
        self.assertEqual(self.call(collect_only=True)['status'], 'not_submitted')
        self.assertEqual(self.runner.creates, 0)

    def test_existing_unknown_pilot_is_respected(self):
        write_json(self.root / 'music_jobs/suno_20261119/jobs.json', [self.job])
        write_json(self.root / 'local_data/suno_pilot/receipt.json', {'status': 'unknown', 'suno_ids': []})
        self.assertEqual(self.call()['status'], 'unknown')
        self.assertEqual(self.runner.creates, 0)

    def test_locked_chorus_is_checked_before_numeric_analysis(self):
        draft = {key: ['生活'] for key in ('Verse 1', 'Verse 2', 'Chorus 1', 'Chorus 2')}
        draft.update(title='测试', style_en='Mandarin pop', style_reason_zh='直白', review='检查完成')
        brief = {'fixed_sections': {'Chorus 1': ['用户锁定原文']}}
        with self.assertRaisesRegex(ValueError, '锁定'):
            validate_draft(draft, brief, self.root)

    def test_archive_rejects_html_then_saves_real_audio_and_reuses_it(self):
        self.call()
        self.call()
        folder = self.root / 'batch'
        write_json(folder / 'jobs.json', [self.job])
        with patch('song_workflow.urllib.request.urlopen', return_value=io.BytesIO(b'<html>error</html>')):
            result = archive(folder, self.root)
        self.assertEqual(result[0]['assets'], [])
        self.assertTrue(result[0]['errors'])
        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(16000)
            stream.writeframes(b'\0\0' * 1600)
        with patch('song_workflow.urllib.request.urlopen', return_value=io.BytesIO(buffer.getvalue())):
            result = archive(folder, self.root)
        self.assertEqual(result[0]['assets'][0]['format'], 'wav')
        with patch('song_workflow.urllib.request.urlopen', side_effect=AssertionError('不应重复下载')):
            self.assertEqual(archive(folder, self.root)[0]['status'], 'archived')


if __name__ == '__main__':
    unittest.main()
