"""Install the complete local export on Mac without changing cloud credentials."""
from pathlib import Path
from datetime import datetime
import argparse
import hashlib
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys


def verify(source):
    manifest=json.loads((source/'MIGRATION_MANIFEST.json').read_text(encoding='utf-8'))
    for item in manifest['files']:
        p=source/item['path']
        if hashlib.sha256(p.read_bytes()).hexdigest()!=item['sha256']:
            raise RuntimeError('文件损坏：'+item['path'])
    return len(manifest['files'])


def prepare_certificates(folder):
    cert=folder/'mac-ca.pem'
    chunks=[]
    for keychain in ['/System/Library/Keychains/SystemRootCertificates.keychain',
                     '/Library/Keychains/System.keychain', None]:
        args=['/usr/bin/security','find-certificate','-a','-p']
        if keychain:args.append(keychain)
        result=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        if b'BEGIN CERTIFICATE' in result.stdout:chunks.append(result.stdout)
    if not chunks:raise RuntimeError('未能读取Mac可信证书。停止安装，保留HTTPS验证。')
    cert.write_bytes(b'\n'.join(chunks))
    env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    for key in ['PIP_CERT','SSL_CERT_FILE','NODE_EXTRA_CA_CERTS','REQUESTS_CA_BUNDLE']:
        env[key]=str(cert)
    return env


