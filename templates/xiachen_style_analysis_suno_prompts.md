# 中下沉曲库风格分析与两首 Suno 提示词

- 写成时间：2026-11-14（Asia/Shanghai）
- 只做分析和提示词，**没有提交 Suno，没有登录，没有发布，没有上传到任何平台**。
- 数字一律来自已有实测文件；没测到的写「无法核实」，不编造。
- 曲速分辨率约 ±3 BPM（节拍跟踪帧长限制），提示词里的 BPM 是写作中心值，不是原曲精确值。

## 数据来源

| 文件 | 用途 |
|---|---|
| `/workspace/leon/zhongxiacheng_melody_analysis.csv` | 中下沉 71 首逐首音频实测（主分析口径） |
| `/workspace/leon/zhongxiacheng_audio/melody_work/stats.json` | 上表的汇总统计（中位、四分位、分组） |
| `/workspace/leon/zhongxiacheng_melody_method.md` | 测法、覆盖与局限 |
| `/workspace/leon/suno_prompt_templates.md` | 既有 F1–F5 Style 模板（2026-11-14 已按实测改过） |
| `/workspace/leon/zhongxiacheng_lyrics_library.md` 开篇「旋律实测总览」 | 与 stats.json 一致的库内总览；选曲口径（三四五线及县乡） |
| `/workspace/leon/cangsang_xiaojie_jie/melody_analysis.csv`、`melody_method.md`、`report.json` | 沧桑小杰 497 首补充口径，**方法与 71 首不同，不混算** |
| `/workspace/leon/zhongxiacheng_rewrite_now_v2.md` | 《一句再见成了永远》新歌词 |
| `/workspace/leon/zhongxiacheng_recombine_now_v2.md` | 《一张车票盼来团圆》新歌词 |

主张分级：

- **数据统计**：来自上表实测或官方汇总。
- **听感/推断**：未做乐器识别或音色模型，只根据能量、律动、既有模板和题材惯例写作。
- **无法核实**：没有音频、只有试听片段盖不住的段落、没有标注字段、或方法置信度不够。

---

## 一、风格分析

主分析口径是酷狗 TOP500 里筛出的 **71 首中下沉曲**。71 首中：全曲 29、试听片段 33（30 首约 60 秒，另 3 首为 103 / 114 / 139 秒）、未取到 9。有音频、写入 BPM 的 **62 首**。音频只来自酷狗公开播放接口和公开分享页试听，不登录、不绕付费。试听歌的曲速、调性、音域只代表所截到的前段，副歌抬升经常标低置信度或「未覆盖」。

沧桑小杰库是歌词并入来源（497 首），音频分析另做：253 首全曲、244 首未取到、0 首试听；不做逐首人声分离，旋律只在约 90 秒（BPM/调性/能量）和约 60 秒（pyin）片段上提取；BPM 校正规则与 71 首相反（结果 &lt;70 则×2，&gt;160 则÷2）。下面先写 71 首，再单列沧桑小杰，不把两套数字合成一个「全库中位」。

### 1. 曲风标签

- **数据统计 / 选曲口径**（来自资料库筛选说明，不是分类器输出）：面向三四五线及县乡听众；歌词直白、好跟唱；题材以日常生活、爱情纠葛、故乡、打工、人情为主。库内按歌词公式分成 F1 口头禅劝慰（8）、F2 他乡托月（15）、F3 直球提问（10）、F4 催泪对比（25）、F5 口语决断（13）。
- **听感/推断**：适合写成 Mandarin folk-pop / narrative ballad / heartbreak ballad，工作室干净录音，人声靠前，不宜写成演唱会大合唱或电音蹦迪。具体英文标签见既有 `suno_prompt_templates.md`，以及下方两首提示词。
- **无法核实**：未做自动曲风分类，不能给出「民谣 / 流行 / 民族风各占百分之几」。

### 2. BPM（数据统计）

来源：`stats.json` 的 `all`，样本为有音频的 62 首。

