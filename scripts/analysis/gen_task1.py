import sys,json,re,shutil,os
sys.path.insert(0,'/workspace/leon/_task_work')
from validate_line import check, hf
from difflib import SequenceMatcher
from pypinyin import pinyin, Style
L='/workspace/leon/'
SONG='说好再见却再也不见 (催泪版)'
rows=[json.loads(l) for l in open(L+'zhongxiacheng_lyrics_library.jsonl')]
rows=[d for d in rows if d['song']=='迟嘉良 - '+SONG]
orig={d['line_no']:d['text'] for d in rows}
uniq={}
for d in rows:
    uniq.setdefault(d['text'],d['line_no'])
new={1:"缘分偏偏把错的人牵",2:"才换来一生的纠缠",3:"又一个冬天 又到想你的时间",4:"放不下的你却在天边",
5:"也许是曾经彼此留下的遗憾",6:"今生才让我们又一次遇见",7:"风又起 再没有人陪在我身边",8:"心底的那个人 我想一辈子也情愿",
9:"当初的承诺 风一吹就不见",10:"一句再见 从此就成了永远",11:"我一直活在分开那天",12:"那些回忆 怎么忘都难",
13:"原来最痛的不是说再见",14:"是爱过以后 想你一年又一年",15:"心事都藏在心里 说给谁都难",16:"这份真心 还在等你回头看看"}
note={1:"原意「姻缘牵错了人」；「月老／红线／牵错」未达高频，用「缘分偏偏」带出遗憾，句尾落「牵」。",
2:"原意「正因牵错，才有今生这段孽缘」；「孽缘」未达高频，用高频词「纠缠」表达缠不清的缘分。",
3:"原意「又到冬天、想你的季节」；「又是／季节」未达高频，改「又到想你的时间」，句尾落「间」。",
4:"原意「最爱的你却离得很远」；「最爱／遥远」未达高频，改「放不下的你却在天边」。",
5:"原意「前世彼此亏欠」；「或许／前世／亏欠」未达高频，只保留「先前彼此留下遗憾」这层因果（「前世」字面无法高频化）。",
6:"原意「才有今生再遇见」；语序打散，改成「今生才让我们又一次遇见」。",
7:"原意「寒风又起，你不在身边」；「吹起／不在」未达高频，改「风又起／再没有人陪在我身边」。",
8:"原意「入心的人，余生都惦念」；「入心／惦念」未达高频，改「心底的那个人／想一辈子也情愿」。",
9:"原意「随风的誓言已飘远」；「随风／誓言／飘远」未达高频，改「当初的承诺，风一吹就不见」。",
10:"原意「说过再见，此后再也不见」；为把相似度压到 0.6 以下，改为钩子句「一句再见，从此就成了永远」（永远不再相见）。",
11:"原意「人停在了过去」；「留在／昨天」未达高频，改「一直活在分开那天」。",
12:"原意「回忆翻不过去」；「翻篇」未达高频，改「怎么忘都难」。",
13:"原意「最痛的不是离别本身」；改「原来最痛的不是说再见」，「说再见」即离别。",
14:"原意「是爱过之后无尽的思念」；「过后／无尽」未达高频，用「一年又一年」写「无尽」。",
15:"原意「心事锁在心里」；「锁／心间」未达高频，改「藏在心里／说给谁都难」。",
16:"原意「一片痴心盼你回来」；「一片／痴心／归」未达高频，改「这份真心／等你回头看看」。"}
def fin(ch):
    return pinyin(ch,style=Style.FINALS)[0][0].replace('v','ü')
def sim(a,b): return SequenceMatcher(None,a.replace(' ',''),b).ratio()
SEC={'Verse 1':'Verse 1','Chorus':'Chorus','Verse 2':'Verse 2','Outro':'Outro'}
# build performance order from library
perf=[]; prev=None
for d in sorted(rows,key=lambda x:x['line_no']):
    if d['section']!=prev: perf.append(('SEC',d['section'])); prev=d['section']
    perf.append(('L',d))
out=[]; nrhyme=0; nsung=0; maxs=0
clean=[]
i=0
for kind,x in perf:
    if kind=='SEC':
        out.append(f"| | **[{x}]** | | **[{x}]** | |"); clean.append(f"\n[{x}]"); continue
    i+=1
    n=uniq[x['text']]
    o=orig[n]
    if x['text']=='呜':
        out.append(f"| {i} | （拟声，不另造） | — | {o}（第{n}句） | — |"); continue
    t=new[n]; last=t[-1]; f=fin(last); s=sim(t,o); maxs=max(maxs,s)
    nsung+=1; nrhyme+= f in('an','ian','uan','üan')
    out.append(f"| {i} | {t} | {last} / {f} | {o}（第{n}句） | {s:.2f} |")
    clean.append(t)
table="\n".join(["| 行号 | 改写 | 句尾字/韵母 | 原文（说好再见却再也不见·第N句） | 相似度 |","|---:|---|---|---|---:|"]+out)
cleantxt="\n".join(clean).strip()
# per-unique evidence table
ev=["| 第N句 | 改写 | 句尾字/韵母 | 原文（说好再见却再也不见 (催泪版)·第N句） | 相似度 | 分词 | 逐词高频依据 | 说明 |","|---:|---|---|---|---:|---|---|---|"]
allok=True
for n in range(1,17):
    t=new[n]; toks,ok,bad=check(t); allok&= not bad
    evid="；".join(f"{w}（{hf[w]['occ']}次/{hf[w]['n_songs']}首，{hf[w]['type']}）" for w,_ in toks)
    ev.append(f"| {n} | {t} | {t[-1]} / {fin(t[-1])} | {orig[n]} | {sim(t,orig[n]):.2f} | {' / '.join(w for w,_ in toks)} | {evid} | {note[n]} |")
ev.append("| 17 | （不另造） | — | 呜 | — | — | — | 拟声，无实义，改写不另造。 |")
json.dump(dict(table=table,clean=cleantxt,ev="\n".join(ev),nrhyme=nrhyme,nsung=nsung,maxs=maxs,allok=allok),open('/workspace/leon/_task_work/rhyme/task1_out.json','w'),ensure_ascii=False)
print(table); print(nrhyme,nsung,maxs,allok)