def register_skills(project, home, stamp):
    roots=[project/'skills',project/'plugin_exports/owned/xiaokui-local-media/skills']
    installed=[]
    for root in roots:
        for skill in sorted(root.rglob('SKILL.md')):
            name=skill.parent.name
            target=home/'.codex/skills'/name
            if target.exists():
                backup=home/'.codex/skill-backups/xiachen'/stamp/name
                backup.parent.mkdir(parents=True,exist_ok=True)
                shutil.copytree(target,backup)
            shutil.copytree(skill.parent,target,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__'))
            p=target/'SKILL.md'
            text=p.read_text(encoding='utf-8')
            text=text.replace('/workspace/leon/zhongxiacheng_lyrics_library.jsonl',str(project/'data/library/zhongxiacheng_lyrics_library.jsonl'))
            text+='\n\n## 本地迁移定位\n\n项目目录：`'+str(project)+'`。先读项目 AGENTS.md 和 START_HERE_LOCAL.md；用户最新规则优先。原文中其他旧机器路径仅供历史定位，不代表本机可执行。\n'
            p.write_text(text,encoding='utf-8')
            installed.append(name)
    return installed


def link_runtime(project, base, previous, home):
    """Reuse the actual local receipts/database, including an active SQLite WAL."""
    links = {}
    for name in ('local_data', 'downloads'):
        candidates = []
        if previous:
            candidates.append(previous / name)
        candidates.append(home / 'Desktop/xiachen-local' / name)
        shared = base / 'runtime' / name
        location = next((p.resolve() for p in candidates if p.is_dir()), shared)
        location.mkdir(parents=True, exist_ok=True)
        (project / name).symlink_to(location, target_is_directory=True)
        links[name] = str(location)
    return links


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--with-media',action='store_true')
    args=parser.parse_args()
    if sys.platform!='darwin':raise RuntimeError('此安装器供Mac运行。')
    if sys.version_info<(3,10):raise RuntimeError('需要Python 3.10以上。')
    source=args.source.resolve()
    print('1/6 校验完整迁移包……',flush=True)
    file_count=verify(source)
    home=Path.home();stamp=datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    base=home/'Library/Application Support/XiachenWorkflow'
    current=base/'current'
    previous=current.resolve() if current.is_dir() else None
    target=base/'releases'/stamp
    if target.exists():raise RuntimeError('本次安装目录已存在，请稍后重试。')
    print('2/6 安装完整项目，保留原桌面项目……',flush=True)
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copytree(source,target,ignore=shutil.ignore_patterns('__pycache__','*.pyc','.venv','local_data','downloads'))
    runtime_links=link_runtime(target,base,previous,home)
    runtime=base/'runtime';runtime.mkdir(parents=True,exist_ok=True)
    env=prepare_certificates(runtime)
    # A local index of prior skills/plugins; no credentials or cookies copied.
    inventory={}
    for label,path in [('existing_skills',home/'.codex/skills'),('existing_plugins',home/'.codex/plugins')]:
        inventory[label]=sorted(p.name for p in path.iterdir()) if path.is_dir() else []
    (target/'本机原有技能插件清单.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')
    ignore=shutil.ignore_patterns('__pycache__','*.pyc','.git','.venv','node_modules',
                                 'auth.json','credentials.json','.env','.env.*','Cookies','Login Data','browser_profile')
    prior_skills=home/'.codex/skills'
    if prior_skills.is_dir():
        shutil.copytree(prior_skills,target/'local_existing_skills',ignore=ignore)
    private_factory=home/'Library/Application Support/AI音乐批量工坊'
    if private_factory.is_dir():
        shutil.copytree(private_factory,target/'local_existing_workflows/AI音乐批量工坊',ignore=ignore)
    print('3/6 安装基础依赖并校验2241首主库……',flush=True)
    subprocess.run([sys.executable,str(target/'local.py'),'setup'],env=env,check=True,cwd=target)
    print('4/6 注册项目技能与私人插件技能……',flush=True)
    names=register_skills(target,home,stamp)
    checks={'file_integrity':file_count,'local_skills_registered':names,'core_library':'passed',
            'media_runtime':'not_requested','runtime_links':runtime_links}
    print('5/6 检查现有私人Suno入口……',flush=True)
    runner=home/'Library/Application Support/AI音乐批量工坊/factory/runner.py'
    checks['existing_suno_runner_found']=runner.is_file()
    if runner.is_file():
        try:
            with (target/'本机Suno连接检查.log').open('w',encoding='utf-8') as stream:
                result=subprocess.run([sys.executable,str(target/'deploy/existing_suno.py'),'check'],
                    env=env,cwd=target,stdout=stream,stderr=subprocess.STDOUT,timeout=90)
            checks['suno_check_exit_code']=result.returncode
        except subprocess.TimeoutExpired:
            checks['suno_check']='read_only_check_timed_out'
    else:checks['suno_check']='existing_private_runner_missing'
    if args.with_media:
        print('6/6 安装已导出的私人媒体插件依赖（可能下载较大模型）……',flush=True)
        bootstrap=target/'plugin_exports/owned/xiaokui-local-media/skills/sam21-garment-recolor/scripts/bootstrap.sh'
        if platform.machine()=='arm64' and bootstrap.is_file():
            checks['media_runtime']='passed' if subprocess.call(['/bin/bash',str(bootstrap)],env=env,cwd=target)==0 else 'installation_failed_core_preserved'
        else:checks['media_runtime']='requires_apple_silicon_mac'
    if not current.exists() or current.is_symlink():
        pending=base/('current-'+stamp)
        pending.symlink_to(target,target_is_directory=True)
        os.replace(pending,current)
    desktop=home/'Desktop';desktop.mkdir(exist_ok=True)
    launch=desktop/'打开中下沉工作流.command'
    if launch.exists():shutil.copy2(launch,desktop/('打开中下沉工作流.command.backup-'+stamp))
    launch.write_text('''#!/bin/bash
set -e
ROOT='''+shlex.quote(str(target))+'''
export SSL_CERT_FILE="$HOME/Library/Application Support/XiachenWorkflow/runtime/mac-ca.pem"
export PIP_CERT="$SSL_CERT_FILE"
export NODE_EXTRA_CA_CERTS="$SSL_CERT_FILE"
"$ROOT/.venv/bin/python" "$ROOT/local.py"
''',encoding='utf-8')
    launch.chmod(0o755)
    workshop=desktop/'打开歌曲工坊.command'
    if workshop.exists():shutil.copy2(workshop,desktop/('打开歌曲工坊.command.backup-'+stamp))
    workshop.write_text(launch.read_text(encoding='utf-8').replace('"$ROOT/local.py"\n',
                        '"$ROOT/local.py" factory\n'),encoding='utf-8')
    workshop.chmod(0o755)
    (target/'本机安装结果.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    note='本地项目已安装：'+str(target)+'\n在Codex中新建本地任务并打开以上文件夹，先读 context/本地Agent接手.md。\n桌面工坊入口：'+str(workshop)+'\n工具菜单入口：'+str(launch)+'\n'
    (desktop/'中下沉本地项目位置.txt').write_text(note,encoding='utf-8')
    print(note,flush=True)
    subprocess.run(['/usr/bin/open',str(target)])
    subprocess.Popen([str(target/'.venv/bin/python'),str(target/'local.py'),'factory'],
                     env=env,cwd=target,start_new_session=True)
    return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except (RuntimeError,OSError,ValueError,subprocess.CalledProcessError) as error:
        print('安装未完成：'+str(error),file=sys.stderr)
        raise SystemExit(1)
