#!/usr/bin/env python3
from pathlib import Path
import os
import subprocess
import sys
import venv

if sys.version_info < (3, 10):
    raise SystemExit('需要 Python 3.10 或更新版本。')
if sys.platform == 'win32':
    raise SystemExit('当前合并引擎使用 fcntl，仅支持 Mac/Linux。')
from kugou import BASE, certificates

certificates()
env = BASE / '.venv'
if not (env / 'bin/python').is_file():
    venv.EnvBuilder(with_pip=True).create(env)
subprocess.run([str(env / 'bin/python'), '-m', 'pip', 'install', '--no-index',
                '--find-links', str(BASE / 'wheels'), '-r',
                str(BASE / 'requirements.txt')], env=dict(os.environ), check=True)
print('安装完成：' + str(env / 'bin/python'))
