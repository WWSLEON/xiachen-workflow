import json,re,difflib,os,pickle
import jieba
jieba.setLogLevel(60)
from pypinyin import pinyin,Style
INFO=re.compile(r'^\s*(OP|op|Op|SP|歌手|录混|作词|作曲|编曲|制作|混音|监制)\s*[：:]')
LIBS=[('中下沉库','/workspace/leon/zhongxiacheng_lyrics_library.jsonl'),('沧桑小杰库','/workspace/leon/cangsang_xiaojie_jie/lyrics_library.jsonl')]
def norm(t): return re.sub(r'[^\u4e00-\u9fff]','',t)
rows=[]
for lib,f in LIBS:
    for l in open(f):
        x=json.loads(l); x['lib']=lib; rows.append(x)
lyr=[x for x in rows if not INFO.match(x['text']) and x['text'].strip()]
C='/workspace/leon/_alt01/vocab.pkl'
if os.path.exists(C): vocab=pickle.load(open(C,'rb'))
else:
    vocab=set()
    for x in lyr:
        for w in jieba.lcut(x['text']):
            if re.search(r'[\u4e00-\u9fff]',w): vocab.add(w)
    pickle.dump(vocab,open(C,'wb'))
uniq=sorted(set(norm(x['text']) for x in lyr if norm(x['text'])))
alltext='\n'.join(x['text'] for x in lyr)
ZHE={'言前':['an','ian','uan','van']}
def endch(t): return re.findall(r'[\u4e00-\u9fff]',t)[-1]
def fin(ch): return pinyin(ch,style=Style.FINALS)[0][0]
def rhyme_ok(t): return fin(endch(t)) in ZHE['言前']
def lev(a,b):
    p=list(range(len(b)+1))
    for i,ca in enumerate(a,1):
        c=[i]
        for j,cb in enumerate(b,1): c.append(min(p[j]+1,c[j-1]+1,p[j-1]+(ca!=cb)))
        p=c
    return p[-1]
def best(t):
    n=norm(t); bs=(0,None)
    for u in uniq:
        r=difflib.SequenceMatcher(None,n,u).ratio()
        if r>bs[0]: bs=(r,u)
    return bs
def minlev(t):
    n=norm(t); return min(lev(n,u) for u in uniq if abs(len(u)-len(n))<=2) if True else 0
def oov(t): return [w for w in jieba.lcut(t) if re.search(r'[\u4e00-\u9fff]',w) and w not in vocab]
def find(text,song):
    return [x for x in rows if x['song']==song and x['text']==text]
