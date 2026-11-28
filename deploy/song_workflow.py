"""Prepare corpus-grounded agent briefs and execute durable private-Suno jobs."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.parse import urlparse

from pypinyin import lazy_pinyin, Style

from existing_suno import existing_runner
from lyric_fast import RHYME_GROUPS, SECTIONS, check_draft, norm

ROOT = Path(__file__).resolve().parents[1]
STRICT, MIX, FRESH = '严格保意仿写', '曲库组合改编', '取材后新写'


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, prefix='.' + path.name,
                                     encoding='utf-8', delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def validate_ids(items):
    if not isinstance(items, list) or not items:
        raise ValueError('任务必须是非空 JSON 数组')
    ids = [item.get('id') for item in items]
    if any(not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', key) for key in ids):
        raise ValueError('每首歌的 id 仅使用英文字母、数字、横线或下划线')
    if len(set(ids)) != len(ids):
        raise ValueError('同一批次的 id 不能重复')


def writing_constraints(brief):
    mode = brief.get('writing_mode', MIX)
    if mode not in (STRICT, MIX, FRESH):
        raise ValueError('writing_mode 使用严格保意仿写、曲库组合改编或取材后新写')
    source_text = brief.get('source_text', [])
    if not isinstance(source_text, list) or any(not isinstance(s, str) or not s.strip() for s in source_text):
        raise ValueError('source_text 应为逐行的用户原稿')
    fixed = brief.get('fixed_sections', {})
    if not isinstance(fixed, dict):
        raise ValueError('fixed_sections 应按段落提供锁定原文')
    locks = {}
    for section, lines in fixed.items():
        if section not in SECTIONS or not isinstance(lines, list) or not lines or any(
                not isinstance(s, str) or not s.strip() for s in lines):
            raise ValueError('锁定段落无效：' + str(section))
        locks.update({(section, i): text for i, text in enumerate(lines, 1)})
    fixed_lines = brief.get('fixed_lines', [])
    if not isinstance(fixed_lines, list):
        raise ValueError('fixed_lines 应为锁句列表')
    for lock in fixed_lines:
        if isinstance(lock, str) and lock.strip():
            continue  # Legacy untargeted locks are matched to their positions in the draft.
        if not isinstance(lock, dict):
            raise ValueError('每条锁句需要 section、line_no 和 text')
        section, i, text = lock.get('section'), lock.get('line_no'), lock.get('text')
        if section not in SECTIONS or type(i) is not int or i < 1 or not isinstance(text, str) or not text.strip():
            raise ValueError('锁句需要有效段落、从1起的行号和原文')
        if (section in fixed and i > len(fixed[section])) or locks.get((section, i), text) != text:
            raise ValueError(f'锁句与同位置要求冲突：{section} 第{i}行')
        locks[section, i] = text
    return mode, locks


def batch_writing_rules(root, briefs):
    skill_dir = root / 'skills/xiachen-local-core'
    rules = (skill_dir / 'SKILL.md').read_text(encoding='utf-8')
    template = (skill_dir / 'references/batch_prompt.md').read_text(encoding='utf-8')
    sections = [rules, template]
    alternate_ids = [b['id'] for b in briefs
                     if b.get('writing_template') == 'xiachen-lyric-alternate']
    if alternate_ids:
        alternate = (root / 'skills/xiachen-lyric-alternate/SKILL.md').read_text(encoding='utf-8')
        sections.append('以下交替模板仅用于任务 ' + '、'.join(alternate_ids) + '。\n' + alternate)
    return '\n\n'.join(sections)


def batch_materials(briefs, root):
    requests = []
    for brief in briefs:
        request = {'theme': brief.get('search', brief['theme']), 'limit': 8}
        for key in ('artists', 'songs', 'grade'):
            if key in brief:
                request[key] = brief[key]
        requests.append(request)
    process = subprocess.run([sys.executable, root / 'local.py', 'semantic', 'materials-batch'],
                             input=json.dumps(requests, ensure_ascii=False), capture_output=True, text=True)
    if process.returncode:
        raise RuntimeError('批量取材未完成：' + process.stderr.strip())
    results = json.loads(process.stdout)
    if not isinstance(results, list) or len(results) != len(briefs):
        raise ValueError('取材结果与任务数不一致')
    return {brief['id']: hits for brief, hits in zip(briefs, results)}


def prepare(briefs, output, root=ROOT):
    validate_ids(briefs)
    for brief in briefs:
        writing_constraints(brief)
        if not isinstance(brief.get('theme'), str) or not brief['theme'].strip():
            raise ValueError('每首必须有 theme')
        if brief.get('rhyme') not in RHYME_GROUPS:
            raise ValueError('rhyme 使用十三辙名称，例如 梭波、江阳、中东')
    # With a specified original, strict rewriting takes its meaning solely from that text.
    search_briefs = [b for b in briefs if b.get('writing_mode') != STRICT or not b.get('source_text')]
    master = root / 'data/library/zhongxiacheng_lyrics_library.jsonl'
    started = time.monotonic()
    passages = batch_materials(search_briefs, root) if search_briefs else {}
    retrieval_seconds = round(time.monotonic() - started, 4) if search_briefs else 0
    raw = master.read_bytes()
    contexts = {(p['source'], p['song']): [] for found in passages.values() for p in found}
    if contexts:
        for line in raw.splitlines():
            row = json.loads(line)
            key = row['source'], row['song']
            if key in contexts:
                contexts[key].append(row)
    tasks = []
    for brief in briefs:
        found = passages.get(brief['id'], [])
        mode = brief.get('writing_mode', MIX)
        if not found and (mode == MIX or (mode == STRICT and not brief.get('source_text'))
                          or (mode == FRESH and any(brief.get(k) for k in ('artists', 'songs', 'grade')))):
            raise ValueError('没有检索到素材，请调整搜索词：' + brief['id'])
        for p in found:
            rows = [r for r in contexts[p['source'], p['song']]
                    if r['section'] == p['section'] and p['first'] <= r['line_no'] <= p['last']]
            if not rows or '\n'.join(r['text'] for r in rows) != p['text']:
                raise ValueError('取材片段与主库不一致，请重新准备批次：' + p['song'])
            ending = re.sub(r'[^\u4e00-\u9fff]', '', rows[-1]['text'])[-1:]
            p['rows'] = rows
            p['last_line_final'] = lazy_pinyin(ending, style=Style.FINALS)[0] if ending else ''
        source_keys = list(dict.fromkeys((p['source'], p['song']) for p in found))
        tasks.append(dict(brief, writing_mode=mode, passages=found,
                          source_contexts=[{'source': key[0], 'song': key[1], 'rows': contexts[key]}
                                           for key in source_keys]))
    pack = {'library_sha256': hashlib.sha256(raw).hexdigest(), 'tasks': tasks,
            'retrieval_seconds': retrieval_seconds, 'status': 'awaiting_agent_drafts'}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'briefs.json', pack)
    prompt = batch_writing_rules(root, briefs) + '\n\n```json\n' + json.dumps(pack, ensure_ascii=False, indent=2) + '\n```\n'
    (output / 'agent_prompt.md').write_text(prompt, encoding='utf-8')
    return {'status': pack['status'], 'songs': len(tasks), 'path': str(output),
            'retrieval_seconds': retrieval_seconds}


def validate_draft(draft, brief, root=ROOT):
    request = brief
    if 'writing_mode' not in brief and 'writing_mode' in draft:
        request = dict(brief, writing_mode=draft['writing_mode'])
    mode, locks = writing_constraints(request)
    if draft.get('writing_mode', mode) != mode:
        raise ValueError('成稿写词模式与任务不符')
    for field in ('title', 'style_en', 'style_reason_zh', 'review'):
        if not isinstance(draft.get(field), str) or not draft[field].strip():
            raise ValueError('缺少字段：' + field)
    if re.search(r'[\u4e00-\u9fff]', draft['style_en']) or not re.search(r'[A-Za-z]', draft['style_en']):
        raise ValueError('style_en 必须使用英文')
    for section in SECTIONS:
        lines = draft.get(section)
        if not isinstance(lines, list) or not lines or any(not isinstance(t, str) or not t.strip() for t in lines):
            raise ValueError('缺少完整段落：' + section)
    lines_by_position = {(section, i): text for section in SECTIONS for i, text in enumerate(draft[section], 1)}
    for section, lines in brief.get('fixed_sections', {}).items():
        if draft.get(section) != lines:
            raise ValueError('用户锁定的段落被改动：' + section)
    for text in brief.get('fixed_lines', []):
        if isinstance(text, str):
            matches = {pos: value for pos, value in lines_by_position.items() if value == text}
            if not matches:
                raise ValueError('未逐字保留锁句：' + text)
            for pos, value in matches.items():
                locks.setdefault(pos, value)
    for position, text in locks.items():
        if lines_by_position.get(position) != text:
            raise ValueError(f'用户锁定的原文被改动：{position[0]} 第{position[1]}行')
    editable = {text for pos, text in lines_by_position.items() if pos not in locks}
    allowed = {(p['source'], p['song'], r['line_no'], r['text'])
               for p in brief.get('source_contexts', brief.get('passages', [])) for r in p['rows']}
    originals = {('用户原稿', '用户原稿', i, text) for i, text in enumerate(brief.get('source_text', []), 1)}
    if mode == STRICT and originals:
        allowed = originals
    else:
        allowed.update(originals)
    references = draft.get('source_notes')
    if not isinstance(references, list):
        raise ValueError('source_notes 应为来源记录列表')
    all_lines = set(lines_by_position.values())
    referenced = set()
    corpus_adaptations = set()
    for ref in references:
        if not isinstance(ref, dict):
            raise ValueError('来源记录格式无效')
        key = (ref.get('source'), ref.get('song'), ref.get('line_no'), ref.get('original'))
        if (not all(isinstance(ref.get(k), str) for k in ('source', 'song', 'original', 'meaning', 'lyric'))
                or type(ref.get('line_no')) is not int or key not in allowed
                or not ref['meaning'].strip()
                or (ref['lyric'] not in all_lines and not (mode == FRESH and ref['lyric'] == ''))):
            raise ValueError('来源或改写对应关系无法核对')
        referenced.add(ref['lyric'])
        if key not in originals:
            corpus_adaptations.add(ref['lyric'])
    if mode == MIX and editable and not editable.intersection(corpus_adaptations):
        raise ValueError('曲库组合改编须记录可改行对应的曲库来源')
    if mode == STRICT:
        if editable - referenced:
            raise ValueError('严格保意仿写缺少可改行的原文与本义对照')
        original_text = {norm(key[3]) for key in allowed}
        if any(norm(line) in original_text for line in editable):
            raise ValueError('严格保意仿写须为可改行换一种表达')
    # check_draft's cache is shared with the existing lyric-check command.
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'draft.json'
        write_json(path, draft)
        report = check_draft(path, brief['rhyme'], root)
    report['writing_mode'] = mode
    report['locked_line_count'] = len(locks)
    report['locked_rhyme_issues'] = []
    bad = []
    positions = (pos for pos, text in lines_by_position.items() if norm(text))
    for (section, i), rhyme in zip(positions, report['rhymes']):
        if not rhyme['ok']:
            if (section, i) in locks:
                report['locked_rhyme_issues'].append(dict(rhyme, section=section, line_no=i))
            else:
                bad.append(f"{section} 第{i}行 {rhyme['text']}")
    if bad:
        raise ValueError('韵脚未通过：' + ' / '.join(bad))
    return report


def stage(folder, drafts, root=ROOT):
    folder = Path(folder)
    pack = read_json(folder / 'briefs.json')
    current = hashlib.sha256((root / 'data/library/zhongxiacheng_lyrics_library.jsonl').read_bytes()).hexdigest()
    if current != pack['library_sha256']:
        raise ValueError('主库已变化，请重新准备批次以核对来源')
    validate_ids(drafts)
    tasks = {task['id']: task for task in pack['tasks']}
    if {d['id'] for d in drafts} != set(tasks):
        raise ValueError('成稿 id 必须与该批次全部任务一一对应')
    jobs = []
    reports = {}
    for draft in drafts:
        brief = tasks[draft['id']]
        reports[draft['id']] = validate_draft(draft, brief, root)
        lyrics = '\n\n'.join('[' + section + ']\n' + '\n'.join(draft[section]) for section in SECTIONS)
        jobs.append({'id': draft['id'], 'title': draft['title'], 'lyrics': lyrics,
                     'style_en': draft['style_en']})
    ledger_path = root / 'local_data/song_workflow/jobs.sqlite'
    if ledger_path.exists():
        with sqlite3.connect(ledger_path) as db:
            for job in jobs:
                previous = db.execute('SELECT fingerprint FROM jobs WHERE id=?', (job['id'],)).fetchone()
                if previous and previous[0] != fingerprint(job):
                    raise ValueError('该id已有提交记录，修改后请使用新id：' + job['id'])
    write_json(folder / 'drafts.json', drafts)
    write_json(folder / 'checks.json', reports)
    write_json(folder / 'jobs.json', jobs)
    return {'status': 'ready', 'songs': len(jobs), 'path': str(folder),
            'similarity': 'recorded internal metric; no platform duplicate result',
            'meaning_review': 'agent-written review retained; not established by numeric checks'}


def fingerprint(job):
    content = {k: job[k] for k in ('title', 'lyrics', 'style_en')}
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def compose(folder, root=ROOT):
    folder = Path(folder).resolve()
    if (folder / 'jobs.json').exists():
        return {'status': 'ready', 'songs': len(read_json(folder / 'jobs.json')), 'reused': True}
    candidates = [shutil.which('codex'),
                  '/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex',
                  '/opt/codex/bin/codex']
    cli = next((str(p) for p in candidates if p and Path(p).is_file()), None)
    if cli is None:
        raise RuntimeError('未找到已登录的 Codex CLI，请在本地 Codex 中执行 agent_prompt.md 的创作任务')
    properties = {key: {'type': 'string'} for key in
                  ('id', 'title', 'style_en', 'style_reason_zh', 'review')}
    properties.update({key: {'type': 'array', 'items': {'type': 'string'}} for key in SECTIONS})
    properties['writing_mode'] = {'type': 'string', 'enum': [STRICT, MIX, FRESH]}
    ref_properties = {key: {'type': 'string'} for key in
                      ('source', 'song', 'original', 'meaning', 'lyric')}
    ref_properties['line_no'] = {'type': 'integer'}
    properties['source_notes'] = {'type': 'array', 'items': {
        'type': 'object', 'properties': ref_properties, 'required': list(ref_properties),
        'additionalProperties': False}}
    schema = {'type': 'object', 'properties': {'drafts': {'type': 'array', 'items': {
        'type': 'object', 'properties': properties, 'required': list(properties),
        'additionalProperties': False}}}, 'required': ['drafts'], 'additionalProperties': False}
    schema_path = folder / 'output_schema.json'
    write_json(schema_path, schema)
    prompt = (folder / 'agent_prompt.md').read_text(encoding='utf-8')
    current_rules = batch_writing_rules(root, read_json(folder / 'briefs.json')['tasks'])
    if current_rules not in prompt:
        # Keep task-specific notes from older pending batches and apply the current shared rules.
        prompt += '\n\n本批任务和用户定稿继续有效。通用写词规范以此版本为准。\n' + current_rules
    prompt = (root / 'AGENTS.md').read_text(encoding='utf-8') + '\n\n' + prompt
    prompt += '\n只输出符合schema的JSON对象，drafts字段为成稿数组。全部资料已给定，请直接创作。'
    prompt += '\n无需调用工具或访问外部服务。当前任务只写歌词和英文Style。'
    message_path = folder / 'agent_output.json'
    for attempt in range(2):
        message_path.unlink(missing_ok=True)
        process = subprocess.run([cli, 'exec', '--skip-git-repo-check', '--sandbox', 'read-only',
            '--ignore-user-config', '--ephemeral', '--cd', str(folder),
            '--output-schema', str(schema_path), '--output-last-message', str(message_path), '-'],
            input=prompt, text=True, capture_output=True, timeout=600)
        (folder / f'agent_attempt_{attempt+1}.log').write_text(
            process.stderr + '\n' + process.stdout, encoding='utf-8')
        if process.returncode or not message_path.is_file():
            raise RuntimeError('创作CLI未完成，请查看批次中的 agent_attempt 日志')
        drafts = read_json(message_path)['drafts']
        try:
            return stage(folder, drafts, root)
        except ValueError as exc:
            if attempt:
                raise
            prompt += '\n上一版检查反馈：' + str(exc)
            prompt += '\n上一版输出：' + json.dumps(drafts, ensure_ascii=False)
            prompt += '\n请修正具体错误后返回整批完整JSON，保留用户锁定原文。'


def ledger(root=ROOT):
    path = root / 'local_data/song_workflow/jobs.sqlite'
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('''CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE NOT NULL, payload TEXT NOT NULL,
        result TEXT NOT NULL, error TEXT, updated_at TEXT NOT NULL)''')
    db.commit()
    return db


def now():
    return datetime.now(timezone.utc).isoformat()


def result_ids(result):
    ids = result.get('suno_ids', [])
    if not isinstance(ids, list) or any(not isinstance(key, str) or not key.strip() for key in ids):
        raise ValueError('Suno 返回的 ID 格式异常')
    return ids


def execute_job(db, runner, job, collect_only=False, root=ROOT):
    digest = fingerprint(job)
    # Hold a write transaction only while reserving. Remote calls happen after commit.
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT * FROM jobs WHERE id=? OR fingerprint=?', (job['id'], digest)).fetchall()
        if len(row) > 1 or (row and row[0]['fingerprint'] != digest):
            raise ValueError('同一 id 的歌词或风格发生变化，请使用新 id')
        if row:
            record = row[0]
            previous = json.loads(record['result'])
            job = json.loads(record['payload'])
            created = False
        else:
            if collect_only:
                return {'id': job['id'], 'status': 'not_submitted'}
            # Reuse legacy pilot receipts, including unresolved reservations.
            legacy = root / 'local_data/suno_pilot/receipt.json'
            pilot_jobs = root / 'music_jobs/suno_20261119/jobs.json'
            previous = {'status': 'unknown', 'suno_ids': [], 'creation_requested': True}
            created = True
            if legacy.exists() and pilot_jobs.exists() and fingerprint(read_json(pilot_jobs)[0]) == digest:
                previous = read_json(legacy)
                created = False
            db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?)',
                (job['id'], digest, json.dumps(job, ensure_ascii=False),
                 json.dumps(previous, ensure_ascii=False), None, now()))
    if previous.get('status') == 'complete':
        return dict(previous, id=job['id'], reused=True)
    ids = result_ids(previous)
    if not created and not ids:
        return dict(previous, id=job['id'], message='已有提交预留但缺少ID，请核对私人入口台账后补录，避免重复提交。')
    try:
        result = runner.generate(root, job) if created else runner.collect(root, dict(job, suno_ids=ids))
        if not isinstance(result, dict):
            raise ValueError('私人入口返回格式异常')
        result = dict(result, listening_review_complete=False)
        returned_ids = result_ids(result)
        if ids and not returned_ids:
            result['suno_ids'] = ids
        if not result_ids(result):
            result['status'] = 'unknown'
        links = result.get('audio_urls') or result.get('song_urls')
        if result.get('status') == 'complete' and not links:
            result['status'] = 'submitted'
        with db:
            db.execute('UPDATE jobs SET result=?, error=NULL, updated_at=? WHERE id=?',
                (json.dumps(result, ensure_ascii=False), now(), job['id']))
        return dict(result, id=job['id'])
    except Exception as exc:
        with db:
            db.execute('UPDATE jobs SET error=?, updated_at=? WHERE id=?', (str(exc), now(), job['id']))
        return dict(previous, id=job['id'], error=str(exc))


def run_jobs(folder, limit, collect_only=False, root=ROOT):
    jobs = read_json(Path(folder) / 'jobs.json')
    validate_ids(jobs)
    runner = existing_runner()
    if not collect_only:
        doctor = runner.doctor()
        if not doctor.get('cli_exists') or not doctor.get('logged_in'):
            raise RuntimeError('本机私人入口尚未登录或 CLI 缺失')
        probe = runner.probe(root)
        if probe.get('status') != 'connected':
            raise RuntimeError(str(probe.get('message') or 'Suno 只读连接检查未通过'))
    db = ledger(root)
    try:
        results = [execute_job(db, runner, job, collect_only, root) for job in jobs[:limit]]
    finally:
        db.close()
    write_json(Path(folder) / 'results.json', results)
    return results


def recover_ids(job_id, ids, root=ROOT):
    result_ids({'suno_ids': ids})
    db = ledger(root)
    try:
        with db:
            row = db.execute('SELECT result FROM jobs WHERE id=?', (job_id,)).fetchone()
            if not row:
                raise ValueError('本机台账没有该任务')
            previous = json.loads(row['result'])
            if result_ids(previous) or previous.get('status') == 'complete':
                raise ValueError('该任务已有ID或已完成，请使用 collect')
            result = dict(previous, status='submitted', suno_ids=ids,
                          message='已补录核实过的私人入口ID，等待collect查询')
            db.execute('UPDATE jobs SET result=?, updated_at=? WHERE id=?',
                       (json.dumps(result, ensure_ascii=False), now(), job_id))
        return result
    finally:
        db.close()


def archive(folder, root=ROOT):
    folder = Path(folder)
    jobs = read_json(folder / 'jobs.json')
    db = ledger(root)
    summaries = []
    try:
        for job in jobs:
            digest = fingerprint(job)
            record = db.execute('SELECT result FROM jobs WHERE fingerprint=?', (digest,)).fetchone()
            result = json.loads(record['result']) if record else {}
            destination = root / 'downloads' / digest
            destination.mkdir(parents=True, exist_ok=True)
            manifest = destination / 'assets.json'
            saved = read_json(manifest) if manifest.exists() else []
            errors = []
            urls = result.get('audio_urls') or []
            for url in urls:
                temporary = None
                try:
                    if not isinstance(url, str) or urlparse(url).scheme != 'https':
                        raise ValueError('音频直链必须为HTTPS')
                    previous = next((a for a in saved if a['url'] == url), None)
                    if previous:
                        path = destination / previous['file']
                        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == previous['sha256']:
                            continue
                    with tempfile.NamedTemporaryFile(dir=destination, delete=False) as stream:
                        temporary = Path(stream.name)
                        with urllib.request.urlopen(url, timeout=45) as response:
                            header = response.read(16)
                            if header[:4] == b'RIFF' and header[8:12] == b'WAVE':
                                extension = '.wav'
                            elif header[:3] == b'ID3' or (len(header) > 1 and header[0] == 255 and header[1] & 224 == 224):
                                extension = '.mp3'
                            elif header[:4] == b'fLaC':
                                extension = '.flac'
                            elif header[:4] == b'OggS':
                                extension = '.ogg'
                            elif header[4:8] == b'ftyp':
                                extension = '.m4a'
                            else:
                                raise ValueError('返回内容未识别为音频文件')
                            stream.write(header)
                            while chunk := response.read(1024 * 1024):
                                stream.write(chunk)
                    sha = hashlib.sha256(temporary.read_bytes()).hexdigest()
                    target = destination / (sha[:16] + extension)
                    temporary.replace(target)
                    saved = [a for a in saved if a['url'] != url]
                    saved.append({'url': url, 'file': target.name, 'bytes': target.stat().st_size,
                                  'sha256': sha, 'format': extension[1:]})
                    write_json(manifest, saved)
                except (OSError, ValueError) as exc:
                    errors.append(str(exc))
                finally:
                    if temporary:
                        temporary.unlink(missing_ok=True)
            write_json(destination / 'metadata.json', dict(job, result=result, assets=saved, errors=errors))
            summaries.append({'id': job['id'], 'assets': saved, 'errors': errors,
                              'status': 'archived' if saved and not errors else 'pending',
                              'message': '' if urls else '尚无平台返回的音频直链'})
    finally:
        db.close()
    return summaries


def main():
    parser = argparse.ArgumentParser(description='主库检索 → Agent写词/英文Style → 检查 → 私人Suno任务台账')
    commands = parser.add_subparsers(dest='command', required=True)
    prepare_parser = commands.add_parser('prepare', help='批量检索并生成 Agent 创作任务')
    prepare_parser.add_argument('briefs', type=Path)
    prepare_parser.add_argument('--output', type=Path, required=True)
    stage_parser = commands.add_parser('stage', help='检查成稿并准备生成任务')
    stage_parser.add_argument('folder', type=Path)
    stage_parser.add_argument('drafts', type=Path)
    compose_parser = commands.add_parser('compose', help='调用已登录Codex CLI写词、匹配英文Style并检查')
    compose_parser.add_argument('folder', type=Path)
    archive_parser = commands.add_parser('archive', help='保存平台已返回的真实音频直链及元数据')
    archive_parser.add_argument('folder', type=Path)
    for name in ('run', 'collect'):
        sub = commands.add_parser(name, help='提交任务' if name == 'run' else '仅按已有ID查回')
        sub.add_argument('folder', type=Path)
        sub.add_argument('--limit', type=int, default=1)
    commands.add_parser('status', help='读取本机执行台账')
    recover_parser = commands.add_parser('recover', help='补录从私人入口台账核实的ID')
    recover_parser.add_argument('id')
    recover_parser.add_argument('--suno-id', action='append', required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        result = prepare(read_json(args.briefs), args.output)
    elif args.command == 'stage':
        result = stage(args.folder, read_json(args.drafts))
    elif args.command == 'compose':
        result = compose(args.folder)
    elif args.command == 'archive':
        result = archive(args.folder)
    elif args.command in ('run', 'collect'):
        if args.limit < 1:
            raise ValueError('limit 必须大于零')
        result = run_jobs(args.folder, args.limit, args.command == 'collect')
    elif args.command == 'recover':
        result = recover_ids(args.id, args.suno_id)
    else:
        db = ledger()
        try:
            result = [dict(row, result=json.loads(row['result'])) for row in
                      db.execute('SELECT id, result, error, updated_at FROM jobs ORDER BY updated_at')]
        finally:
            db.close()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.command in ('run', 'collect'):
        return 0 if all(item.get('status') in ('complete', 'submitted', 'not_submitted') and
                        not item.get('error') for item in result) else 1
    if args.command == 'archive':
        return 0 if all(item['status'] == 'archived' for item in result) else 1
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, RuntimeError, OSError, ImportError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        print('工作流未完成：' + str(exc), file=sys.stderr)
        raise SystemExit(1)
