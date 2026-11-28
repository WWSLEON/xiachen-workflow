#!/usr/bin/env python3
"""Per-song audio melody analysis. Usage: analyze.py RANK [RANK...]  (writes results/RANK.json)"""
import sys, os, re, json, warnings
import numpy as np, librosa, scipy.stats, scipy.signal, scipy.ndimage
warnings.filterwarnings("ignore")
A="/workspace/leon/zhongxiacheng_audio"; W=f"{A}/melody_work"; SEP=f"{A}/sep/htdemucs"
JL="/workspace/leon/zhongxiacheng_lyrics_library.jsonl"
NOTES=['C','C#','D','D#','E','F','F#','G','G#','A','A#','B']
KMAJ=np.array([6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88])
KMIN=np.array([6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17])
TS=re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
def norm(s): return re.sub(r"[\s\W_]+","",s or "")
def mname(m): m=int(round(m)); return f"{NOTES[m%12]}{m//12-1}"

def lib_lines(rank):
    out=[]
    for l in open(JL,encoding="utf-8"):
        d=json.loads(l)
        if int(d["rank"])==rank: out.append(d)
    return sorted(out,key=lambda d:d["line_no"])

def parse_lrc(path, lib):
    if not os.path.exists(path): return []
    rows=[]
    for raw in open(path,encoding="utf-8",errors="replace").read().splitlines():
        ts=TS.findall(raw); txt=TS.sub("",raw).strip()
        for mm,ss in ts:
            rows.append((int(mm)*60+float(ss.replace(":",".")),txt))
    rows.sort()
    # sequential match to library lines for section labels
    out=[]; j=0; libn=[(norm(d["text"]),d["section"]) for d in lib]
    for i,(t,txt) in enumerate(rows):
        n=norm(txt)
        if not n or t<1.0: out.append((t,txt,None)); continue  # t<1s = title/credit header line
        sec=None
        for k in range(j,min(j+6,len(libn))):
            if libn[k][0]==n: sec=libn[k][1]; j=k+1; break
        out.append((t,txt,sec))
    lines=[]
    for i,(t,txt,sec) in enumerate(out):
        if sec is None: continue
        nxt=out[i+1][0] if i+1<len(out) else t+6
        lines.append({"t0":t,"t1":min(nxt,t+8.0),"text":txt,"sec":sec})
    return lines

def grp(sec):
    s=(sec or "").lower()
    if "pre" in s: return "pre"
    if "chorus" in s: return "chorus"
    if "verse" in s: return "verse"
    if "bridge" in s: return "bridge"
    return "other"

def key_est(chroma_mean):
    c=chroma_mean/ (chroma_mean.sum()+1e-9); res=[]
    for i in range(12):
        res.append((np.corrcoef(c,np.roll(KMAJ,i))[0,1],i,"major"))
        res.append((np.corrcoef(c,np.roll(KMIN,i))[0,1],i,"minor"))
    res.sort(reverse=True); return res

def load(path,sr):
    try: return librosa.load(path,sr=sr,mono=True)
    except Exception:
        import subprocess,tempfile
        tmp=tempfile.mktemp(suffix=".wav"); subprocess.run(["ffmpeg","-v","error","-y","-i",path,"-ac","1","-ar",str(sr),tmp],check=True)
        out=librosa.load(tmp,sr=sr,mono=True); os.remove(tmp); return out

