#!/usr/bin/env python3
"""Portable local launcher. Python 3.10+; no cloud paths or credentials required."""
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
ENV = ROOT / '.venv'
PYTHON = ENV / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def save_download(download, folder):
    """Keep completed downloads after the browser context is closed."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '_', download.suggested_filename).strip(' .') or 'audio.bin'
    target = folder / name
    number = 1
    while target.exists():
        target = folder / f'{Path(name).stem}_{number}{Path(name).suffix}'
        number += 1
    try:
        download.save_as(str(target))
        print('文件已保存：'+str(target), flush=True)
    except Exception as exc:
        print('下载未保存成功：'+type(exc).__name__, flush=True)


def attach_downloads(context):
    folder = ROOT / 'downloads'
    def attach(page):
        page.on('download', lambda download: save_download(download, folder))
    for page in context.pages:
        attach(page)
    context.on('page', attach)


def local_browser_options():
    # Installed Chrome includes media codecs that bundled Chromium may lack.
    chrome = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    return {'channel': 'chrome'} if sys.platform == 'darwin' and chrome.exists() else {}


def run(args):
    env = dict(os.environ, PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    return subprocess.call([str(x) for x in args], cwd=ROOT, env=env)


def setup():
    if not PYTHON.exists():
        venv.EnvBuilder(with_pip=True).create(ENV)
    result = run([PYTHON, '-m', 'pip', 'install', '-r', ROOT / 'deploy/requirements.lock.txt', 'tzdata>=2025.2'])
    if result:
        return result
    return run([PYTHON, ROOT / 'deploy/cli.py', 'check'])


def prompt_text():
    current = json.loads((ROOT / 'drafts/CURRENT.json').read_text(encoding='utf-8'))
    # Resolve old cloud draft paths by basename; never depend on /workspace.
    folder = ROOT / 'drafts' / Path(current['path']).name
    lyrics = (folder / 'Suno歌词.txt').read_text(encoding='utf-8')
    return ('请根据以下完整歌词生成一首中文歌曲，歌名：' + current['title'] +
            '。成熟男声，略带沙哑烟嗓，抒情流行，72 BPM，钢琴与木吉他，'
            '克制而有情绪的弦乐，咬字清楚，自然演唱。保留歌词及重复段落，不需要MV。\n\n' + lyrics)


def douyin():
    from playwright.sync_api import sync_playwright
    folder = ROOT / 'local_data'
    folder.mkdir(exist_ok=True)
    prompt = prompt_text()
    (folder / '生成提示词.txt').write_text(prompt, encoding='utf-8')
    with sync_playwright() as p:
        # Visible local browser, with a dedicated profile that stays on this machine.
        context = p.chromium.launch_persistent_context(
            str(folder / 'browser_profile'), headless=False,
            no_viewport=True, accept_downloads=True, **local_browser_options())
        attach_downloads(context)
        page = context.pages[0] if context.pages else context.new_page()
        try:
            page.goto('https://music.douyin.com/studio', wait_until='domcontentloaded', timeout=60000)
            page.locator('[contenteditable=true]').first.fill(prompt, timeout=30000)
            print('歌词已填入。请在打开的浏览器里登录，然后点击发送。', flush=True)
        except Exception as exc:
            print('网页界面可能已变化。完整内容已保存至：', folder / '生成提示词.txt', flush=True)
            print(type(exc).__name__, flush=True)
        print('浏览器会保持打开；完成后关闭窗口即可。不会自动购买、充值或发布。', flush=True)
        while context.pages:
            try:
                context.pages[0].wait_for_timeout(500)
            except Exception:
                break
        context.close()
    return 0


def haimian(index=1):
    from playwright.sync_api import sync_playwright
    jobs = json.loads((ROOT / 'music_jobs/haimian_20261118/jobs.json').read_text(encoding='utf-8'))
    if not 1 <= index <= len(jobs):
        raise ValueError('歌曲编号超出范围')
    job = jobs[index-1]
    folder = ROOT / 'local_data/haimian'
    folder.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(str(folder/'browser_profile'),
            headless=False, no_viewport=True, accept_downloads=True, **local_browser_options())
        attach_downloads(context)
        page = context.pages[0] if context.pages else context.new_page()
        try:
            page.goto('https://www.haimian.com/create', wait_until='domcontentloaded', timeout=60000)
            page.get_by_role('tab', name='自定义写歌', exact=True).click(timeout=30000)
            page.locator('[contenteditable=true]:visible').first.fill(job['lyrics'])
            page.get_by_placeholder('输入风格、情绪、乐器等来控制生成的音乐').fill(job['music_prompt'])
            page.get_by_placeholder('请输入歌名（可选）').fill(job['title'])
            page.get_by_role('button', name='生成音乐', exact=True).scroll_into_view_if_needed()
            print('已填写：'+job['title']+'。请在这个可见窗口登录、查看额度并点击生成音乐。', flush=True)
        except Exception as exc:
            print('页面未能自动填完，请从 music_jobs/haimian_20261118 复制歌词与提示词。', flush=True)
            print(type(exc).__name__, flush=True)
        print('窗口会保持打开；不自动充值、购买或发布。', flush=True)
        while context.pages:
            try: context.pages[0].wait_for_timeout(500)
            except Exception: break
        context.close()
    return 0


def main():
    args = sys.argv[1:]
    if sys.version_info < (3, 10):
        print('请先安装 Python 3.10 或更新版本。')
        return 1
    if not args:
        print('1 检查词库   2 搜索歌词   3 汽水创作   4 安装/修复依赖   5 海绵音乐   6 私人Suno单曲试作   7 检查私人Suno连接   8 歌曲工坊')
        choice = input('请选择（默认 1）：').strip() or '1'
        args = {'1': ['check'], '2': ['search', input('搜索关键词：')] if choice == '2' else [],
                '3': ['douyin'], '4': ['setup'], '5': ['haimian'],
                '6': ['suno'], '7': ['suno-check'], '8': ['factory']}.get(choice, ['check'])
    if args[0] in ('suno','suno-check'):
        return run([sys.executable, ROOT/'deploy/existing_suno.py',
                    'sample' if args[0]=='suno' else 'check'])
    if args[0] in ('chart-daily', 'chart-screen'):
        certs = ROOT / 'local_data/runtime/mac-ca.pem'
        if certs.is_file():
            os.environ.setdefault('SSL_CERT_FILE', str(certs))
        script = 'chart_daily.py' if args[0] == 'chart-daily' else 'chart_screen.py'
        return run([PYTHON, ROOT / 'deploy' / script, *args[1:]])
    if args[0] == 'semantic':
        interpreter = ROOT / 'local_data/lyric-tools/semantic/.venv/bin/python'
        if not interpreter.is_file():
            print('未找到本机 BGE 语义检索环境。', file=sys.stderr)
            return 1
        return run([interpreter, ROOT / 'deploy/semantic_search.py', *args[1:]])
    if args[0] == 'rhyme':
        return run([PYTHON, ROOT / 'deploy/rhyme_finder.py', *args[1:]])
    if args[0] == 'kugou-artist':
        skill = ROOT / 'skills/kugou-artist-library'
        interpreter = skill / '.venv/bin/python'
        if not interpreter.is_file():
            print('请先在 skills/kugou-artist-library 运行 python3 scripts/setup.py。', file=sys.stderr)
            return 1
        return run([interpreter, skill / 'scripts/kugou.py', '--root', ROOT, *args[1:]])
    if args[0] == 'artists':
        return run([PYTHON, ROOT / 'deploy/kugou_artist_search.py', *args[1:]])
    if args[0] == 'setup':
        return setup()
    if args[0] == 'factory' and sys.platform == 'darwin':
        from deploy.mac_install import prepare_certificates
        runtime = ROOT / 'local_data/runtime'
        runtime.mkdir(parents=True, exist_ok=True)
        os.environ.update(prepare_certificates(runtime))
    if not PYTHON.exists():
        result = setup()
        if result:
            return result
    if args[0] == 'factory':
        return run([PYTHON, ROOT / 'deploy/song_workshop.py', *args[1:]])
    if args[0] == 'batch':
        return run([PYTHON, ROOT / 'deploy/song_workflow.py', *args[1:]])
    if args[0] in ('collect', 'merge'):
        script = 'kugou_collect.py' if args[0] == 'collect' else 'kugou_merge.py'
        return run([PYTHON, ROOT / 'deploy' / script, *args[1:]])
    if args[0] in ('douyin','haimian'):
        result = run([PYTHON, '-m', 'pip', 'install', 'playwright==1.56.0'])
        if result:
            return result
        result = run([PYTHON, '-m', 'playwright', 'install', 'chromium'])
        if result:
            return result
        return run([PYTHON, ROOT / 'local.py', '_'+args[0], *args[1:]])
    if args[0] == '_douyin':
        return douyin()
    if args[0] == '_haimian':
        return haimian(int(args[1]) if len(args)>1 else 1)
    return run([PYTHON, ROOT / 'deploy/cli.py', *args])


if __name__ == '__main__':
    raise SystemExit(main())
