#!/usr/bin/env python3
"""For songs with no free full-track URL: download the public 60s trial clip exposed on Kugou's public mobile share page (no login)."""
import csv,json,re,os,subprocess,urllib.request
from concurrent.futures import ThreadPoolExecutor
L="/workspace/leon"; A=f"{L}/zhongxiacheng_audio"
UA="Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148"
def get(u,t=60):
    return urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":UA,"Referer":"https://m.kugou.com/"}),timeout=t).read()
top={r["rank"]:r for r in csv.DictReader(open(f"{L}/kugou_top500.csv",encoding="utf-8-sig"))}
st=json.load(open(f"{A}/melody_work/fetch_status.json"))
def probe(p): return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",p]).strip())
def one(r):
    rk=str(r["rank"]); mp3=f"{A}/{int(rk):03d}.mp3"
    if r.get("audio_sec"): r["audio_kind"]="全曲"; return r
    try:
        eid=re.search(r"mixsong/([^.]+)\.html",top[rk]["source_url"]).group(1)
        html=get(f"https://m.kugou.com/mixsong/{eid}.html").decode("utf-8","replace")
        urls=[u.replace("\\/","/") for u in re.findall(r'https?:\\?/\\?/[^"]+?\.mp3',html)]
        m=re.search(r'"timelength":"?(\d+)',html) or re.search(r'"timeLength":"?(\d+)',html)
        if urls:
            open(mp3,"wb").write(get(urls[0])); r["audio_sec"]=round(probe(mp3),1)
            r["audio_kind"]=f"试听{int(round(r['audio_sec']))}秒"; r["trial_url_pattern"]=re.search(r"/yp/([^/]+)/",urls[0]).group(1) if "/yp/" in urls[0] else ""
        else: r["audio_kind"]="未取到"
        ho=re.search(r'"hash_offset":(\{[^}]*\})',html)
        if ho: r["hash_offset"]=json.loads(ho.group(1))
    except Exception as e: r["audio_kind"]="未取到"; r["trial_err"]=str(e)[:200]
    return r
st=list(ThreadPoolExecutor(6).map(one,st))
json.dump(st,open(f"{A}/melody_work/fetch_status.json","w"),ensure_ascii=False,indent=1)
from collections import Counter; print(Counter(x["audio_kind"][:2] for x in st))
for x in st:
    if x["audio_kind"]!="全曲": print(x["rank"],x["title"],x["audio_kind"],x.get("hash_offset",{}).get("start_ms"),x.get("hash_offset",{}).get("end_ms"),x.get("trial_err",""))
