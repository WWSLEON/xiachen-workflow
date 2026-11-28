import re,glob,csv,os
from collections import Counter
from pypinyin import pinyin, Style
D='/workspace/leon/zhongxiacheng_task2_recombine/'
ZHE={'发花':['a','ia','ua'],'梭波':['o','uo','e'],'乜斜':['ie','ve','üe','ê'],'衣期':['i','v','ü','er'],'姑苏':['u'],
'怀来':['ai','uai'],'灰堆':['ei','uei','ui'],'遥条':['ao','iao'],'油求':['ou','iou','iu'],'言前':['an','ian','uan','van','üan'],
'人辰':['en','in','uen','un','vn','ün'],'江阳':['ang','iang','uang'],'中东':['eng','ing','ong','iong','ueng']}
F2Z={f:z for z,fs in ZHE.items() for f in fs}
PART=set('啊呀哦哟啦哎呐咿呦喔')
CJK=re.compile(r'[\u4e00-\u9fff]')
def tail(line):
    chars=[c for c in line if CJK.match(c)]
    while len(chars)>1 and chars[-1] in PART: chars.pop()
    if not chars: return None,None,None
    py=pinyin(''.join(chars),style=Style.FINALS,strict=True)
    f=py[-1][0] if py else ''
    return chars[-1],f,F2Z.get(f,'?'+f)
rows=[]
for p in sorted(glob.glob(D+'[0-9][0-9]_*.md')):
    s=open(p).read()
    m=re.search(r'## 干净版全文\s*```(.*?)```',s,re.S)
    title=re.search(r'《(.+?)》',s).group(1)
    sec=None; lines=[]
    for ln in m.group(1).splitlines():
        ln=ln.strip()
        if not ln: continue
        t=re.match(r'^\[(.+)\]$',ln)
        if t: sec=t.group(1); continue
        lines.append((sec or '',ln))
    info=[]
    for i,(sec,ln) in enumerate(lines,1):
        c,f,z=tail(ln)
        ch=('chorus' in sec.lower() and 'pre' not in sec.lower()) or '副歌' in sec
        info.append(dict(i=i,sec=sec,line=ln,ch=c,f=f,z=z,need=(i%2==0) or ch))
    need=[x for x in info if x['need'] and x['z']]
    cnt=Counter(x['z'] for x in need)
    main=cnt.most_common(1)[0][0]
    n_need_ok=sum(x['z']==main for x in need)
    n_all_ok=sum(x['z']==main for x in info)
    ok=n_need_ok==len(need)
    off=[f"{x['i']}:{x['ch']}({x['z']})" for x in need if x['z']!=main]
    num=os.path.basename(p)[:2]
    rows.append([num,title,main+'辙',f"{n_all_ok}/{len(info)}",f"{n_need_ok}/{len(need)}",'是' if ok else '否',
                 ' '.join(f"{x['ch']}{x['z']}" for x in info),'；'.join(off)])
with open('/workspace/leon/zhongxiacheng_task2_rhyme_check.csv','w',newline='',encoding='utf-8-sig') as fh:
    w=csv.writer(fh); w.writerow(['编号','歌名','主韵部','全篇押主韵句数/总句数','偶数句+副歌押主韵句数/需押句数','是否合规','逐句句尾字+韵部','不押主韵的偶数句/副歌句（行号:句尾字）'])
    w.writerows(rows)
ok=sum(r[5]=='是' for r in rows); print(len(rows),ok,len(rows)-ok)
for r in rows: print(r[0],r[1],r[2],r[3],r[4],r[5])
from collections import Counter as C
print(C(r[2] for r in rows))
