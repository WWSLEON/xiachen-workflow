#!/usr/bin/env python3
"""Aggregate per-song results -> CSV + stats json (+ per-formula)."""
import json, glob, csv, statistics as stt, os, sys
from collections import Counter
W="/workspace/leon/zhongxiacheng_audio/melody_work"; L="/workspace/leon"
fm=json.load(open(f"{W}/formula_map.json")); F={r:k for k in ["F1","F2","F3","F4","F5"] for r in fm[k]}
extra_map=json.load(open(f"{W}/formula_map_added.json")) if os.path.exists(f"{W}/formula_map_added.json") else {}
for k,v in extra_map.items():
    if k.startswith("F"): 
        for r in v: F[r]=k
weak=set(fm["_weak"])|set(extra_map.get("_weak",[]))
res=[json.load(open(p)) for p in sorted(glob.glob(f"{W}/results/*.json"))]
res.sort(key=lambda r:r["rank"])
def classify(r):
    p=r.get("rhythm_profile")
    if not p: return None
    six=(p["16th_a"]+p["16th_b"])/2; tri=(p["trip_1"]+p["trip_2"])/2
    if r.get("meter")=="3/4": return "3/4三拍律动"
    if six>=0.3: return "16分律动（密）"
    if p["8th_off"]>=0.45: return "8分律动"
    if tri>p["8th_off"]: return "三连音/摇摆感"
    return "四分拍点为主（稀疏）"
FEEL={}
for r in res:
    c=classify(r)
    if c: r["rhythm_feel"]=c; FEEL[str(r["rank"])]=c
json.dump(FEEL,open(f"{W}/rhythm_feel.json","w"),ensure_ascii=False,indent=1)
def lowitems(r):
    out=[]
    if r.get("audio")=="未取到": return ["未取到音频"]
    if r.get("bpm_conf")=="低" or r.get("bpm_alt"): out.append("BPM"+("（半/倍速存疑："+"/".join(map(str,r.get("bpm_alt") or []))+"）" if r.get("bpm_alt") else ""))
    if r.get("key_conf")=="低": out.append("调性")
    if r.get("key_relative_ambiguous"): out.append("关系大小调难分")
    if r.get("meter_conf")=="低": out.append("拍号")
    if str(r.get("range_conf","")).startswith("低"): out.append("音域")
    if str(r.get("lift_conf","")).startswith("低") or str(r.get("lift_conf","")).startswith("未"): out.append("主副歌音高差")
    return out
cols=["rank","title","singer","formula","formula_weak","audio_status","analyzed_s","api_duration_s","bpm","bpm_alt","bpm_halftime_view","bpm_conf","bpm_raw","beat_cv","syllables_per_beat",
      "meter","meter_conf","rhythm_feel","perc_onsets_per_beat","backbeat_contrast","percussive_energy_ratio",
      "key","key_conf","key_r","key_margin","key_second","key_relative_ambiguous","key_source",
      "vocal_source","pitch_p5","pitch_median","pitch_p95","range_semitones_p5_p95","range_conf","vocal_pentatonic_share","interval_step_share","interval_leap_share",
      "line_rising_share","line_falling_share","line_end_minus_start_median","verse_median","chorus_median","chorus_minus_verse_median_st","chorus_minus_verse_p90_st",
      "lift_method","lift_by_repetition_st","lift_by_library_label_st","title_hook_side","lift_conf","chorus_minus_verse_energy_db","energy_curve","energy_peak_pos_pct","energy_dynamic_db",
      "intro_s","lrc_section_seq","novelty_boundaries_s","low_conf_items"]
rows=[]
for r in res:
    d=dict(r); d["formula"]=F.get(r["rank"],"未归类"); d["formula_weak"]="是" if r["rank"] in weak else ""
    d["audio_status"]=r.get("audio","未取到"); d["low_conf_items"]="；".join(lowitems(r))
    d["bpm_halftime_view"]=(round(r["bpm"]/2,1) if r.get("bpm") and r["bpm"]>=115 else r.get("bpm"))
    d["bpm_alt"]="/".join(map(str,r.get("bpm_alt") or [])); d["novelty_boundaries_s"]=" ".join(map(str,r.get("novelty_boundaries_s") or []))
    rows.append(d)
with open(f"{L}/zhongxiacheng_melody_analysis.csv","w",newline="",encoding="utf-8-sig") as f:
    w=csv.DictWriter(f,fieldnames=cols,extrasaction="ignore"); w.writeheader(); [w.writerow(x) for x in rows]
# ---- stats ----
def med(xs): xs=[x for x in xs if x is not None]; return round(stt.median(xs),2) if xs else None
def q(xs,p):
    xs=sorted(x for x in xs if x is not None)
    if not xs: return None
    k=(len(xs)-1)*p; i=int(k); return round(xs[i]+(xs[min(i+1,len(xs)-1)]-xs[i])*(k-i),1)
