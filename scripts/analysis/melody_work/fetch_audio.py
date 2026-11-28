#!/usr/bin/env python3
"""Fetch audio (public Kugou playInfo, no login) + timestamped LRC for the 65 zhongxiacheng songs."""
import csv, json, os, time, base64, subprocess, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor
L="/workspace/leon"; A=f"{L}/zhongxiacheng_audio"
UA="Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"
def get(url,t=30):
    r=urllib.request.Request(url,headers={"User-Agent":UA,"Referer":"https://m.kugou.com/"})
    with urllib.request.urlopen(r,timeout=t) as f: return f.read()
top={r["rank"]:r for r in csv.DictReader(open(f"{L}/kugou_top500.csv",encoding="utf-8-sig"))}
sel=list(csv.DictReader(open(f"{L}/zhongxiacheng_selection.csv",encoding="utf-8-sig")))
def probe(p):
    try: return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]).strip())
    except Exception: return 0.0
def one(s):
    rk=s["rank"]; h=top[rk]["hash"]; out={"rank":int(rk),"title":s["title"],"singer":s["singer"],"hash":h}
    mp3=f"{A}/{int(rk):03d}.mp3"; lrcp=f"{A}/{int(rk):03d}.lrc"
    try:
        d=json.loads(get(f"https://m.kugou.com/app/i/getSongInfo.php?cmd=playInfo&hash={h}"))
        out["api_timeLength"]=d.get("timeLength"); out["pay_type"]=d.get("pay_type"); out["privilege"]=d.get("privilege")
        url=d.get("url") or ((d.get("backup_url") or [None])[0])
        out["api_url_present"]=bool(url)
        if url and not (os.path.exists(mp3) and os.path.getsize(mp3)>10000):
            open(mp3,"wb").write(get(url,120))
        if os.path.exists(mp3):
            out["audio_sec"]=round(probe(mp3),1)
    except Exception as e: out["err"]=str(e)[:200]
    try:
        if not os.path.exists(lrcp):
            q=json.loads(get(f"https://krcs.kugou.com/search?ver=1&man=yes&client=mobi&keyword=&duration=&hash={h}&album_audio_id="))
            c=(q.get("candidates") or [])
            if c:
                c=c[0]; z=json.loads(get(f"https://lyrics.kugou.com/download?ver=1&client=pc&id={c['id']}&accesskey={c['accesskey']}&fmt=lrc&charset=utf8"))
                open(lrcp,"w",encoding="utf-8").write(base64.b64decode(z["content"]).decode("utf-8","replace"))
        out["lrc"]=os.path.exists(lrcp)
    except Exception as e: out["lrc"]=False; out["lrc_err"]=str(e)[:200]
    return out
res=list(ThreadPoolExecutor(6).map(one,sel))
json.dump(res,open(f"{A}/melody_work/fetch_status.json","w"),ensure_ascii=False,indent=1)
for r in res: print(r["rank"],r["title"],r.get("api_timeLength"),r.get("audio_sec"),r.get("lrc"),r.get("err",""))
