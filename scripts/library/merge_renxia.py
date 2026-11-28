#!/usr/bin/env python3
import json, os, shutil, hashlib, sys
from datetime import datetime
from zoneinfo import ZoneInfo
LIB = '/workspace/leon/zhongxiacheng_lyrics_library.jsonl'
NEW = '/workspace/leon/renxia/lyrics_library.jsonl'
ts = datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
BAK = f'{LIB}.bak_before_renxia_{ts}'
new_bytes = open(NEW, 'rb').read()
assert new_bytes.endswith(b'\n')
orig = open(LIB, 'rb').read()
n_orig = orig.count(b'\n')
assert n_orig == 20115, n_orig
assert orig.endswith(b'\n')
shutil.copy2(LIB, BAK)
assert open(BAK, 'rb').read() == orig
tmp = LIB + f'.tmp_renxia_{ts}'
with open(tmp, 'wb') as f:
    f.write(orig); f.write(new_bytes); f.flush(); os.fsync(f.fileno())
# guard: library unchanged since we read it
assert open(LIB, 'rb').read() == orig, 'library changed during merge'
os.replace(tmp, LIB)
print(json.dumps({'backup': BAK, 'orig_lines': n_orig, 'new_lines': new_bytes.count(b'\n'),
                  'orig_sha256': hashlib.sha256(orig).hexdigest()}, ensure_ascii=False))
