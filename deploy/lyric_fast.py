"""Fast whole-song checks. Original lines may be reused; no per-line similarity gate."""
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import time
from pypinyin import lazy_pinyin, Style

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ('Verse 1', 'Verse 2', 'Chorus 1', 'Chorus 2')
RHYME_GROUPS = {
    '言前': {'an','ian','uan','van'}, '江阳': {'ang','iang','uang'},
    '发花': {'a','ia','ua'}, '梭波': {'e','o','uo'}, '乜斜': {'ie','ve'},
    '怀来': {'ai','uai'}, '灰堆': {'ei','ui','uei'}, '遥条': {'ao','iao'},
    '由求': {'ou','iu','iou'}, '人辰': {'en','in','un','uen','vn'},
    '中东': {'eng','ing','ong','iong','ueng'}, '姑苏': {'u'}, '一七': {'i','v'},
}
METHOD = 'whole-song-SequenceMatcher-v1-deduplicated-lines-autojunk-false'


def norm(text):
    return re.sub(r'[^\w\u4e00-\u9fff]', '', text).casefold()


def corpus(root=ROOT):
    raw = (root/'data/library/zhongxiacheng_lyrics_library.jsonl').read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    folder = root/'work/cache'; folder.mkdir(parents=True, exist_ok=True)
    cache = folder/f'lyric_corpus_v1_{digest}.json'
    if cache.exists():
        return digest, json.loads(cache.read_text())
    songs = defaultdict(dict)
    for line in raw.splitlines():
        if not line.strip(): continue
        row = json.loads(line)
        text = norm(row['text'])
        if text: songs[row['source'], row['song']].setdefault(text, None)
    result = {'songs': [{'source':k[0], 'song':k[1], 'text':''.join(lines)} for k,lines in songs.items()],
              'lines':list({line for lines in songs.values() for line in lines})}
    temporary = cache.with_suffix('.tmp')
    temporary.write_text(json.dumps(result, ensure_ascii=False)); temporary.replace(cache)
    return digest, result


def check_draft(path, rhyme='言前', root=ROOT):
    started = time.perf_counter()
    draft = json.loads(Path(path).read_text())
    if rhyme not in RHYME_GROUPS: raise ValueError(f'Unknown rhyme group: {rhyme}')
    digest, data = corpus(root)
    lines = [line for section in SECTIONS for line in draft.get(section, []) if norm(line)]
    if not lines: raise ValueError('No lyric lines found')
    # Identical repeated sections do not dilute the score on either side.
    text = ''.join(dict.fromkeys(norm(line) for line in lines))
    key = hashlib.sha256((METHOD+digest+text).encode()).hexdigest()
    score_path = root/'work/cache'/f'lyric_score_{key}.json'
    reused_score = score_path.exists()
    if reused_score:
        best = json.loads(score_path.read_text())
    else:
        best = {'ratio':0.0, 'song':None, 'source':None}
        for song in data['songs']:
            sm = SequenceMatcher(None, text, song['text'], autojunk=False)
            if sm.real_quick_ratio() <= best['ratio'] or sm.quick_ratio() <= best['ratio']: continue
            value = sm.ratio()
            if value > best['ratio']: best = {'ratio':value, 'song':song['song'], 'source':song['source']}
        score_path.write_text(json.dumps(best, ensure_ascii=False))
    rhymes = []
    for line in lines:
        ending = norm(line)
        # In 睡不着 the result complement is zháo, including when the line ends in punctuation.
        final = 'ao' if ending.endswith('睡不着') else lazy_pinyin(ending, style=Style.FINALS)[-1]
        rhymes.append({'text':line, 'ending':ending[-1], 'final':final, 'ok':final in RHYME_GROUPS[rhyme]})
    originals = set(data['lines'])
    result = {
        'library_sha256':digest, 'songs_compared':len(data['songs']), 'method':METHOD,
        'whole_song_highest_similarity':best, 'whole_song_below_half':best['ratio'] < .5,
        'rhyme_group':rhyme, 'rhyme_ok':all(r['ok'] for r in rhymes),
        'rhyme_issues':[r for r in rhymes if not r['ok']], 'rhymes':rhymes,
        'exact_reuse_lines':sum(norm(line) in originals for line in lines), 'lyric_lines':len(lines),
        'source_meaning_review':'manual; not inferred from this score',
        'platform_duplicate_result':'not measured; this is an internal character similarity metric',
        'score_cache_hit':reused_score, 'elapsed_seconds':round(time.perf_counter()-started,4),
    }
    result['text_checks_ok'] = result['whole_song_below_half'] and result['rhyme_ok']
    return result
