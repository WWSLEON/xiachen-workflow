import sys;sys.path.insert(0,'/workspace/leon/_task_work/alt')
import lib,songs,json
def expand(S):
    secs=[];last={}
    for name,lines in S['sections']:
        if lines is None:
            off=S.get('repeat_offset',0)
            src=last['Chorus'] if name=='Chorus' else last['Verse 2']
            lines=[(a,b,c,d,e+off,f) for (a,b,c,d,e,f) in src]
            secs.append((name,lines,'rep'))
            continue
        last[name]=lines
        secs.append((name,lines,''))
    return secs
def run(S):
    rows=[];checks=[];issues=[]
    secs=expand(S)
    # line_no per occurrence: for 原, repeated chorus uses next occurrence of same text in that song if exists
    used={}
    for si,(name,lines,rep) in enumerate(secs):
        prev=None
        for i,(typ,t,libn,song,ln,how) in enumerate(lines):
            src=[d for d in lib.CORPUS if d['song']==song and d['line_no']==ln and d['lib']==libn]
            assert src,(song,ln)
            o=src[0]['text']
            tl=lib.tail(t); ov=lib.oov(t)
            r=dict(rep=rep,sec=name,typ=typ,text=t,lib=libn,song=song,ln=ln,orig=o,how=how,tail=tl,oov=ov)
            if typ=='原':
                r['exact']=(t==o)
                if not r['exact']: issues.append(f'原句不一致 {t}')
            else:
                r['so']=lib.sim(t,o); ms,d=lib.maxsim(t); r['ms']=ms; r['msd']=d
                if r['so']>=0.5 or ms>=0.5: issues.append(f'相似度超标 {t}')
            if tl[2]!=S['zhe']: issues.append(f'不押韵 {t}')
            if ov: issues.append(f'库外词 {t} {ov}')
            if prev=='原' and typ=='原': issues.append(f'段内连续原句 {name} {t}')
            if i==1 and name in('Verse 1','Chorus') and prev=='原' and typ=='原': issues.append('开头两句都是原句')
            prev=typ; rows.append(r)
    return secs,rows,issues
def song_short(s): return s.split(' - ',1)[1]
def singer(s): return s.split(' - ',1)[0]
def table(S,rows):
    out=['| 行号 | 新歌词 | 类型与来源（原句/仿写；歌名·歌手·库名·line_no；仿写句附对应原文） | 变换方式 | 句尾字/韵母 |','|---:|---|---|---|---|']
    n=0;cur=None
    for r in rows:
        if r['sec']!=cur:
            cur=r['sec']; out.append(f'| | **[{cur}]** | | | |')
        n+=1
        src=f"《{song_short(r['song'])}》·{singer(r['song'])}·{r['lib']}·line_no {r['ln']}"+("（重复段）" if r['rep'] else "")
        if r['typ']=='原': c=f"原句；{src}"; how='—（一字不改）'
        else: c=f"仿写；{src}；对应原文「{r['orig']}」"; how=r['how']
        out.append(f"| {n} | {r['text']} | {c} | {how} | {r['tail'][0]} / {r['tail'][1]} |")
    return '\n'.join(out)
def selfcheck(rows):
    out=['| 行号 | 类型 | 新歌词 | 与对应原句相似度 | 与全库最接近一句相似度（该句出处） | 库外词 | 句尾辙 |','|---:|---|---|---:|---|---|---|']
    seen=set();n=0
    for r in rows:
        n+=1
        if r['typ']=='原':
            out.append(f"| {n} | 原句 | {r['text']} | 1.00（原文一字不差：{'是' if r['exact'] else '否'}） | — | {'、'.join(r['oov']) or '无'} | {r['tail'][2]} |")
        else:
            d=r['msd']
            out.append(f"| {n} | 仿写 | {r['text']} | {r['so']:.2f} | {r['ms']:.2f}（「{d['text']}」{song_short(d['song'])}·{d['lib']}·L{d['line_no']}） | {'、'.join(r['oov']) or '无'} | {r['tail'][2]} |")
    return '\n'.join(out)
res={}
for key,S in (('A1',songs.A1),('A2',songs.A2)):
    secs,rows,issues=run(S)
    res[key]=(S,rows,issues)
    print(key,len(rows),issues)
    for r in rows:
        if r['typ']=='仿': print(f"  {r['text']} so={r['so']:.2f} ms={r['ms']:.2f}")
import pickle;pickle.dump({k:(v[1],v[2]) for k,v in res.items()},open('/workspace/leon/_task_work/alt/res.pkl','wb'))
json.dump({k:dict(table=table(v[0],v[1]),check=selfcheck(v[1]),issues=v[2],n=len(v[1]),
  nfang=sum(r['typ']=='仿' for r in v[1]),nyuan=sum(r['typ']=='原' for r in v[1]),
  maxso=max(r['so'] for r in v[1] if r['typ']=='仿'),maxms=max(r['ms'] for r in v[1] if r['typ']=='仿')) for k,v in res.items()},
  open('/workspace/leon/_task_work/alt/out.json','w'),ensure_ascii=False)
