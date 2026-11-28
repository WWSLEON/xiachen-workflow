from common import *
import difflib,collections,json
Z='沧桑小杰 - '
plan=[('S','Verse 1'),
('O','背起行囊告别家园',Z+'正月离家只为挣钱'),
('I','心里再舍不得 也迟迟不肯开口说再见','千般留恋难说再见',Z+'正月离家只为挣钱'),
('O','正月离家泪流满面',Z+'一场团圆一场离别'),
('I','要不是肩上扛着重担','身上若无千斤重担',Z+'一场团圆一场离别'),
('O','在外风风雨雨一年又一年','天津李四、李佳燃 - 故乡的炊烟'),
('I','心里的委屈不敢对谁言','心酸和委屈往肚里咽',Z+'野心也曾大过天'),
('S','Pre-Chorus'),
('O','一通电话捎来惦念',Z+'故乡故乡你别笑我'),
('I','句句叮咛里全是挂牵','一声叮嘱藏满挂牵',Z+'故乡故乡你别笑我'),
('S','Chorus','C'),
('O','腊月回家归心似箭',Z+'一场团圆一场离别'),
('I','攥在手中的车票 是我盼了一年的团圆','一张车票盼来团圆',Z+'故乡故乡你别笑我'),
('O','走到这个年纪 才怕父母老远',Z+'谁又敢说如愿'),
('I','往后的日子 我又能在爹娘身边陪几天','还能陪爹娘几天',Z+'我想去趟阎王殿'),
('O','趁着家人还在身边',Z+'有些人一别难再见'),
('I','把爹娘的模样多看几遍','好好看看他们的脸',Z+'有些人一别难再见'),
('S','Verse 2'),
('O','春去秋来一晃多少年',Z+'这世上只有爸妈的饭不要钱'),
('I','镜子里的头发 又白了一片','青丝白发添了多少遍',Z+'这世上只有爸妈的饭不要钱'),
('O','岁月偷偷苍老了容颜','轻烟小宇 - 又是一个悲伤的冬天'),
('I','父亲的背早已被生活压弯','父亲把腰弯成了弯','噗尼阿木 - 归途'),
('O','只怕对家人有亏欠',Z+'你别笑我粗糙的手'),
('I','只要为了家人 吃多少苦都不抱怨','再多的苦我也甘愿',Z+'你别笑我粗糙的手'),
('S','Chorus','R'),
('S','Outro'),
('O','陪伴父母安度晚年',Z+'人人就怕老来难'),
('I','一家人常在一起相伴 就是我唯一的心愿','只求儿孙能常相伴',Z+'人人就怕老来难'),
]
TR={
'心里再舍不得 也迟迟不肯开口说再见':'拆句（一句拆成两小句）＋先因后果：先写「舍不得」，再写「不肯开口」',
'要不是肩上扛着重担':'换句式：把「若无……」的否定条件改成「要不是……扛着」的反事实句',
'心里的委屈不敢对谁言':'换主语＋换句式：「心酸和委屈」不再作被咽下的宾语，改由「心里的委屈」作主语，写成「不敢说出口」',
'句句叮咛里全是挂牵':'换句式：把主谓宾「叮嘱藏满挂牵」改成「叮咛里全是挂牵」的方位判断句',
'攥在手中的车票 是我盼了一年的团圆':'换句式＋调语序：改成「车票是团圆」的判断句，并加上「我」作视角',
'往后的日子 我又能在爹娘身边陪几天':'拆句＋换主语＋改设问：先写时间状语，再以「我」为主语发问',
'把爹娘的模样多看几遍':'换句式：「好好看看他们的脸」改成把字句，「他们」写明为「爹娘」',
'镜子里的头发 又白了一片':'换主语＋拆句：从「青丝白发」的叙述改成从镜子里看到的头发',
'父亲的背早已被生活压弯':'把字句改被字句，并加上施动者「生活」',
'只要为了家人 吃多少苦都不抱怨':'拆句＋换句式：写成「只要……都……」的条件句，「甘愿」改从反面说成「不抱怨」',
'一家人常在一起相伴 就是我唯一的心愿':'合句＋换句式：先说愿望内容，再落成「就是我的心愿」的判断句，从「只求」改为陈述',
}
def srcof(u):
    for x in lyr:
        if norm(x['text'])==u:
            t,s_=x['song'].split(' - ',1)[1],x['song'].split(' - ',1)[0]; return f"《{t}》·{s_}·{x['lib']}·line_no {x['line_no']}"