| 口径 | 中位 | 四分位 | 范围 | 说明 |
|---|---:|---|---|---|
| 原始估计 | 95.7 | 78.9–117.5 | 68.0–129.2 | 分布呈两团 |
| 半速口径（`bpm_halftime_view`，≥115 折半） | 71.8 | 64.6–95.7 | 58.8–112.3 | 只作参考 |

原始分箱：&lt;70 有 9 首，70–79 有 7，80–89 有 6，90–99 有 13，100–119 有 12，120–139 有 15。≥115 的有 21 首；后一团每拍字数往往偏少（0.6–1.4），方法说明认为很可能是慢歌被测成双倍拍。12 首标了半/倍速存疑或低置信度；去掉这 12 首后，原始中位仍是 95.7（50 首）。

按公式（有音频者；括号内为半速口径中位）：

- F1：原始中位 90.7（半速 68.0）
- F2：95.7（95.7，组内几乎不必折半）
- F3：117.5（64.6）
- F4：112.6（66.3）
- F5：95.7（90.9）

写 Suno 时：F3/F4 类慢歌若原始落在 117–130 且有双倍拍存疑，按约 64–68 BPM、half-time feel 写，不写 120+ 快歌。若单首实测置信度高、无倍速备选、每拍字数正常，则以该首实测为准（见《一句再见成了永远》对蓝本的处理）。

### 3. 调性与调式（数据统计）

调性置信度为「中」或「高」的 56 首：小调 34、大调 22。最常见：C 大调 6、F# 小调 6、D# 大调 5，F 小调、A# 小调、D# 小调各 4。5 首关系大小调难分。6 首调性置信度低，不纳入上面的计数。

未做转调检测，全曲是否换调 **无法核实**。

### 4. 时长（数据统计）

仅全曲 29 首可用目录/接口时长：中位 217 秒（约 3 分 37 秒），范围 159–253 秒（约 2 分 39 秒–4 分 13 秒），四分位 191.5–232.5 秒。试听片段的 MP3 文件头常写整首时长，不能当实际分析长度；33 首试听按解码长度计，其中 30 首为 60 秒。

### 5. 节奏型（数据统计）

有音频 62 首：

- 拍号：4/4 有 58 首，3/4 有 2 首（87、331），12/8 或 4/4 摇摆有 2 首（189、375）。4 首拍号低置信度。
- 律动：8 分律动 29，四分拍点为主（稀疏）28，16 分密集只有 1 首（25《若你看见花开》），3/4 三拍 2，三连音/摇摆 2。
- 打击乐起音中位 2.17 个/拍；相邻拍强弱交替（backbeat contrast）中位 0.31；打击乐能量占比中位 0.168（四分位约 0.13–0.21）。

含义：绝大部分是 4/4；律动在「不密的 8 分」和「更疏的四分拍点」之间，几乎不做密集 16 分或大鼓墙。

### 6. 乐器与编曲

- **数据统计**：打击乐能量占比低（中位 0.168），加上大量「四分稀疏 / 8 分律动」，支持「鼓件偏疏、不是鼓墙或电子大节拍」这一条。前奏到进人声，62 首中位 17.2 秒（全曲 29 首中位 17.7 秒）。全曲 29 首的能量峰值中位在全曲 71% 处（若把试听也算进去，中位会变成 79%，不可与全曲口径混用）；全曲动态（95% 分位减 10% 分位）中位 6.7 dB，属于中等、不是大起大落的电影配乐动态。副歌相对主歌的响度，在抬升置信度为「中」的 25 首里，中位只高 1.3 dB，抬升主要靠音区而不是音量。
- **听感/推断（未做乐器识别，无法当作统计）**：既有 Suno 模板和类型惯例里，常用木吉他、少量钢琴、淡弦乐或类二胡/低弦、软贝斯、轻垫音（冬风垫等）。F2 思乡叙事里「木吉他 + 少许类二胡」是写作设定；F4 催泪里「木吉他 + 钢琴 + 淡弦 + 冬风垫、第二段副歌才加清楚的踢鼓」也是写作设定。没有跑乐器分类器，不能列出「百分之多少有二胡 / 钢琴」。
- **无法核实**：逐首真实编制、有没有原声二胡还是合成垫音、有没有和声叠加。