def stats(rs):
    a=[r for r in rs if r.get("audio") not in (None,"未取到") and "error" not in r]
    bp=[r["bpm"] for r in a]; bpc=[r["bpm"] for r in a if r.get("bpm_conf")!="低" and not r.get("bpm_alt")]
    fb=[round(b/2,1) if b>=115 else b for b in bp]
    fbins=Counter("<70" if b<70 else "70–79" if b<80 else "80–89" if b<90 else "90–99" if b<100 else "100–114" for b in fb)
    bins=Counter()
    for b in bp: bins["<70" if b<70 else "70–79" if b<80 else "80–89" if b<90 else "90–99" if b<100 else "100–119" if b<120 else "120–139" if b<140 else "≥140"]+=1
    keys=[r for r in a if r.get("key_conf")!="低"]
    mode=Counter(r["key"].split()[1] for r in keys); ton=Counter(r["key"] for r in keys)
    lifts=[r["chorus_minus_verse_median_st"] for r in a if r.get("chorus_minus_verse_median_st") is not None and r.get("lift_conf")=="中"]
    lifts_all=[r["chorus_minus_verse_median_st"] for r in a if r.get("chorus_minus_verse_median_st") is not None]
    p90=[r["chorus_minus_verse_p90_st"] for r in a if r.get("chorus_minus_verse_p90_st") is not None and r.get("lift_conf")=="中"]
    en=[r.get("chorus_minus_verse_energy_db") for r in a if r.get("lift_conf")=="中"]
    rng=[r["range_semitones_p5_p95"] for r in a if r.get("range_conf")=="中"]
    return {"n_total":len(rs),"n_audio":len(a),
      "audio_status":dict(Counter(("全曲" if r.get("audio")=="全曲" else "试听" if str(r.get("audio","")).startswith("试听") else "未取到") for r in rs)),
      "bpm_median":med(bp),"bpm_q25":q(bp,.25),"bpm_q75":q(bp,.75),"bpm_min":min(bp) if bp else None,"bpm_max":max(bp) if bp else None,"bpm_bins":dict(bins),"bpm_folded_median":med(fb),"bpm_folded_q25":q(fb,.25),"bpm_folded_q75":q(fb,.75),"bpm_folded_bins":dict(fbins),"n_ge115":sum(1 for b in bp if b>=115),
      "bpm_median_confident":med(bpc),"n_bpm_confident":len(bpc),"n_bpm_ambiguous":sum(1 for r in a if r.get("bpm_alt") or r.get("bpm_conf")=="低"),
      "meter":dict(Counter(r.get("meter") for r in a)),"meter_lowconf":sum(1 for r in a if r.get("meter_conf")=="低"),
      "rhythm_feel":dict(Counter(r.get("rhythm_feel") for r in a)),
      "perc_onsets_per_beat_median":med([r.get("perc_onsets_per_beat") for r in a]),"backbeat_median":med([r.get("backbeat_contrast") for r in a]),
      "n_key_confident":len(keys),"key_mode":dict(mode),"key_top":ton.most_common(8),"n_key_relative_amb":sum(1 for r in a if r.get("key_relative_ambiguous")),
      "range_median_st":med(rng),"n_range_confident":len(rng),"range_all_median":med([r.get("range_semitones_p5_p95") for r in a]),
      "pitch_median_of_medians":med([r.get("pitch_median_midi") for r in a]),
      "pentatonic_share_median":med([r.get("vocal_pentatonic_share") for r in a]),
      "step_share_median":med([r.get("interval_step_share") for r in a]),"leap_share_median":med([r.get("interval_leap_share") for r in a]),
      "line_end_minus_start_median":med([r.get("line_end_minus_start_median") for r in a]),
      "line_falling_share_median":med([r.get("line_falling_share") for r in a]),"line_rising_share_median":med([r.get("line_rising_share") for r in a]),
      "lift_median_conf":med(lifts),"n_lift_conf":len(lifts),"lift_pos_conf":sum(1 for x in lifts if x>0.5),"lift_q25":q(lifts,.25),"lift_q75":q(lifts,.75),
      "lift_p90_median_conf":med(p90),"lift_median_all":med(lifts_all),"n_lift_all":len(lifts_all),
      "chorus_energy_db_median":med(en),
      "intro_median_s":med([r.get("intro_s") for r in a if r.get("audio")=="全曲" or True]),
      "energy_peak_pos_median_full":med([r.get("energy_peak_pos_pct") for r in a if r.get("audio")=="全曲"]),
      "dynamic_db_median_full":med([r.get("energy_dynamic_db") for r in a if r.get("audio")=="全曲"]),
    }
S={"all":stats(res)}
for k in ["F1","F2","F3","F4","F5"]: S[k]=stats([r for r in res if F.get(r["rank"])==k])
for k in sorted(set(F.values())-set(S)): S[k]=stats([r for r in res if F.get(r["rank"])==k])
S["_feel_all"]=dict(Counter(FEEL.values()))
for k in ["F1","F2","F3","F4","F5"]: S["_feel_"+k]=dict(Counter(FEEL[str(r["rank"])] for r in res if F.get(r["rank"])==k and str(r["rank"]) in FEEL))
json.dump(S,open(f"{W}/stats.json","w"),ensure_ascii=False,indent=1)
print(json.dumps(S["all"],ensure_ascii=False,indent=1))
for k in ["F1","F2","F3","F4","F5"]:
    s=S[k]; print(k,s["n_total"],s["n_audio"],"bpm",s["bpm_median"],"fold",s["bpm_folded_median"],s["bpm_folded_q25"],s["bpm_folded_q75"],s["n_ge115"],s["bpm_bins"],"mode",s["key_mode"],"feel",s["rhythm_feel"],"lift",s["lift_median_conf"],s["n_lift_conf"],"penta",s["pentatonic_share_median"],"range",s["range_median_st"],"intro",s["intro_median_s"])
