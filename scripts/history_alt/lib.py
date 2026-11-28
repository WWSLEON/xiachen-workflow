"""交替模式自检工具：两库语料、jieba 默认词典词表、相似度、十三辙。"""
import json,re,os,pickle
from difflib import SequenceMatcher
import jieba
from pypinyin import pinyin, Style
jieba.setLogLevel(60)
TK=jieba.Tokenizer()          # 默认词典，不加任何自定义词
L='/workspace/leon/'
LIBS=[('中下沉库',L+'zhongxiacheng_lyrics_library.jsonl'),('沧桑小杰库',L+'cangsang_xiaojie_jie/lyrics_library.jsonl')]
NORM=re.compile(r'[^\u4e00-\u9fff0-9A-Za-z]')
def norm(s): return NORM.sub('',s)
CACHE=L+'_task_work/alt/corpus.pkl'
if os.path.exists(CACHE):
    CORPUS,VOCAB=pickle.load(open(CACHE,'rb'))
else:
    CORPUS=[];VOCAB=set()
    for lib,p in LIBS:
        for l in open(p):
            d=json.loads(l); d['lib']=lib; d['n']=norm(d['text']); CORPUS.append(d)
            for w in TK.cut(d['text']):
                w=w.strip()
                if w and re.search(r'[\u4e00-\u9fff]',w): VOCAB.add(w)
    pickle.dump((CORPUS,VOCAB),open(CACHE,'wb'))
ZHE={'发花':['a','ia','ua'],'梭波':['o','uo','e'],'乜斜':['ie','ve','üe'],'衣期':['i','v','ü','er'],'姑苏':['u'],
'怀来':['ai','uai'],'灰堆':['ei','uei','ui'],'遥条':['ao','iao'],'油求':['ou','iou','iu'],'言前':['an','ian','uan','van','üan'],
'人辰':['en','in','uen','un','vn','ün'],'江阳':['ang','iang','uang'],'中东':['eng','ing','ong','iong','ueng']}
F2Z={f:z for z,fs in ZHE.items() for f in fs}
def tail(t):
    c=[x for x in t if '\u4e00'<=x<='\u9fff']
    f=pinyin(''.join(c),style=Style.FINALS,strict=True)[-1][0]
    return c[-1],f.replace('v','ü'),F2Z.get(f,'?')
def sim(a,b): return SequenceMatcher(None,norm(a),norm(b)).ratio()
def oov(t): return [w for w in (x.strip() for x in TK.cut(norm(t))) if w and re.search(r'[\u4e00-\u9fff]',w) and w not in VOCAB]
def toks(t): return [w for w in (x.strip() for x in TK.cut(norm(t))) if w and re.search(r'[\u4e00-\u9fff]',w)]
def maxsim(t,exclude_exact=True):
    n=norm(t); best=(0,None)
    for d in CORPUS:
        if exclude_exact and d['n']==n: continue
        sm=SequenceMatcher(None,n,d['n'])
        if sm.real_quick_ratio()<=best[0] or sm.quick_ratio()<=best[0]: continue
        r=sm.ratio()
        if r>best[0]: best=(r,d)
    return best
def find(song_sub,line_no=None,text=None,lib=None):
    out=[d for d in CORPUS if song_sub in d['song'] and (line_no is None or d['line_no']==line_no) and (text is None or d['text']==text) and (lib is None or d['lib']==lib)]
    return out
def search(pat,zhe=None,lib=None):
    r=re.compile(pat)
    return [d for d in CORPUS if r.search(d['text']) and (zhe is None or tail(d['text'])[2]==zhe) and (lib is None or d['lib']==lib)]