结构（LRC 段落序列，全曲 29 首更可信）：最常见是 V–C–V–C–O（11 首），其次 V–C–V–C–B（6）和 V–C–V–C（6）。也就是：前奏约 15–20 秒进人声 → 主歌较轻 → 副歌音区抬起但音量不加很多 → 第二段主歌补细节 → 再副歌（可有桥段）→ outro 收回。全库（含试听）会出现大量只有 V 或 V–C，那是片段没盖到后半，不能当成结构结论。

主旋律（数据统计，人声来自 Demucs 分轨 + pyin）：

- 五声音阶音占比中位 89%（62 首）。
- 相邻音级进中位 65%，跳进 17%。
- 音域（置信度「中」的 27 首）中位约 15 半音；试听、对唱、跨度超过 20 半音的标低置信度，不纳入该中位。
- 句尾比句首中位低 0.41 半音；下行句中位 49%，上行句 35%。
- 副歌抬升（置信度「中」的 25 首）：副歌中位音比主歌高 3.2 半音（四分位 1.1–7.0），其中 21 首明显抬高（&gt;0.5 半音）；高音区（90% 分位）抬升中位 4.7 半音。F4 组抬升最大：9 首可信者中位 +6.1 半音；F2 组 7 首可信者中位 +2.35 半音。

### 7. 音色（听感/推断为主）

- **有数据支撑的部分**：动态中等（全曲中位 6.7 dB）、人声需要靠前（模板与「副歌几乎不加音量」一致）、打击乐占比低，所以不应写成浑浊的现场墙或电影预告片。
- **听感/推断**：干净录音室、声部分离、残响受控；不是演唱会、不是合唱气势、不是脏失真。
- **无法核实**：具体麦克风、混响算法、母带响度，没有测量。

### 8. 人声风格

- **无法核实（没有性别字段，未做性别识别）**：不能给出男女声比例。62 首人声中位音的中位数约 MIDI 61（C#4 附近），分布从约 F3 到 A4，不能据此推断性别：对唱、分轨残留、八度误判都会拉开这个值。
- **歌名/歌手标注（不是声学鉴定）**：71 首里歌名带「烟嗓」的可见《秋风一吹又老一岁 (女版烟嗓)》《情深难抵命运的游戏 (烟嗓男版)》，歌手名有「烟嗓船长」；另有「爆发女版」「男女扎心合唱」「乡野对唱版」等。歌手栏用顿号的对唱/合唱约 6 首。说明库里男声、女声、对唱、带「烟嗓」卖点的版本都有，但「烟嗓」是标题用语，不是沙哑度测量。
- **听感/推断 / 写作设定**：中下沉口语情歌、思乡和催泪对比，常见写法是独唱、近麦、吐字清楚、略带颗粒或沙哑、主歌克制、副歌可拉高但不喊叫。两首新词的提示词按男声独唱来写，是因为蓝本与「离家挣钱 / 父母」叙事的常用演唱设定，不是全库统计结果。

### 9. 沧桑小杰库（补充，不与 71 首混算）

来源：`report.json`（抓取时间 2026-11-14 02:12:56，Asia/Shanghai）。目录 497 首（去重后），歌词 497 首都取到；音频全曲 253、未取到 244、试听 0。

- BPM（253 首）：中位 117.5，范围 80.7–152.0，四分位约 89.1–117.5。注意：该方法把低于 70 的结果乘 2，容易把慢歌推到 117 附近，与 71 首「117–130 可能是双倍拍」的警示正好相反，**不能直接说沧桑小杰整体比中下沉更快**。
- 调性：报告里前若干都是小调（A minor 90、C# minor 49、F# minor 34 等），csv 里 253 首 `key_mode` 全是 minor。但调性置信度中位只有约 0.017，方法说明已写前两名几乎经常并列。**253 首全判小调不可当作定论**，只说明这套模板匹配偏小调，属低置信度结果。
- 拍号：4/4 有 250 首，3/4 有 3 首（在有 BPM 的 253 首里）。
- 目录时长（497 首）：中位 217 秒，范围 120–297 秒。
- 版本字段可见「摇摆版」17、「沧桑版」12、「DJ版」10、「DJ阿能版」7、「DJ摇摆版」4 等；标题或版本里含「DJ」或「摇摆」的约 55 首。歌手资料写的是华语男歌手，这只对这个歌手目录成立。
- 本任务的《一张车票盼来团圆》虽然歌词大量来自沧桑小杰句库，曲风仍按 71 首里 F2 的实测写，**不按 DJ / 越南鼓 / 空灵鼓remix 写**。

