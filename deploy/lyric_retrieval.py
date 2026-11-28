"""Persistent Chinese passage retrieval for batches; does not generate lyrics."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import time

ROOT = Path(__file__).resolve().parents[1]


def tokens(text):
    text = re.sub(r'[^a-z0-9\u4e00-\u9fff]', '', text.lower())
    return list(dict.fromkeys([text[i:i+2] for i in range(len(text)-1)] + list(text)))


def connect(root=ROOT):
    raw = (root/'data/library/zhongxiacheng_lyrics_library.jsonl').read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    folder = root/'work/cache'; folder.mkdir(parents=True, exist_ok=True)
    path = folder/f'passages_v1_{digest}.sqlite'
    if path.exists():
        return sqlite3.connect(path), digest, True
    temp = path.with_suffix('.tmp.sqlite')
    temp.unlink(missing_ok=True)
    db = sqlite3.connect(temp)
    try:
        db.execute('CREATE TABLE passages (id INTEGER PRIMARY KEY,source TEXT,song TEXT,section TEXT,lines TEXT,final TEXT)')
        db.execute('CREATE VIRTUAL TABLE passage_fts USING fts5(tokens)')
        grouped = defaultdict(list)
        for line in raw.splitlines():
            r = json.loads(line)
            grouped[r['source'],r['song'],r['section']].append(r)
        seen = set()
        from pypinyin import lazy_pinyin, Style
        final_cache = {}
        for (source,song,section), rows in grouped.items():
            for offset in range(0,len(rows),4):
                block = rows[offset:offset+4]
                text = '\n'.join(r['text'] for r in block)
                key = source,song,section,text
                if key in seen: continue
                seen.add(key)
                ending = re.sub(r'[^\u4e00-\u9fff]', '', block[-1]['text'])[-1:]
                if not ending: continue
                if ending not in final_cache:
                    final_cache[ending] = lazy_pinyin(ending,style=Style.FINALS)[0]
                cursor = db.execute('INSERT INTO passages(source,song,section,lines,final) VALUES(?,?,?,?,?)',
                    (source,song,section,json.dumps(block,ensure_ascii=False),final_cache[ending]))
                db.execute('INSERT INTO passage_fts(rowid,tokens) VALUES(?,?)',
                    (cursor.lastrowid,' '.join(tokens(text+' '+song))))
        db.commit()
    except BaseException:
        db.close(); temp.unlink(missing_ok=True); raise
    db.close(); temp.replace(path)
    return sqlite3.connect(path),digest,False


def search(db,theme,rhyme=None,limit=8):
    terms=tokens(theme)
    if not terms: raise ValueError('主题不能为空')
    clauses=['passage_fts MATCH ?']; args=[' OR '.join('"'+t+'"' for t in terms)]
    if rhyme:
        from lyric_fast import RHYME_GROUPS
        finals=sorted(RHYME_GROUPS[rhyme])
        clauses.append('p.final IN ('+','.join('?' for _ in finals)+')'); args.extend(finals)
    args.append(max(1,min(int(limit),100)))
    query='SELECT p.source,p.song,p.section,p.lines,p.final FROM passage_fts JOIN passages p ON p.id=passage_fts.rowid WHERE '+' AND '.join(clauses)+' ORDER BY bm25(passage_fts),p.id LIMIT ?'
    return [{'source':r[0],'song':r[1],'section':r[2],'rows':json.loads(r[3]),'last_line_final':r[4]} for r in db.execute(query,args)]


def batch(tasks,root=ROOT):
    start=time.perf_counter(); db,digest,hit=connect(root)
    indexed=time.perf_counter()
    try:
        results=[{'theme':t['theme'],'rhyme':t.get('rhyme'),
                  'passages':search(db,t['theme'],t.get('rhyme'),t.get('limit',8))} for t in tasks]
    finally: db.close()
    return {'library_sha256':digest,'index_cache_hit':hit,
            'index_seconds':round(indexed-start,4),'retrieval_seconds':round(time.perf_counter()-indexed,4),
            'total_seconds':round(time.perf_counter()-start,4),'tasks':results,
            'scope':'source passages only; last-line rhyme filter; not completed songs or semantic approval'}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='按主题批量检索主库四行片段，保留来源；不是自动成歌器')
    parser.add_argument('tasks',type=Path,help='JSON 数组，元素为 theme / rhyme(可选) / limit(可选)')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    result=batch(json.loads(args.tasks.read_text(encoding='utf-8')))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='tasks'},ensure_ascii=False))