def nm(song): s,t=song.split(' - ',1); return t,s
problems=[];out=[];chorus=[];inch=False;n=0;stats=[];per=collections.Counter();libs=collections.defaultdict(set);linecount=collections.Counter()
def cell(e):
    global n
    ch=endch(e[1]); f=fin(ch); py=pinyin(ch,style=Style.TONE)[0][0]; ok=f in ZHE['言前']
    if not ok: problems.append(('韵',e[1]))
    if e[0]=='O':
        h=find(e[1],e[2])
        if not h: problems.append(('原句未找到',e[1])); src='未定位'
        else:
            x=h[0]; t,s=nm(e[2]); src=f"原句；《{t}》·{s}·{x['lib']}·line_no {x['line_no']}"
    else:
        h=find(e[2],e[3])
        if not h: problems.append(('仿写出处未找到',e[2])); src='未定位'
        else:
            x=h[0]; t,s=nm(e[3])
            r=difflib.SequenceMatcher(None,norm(e[1]),norm(e[2])).ratio(); b=best(e[1]); o=oov(e[1])
            ml=min(lev(norm(e[1]),u) for u in uniq)
            if r>=0.5 or b[0]>=0.5 or o or ml<=2: problems.append(('仿写不合格',e[1],r,b,o,ml))
            src=f"仿写；对应《{t}》·{s}·{x['lib']}·line_no {x['line_no']}：「{e[2]}」"
            stats.append((e[1],e[2],r,b[0],b[1],o,ml,x['lib'],srcof(b[1]),f"《{t}》·{s}·{x['lib']}·line_no {x['line_no']}"))
    return src,f"{ch}（{py}）/ {f} {'✓' if ok else '✗'}",ok
oks=0;tot=0;seq=[];cur=''
for e in plan:
    if e[0]=='S':
        out.append(f"| | **[{e[1]}]** | | | | |"); cur=e[1]
        inch = len(e)>2 and e[2]=='C'
        if len(e)>2 and e[2]=='R':
            for c in chorus:
                n+=1; src,rh,ok=cell(c); out.append(f"| {n} | Chorus | {c[1]} | {src}（副歌重复） | {TR.get(c[1],'—')} | {rh} |"); seq.append(("Chorus(重复)",c[0]))
        continue
    n+=1; tot+=1; src,rh,ok=cell(e); oks+=ok
    out.append(f"| {n} | {cur} | {e[1]} | {src} | {TR.get(e[1],'—')} | {rh} |"); seq.append((cur,e[0]))
    if inch: chorus.append(e)
    song=e[2] if e[0]=='O' else e[3]; per[song]+=1
    lib=(find(e[1],e[2]) if e[0]=='O' else find(e[2],e[3]))[0]['lib']; libs[lib].add(song); linecount[lib]+=1
print('PROBLEMS',problems); print('lines',tot,'rhyme',oks,'maxper',max(per.values()),'songs',len(per))
for k,v in libs.items(): print(k,len(v),'songs',linecount[k],'lines')
for s in stats: print(f"{s[0]} | vs原文 {s[2]:.2f} | 全库最高 {s[3]:.2f}「{s[4]}」| oov {s[5]} | minlev {s[6]}")
json.dump({'out':out,'stats':stats,'tot':tot,'oks':oks,'libs':{k:[len(v),linecount[k]] for k,v in libs.items()},'nsongs':len(per),'problems':problems},open('res.json','w'),ensure_ascii=False)

import itertools
chk={}
def sec(name): return [t for s_,t in seq if s_==name]
chk['主歌一前两句不全是原句']=sec('Verse 1')[:2]!=['O','O']
chk['副歌前两句不全是原句']=sec('Chorus')[:2]!=['O','O']
chk['段内无连续两句原句']=all(not(seq[i][0]==seq[i+1][0] and seq[i][1]=='O'=='O'==seq[i+1][1]) for i in range(len(seq)-1))
chk['全篇（跨段）原句仿写严格交替']=all(seq[i][1]!=seq[i+1][1] for i in range(len(seq)-1))
# same-song adjacent originals placed consecutively (any two consecutive lines both originals from same song)
chk['无同一原歌相邻原句连着搬']=chk['段内无连续两句原句'] and chk['全篇（跨段）原句仿写严格交替']
print(chk); print(''.join(t for _,t in seq))
r=json.load(open('res.json')); r['chk']=chk; json.dump(r,open('res.json','w'),ensure_ascii=False)