### 10. 无法核实（汇总）

- 9 首中下沉入选曲没有可播放链接，旋律全项无法核实。
- 33 首只有从 0 秒起的试听，后半段结构、完整音域、完整副歌抬升经常无法核实。
- 未做乐器识别、未做性别识别、未做沙哑度/烟嗓声学测量、未做曲风自动分类、未人工逐首听核对。
- 半/倍速问题无法单靠信号定论；117–130 那一团保持「存疑」。
- 沧桑小杰调性与 BPM 因方法不同、调性置信度低，不并入 71 首结论。

---

## 二、两首 Suno 提示词

提示词要写清曲风、BPM、乐器、音色、定位、目标人群、人声音色。英文 Style 单独一段，可直接粘进 Suno 的 Style 框（约 770–810 字符，覆盖上述要素后无法压进约 200 字符；长度与库内 F1–F5 模板一致，Style 框正文低于 1000 字符）。不写任何真名歌手，不写 in the style of。排除项单独一行，需要的话粘进 Negative / Exclude。

歌词只用各稿「新歌词」列，加上段落标签和可选 metatag；副歌重复段与原稿一致。可提交副本在 `suno_outputs/` 下，不提交 Suno。

### A. 《一句再见成了永远》

- 歌词来源：`/workspace/leon/zhongxiacheng_rewrite_now_v2.md`（交替模式重写稿，公式 F4 催泪对比）。
- 蓝本对照（数据统计，仅前 60 秒试听）：酷狗中下沉排名 8，《说好再见却再也不见 (催泪版)》。BPM **89.1**，置信度高，无半/倍速备选，每拍字数 1.02，半速口径仍是 89.1，所以本首写 **约 89 BPM**，不用 F4 组半速中位 66.3。调性 **F 小调**，置信度高（r=0.883，与第二候选 F 大调相差 0.188）。4/4，四分拍点稀疏。前奏 23.9 秒。五声占比 0.927，级进 0.574。人声音高大约 F3–C4–F4，音域 12.1 半音，但音域和副歌抬升都因「仅试听片段」标了低置信度；片段内副歌只高出约 1.55 半音、响度 +0.7 dB，不能代表全曲。提示词里副歌「明显抬高、钩子用高音区哭腔」跟的是 **F4 组 9 首可信样本的中位 +6.1 半音**，不是这条 60 秒试听本身。
- 可提交文件：
  - `/workspace/leon/suno_outputs/yijuzaijian/style_v2.txt`
  - `/workspace/leon/suno_outputs/yijuzaijian/lyrics_v2.txt`

**要素对照（中文）**

| 项 | 内容 | 依据 |
|---|---|---|
| 曲风 | 华语催泪情歌 / slow Mandarin heartbreak ballad，4/4，四分稀疏律动 | 蓝本+F4；律动为数据，曲风英文标签为写作设定 |
| BPM | 约 89（写作范围可理解为 86–92，含 ±3） | 蓝本试听 60 秒实测 89.1，置信度高 |
| 调性 | F 小调 | 蓝本实测，置信度高 |
| 乐器 | 柔和钢琴、木吉他、淡弦乐、冬风垫音；鼓件稀疏，靠后的副歌再把踢鼓说清楚 | 听感/推断；鼓稀疏有打击乐能量数据支撑 |
| 音色 | 干净录音室，人声靠前，残响受控、略润，声部分离，不浑、不做演唱会墙 | 听感/推断 |
| 定位 | 中下沉催泪对比情歌，钩子好跟唱，适合 KTV 和短视频循环 | 选曲口径 + F4 公式 |
| 目标人群 | 三四五线及县乡听众，分手、错过、寒冬惦念这类情感向听众 | 资料库选曲口径，不是用户画像统计 |
| 人声音色 | 男声独唱，近麦，略带沙哑颗粒；主歌走中音区、克制；副歌钩子拉成高音区哭腔，但不喊 | 写作设定（蓝本为男声演唱，未做音色鉴定） |

