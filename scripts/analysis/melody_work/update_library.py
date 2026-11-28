#!/usr/bin/env python3
"""Re-read the CURRENT library md and replace only (a) each analyzed song's 旋律／编曲 subsection and (b) the overview melody block."""
import json, re, glob, os, shutil, time
L="/workspace/leon"; W=f"{L}/zhongxiacheng_audio/melody_work"; MD=f"{L}/zhongxiacheng_lyrics_library.md"
res={json.load(open(p))["rank"]:json.load(open(p)) for p in glob.glob(f"{W}/results/*.json")}
S=json.load(open(f"{W}/stats.json")); feel=json.load(open(f"{W}/rhythm_feel.json"))
fm=json.load(open(f"{W}/formula_map.json")); fa=json.load(open(f"{W}/formula_map_added.json"))
F={r:k for m in (fm,fa) for k in ["F1","F2","F3","F4","F5"] for r in m.get(k,[])}; weak=set(fm["_weak"])|set(fa["_weak"])
def fmt_s(x): x=float(x); return f"{int(x//60)}分{int(round(x%60)):02d}秒"
def low(r):
    o=[]
    if r.get("bpm_alt"): o.append("BPM半/倍速")
    if r.get("bpm_conf")=="低": o.append("BPM")
    if r.get("key_conf")=="低": o.append("调性")
    if r.get("key_relative_ambiguous"): o.append("关系大小调")
    if r.get("meter_conf")=="低": o.append("拍号")
    if str(r.get("range_conf","")).startswith("低"): o.append("音域")
    if not str(r.get("lift_conf","中")).startswith("中"): o.append("主副歌音高差")
    return o
