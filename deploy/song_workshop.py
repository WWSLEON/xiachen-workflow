"""Local song workshop. UI actions call the same checked CLI workflow."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import urlparse
import uuid
import webbrowser

from existing_suno import existing_runner
from song_workflow import ROOT, archive, compose, fingerprint, ledger, prepare, read_json, run_jobs, write_json

BATCH_ROOT = ROOT / 'music_jobs/workshop'
TOKEN = secrets.token_urlsafe(32)
WORKERS = ThreadPoolExecutor(max_workers=2)
ACTIVE = set()
LOCK = threading.Lock()


def folders():
    BATCH_ROOT.mkdir(parents=True, exist_ok=True)
    return {p.name: p for p in sorted(BATCH_ROOT.iterdir(), reverse=True)
            if p.is_dir() and (p / 'briefs.json').is_file()}


def snapshot():
    db = ledger()
    try:
        receipts = {r['fingerprint']: json.loads(r['result']) for r in
                    db.execute('SELECT fingerprint,result FROM jobs')}
    finally:
        db.close()
    result = []
    for key, folder in folders().items():
        pack = read_json(folder / 'briefs.json')
        jobs = read_json(folder / 'jobs.json') if (folder / 'jobs.json').exists() else []
        drafts = read_json(folder / 'drafts.json') if (folder / 'drafts.json').exists() else []
        checks = read_json(folder / 'checks.json') if (folder / 'checks.json').exists() else {}
        state = read_json(folder / 'ui_state.json') if (folder / 'ui_state.json').exists() else {}
        with LOCK:
            active = key in ACTIVE
        if state.get('active') and not active:
            state = dict(state, message='上次运行已中断，可继续创作或按已有ID查询', active=False)
        result.append({'id': key, 'tasks': [{'id': t['id'], 'theme': t['theme']} for t in pack['tasks']],
                       'state': state, 'active': active,
                       'jobs': [dict(job, receipt=receipts.get(fingerprint(job), {}),
                                     assets=read_json(ROOT / 'downloads' / fingerprint(job) / 'assets.json')
                                     if (ROOT / 'downloads' / fingerprint(job) / 'assets.json').exists() else [],
                                     asset_folder=fingerprint(job),
                                     draft=next((d for d in drafts if d['id'] == job['id']), {}),
                                     check=checks.get(job['id'], {})) for job in jobs]})
    return result


def background(folder, action, limit=1):
    key = folder.name
    with LOCK:
        if key in ACTIVE:
            raise ValueError('该批次正在执行')
        ACTIVE.add(key)

    def work():
        try:
            write_json(folder / 'ui_state.json', {'active': True, 'action': action, 'message': '正在处理'})
            if action == 'compose':
                compose(folder)
                message = '歌词、英文提示词和检查结果已保存'
            elif action == 'archive':
                results = archive(folder)
                message = '；'.join(str(r['message'] or r['errors'] or r['status']) for r in results)
            else:
                results = run_jobs(folder, limit, collect_only=action == 'collect')
                while results and all(r.get('status') in ('submitted', 'complete') and
                                      not r.get('error') for r in results) and any(
                                      r.get('status') == 'submitted' for r in results):
                    write_json(folder / 'ui_state.json', {'active': True, 'action': action,
                                                         'message': 'Suno处理中，正在按已有ID查回'})
                    time.sleep(10)
                    results = run_jobs(folder, limit, collect_only=True)
                message = '；'.join(str(r.get('error') or r.get('message') or r.get('status')) for r in results)
                if results and all(r.get('status') == 'complete' for r in results):
                    archives = archive(folder)
                    if any(r['status'] != 'archived' for r in archives):
                        message += '；部分作品尚无可保存的音频直链，请检查候选链接'
            write_json(folder / 'ui_state.json', {'active': False, 'action': action, 'message': message})
        except Exception as exc:
            write_json(folder / 'ui_state.json', {'active': False, 'action': action,
                                                 'message': str(exc), 'error': True})
        finally:
            with LOCK:
                ACTIVE.discard(key)

    WORKERS.submit(work)


class Handler(BaseHTTPRequestHandler):
    def send(self, value, status=200, content_type='application/json; charset=utf-8'):
        data = value.encode('utf-8') if isinstance(value, str) else json.dumps(value, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def valid_host(self):
        return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',
                                            f'localhost:{self.server.server_port}')

    def do_GET(self):
        if not self.valid_host():
            return self.send({'error': '请通过本机地址访问'}, 403)
        try:
            if self.path == '/':
                html = Path(__file__).with_suffix('.html').read_text(encoding='utf-8').replace('__TOKEN__', TOKEN)
                return self.send(html, content_type='text/html; charset=utf-8')
            if self.path == '/api/batches':
                return self.send({'batches': snapshot(), 'library': read_json(ROOT / 'data/library/library_state.json')})
            if self.path.startswith('/assets/'):
                path = (ROOT / 'downloads' / self.path[len('/assets/'):]).resolve()
                if not path.is_relative_to((ROOT / 'downloads').resolve()) or not path.is_file():
                    return self.send({'error': '音频不存在'}, 404)
                if path.suffix not in ('.mp3', '.wav', '.m4a', '.ogg', '.flac'):
                    return self.send({'error': '文件类型无效'}, 404)
                size = path.stat().st_size
                start, end = 0, size - 1
                range_header = self.headers.get('Range')
                if range_header:
                    match = re.fullmatch(r'bytes=(\d+)-(\d*)', range_header)
                    if not match:
                        return self.send({'error': '无效范围'}, 416)
                    start = int(match[1])
                    end = min(int(match[2]) if match[2] else end, size - 1)
                    if not 0 <= start <= end:
                        return self.send({'error': '范围超出文件大小'}, 416)
                self.send_response(206 if range_header else 200)
                self.send_header('Content-Type', mimetypes.guess_type(path)[0] or 'application/octet-stream')
                self.send_header('Accept-Ranges', 'bytes')
                self.send_header('Content-Length', str(end - start + 1))
                if range_header:
                    self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
                self.end_headers()
                with path.open('rb') as stream:
                    stream.seek(start)
                    remaining = end - start + 1
                    while remaining:
                        chunk = stream.read(min(1024 * 1024, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                return
            return self.send({'error': '路径不存在'}, 404)
        except Exception as exc:
            self.send({'error': str(exc)}, 500)

    def do_POST(self):
        if not self.valid_host() or not secrets.compare_digest(self.headers.get('X-Workflow-Token', ''), TOKEN):
            return self.send({'error': '请从工坊页面操作'}, 403)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 1024 * 1024:
                raise ValueError('请求内容为空或超过1MB')
            data = json.loads(self.rfile.read(size))
            if self.path == '/api/batches':
                theme = str(data.get('theme', '')).strip()
                count = int(data.get('count', 1))
                if not theme or not 1 <= count <= 10:
                    raise ValueError('请填写主题，每批1到10首')
                key = datetime.now().strftime('%Y%m%d_%H%M%S_') + uuid.uuid4().hex[:6]
                folder = BATCH_ROOT / key
                options = {field: data[field] for field in
                           ('writing_mode', 'source_text', 'fixed_lines', 'fixed_sections') if field in data}
                tasks = [{'id': f'{key}-{i+1:02}', 'theme': theme,
                          'search': data.get('search') or theme, 'rhyme': data.get('rhyme', '梭波'),
                          'notes': str(data.get('notes', '')), **options,
                          'variation': f'本批第{i+1}首，在所选模式及锁句范围内变化表达'} for i in range(count)]
                prepare(tasks, folder)
                background(folder, 'compose')
                return self.send({'id': key}, 202)
            if self.path == '/api/action':
                folder = folders().get(data.get('id'))
                if folder is None:
                    raise ValueError('没有找到该批次')
                action = data.get('action')
                if action not in ('compose', 'render', 'collect', 'archive'):
                    raise ValueError('操作无效')
                limit = int(data.get('limit', 1))
                if limit < 1:
                    raise ValueError('生成数量必须大于零')
                background(folder, action, limit)
                return self.send({'status': 'started'}, 202)
            if self.path == '/api/connection':
                runner = existing_runner()
                doctor = runner.doctor()
                if not doctor.get('cli_exists') or not doctor.get('logged_in'):
                    return self.send({'status': 'unavailable', 'message': '本机Codex CLI未就绪或未登录'})
                probe = runner.probe(ROOT)
                return self.send({key: probe.get(key) for key in ('status', 'credit_summary', 'message')})
            return self.send({'error': '路径不存在'}, 404)
        except (ValueError, KeyError, RuntimeError, OSError, ImportError) as exc:
            self.send({'error': str(exc)}, 400)

    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description='本地中下沉歌曲工坊')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'歌曲工坊已启动 http://127.0.0.1:{server.server_port}', flush=True)
    if not args.no_browser:
        webbrowser.open(f'http://127.0.0.1:{server.server_port}')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
