#!/usr/bin/env python3
"""任夏：同名版本去重、与中下沉库去重、生成 jsonl/csv/report（不写入总库）。"""
import sys, json, re, csv
from pathlib import Path
from collections import defaultdict, Counter
sys.path.insert(0, '/workspace/leon/cangsang_xiaojie_jie/scripts')
import pipeline as P
import opencc, difflib
T2S = opencc.OpenCC('t2s')
ROOT = Path('/workspace/leon/renxia'); RAW = ROOT / 'raw'
P.ROOT = ROOT; P.RAW = RAW
LIB = Path('/workspace/leon/zhongxiacheng_lyrics_library.jsonl')
SOURCE = '任夏'
VER = r"(DJ[\w\s]*版|[Ll]ive[\w]*版?|现场版?|伴奏|纯音乐|片段|女版|男版|对唱版|合唱版|烟嗓版|慢摇版|加快版|降调版|升调版|Remix|抖音版|完整版|正式版)$"

def strip_brackets(t):
    return re.sub(r"[\(（\[【][^\)）\]】]*[\)）\]】]", "", t or "")

def base_title(t):
    b = strip_brackets(t).strip()
    prev = None
    while prev != b:
        prev = b
        b = re.sub(r"[\s\-_·]*" + VER, "", b).strip()
    return b

def norm(s):
    s = T2S.convert(strip_brackets(s or '')).casefold()
    return re.sub(r"[^\w\u4e00-\u9fff]|_", "", s)

def artist_key(a):
    return frozenset(norm(x) for x in re.split(r"[、,，/&＆]", T2S.convert(a or '')) if norm(x))

import unicodedata
ROLE_RE = re.compile(r"(宣发|宣传|宣推|统筹|策划|企划|经纪|经济|总监|键盘|^OP$|^SP$|修音|编辑|发行|调音|编曲|下曲|执行|公司|计划|制作|监制|录音|混音|母带|和声|吉他|贝斯|鼓|弦乐|作词|作曲|作 ?词|作 ?曲|出品|鸣谢|封面|海报|视觉|设计)", re.I)
NOISE_RE = re.compile(r"(版权所有|未经许可|未经允许|请勿使用|星曜计划|听歌就在|酷狗音乐人|翻唱请联系|商用请联系)")
SPEAKERS = {'合', '女', '男', '前任', '独白', 'rap', '男声', '女声', '合唱'}

def clean_plain(lrc, artist):
    """在 pipeline.parse_lrc 结果上补两步：去 BOM；去 '角色：人名' 署名行；对唱标签 '任夏：xxx' 去标签留歌词。不改写歌词文字。"""
    plain, _, _ = P.parse_lrc((lrc or '').replace('\ufeff', ''))
    names = {x.strip() for x in re.split(r"[、,，/&＆]", artist or '') if x.strip()} | {'任夏'}
    out = []
    for t in plain:
        if NOISE_RE.search(t):
            continue
        m = re.match(r"^([^：:]{1,40})[：:]\s*(.*)$", t)
        if m:
            pre = unicodedata.normalize('NFKC', m.group(1)).strip()
            rest = m.group(2).strip()
            if ROLE_RE.search(pre):
                continue
            if pre in names or pre.lower() in SPEAKERS or (len(pre) <= 4 and not rest):
                if not rest or rest in names or (pre == '独白' and len(rest) <= 4 and rest in names):
                    continue
                t = rest
        if not out and '任夏' in t and re.search(r"\s[-–—]\s", t):
            continue  # 超长的 "歌手们 - 歌名" 标题行
        if out and out[-1] == t:
            continue
        out.append(t)
    return out

def is_instrumental(title):
    return bool(re.search(r"(伴奏|纯音乐|[Ii]nstrumental|消音)", title))

