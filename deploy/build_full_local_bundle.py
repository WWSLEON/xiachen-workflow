"""Export the complete portable project, context, library, skills and inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def exclusion(path):
    parts = path.parts
    if any(name in {'.venv', '.git', '__pycache__', 'node_modules', 'browser_profile', 'chrome_profile'} for name in parts):
        return '本机运行环境、缓存或浏览器会话，由目标机器建立'
    if parts[0] in {'local_data', 'downloads'}:
        return '本机运行目录由安装器复用，云端任务状态另存context'
    if path.name in {'auth.json', 'credentials.json', 'Cookies', 'Login Data', 'public_cookies.txt', 'mac-ca.pem'}:
        return '账号、浏览器状态或机器证书'
    if path.name.startswith('.env') and path.name not in {'.env.example', '.env.sample'}:
        return '环境密钥配置'
    if path.suffix in {'.pyc', '.part', '.tmp'} or path.name.endswith(('-wal', '-shm')):
        return '可再生临时文件'
    if path.name in {'WORKSHOP_MANIFEST.json', 'MIGRATION_MANIFEST.json', 'MIGRATION_EXCLUSIONS.json'}:
        return '由本次完整部署清单统一替代'
    if path.name.startswith('agent_attempt_') and path.suffix == '.log':
        return 'CLI内部运行日志，已核实的状态与错误另存接手文档'
    if len(parts) > 2 and parts[:2] in {('work', 'douyin_trial'), ('work', 'haimian_trial')} and path.suffix != '.py':
        return '旧云端登录和调试画面'
    if path.parent.as_posix() == 'work/video_reference' and path.name in {'narration.wav', 'narration_full.wav'}:
        return '可由随包原视频重新提取的PCM音轨，复现命令已保留'
    return None


def cloud_receipts(source):
    result = {'song_workflow': [], 'pilot': None}
    database = source / 'local_data/song_workflow/jobs.sqlite'
    if database.is_file():
        with sqlite3.connect(database) as db:
            db.row_factory = sqlite3.Row
            result['song_workflow'] = [dict(row) for row in db.execute(
                'SELECT id,payload,result,error,updated_at FROM jobs')]
    pilot = source / 'local_data/suno_pilot/receipt.json'
    if pilot.is_file():
        result['pilot'] = json.loads(pilot.read_text(encoding='utf-8'))
    return result


def make_package(source, output, attachments=None):
    source = source.resolve()
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads((source / 'data/library/library_state.json').read_text(encoding='utf-8'))
    library = source / 'data/library/zhongxiacheng_lyrics_library.jsonl'
    if hashlib.sha256(library.read_bytes()).hexdigest() != state['sha256']:
        raise RuntimeError('打包前主库哈希不符')
    exclusions = []
    with tempfile.TemporaryDirectory(prefix='xiachen-complete-') as temporary:
        bundle = Path(temporary) / '中下沉完整本地部署'
        project = bundle / 'project'
        project.mkdir(parents=True)
        for directory, directories, names in os.walk(source, followlinks=False):
            relative_directory = Path(directory).relative_to(source)
            keep = []
            for name in directories:
                relative = relative_directory / name
                reason = exclusion(relative)
                if reason:
                    exclusions.append({'path': relative.as_posix() + '/', 'reason': reason})
                elif (source / relative).is_symlink():
                    exclusions.append({'path': relative.as_posix() + '/', 'reason': '外部目录连接在本机恢复'})
                else:
                    keep.append(name)
            directories[:] = keep
            for name in names:
                relative = relative_directory / name
                reason = exclusion(relative)
                if reason:
                    exclusions.append({'path': relative.as_posix(), 'reason': reason})
                    continue
                origin = source / relative
                if origin.is_symlink():
                    exclusions.append({'path': relative.as_posix(), 'reason': '机器本地文件连接'})
                    continue
                destination = project / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origin, destination)
        inputs = []
        if attachments:
            for origin in sorted(attachments.rglob('*')):
                if not origin.is_file():
                    continue
                sha = hashlib.sha256(origin.read_bytes()).hexdigest()
                destination = project / 'original_uploads' / origin.name
                if destination.exists() and hashlib.sha256(destination.read_bytes()).hexdigest() != sha:
                    destination = destination.with_name(destination.stem + '_' + sha[:12] + destination.suffix)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origin, destination)
                inputs.append({'name': origin.name, 'path': destination.relative_to(project).as_posix(),
                               'bytes': origin.stat().st_size, 'sha256': sha})
        save_json(project / 'original_uploads/输入清单.json', inputs)
        save_json(project / 'context/云端任务状态.json', cloud_receipts(source))
        current = project / 'drafts/CURRENT.json'
        if current.is_file():
            item = json.loads(current.read_text(encoding='utf-8'))
            item['path'] = 'drafts/' + Path(item['path']).name
            save_json(current, item)
        save_json(project / 'MIGRATION_EXCLUSIONS.json', {'excluded': exclusions,
            'runtime': '原Mac运行目录、任务台账和下载目录由本机安装器发现并连接复用',
            'hosted_services': '云端技能说明与远程服务接入状态见plugin_exports/catalog.json'})
        reference = project / 'tools/suno/NOTICE.md'
        reference.parent.mkdir(parents=True, exist_ok=True)
        reference.write_text('社区Suno CLI的历史调研存档，含Linux二进制及许可。当前采用本机已有私人factory.runner入口。\n', encoding='utf-8')
        for path in project.rglob('*'):
            if path.is_file() and (path.suffix in {'.sh', '.command'} or path.relative_to(project).as_posix() == 'bin/xiachen'):
                path.chmod(path.stat().st_mode | 0o111)
        file_list = [{'path': path.relative_to(project).as_posix(), 'bytes': path.stat().st_size,
                      'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
                     for path in sorted(project.rglob('*')) if path.is_file()]
        summary = {'master': {'songs': state['songs'], 'lyric_rows': state['lines'], 'sha256': state['sha256']},
                   'project_files': len(file_list) + 1,
                   'project_skills': len(list((project / 'skills').rglob('SKILL.md'))),
                   'owned_plugin_skills': len(list((project / 'plugin_exports/owned/xiaokui-local-media/skills').rglob('SKILL.md'))),
                   'cloud_skill_reference_docs': len(list((project / 'plugin_exports/skill-references').rglob('SKILL.md'))),
                   'original_uploads': inputs,
                   'mac_install_verified': False,
                   'reference_video_included': (project / 'work/video_reference/source.mp4').is_file()}
        save_json(project / 'MIGRATION_MANIFEST.json', {'scope': '完整可迁移项目、已建立主库、抓取入库流程、上下文、技能与可导出插件源码',
                  'summary': summary, 'files': file_list})
        installer = bundle / '安装到本机.command'
        installer.write_text('''#!/bin/bash
set -e
task_root="$(cd -- "$(dirname -- "$0")" && pwd)"
task_python=""
for task_candidate in python3.12 python3.13 python3.11 python3.10 python3; do
  if command -v "$task_candidate" >/dev/null 2>&1 && "$task_candidate" -c 'import sys;sys.exit(sys.version_info < (3,10))'; then
    task_python="$(command -v "$task_candidate")"
    break
  fi
done
if [[ -z "$task_python" ]]; then
  printf '%s\\n' '需要Python 3.10或更新版本，正在打开官方Python 3.12安装包。'
  open 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-macos11.pkg'
  exit 1
fi
"$task_python" "$task_root/project/deploy/mac_install.py" --source "$task_root/project"
''', encoding='utf-8')
        installer.chmod(0o755)
        (bundle / '先看这里.txt').write_text('''完整Mac本地部署包

1. 完整解压，打开“安装到本机.command”。如果系统不能直接运行，在终端输入bash和一个空格，把此文件拖入后回车。
2. 安装器自动检查文件、配置Mac可信证书、安装依赖、校验主库、注册8个本地技能、检查原有私人Suno，并生成桌面入口、打开歌曲工坊。
3. 在本地Codex打开桌面“中下沉本地项目位置.txt”写明的项目目录，将“给本地Agent的接手提示词.txt”发给本地Agent。

本包包含完整当前主库、Markdown展示版、分级索引、原始采集批次、缺失清单、备份、建库和抓取规则、最新工坊源码、草稿及英文提示词、项目上下文、原始上传资料、参考视频和拆解材料、6个项目技能、私人插件完整源码和2个技能、25份云端技能说明。

文件完整性见project/MIGRATION_MANIFEST.json，实际导出范围见project/MIGRATION_EXCLUSIONS.json。
安装位置在本机Library/Application Support/XiachenWorkflow/releases。原项目运行台账和下载目录由安装器在Mac连接复用。
本机安装结果.json保存依赖、主库、技能和Suno检查结果。账号和托管服务在本机连接授权，模型与平台依赖按运行脚本联网准备。
私人媒体插件依赖安装脚本在project/plugin_exports/owned/xiaokui-local-media/skills/sam21-garment-recolor/scripts/bootstrap.sh，SAM运行要求Apple Silicon。
本包已进行云端文件、主库与隔离逻辑验证，Mac实际安装状态以目标机器结果为准。
''', encoding='utf-8')
        (bundle / '给本地Agent的接手提示词.txt').write_text('''继续这个中下沉歌曲工作流项目。请先读取AGENTS.md、context/本地Agent接手.md、context/歌词建库与抓取规则.md、context/项目对话与决策纪要.md、data/library/library_state.json及WORKFLOW_START_HERE.md，结合本机安装结果继续工作。
先确认当前项目目录、2241首版本81669行主库、技能注册、任务记录和原私人Suno连接。已有生成ID先查询恢复。按我的最新要求执行，主动排查可恢复问题，只有必须由我亲自登录或操作时再说明具体阻塞。
这是整包迁移，包含主库和建库抓取全流程，请从当前主库和实际状态接着做。后续我会直接给你创作、抓榜或生成歌曲任务。
''', encoding='utf-8')
        save_json(bundle / '部署包目录.json', summary)
        temporary_zip = output.with_suffix(output.suffix + '.part')
        with zipfile.ZipFile(temporary_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for path in sorted(bundle.rglob('*')):
                if path.is_file():
                    archive.write(path, str(Path(bundle.name) / path.relative_to(bundle)))
        temporary_zip.replace(output)
    with zipfile.ZipFile(output) as archive:
        bad = archive.testzip()
        if bad:
            raise RuntimeError('压缩包校验失败：' + bad)
    return dict(summary, zip_path=str(output), zip_bytes=output.stat().st_size,
                zip_sha256=hashlib.sha256(output.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser(description='导出完整中下沉项目、主库、上下文和技能插件部署包')
    parser.add_argument('--source', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--attachments', type=Path)
    args = parser.parse_args()
    print(json.dumps(make_package(args.source, args.output, args.attachments), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