def analyze(rank):
    st={int(x["rank"]):x for x in json.load(open(f"{W}/fetch_status.json"))}[rank]
    mp3=f"{A}/{rank:03d}.mp3"; R={"rank":rank,"title":st["title"],"singer":st["singer"],"api_duration_s":st.get("api_timeLength") or None}
    lib=lib_lines(rank); lines=parse_lrc(f"{A}/{rank:03d}.lrc",lib)
    if not os.path.exists(mp3):
        R["audio"]="未取到"; return R
    y,sr=load(mp3,22050); dur=len(y)/sr
    R["analyzed_s"]=round(dur,1)
    R["audio"]="全曲" if st.get("audio_kind")=="全曲" else f"试听{int(round(dur))}秒"
    if not R["api_duration_s"] and lines: R["lrc_last_line_s"]=round(lines[-1]["t0"],1)
    lines=[l for l in lines if l["t0"]<dur-1]
    for l in lines: l["t1"]=min(l["t1"],dur)
    # ---------- tempo ----------
    yh,yp=librosa.effects.hpss(y)
    hop=512; oenv=librosa.onset.onset_strength(y=yp,sr=sr,hop_length=hop)
    tg=librosa.feature.tempogram(onset_envelope=oenv,sr=sr,hop_length=hop,win_length=384)
    gt=tg.mean(axis=1); bpms=librosa.tempo_frequencies(tg.shape[0],sr=sr,hop_length=hop)
    def S(b):
        ok=np.isfinite(bpms)&(bpms>0); return float(np.interp(b,bpms[ok][::-1],gt[ok][::-1]))
    t0=float(librosa.feature.tempo(onset_envelope=oenv,sr=sr,hop_length=hop,start_bpm=100,std_bpm=1.0)[0])
    t1,beats=librosa.beat.beat_track(onset_envelope=oenv,sr=sr,hop_length=hop,start_bpm=100,tightness=100)
    t1=float(np.atleast_1d(t1)[0])
    # syllable rate from LRC (chars per second of sung line) as half/double tie-breaker
    syl=[]
    for l in lines:
        n=len(re.findall(r"[\u4e00-\u9fff]",l["text"])); d=l["t1"]-l["t0"]
        if n>=3 and 1.0<d<8: syl.append(n/d)
    sylrate=float(np.median(syl)) if syl else None
    cands=sorted({round(t0*f,2) for f in (0.5,1,2)})
    cands=[c for c in cands if 55<=c<=180]
    def score(c):
        s=S(c)/max(S(t0),1e-9)
        pen=0 if 65<=c<=140 else 0.5
        spb=(sylrate*60/c) if sylrate else 2.0   # syllables per beat; ~1.5-2.5 typical (8th notes)
        return s - pen - 0.35*abs(np.log2(spb/2.0))
    best=max(cands,key=score) if cands else t0
    alt=[c for c in cands if c!=best and abs(score(c)-score(best))<0.25 and 60<=c<=160]
    bt=librosa.frames_to_time(beats,sr=sr,hop_length=hop)
    ibi=np.diff(bt); cv=float(np.std(ibi)/np.median(ibi)) if len(ibi)>4 else 1
    agree=min(abs(np.log2(t1/best)) % 1, 1-abs(np.log2(t1/best)) % 1) < 0.06
    conf="高" if (cv<0.06 and agree and not alt) else ("中" if (cv<0.12 and agree) else "低")
    if alt: conf="低" if conf=="低" else "中"
    R.update(bpm=round(best,1),bpm_raw=round(t0,1),bpm_beattrack=round(t1,1),bpm_alt=[round(a,1) for a in alt],
             bpm_conf=conf,beat_cv=round(cv,3),syllables_per_sec=round(sylrate,2) if sylrate else None,
             syllables_per_beat=round(sylrate*60/best,2) if sylrate else None)
    # ---------- meter / rhythm profile ----------
    beat_period=60/best
    btimes=np.arange(bt[0] if len(bt) else 0, dur-beat_period, beat_period) if len(bt) else np.array([])
    # re-phase using tracked beats where available
    if len(bt)>8: btimes=bt
    ot=librosa.times_like(oenv,sr=sr,hop_length=hop); on=oenv/ (oenv.max()+1e-9)
    def at(ts): return np.interp(ts,ot,on)
    prof={}
    if len(btimes)>8:
        d=np.diff(btimes); b0=btimes[:-1]
        for name,f in (("beat",0),("16th_a",.25),("8th_off",.5),("16th_b",.75),("trip_1",1/3),("trip_2",2/3)):
            prof[name]=float(np.mean(at(b0+f*d)))
        base=prof["beat"]+1e-9; rel={k:round(v/base,2) for k,v in prof.items()}
        acc=at(b0); acc=acc-acc.mean()
        ac=[float(np.dot(acc[:-k],acc[k:])/ (np.dot(acc,acc)+1e-9)) for k in (2,3,4)]
        if ac[1]>max(ac[0],ac[2])+0.05: meter,mconf="3/4",("中" if ac[1]>0.2 else "低")
        else: meter,mconf="4/4",("中" if max(ac[0],ac[2])>0.1 else "低")
        trip=(rel["trip_1"]+rel["trip_2"])/2; eighth=rel["8th_off"]; six=(rel["16th_a"]+rel["16th_b"])/2
        if trip>eighth*1.1 and trip>six: feel="三连音/摇摆感（类6/8、12/8）"
        elif six>0.75: feel="16分律动（密）"
        elif eighth>0.7: feel="8分律动"
        else: feel="以拍点为主（稀疏）"
        if feel.startswith("三连音") and meter=="4/4": meter="12/8 或 4/4 摇摆"
        odd=acc[0::2]; even=acc[1::2]; m=min(len(odd),len(even))
        backbeat=float(abs(np.mean(at(b0)[0::2][:m])-np.mean(at(b0)[1::2][:m]))/(np.mean(at(b0))+1e-9))
        R.update(meter=meter,meter_conf=mconf,rhythm_profile=rel,rhythm_feel=feel,backbeat_contrast=round(backbeat,2),
                 meter_autocorr={"2":round(ac[0],2),"3":round(ac[1],2),"4":round(ac[2],2)})
    pons=librosa.onset.onset_detect(onset_envelope=oenv,sr=sr,hop_length=hop,units="time")
    R["perc_onsets_per_sec"]=round(len(pons)/dur,2)
    R["perc_onsets_per_beat"]=round(len(pons)/dur*beat_period,2)
    R["percussive_energy_ratio"]=round(float(np.sum(yp**2)/(np.sum(y**2)+1e-9)),3)
    # ---------- key ----------
    nv=f"{SEP}/{rank:03d}/no_vocals.mp3"
    yk=librosa.load(nv,sr=22050,mono=True)[0] if os.path.exists(nv) else yh
    ch=librosa.feature.chroma_cqt(y=librosa.effects.harmonic(yk) if not os.path.exists(nv) else yk,sr=sr,hop_length=2048)
    kr=key_est(ch.mean(axis=1))
    (r1,i1,m1),(r2,i2,m2)=kr[0],kr[1]
    rel_of=lambda i,m:((i+9)%12,"minor") if m=="major" else ((i+3)%12,"major")
    rel_amb=(i2,m2)==rel_of(i1,m1) and r1-r2<0.06
    kconf="高" if (r1>=0.75 and r1-r2>=0.08) else ("中" if (r1>=0.6 and r1-r2>=0.03) else "低")
    R.update(key=f"{NOTES[i1]} {'大调' if m1=='major' else '小调'}",key_r=round(r1,3),key_second=f"{NOTES[i2]} {'大调' if m2=='major' else '小调'}",
             key_margin=round(r1-r2,3),key_conf=kconf,key_relative_ambiguous=bool(rel_amb),key_source="伴奏分轨" if os.path.exists(nv) else "混音和声成分")
    # ---------- melody (pyin on separated vocals) ----------
    vp=f"{SEP}/{rank:03d}/vocals.mp3"; R["vocal_source"]="Demucs人声分轨" if os.path.exists(vp) else "混音（未分离，精度低）"
    yv,vsr=load(vp if os.path.exists(vp) else mp3,16000)
    vh=320
    f0,vf,vprob=librosa.pyin(yv,fmin=70,fmax=1000,sr=vsr,frame_length=2048,hop_length=vh)
    rms=librosa.feature.rms(y=yv,frame_length=2048,hop_length=vh)[0][:len(f0)]
    rdb=librosa.amplitude_to_db(rms,ref=np.max)
    ok=vf&(vprob>0.5)&(rdb>-35)&np.isfinite(f0)
    midi=np.full(len(f0),np.nan); midi[ok]=librosa.hz_to_midi(f0[ok])
    sm=scipy.signal.medfilt(np.nan_to_num(midi,nan=0),5); midi=np.where(ok&(sm>0),sm,np.nan)
    tt=librosa.times_like(f0,sr=vsr,hop_length=vh)
    # restrict to sung-lyric spans (LRC) when available; fold octave jumps relative to a 3 s running median
    if lines:
        inl=np.zeros(len(tt),bool)
        for l in lines: inl|=(tt>=l["t0"])&(tt<l["t1"])
        midi=np.where(inl,midi,np.nan)
    fin=np.isfinite(midi)
    if fin.sum()>50:
        idx=np.where(fin)[0]; ref=scipy.ndimage.median_filter(midi[idx],size=151,mode="nearest")
        d=midi[idx]-ref; fold=np.round(d/12)*12; fold[np.abs(d)<9]=0
        R_oct=int((fold!=0).sum()); midi[idx]=midi[idx]-fold
    else: R_oct=0
    R["octave_folded_frames"]=R_oct
    vm=midi[np.isfinite(midi)]
    R["voiced_frames"]=int(len(vm))
    if len(vm)>200:
        p=np.percentile(vm,[5,50,95])
        R.update(pitch_p5=mname(p[0]),pitch_median=mname(p[1]),pitch_p95=mname(p[2]),pitch_p5_midi=round(p[0],1),pitch_median_midi=round(p[1],1),pitch_p95_midi=round(p[2],1),
                 range_semitones_p5_p95=round(p[2]-p[0],1))
        duet=any(k in st["title"]+st["singer"] for k in ("对唱","合唱","、"))
        R["range_conf"]="低（对唱/多人声，音域为合并值）" if duet else ("低（>20半音，可能含八度误判）" if p[2]-p[0]>20 else ("中" if R["audio"]=="全曲" else "低（仅试听片段）"))
        # pitch-class vs key -> pentatonic share
        tonic=i1 if m1=="major" else (i1+3)%12
        pcs=(np.round(vm).astype(int)-tonic)%12
        R["vocal_pentatonic_share"]=round(float(np.isin(pcs,[0,2,4,7,9]).mean()),3)
        # note segmentation -> intervals
        q=np.round(midi); notes=[]; cur=None; cnt=0
        for v in q:
            if np.isnan(v): 
                if cur is not None and cnt>=4: notes.append(cur)
                cur=None; cnt=0; continue
            if v==cur: cnt+=1
            else:
                if cur is not None and cnt>=4: notes.append(cur)
                cur=v; cnt=1
        iv=np.abs(np.diff(notes)) if len(notes)>3 else np.array([])
        iv=iv[iv<=12]
        if len(iv):
            R.update(interval_step_share=round(float((iv<=2).mean()),3),interval_leap_share=round(float((iv>=5).mean()),3),interval_mean=round(float(iv.mean()),2))
    # ---------- per-line alignment ----------
    L=[]
    for l in lines:
        m=(tt>=l["t0"])&(tt<l["t1"])&np.isfinite(midi)
        if m.sum()<15: continue
        x=tt[m]; v=midi[m]; n=len(v); k=max(3,n*3//10)
        L.append({"g":grp(l["sec"]),"sec":l["sec"],"med":float(np.median(v)),"p90":float(np.percentile(v,90)),
                  "slope":float(np.polyfit(x-x[0],v,1)[0]),"startend":float(np.median(v[-k:])-np.median(v[:k])),"t0":l["t0"]})
    R["aligned_lines"]=len(L); R["_lines"]=[(round(x["t0"],1),x["g"],round(x["med"],1)) for x in L]
    if L:
        R["line_rising_share"]=round(float(np.mean([x["startend"]>1 for x in L])),3)
        R["line_falling_share"]=round(float(np.mean([x["startend"]<-1 for x in L])),3)
        R["line_end_minus_start_median"]=round(float(np.median([x["startend"] for x in L])),2)
    from collections import Counter
    allcnt=Counter(norm(l["text"]) for l in parse_lrc(f"{A}/{rank:03d}.lrc",lib))
    for x,l in zip(L,[l for l in lines if ((tt>=l["t0"])&(tt<l["t1"])&np.isfinite(midi)).sum()>=15]): x["rep"]=allcnt[norm(l["text"])]; x["text"]=l["text"]
    tcore=norm(re.sub(r"[（(].*?[)）]","",st["title"]))[:4]
    Vr=[x for x in L if x["rep"]==1]; Cr=[x for x in L if x["rep"]>=2]
    Vl=[x for x in L if x["g"]=="verse"]; Cl=[x for x in L if x["g"]=="chorus"]
    lift_rep=(np.median([x["med"] for x in Cr])-np.median([x["med"] for x in Vr])) if len(Vr)>=2 and len(Cr)>=2 else None
    lift_lib=(np.median([x["med"] for x in Cl])-np.median([x["med"] for x in Vl])) if len(Vl)>=2 and len(Cl)>=2 else None
    R["lift_by_repetition_st"]=round(float(lift_rep),2) if lift_rep is not None else None
    R["lift_by_library_label_st"]=round(float(lift_lib),2) if lift_lib is not None else None
    if lift_rep is not None: V,C,R["lift_method"]=Vr,Cr,"重复行=副歌，单次行=主歌"
    else: V,C,R["lift_method"]=Vl,Cl,"资料库段落标签（全曲行均重复，退回）"
    title_in_C=any(tcore and tcore in norm(x["text"]) for x in C); title_in_V=any(tcore and tcore in norm(x["text"]) for x in V)
    R["title_hook_side"]="副歌侧" if title_in_C and not title_in_V else ("主歌侧" if title_in_V and not title_in_C else "两侧/未出现")
    if len(V)>=2 and len(C)>=2:
        R["chorus_minus_verse_median_st"]=round(np.median([x["med"] for x in C])-np.median([x["med"] for x in V]),2)
        R["chorus_minus_verse_p90_st"]=round(np.median([x["p90"] for x in C])-np.median([x["p90"] for x in V]),2)
        R["verse_median"]=mname(np.median([x["med"] for x in V])); R["chorus_median"]=mname(np.median([x["med"] for x in C]))
        agree=(lift_rep is None or lift_lib is None or np.sign(lift_rep)==np.sign(lift_lib) or abs(lift_rep-lift_lib)<1.5)
        R["lift_conf"]="中" if (len(V)>=4 and len(C)>=4 and agree and R["title_hook_side"]!="主歌侧" and lift_rep is not None) else "低"
    else:
        R["chorus_minus_verse_median_st"]=None; R["lift_conf"]="未覆盖（片段内主/副歌行不足）" if R["audio"]!="全曲" else "低（主/副歌对齐行不足）"
    # ---------- energy ----------
    rr=librosa.feature.rms(y=y,frame_length=sr,hop_length=sr//2)[0]; edb=librosa.amplitude_to_db(rr,ref=np.max)
    et=np.arange(len(edb))*0.5
    nb=12; seg=np.array_split(edb,nb); means=np.array([s.mean() for s in seg])
    lo,hi=means.min(),means.max(); bars="▁▂▃▄▅▆▇█"
    R["energy_curve"]="".join(bars[int((m-lo)/(hi-lo+1e-9)*7.99)] for m in means)
    R["energy_peak_pos_pct"]=int(np.argmax(scipy.ndimage.uniform_filter1d(edb,20))/len(edb)*100) if len(edb)>20 else None
    R["energy_dynamic_db"]=round(float(np.percentile(edb,95)-np.percentile(edb,10)),1)
    def edb_in(G):
        vals=[edb[(et>=x["t0"])&(et<x["t0"]+4)].mean() for x in G if ((et>=x["t0"])&(et<x["t0"]+4)).any()]
        return float(np.mean(vals)) if vals else None
    if len(V)>=2 and len(C)>=2:
        ev,ec=edb_in(V),edb_in(C); R["chorus_minus_verse_energy_db"]=round(ec-ev,1) if ev is not None and ec is not None else None
    # ---------- structure ----------
    if lines:
        R["intro_s"]=round(lines[0]["t0"],1)
        seq=[]
        for l in lines:
            g={"verse":"V","chorus":"C","pre":"P","bridge":"B"}.get(grp(l["sec"]),"O")
            if not seq or seq[-1]!=g: seq.append(g)
        R["lrc_section_seq"]="-".join(seq)
        R["lrc_lines_in_audio"]=len(lines)
    try:
        feat=np.vstack([librosa.util.normalize(librosa.feature.chroma_cqt(y=yh,sr=sr,hop_length=4096),axis=0),
                        librosa.util.normalize(librosa.feature.mfcc(y=y,sr=sr,hop_length=4096,n_mfcc=13),axis=1)])
        k=int(max(3,min(12,dur//22)))
        bd=librosa.segment.agglomerative(feat,k); bts=librosa.frames_to_time(bd,sr=sr,hop_length=4096)
        R["novelty_boundaries_s"]=[round(float(b),1) for b in bts[1:]]
    except Exception as e: R["novelty_boundaries_s"]=[]
    return R

if __name__=="__main__":
    for a in sys.argv[1:]:
        rk=int(a); out=f"{W}/results/{rk:03d}.json"
        try: R=analyze(rk)
        except Exception as e: R={"rank":rk,"error":repr(e)[:300]}
        json.dump(R,open(out,"w"),ensure_ascii=False,indent=1,default=float)
        print(rk,"ok" if "error" not in R else R["error"],flush=True)