**Style（粘进 Suno Style 框）**

```
Slow Mandarin heartbreak ballad aimed at lower-tier-city and county listeners, easy to sing along in karaoke and short-video loops. About 89 BPM, 4/4, sparse quarter-note pulse, no busy hi-hats. F minor. Solo male vocal, slightly husky, close and plain; verse stays in a mid register, the chorus hook becomes a raw high-register cry but never a shout. Clean studio recording, voice forward, lush but controlled reverb, instruments separated, never muddy. Soft piano, acoustic guitar, light strings, a winter-wind pad; drums sparse, soft kick clearer from the later chorus. About a 24-second intro with no vocal. Melody mostly pentatonic and stepwise. The contrast hook repeats with the same melody each chorus, clearly higher than the verse. Original, imitate no artist.
```

**Negative styles**

```
anthemic choir, live audience, stadium drums, EDM drop, trap hi-hats, DJ remix, Vietnamese drum, cinematic trailer, opera belting, heavy autotune, cheerful dance-pop, English rap
```

**Lyrics（粘进 Suno Lyrics 框）**

```
[Intro: soft piano and sparse acoustic guitar, light winter-wind pad]
[Verse 1]
就怪这红线牵错边
才有今生这段孽缘
寒冬夜里我想你惦念
最爱的你却那么遥远

[Chorus]
只因前世没还完
才有今生再次遇见
寒风起再没你陪伴
入心的人余生惦念
说过的誓言被吹散
说好再见却再也不见
时间往前我停在那天
回忆总是不肯翻篇

[Verse 2]
说完再见才更惦念
是爱过后无尽的思念
这些心事不对谁言
傻傻盼你回到前

[Build]
[Final Chorus]
只因前世没还完
才有今生再次遇见
寒风起再没你陪伴
入心的人余生惦念
说过的誓言被吹散
说好再见却再也不见
时间往前我停在那天
回忆总是不肯翻篇

[Outro]
说完再见才更惦念
是爱过后无尽的思念
这些心事不对谁言
傻傻盼你回到前
```

### B. 《一张车票盼来团圆》

- 歌词来源：`/workspace/leon/zhongxiacheng_recombine_now_v2.md`（交替模式重组稿，公式 F2 他乡托月望故乡）。没有单首蓝本的逐项实测，曲速和调式跟 **F2 组 15 首（全部有音频）** 的汇总。
- F2 实测（数据统计）：BPM 中位 95.7，四分位 84.9–103.4，组内 0 首半/倍速存疑，半速口径中位仍是 95.7，故写 **约 96 BPM**。调性可信的 12 首里小调 9、大调 3。律动以 8 分为主（9/15），另有四分稀疏 3、3/4 两首、16 分 1 首。前奏中位 17.2 秒。副歌抬升中位 +2.35 半音（7 首可信），句尾下行明显（中位 -1.9 半音），五声占比 89%。提示词按小调、稳健 8 分、中等速度、副歌只抬两三个半音来写，不用 DJ 摇摆。
- 可提交文件：
  - `/workspace/leon/suno_outputs/yizhangchepiao/style_v2.txt`
  - `/workspace/leon/suno_outputs/yizhangchepiao/lyrics_v2.txt`

**要素对照（中文）**

