#!/usr/bin/env python3
import json, sys, csv
from collections import Counter, OrderedDict
sys.path.insert(0, '/workspace/leon/renxia/scripts'); import build_renxia as B
LIB = '/workspace/leon/zhongxiacheng_lyrics_library.jsonl'
BAK = json.load(open('/workspace/leon/renxia/merge_result.json'))['backup']
lib = open(LIB, 'rb').read().split(b'\n')[:-1]
bak = open(BAK, 'rb').read().split(b'\n')[:-1]
res = {}
res['1_orig_identical'] = (lib[:len(bak)] == bak and len(bak) == 20115)
# 2: new lines vs raw lyrics re-derived from raw LRC cache
new = [json.loads(x) for x in lib[len(bak):]]
cache = {}
for l in open('/workspace/leon/renxia/raw/lyrics_cache.jsonl'): o = json.loads(l); cache[o['hash']] = o
songs = list(csv.DictReader(open('/workspace/leon/renxia/songs.csv', encoding='utf-8-sig')))
expected = []
for s in songs:
    for i, t in enumerate(B.clean_plain(cache[s['hash']]['lrc'], s['singer']), 1):
        expected.append((f"{s['singer']} - {s['title']}", int(s['rank']), i, t))
got = [(r['song'], r['rank'], r['line_no'], r['text']) for r in new]
res['2_new_match_raw'] = got == expected
res['2_new_lines'] = len(new); res['2_expected'] = len(expected)
# raw-substring check: every text appears verbatim in its source LRC
res['2_text_in_raw_lrc'] = all(r[3] in cache[s_hash]['lrc'] for r, s_hash in zip(got, [h for s in songs for h in [s['hash']] * len(B.clean_plain(cache[s['hash']]['lrc'], s['singer']))]))
res['2_fields_ok'] = all(list(r.keys()) == ['song','rank','section','line_no','text','rhyme','link_to_prev','theme_tags','source'] and r['source'] == '任夏' for r in new)
# 3
allr = [json.loads(x) for x in lib]
res['3_empty_text'] = sum(1 for r in allr if not str(r['text']).strip())
order = OrderedDict()
for r in allr: order.setdefault(r['song'], r['source'])
res['3_total_songs'] = len(order); res['3_total_lines'] = len(allr)
keys = Counter()
for name in order:
    a, t = name.split(' - ', 1)
    keys[(B.norm(t), tuple(sorted(B.artist_key(a))))] += 1
res['3_dup_song_names'] = sum(1 for n, c in Counter(r['song'] for r in allr if r['line_no'] == 1).items() if c > 1)
res['3_dup_title_artist_keys'] = [k for k, c in keys.items() if c > 1]
res['3_sources'] = dict(Counter(order.values()))
# per-song line_no contiguity
by = OrderedDict()
for r in allr: by.setdefault(r['song'], []).append(r['line_no'])
res['3_line_no_contiguous'] = all(v == list(range(1, len(v)+1)) for v in by.values())
print(json.dumps(res, ensure_ascii=False, indent=1))
json.dump(res, open('/workspace/leon/renxia/verify_result.json', 'w'), ensure_ascii=False, indent=1)