def section(r, old):
    keep=[l for l in old.splitlines() if l.startswith("- **句长节奏")]
    dur_line=[l for l in old.splitlines() if l.startswith("- **时长**")]
    out=["### 旋律／编曲（音频实测，2026-11-14）",""]
    fml=F.get(r["rank"],"未归类")+("（归类较勉强）" if r["rank"] in weak else "")
    if r.get("audio","未取到")=="未取到" or "error" in r:
        out+= (dur_line or [])+["- **音频**：未取到（酷狗公开播放接口无链接，公开分享页也无试听片段；不登录、不绕付费，故未分析）。",
              "- **曲速 BPM／调性／旋律**：仍无法核实（无音频）。",f"- **所属公式（本次补标）**：{fml}"]+keep
        return "\n".join(out)+"\n"
    full=r["audio"]=="全曲"
    src=f"全曲（酷狗公开播放接口，实测 {r['analyzed_s']} 秒）" if full else f"{r['audio']}（酷狗公开分享页试听片段，从 0 秒起；只分析这一段）"
    out.append(f"- **音频来源**：{src}；人声用 Demucs 分离后提取")
    if dur_line: out.append(dur_line[0])
    alt=f"；半/倍速候选 {'/'.join(map(str,r['bpm_alt']))} 未能排除" if r.get("bpm_alt") else ""
    out.append(f"- **曲速 BPM**：约 {r['bpm']}（置信度 {r['bpm_conf']}{alt}；每拍约 {r.get('syllables_per_beat')} 个字）")
    f=feel.get(str(r["rank"]),"—")
    out.append(f"- **拍号与律动**：{r.get('meter','—')}（{r.get('meter_conf','—')}）；{f}；打击乐起音 {r.get('perc_onsets_per_beat')} 个/拍，打击乐能量占比 {round(100*r.get('percussive_energy_ratio',0))}%")
    kr="；与 "+r["key_second"]+" 难分（关系大小调）" if r.get("key_relative_ambiguous") else ""
    out.append(f"- **调性**：{r['key']}（置信度 {r['key_conf']}，r={r['key_r']}，第二候选 {r['key_second']}{kr}）")
    if r.get("pitch_median"):
        out.append(f"- **主唱音域**：{r['pitch_p5']}–{r['pitch_p95']}（取5%–95%分位，跨 {r['range_semitones_p5_p95']} 个半音；置信度 {r.get('range_conf')}），中位音 {r['pitch_median']}；五声音阶音占比 {round(100*r.get('vocal_pentatonic_share',0))}%")
        st=r.get("interval_step_share"); lp=r.get("interval_leap_share")
        trend="句尾多下行收" if (r.get("line_end_minus_start_median") or 0)<-0.5 else ("句尾多上扬" if (r.get("line_end_minus_start_median") or 0)>0.5 else "句内起落基本持平")
        out.append(f"- **旋律走向**：相邻音以级进（≤2半音）为主占 {round(100*(st or 0))}%，跳进（≥5半音）占 {round(100*(lp or 0))}%；逐句看上行句 {round(100*(r.get('line_rising_share') or 0))}%、下行句 {round(100*(r.get('line_falling_share') or 0))}%，句尾比句首中位差 {r.get('line_end_minus_start_median')} 半音（{trend}）")
    if r.get("chorus_minus_verse_median_st") is not None:
        d=r["chorus_minus_verse_median_st"]; e=r.get("chorus_minus_verse_energy_db")
        out.append(f"- **主歌→副歌**：副歌中位音 {r.get('chorus_median')} 比主歌 {r.get('verse_median')} {'高' if d>=0 else '低'} {abs(d)} 个半音（高音区90%分位差 {r.get('chorus_minus_verse_p90_st')}）；副歌响度比主歌 {'+' if (e or 0)>=0 else ''}{e} dB；置信度 {r['lift_conf']}（分段依据：{r.get('lift_method')}）")
    else:
        out.append(f"- **主歌→副歌**：{r.get('lift_conf')}")
    pk=f"，峰值约在 {r['energy_peak_pos_pct']}% 处" if full and r.get("energy_peak_pos_pct") is not None else ""
    out.append(f"- **能量曲线**（{'全曲' if full else '片段'}12等分）：{r['energy_curve']}{pk}；动态约 {r['energy_dynamic_db']} dB")
    nb=" / ".join(map(str,r.get("novelty_boundaries_s") or []))
    out.append(f"- **段落结构**：前奏约 {r.get('intro_s','—')} 秒进人声；歌词段落序列 {r.get('lrc_section_seq','—')}（V主歌/P导歌/C副歌/B桥段，沿用库内段落标签）；音频自相似分段边界（秒）：{nb or '—'}")
    out.append(f"- **所属公式（本次补标）**：{fml}")
    out+=keep
    lo=low(r); out.append(f"- **低置信度项**：{'、'.join(lo) if lo else '无'}")
    return "\n".join(out)+"\n"