| 项 | 内容 | 依据 |
|---|---|---|
| 曲风 | 华语叙事思乡民谣流行 / mid-tempo Mandarin narrative hometown ballad，4/4，稳健 8 分律动 | F2 组数据 + 写作标签 |
| BPM | 约 96（写作范围可理解为 85–104，含组内四分位和 ±3） | F2 中位 95.7 |
| 调性 | 小调（组内可信者 9 小 / 3 大，不锁死某一个调） | F2 调式统计 |
| 乐器 | 木吉他、少许类二胡或低弦、软贝斯；主歌一几乎无鼓，预副歌起加轻原声鼓 | 听感/推断；F2 模板惯例 |
| 音色 | 干净录音室，亲密近麦，残响偏淡，声部清楚，不浑、不做现场气势 | 听感/推断 |
| 定位 | 中下沉思乡归家叙事，腊月、车票、父母、团圆，钩子短、好跟唱 | F2 公式 + 本词题材 |
| 目标人群 | 三四五线及县乡、外出务工和家里人，年节前后听的叙事向听众 | 选曲口径 + 本词题材，不是用户画像统计 |
| 人声音色 | 男声独唱，略沙哑但清楚、偏暖，近麦，不喊；旋律多级进，句尾常下行收 | 写作设定，不是全库性别统计 |

**Style（粘进 Suno Style 框）**

```
Mid-tempo Mandarin narrative hometown ballad aimed at working-age listeners in lower-tier cities and counties, songs about leaving home, parents, and coming back for the New Year. About 96 BPM, 4/4, steady eighth-note groove. Minor key. Solo male vocal, slightly husky but warm and clear, close to the mic, never belting. Clean studio recording, intimate, mild reverb, instruments distinct, never muddy. Acoustic guitar, a sparing erhu-like or low string line, soft bass; verse 1 almost no drums, light acoustic drums from the pre-chorus on. About a 17-second instrumental intro. Melody mostly pentatonic and stepwise, many lines ending on a falling phrase. Chorus sits about two to three semitones higher than the verse, not a key change; the ticket-home hook repeats identically. Original, imitate no artist.
```

**Negative styles**

```
DJ remix, Vietnamese drum, hang drum, EDM drop, trap hi-hats, anthemic choir, live audience, stadium drums, cinematic trailer, opera belting, heavy autotune, cheerful dance-pop, English rap
```

**Lyrics（粘进 Suno Lyrics 框）**

```
[Intro: acoustic guitar and a sparing erhu-like solo]
[Verse 1]
行囊一扛离家门前
千般留恋难说再见
正月要走泪湿了脸
谁愿漂泊去赌明天
在外吃了多少风雨几年
心酸和委屈往肚里咽

[Pre-Chorus]
电话里句句是想念
不想愧对家人的笑脸
月挂在天边
载着思念沉甸甸

[Chorus]
腊月我心先到门前
走到这个年纪 才怕父母老远
双亲面前剩几天
一张车票盼来团圆
春风里我往家里赶
趁着家人还在身边

[Verse 2]
一晃就过了这么多年
那个离家的少年
容颜被岁月给改变
父亲把腰弯成了弯
挣钱顾家没法两全
只怕对家人有亏欠

[Build]
[Final Chorus]
腊月我心先到门前
走到这个年纪 才怕父母老远
双亲面前剩几天
一张车票盼来团圆
春风里我往家里赶
趁着家人还在身边

[Outro]
妈做的饭想多吃几碗
陪伴父母安度晚年
就盼着灯下能团圆
```

---

## 三、文件路径

| 用途 | 路径 |
|---|---|
| 本分析全文（含两首完整提示词与歌词） | `/workspace/leon/xiachen_style_analysis_suno_prompts.md` |
| A Style + Negative | `/workspace/leon/suno_outputs/yijuzaijian/style_v2.txt` |
| A Lyrics | `/workspace/leon/suno_outputs/yijuzaijian/lyrics_v2.txt` |
| B Style + Negative | `/workspace/leon/suno_outputs/yizhangchepiao/style_v2.txt` |
| B Lyrics | `/workspace/leon/suno_outputs/yizhangchepiao/lyrics_v2.txt` |

同目录下原有的 `yijuzaijian/style.txt`、`lyrics.txt` 未覆盖，仍是按 F4 通用模板（约 66 BPM、未锁 F 小调）写的上一版。v2 已改成蓝本实测的约 89 BPM、F 小调。

未提交 Suno，未发布，未登录，未上传。