def main():
    songs = json.loads((RAW / 'songs_all.json').read_text(encoding='utf-8'))
    total = json.loads((RAW / 'songs_raw.json').read_text(encoding='utf-8'))['total']
    cache = {}
    for ln in (RAW / 'lyrics_cache.jsonl').read_text(encoding='utf-8').splitlines():
        if ln.strip():
            o = json.loads(ln); cache[o['hash']] = o
    for s in songs:
        s['base'] = base_title(s['title']); s['key'] = norm(s['base'])
        ly = cache.get(s['hash']) or {}
        s['plain'] = clean_plain(ly.get('lrc'), s['singer']) if ly.get('ok') else []
        a = norm(base_title(s['title'])); b = norm(base_title(ly.get('candidate_song') or ''))
        s['cand_mismatch'] = bool(ly.get('ok')) and bool(b) and not (a in b or b in a) and difflib.SequenceMatcher(None, a, b).ratio() < 0.7
        s['lyrics_ok'] = bool(ly.get('ok')) and P.lyric_quality_ok(s['plain']) and not s['cand_mismatch']
        s['n_lines'] = len(s['plain']); s['nchars'] = sum(len(x) for x in s['plain'])
        s['instrumental'] = is_instrumental(s['title'])
    groups = defaultdict(list)
    for s in songs:
        groups[s['key']].append(s)
    kept, dropped_ver, missing = [], [], []
    for key, mem in groups.items():   # dict preserves first-appearance order = catalog order
        ok = [m for m in mem if m['lyrics_ok'] and not m['instrumental']]
        if not ok:
            missing.append({'base': mem[0]['base'], 'versions': [m['title'] for m in mem], 'singer': mem[0]['singer'], 'hash': mem[0]['hash'],
                            'reason': '取到的歌词与歌名不符，弃用不编造' if any(m.get('cand_mismatch') for m in mem) else '纯伴奏/无歌词' if all(m['instrumental'] for m in mem) else ((cache.get(mem[0]['hash']) or {}).get('reason') or '歌词未取到')})
            for m in mem[1:]:
                dropped_ver.append({**m, 'kept': mem[0]['title'], 'why': '同名版本（整组无歌词）'})
            continue
        best = sorted(ok, key=lambda m: (-m['n_lines'], -m['nchars'], m['title'] != m['base'], m['raw_rank']))[0]
        kept.append(best)
        for m in mem:
            if m is not best:
                dropped_ver.append({**m, 'kept': best['title'], 'why': '同名版本，保留歌词最完整的一首'})
    # dedup vs library (title + artist)
    lib_songs = {}
    with open(LIB, encoding='utf-8') as f:
        for ln in f:
            o = json.loads(ln)
            if o['song'] not in lib_songs:
                a, t = o['song'].split(' - ', 1)
                lib_songs[o['song']] = (norm(t), artist_key(a), o['source'])
    lib_by_title = defaultdict(list)
    for name, (tk, ak, src) in lib_songs.items():
        lib_by_title[tk].append((name, ak, src))
    final, dup_lib, same_title_other = [], [], []
    for s in kept:
        ak = artist_key(s['singer'])
        hits = lib_by_title.get(s['key'], [])
        same = [h for h in hits if h[1] & ak]   # 歌手有交集（含合唱）即视为同一首
        if same:
            dup_lib.append({'title': s['title'], 'singer': s['singer'], 'lib_song': same[0][0], 'lib_source': same[0][2]}); continue
        if hits:
            same_title_other.append({'title': s['title'], 'singer': s['singer'], 'lib_songs': [h[0] for h in hits]})
        final.append(s)
    for i, s in enumerate(final, 1):
        s['rank'] = i
    rows = []
    for s in final:
        plain = s['plain']
        tags = P.theme_tags(s['title'], plain)
        idxs, info = P.detect_chorus(plain)
        labels = P.label_sections(plain, idxs, info)
        prev = None
        for i, (ln, lab) in enumerate(zip(plain, labels), 1):
            rows.append({'song': f"{s['singer']} - {s['title']}", 'rank': s['rank'], 'section': lab, 'line_no': i,
                         'text': ln, 'rhyme': P.rhyme_of(ln), 'link_to_prev': P.link_to_prev(prev, ln),
                         'theme_tags': tags, 'source': SOURCE})
            prev = ln
    with open(ROOT / 'lyrics_library.jsonl', 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    fields = ['rank', 'title', 'singer', 'base', 'version', 'album', 'duration_sec', 'hash', 'album_audio_id', 'publish_date', 'source_url', 'n_lines', 'raw_rank']
    with open(ROOT / 'songs.csv', 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore'); w.writeheader()
        for s in final: w.writerow(s)
    with open(ROOT / 'dropped_versions.csv', 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['title', 'singer', 'base', 'n_lines', 'lyrics_ok', 'kept', 'why', 'hash'], extrasaction='ignore'); w.writeheader()
        for s in dropped_ver: w.writerow(s)
    ver = json.loads((RAW / 'verification.json').read_text(encoding='utf-8'))
    report = {
        'artist': '任夏', 'singerid': 859630,
        'home': 'https://www.kugou.com/yy/singer/home/859630.html', 'home_alt': 'https://www.kugou.com/singer/859630.html',
        'verification': ver,
        'catalog_total': total, 'fetched_raw': len(songs),
        'unique_titles': len(groups),
        'dropped_same_title_versions': len(dropped_ver),
        'kept_after_version_dedup': len(kept),
        'lyrics_missing_count': len(missing), 'lyrics_missing': missing,
        'dup_with_library': len(dup_lib), 'dup_with_library_list': dup_lib,
        'same_title_other_artist_in_library': same_title_other,
        'final_songs': len(final), 'final_lines': len(rows),
        'lyric_candidate_mismatch_rejected': [(s['title'], (cache.get(s['hash']) or {}).get('candidate_song')) for s in songs if s.get('cand_mismatch')],
        'instrumental_entries': sum(1 for s in songs if s['instrumental']),
        'lyric_fetch_ok_entries': sum(1 for s in songs if s['lyrics_ok']),
        'source_label': SOURCE,
        'method': '酷狗公开接口 singer/song 全量分页取目录；krcs.kugou.com + lyrics.kugou.com 取 LRC；解析/段落/韵母/衔接/题材口径直接 import cangsang pipeline.py 同名函数。同名分组键=去括号内容、去 DJ/Live/片段 等版本尾缀、去空格标点、繁转简、小写。每组保留行数最多（并列取字数多、原版优先、目录靠前）的一首。与中下沉库按 歌名键 + 歌手（拆分合唱后有交集）比对。',
        'fetched_at': P.now_sh(), 'timezone': 'Asia/Shanghai (UTC+8)',
    }
    (ROOT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if not isinstance(v, (list, dict))}, ensure_ascii=False, indent=1))
    print('same_title_other', len(same_title_other))

if __name__ == '__main__':
    main()