def overview():
    a=S["all"]; t=[]
    t.append("<!-- melody-overview-start -->")
    t.append("### 旋律实测总览（音频分析，2026-11-14）\n")
    st=a["audio_status"]
    t.append(f"- **音频覆盖**：{a['n_total']} 首中 全曲 {st.get('全曲',0)}、试听片段 {st.get('试听',0)}、未取到 {st.get('未取到',0)}（只用酷狗公开播放接口与公开分享页试听，不登录、不绕付费）。逐首数据见 `zhongxiacheng_melody_analysis.csv`，方法见 `zhongxiacheng_melody_method.md`。")
    t.append(f"- **BPM**：中位 {a['bpm_median']}，四分位 {a['bpm_q25']}–{a['bpm_q75']}，范围 {a['bpm_min']}–{a['bpm_max']}；分布 {json.dumps(a['bpm_bins'],ensure_ascii=False)}。其中 {a['n_bpm_ambiguous']} 首半/倍速或置信度低，排除后中位 {a['bpm_median_confident']}（{a['n_bpm_confident']} 首）。分布呈两团：约 68–100 一团、约 117–130 一团（{a['n_ge115']} 首 ≥115）；后一团多为慢歌被测成双倍拍的可能（每拍字数偏少），若按半速口径折算，整体中位约 {a['bpm_folded_median']}（四分位 {a['bpm_folded_q25']}–{a['bpm_folded_q75']}）。")
    t.append(f"- **调式**：置信度中/高的 {a['n_key_confident']} 首里 {json.dumps(a['key_mode'],ensure_ascii=False)}；最常见 {('、'.join(f'{k}({v})' for k,v in a['key_top'][:6]))}；{a['n_key_relative_amb']} 首关系大小调难分。")
    t.append(f"- **拍号／律动**：{json.dumps(a['meter'],ensure_ascii=False)}；律动 {json.dumps(S['_feel_all'],ensure_ascii=False)}；打击乐起音中位 {a['perc_onsets_per_beat_median']} 个/拍。")
    t.append(f"- **旋律**：主唱音域（可信者）中位 {a['range_median_st']} 半音；五声音阶音占比中位 {round(100*a['pentatonic_share_median'])}%；级进占比中位 {round(100*a['step_share_median'])}%、跳进 {round(100*a['leap_share_median'])}%；句尾比句首中位 {a['line_end_minus_start_median']} 半音。")
    t.append(f"- **副歌抬升**：置信度中的 {a['n_lift_conf']} 首中，副歌中位音比主歌中位高 {a['lift_median_conf']} 半音（四分位 {a['lift_q25']}–{a['lift_q75']}），{a['lift_pos_conf']} 首明显抬高（>0.5半音）；高音区（90%分位）抬升中位 {a['lift_p90_median_conf']} 半音；副歌响度中位 +{a['chorus_energy_db_median']} dB。")
    t.append(f"- **结构**：前奏到进人声中位 {a['intro_median_s']} 秒；全曲能量峰值中位在 {a['energy_peak_pos_median_full']}% 处。")
    t.append("- **按公式**：")
    for k in ["F1","F2","F3","F4","F5"]:
        s=S[k]; t.append(f"  - {k}（{s['n_total']}首，有音频{s['n_audio']}）：BPM中位 {s['bpm_median']}（{s['bpm_q25']}–{s['bpm_q75']}；半速口径中位 {s['bpm_folded_median']}）；调式 {json.dumps(s['key_mode'],ensure_ascii=False)}；律动 {json.dumps(S['_feel_'+k],ensure_ascii=False)}；副歌抬升中位 {s['lift_median_conf']} 半音（{s['n_lift_conf']}首可信）；五声占比 {round(100*(s['pentatonic_share_median'] or 0))}%；前奏 {s['intro_median_s']} 秒")
    t.append("- **注意**：样本小、多首仅试听60秒，分组差异只作写作参考，不作统计结论。")
    t.append("<!-- melody-overview-end -->\n")
    return "\n".join(t)
# --- apply on freshest file ---
md=open(MD,encoding="utf-8").read()
if not os.path.exists(MD+".bak"): shutil.copy(MD,MD+".bak")
parts=re.split(r"(?m)^(?=## )",md); out=[]; n=0
for p in parts:
    m=re.match(r"## (\d+)\. ",p)
    if m and int(m.group(1)) in res:
        r=res[int(m.group(1))]
        mm=re.search(r"(?ms)^### 旋律／编曲[^\n]*\n.*?(?=^### |\Z)",p)
        if mm: p=p[:mm.start()]+section(r,mm.group(0))+"\n"+p[mm.end():].lstrip("\n"); n+=1
    out.append(p)
md2="".join(out)
ov=overview()
if "<!-- melody-overview-start -->" in md2:
    md2=re.sub(r"(?s)<!-- melody-overview-start -->.*?<!-- melody-overview-end -->\n",ov.replace("\\","\\\\"),md2)
else:
    md2=md2.replace("### 边界与未入选说明",ov+"\n### 边界与未入选说明",1)
md2=md2.replace("旋律钩子简单（能从句长与重复上看出来的才写，曲速／调性凡无法核实一律标明）","旋律钩子简单（曲速／调性／旋律已于 2026-11-14 做音频实测，见下方总览；取不到音频的仍标无法核实）")
# guard: the file may have been appended to meanwhile -> re-read and only proceed if unchanged
if open(MD,encoding="utf-8").read()!=md: raise SystemExit("library changed during update; rerun")
open(MD,"w",encoding="utf-8").write(md2); print("sections replaced:",n)
