#!/usr/bin/env python3
"""Fetch the songs listed in zhongxiacheng_added_songs.csv (full via playInfo, else public 60s trial via mobile share page) and merge into fetch_status.json."""
import csv,json,os,re,subprocess,base64,sys
sys.path.insert(0,os.path.dirname(__file__))
import urllib.request
L="/workspace/leon"; A=f"{L}/zhongxiacheng_audio"; W=f"{A}/melody_work"
UA="Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"
def get(u,t=60): return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA,"Referer":"https://m.kugou.com/"}),timeout=t).read()
def dec_len(p):
    o=subprocess.run(["ffmpeg","-v","error","-i",p,"-f","null","-","-stats"],capture_output=True,text=True).stderr
    t=re.findall(r"time=(\d+):(\d+):([\d.]+)",o); h,m,s=t[-1]; return int(h)*3600+int(m)*60+float(s)
top={r["rank"]:r for r in csv.DictReader(open(f"{L}/kugou_top500.csv",encoding="utf-8-sig"))}
st=json.load(open(f"{W}/fetch_status.json")); have={x["rank"] for x in st}
for s in csv.DictReader(open(f"{L}/zhongxiacheng_added_songs.csv",encoding="utf-8-sig")):
    rk=int(s["rank"])
    if rk in have: continue
    h=s["hash"]; r={"rank":rk,"title":s["title"],"singer":s["singer"],"hash":h,"added":True}
    mp3=f"{A}/{rk:03d}.mp3"; lrcp=f"{A}/{rk:03d}.lrc"
    d=json.loads(get(f"https://m.kugou.com/app/i/getSongInfo.php?cmd=playInfo&hash={h}"))
    r["api_timeLength"]=d.get("timeLength"); url=d.get("url")
    if url:
        open(mp3,"wb").write(get(url,120)); r["audio_sec"]=round(dec_len(mp3),1); r["audio_kind"]="全曲"
    else:
        eid=re.search(r"mixsong/([^.]+)\.html",top[str(rk)]["source_url"]).group(1)
        html=get(f"https://m.kugou.com/mixsong/{eid}.html").decode("utf-8","replace")
        urls=[u.replace("\\/","/") for u in re.findall(r'https?:\\?/\\?/[^"]+?\.mp3',html)]
        if urls:
            open(mp3,"wb").write(get(urls[0])); r["audio_sec"]=round(dec_len(mp3),1); r["audio_kind"]=f"试听{int(round(r['audio_sec']))}秒"
        else: r["audio_kind"]="未取到"
    q=json.loads(get(f"https://krcs.kugou.com/search?ver=1&man=yes&client=mobi&keyword=&duration=&hash={h}&album_audio_id="))
    c=q.get("candidates") or []
    if c:
        z=json.loads(get(f"https://lyrics.kugou.com/download?ver=1&client=pc&id={c[0]['id']}&accesskey={c[0]['accesskey']}&fmt=lrc&charset=utf8"))
        open(lrcp,"w",encoding="utf-8").write(base64.b64decode(z["content"]).decode("utf-8","replace"))
    r["lrc"]=os.path.exists(lrcp); st.append(r); print(rk,r["title"],r["audio_kind"],r.get("audio_sec"),r["lrc"])
json.dump(st,open(f"{W}/fetch_status.json","w"),ensure_ascii=False,indent=1)
