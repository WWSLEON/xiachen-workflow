"""Use the user's already installed private factory.runner; one pilot song only."""
from pathlib import Path
import argparse
import importlib
import json
import os
import sys
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
JOB_FILE = ROOT / 'music_jobs/suno_20261119/jobs.json'
RECEIPT = ROOT / 'local_data/suno_pilot/receipt.json'


def existing_runner():
    roots = [Path.home() / 'Library/Application Support/AI音乐批量工坊',
             ROOT / 'local_existing_workflows/AI音乐批量工坊']
    root = next((p for p in roots if (p/'factory/runner.py').is_file()),None)
    if root is None:
        raise RuntimeError('未找到本机私人 Suno 入口；原工坊与本地迁移快照均未找到。')
    sys.path.insert(0, str(root))
    runner = importlib.import_module('factory.runner')
    if not all(callable(getattr(runner, name, None)) for name in ('doctor','probe','generate','collect')):
        raise RuntimeError('旧入口接口有变化，已停止；没有提交生成。')
    return runner


def write_receipt(result):
    RECEIPT.parent.mkdir(parents=True, exist_ok=True)
    temporary = RECEIPT.with_suffix('.tmp')
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    os.replace(temporary, RECEIPT)


def pilot(runner, collect_only=False):
    job = json.loads(JOB_FILE.read_text(encoding='utf-8'))[0]
    if RECEIPT.exists():
        previous = json.loads(RECEIPT.read_text(encoding='utf-8'))
        if previous.get('status') == 'complete':
            return previous
        ids = previous.get('suno_ids', [])
        if not ids:
            raise RuntimeError('已有试作执行记录但没有可查询的ID。先核对旧入口台账，不会重新生成扣费。')
        result = runner.collect(ROOT, dict(job, suno_ids=ids))
    elif collect_only:
        raise RuntimeError('尚无试作记录；查询不会创建新作品。')
    else:
        # Reserve before any remote call, including across process crashes.
        RECEIPT.parent.mkdir(parents=True, exist_ok=True)
        with RECEIPT.open('x', encoding='utf-8') as f:
            json.dump({'status':'unknown','title':job['title'],'suno_ids':[],
                       'creation_requested':True,'message':'已预留一次试作，结果待核实。'},f,ensure_ascii=False)
        print('只生成这一首：'+job['title']+'。请求一次，平台可能返回多个候选。', flush=True)
        result = runner.generate(ROOT, job)
    if not isinstance(result, dict):
        raise RuntimeError('旧入口返回格式异常；保留预留记录，不自动重试。')
    result = dict(result, title=job['title'], listening_review_complete=False)
    write_receipt(result)
    return result


def show_result(result):
    print('状态：'+str(result.get('status','unknown')), flush=True)
    print(str(result.get('message','')), flush=True)
    links = result.get('song_urls', []) or result.get('audio_urls', [])
    for link in links:
        if isinstance(link,str) and link.startswith('https://'):
            print('试听：'+link, flush=True)
    print('结果已保存：'+str(RECEIPT), flush=True)
    valid = [s for s in links if isinstance(s,str) and s.startswith('https://')]
    if result.get('status') == 'complete' and valid:
        webbrowser.open(valid[0])
    return 0 if result.get('status') in ('complete','submitted') else 1


def main():
    parser = argparse.ArgumentParser(description='复用私人 Suno 入口，仅生成一首试作；不安装新CLI、不读取密钥')
    parser.add_argument('action', choices=['check','sample','collect'], default='check', nargs='?')
    args = parser.parse_args()
    runner = existing_runner()
    if args.action in ('check','sample') and not RECEIPT.exists():
        doctor = runner.doctor()
        print('检查现有本地 Suno 连接。',flush=True)
        if not doctor.get('cli_exists') or not doctor.get('logged_in'):
            raise RuntimeError('旧 Codex CLI 未就绪或登录已失效，需要在本机恢复登录；没有提交。')
        probe = runner.probe(ROOT)
        print('只读连接检查：'+str(probe.get('status')),flush=True)
        print(str(probe.get('credit_summary','')),flush=True)
        if probe.get('status') != 'connected':
            raise RuntimeError(str(probe.get('message') or 'Suno 连接未通过；没有提交生成。'))
    if args.action == 'check':
        if RECEIPT.exists():
            print('已有试作记录；使用 collect 查询，不重复提交。')
        return 0
    return show_result(pilot(runner, collect_only=args.action=='collect'))


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (RuntimeError,OSError,ValueError,ImportError) as exc:
        print('停止：'+str(exc),file=sys.stderr)
        raise SystemExit(1)
