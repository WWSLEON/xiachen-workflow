# 下沉市场公式对应的 Suno 提示词模板

本页模板与资料库里的 F1–F5 一一对应。Style 框只放英文；不写任何歌手名；每条均低于 1000 字符。歌词框用下面的段落标签。两份试唱草稿见 `/workspace/leon/suno_drafts/`。

**2026-11-14 更新：曲速、调式、律动、旋律描述改为音频实测结果。** 来源：酷狗公开播放接口与公开试听片段（71 首里全曲 29、试听 33、未取到 9），librosa 测曲速／调性／律动，Demucs 分离人声后用 pyin 提主旋律。逐首数据见 `zhongxiacheng_melody_analysis.csv`，方法与局限见 `zhongxiacheng_melody_method.md`。旧版备份为 `suno_prompt_templates.md.bak`。

全库实测要点（写 Style 时参考）：
- 曲速呈两团：约 68–100 与约 117–130；后一团多为慢歌被测成双倍拍（每拍字数偏少），按半速口径整体中位约 72。所以慢歌模板写「约 64–68 BPM、half-time feel」，不写 120+。
- 调式：可信的 56 首里小调 34、大调 22。
- 律动：8分律动 29、四分拍点稀疏 28，16分密集只有 1 首；拍号几乎都是 4/4（3/4 两首、12/8 摇摆两首）。
- 旋律：主唱五声音阶音占比中位 89%；相邻音级进占 65%、跳进 17%；主唱音域中位约 15 半音；句尾通常略向下收。
- 副歌：可信的 25 首里副歌中位音比主歌高 3.2 半音（四分位 1.1–7.0），21 首明显抬高；副歌响度只高约 1.3 dB，靠音区抬升、不靠音量。
- 前奏：进人声中位约 17 秒。
- 曲速精度约 ±3 BPM（节拍跟踪分辨率），数字是写作提示，不是原曲精确值。

---

## 歌词框通用结构（可直接套）

```
[Intro]
（可选：一句口头禅或低声呼叫对象，如月、风、人。不要堆制作人员行。）

[Verse 1]
4–8 行。先交代场景或关系下滑，句与句按 顺承／因果／场景→情绪 接，不要跳切。
句长尽量齐，常见 7–12 字。

[Pre-Chorus]  （可选）
2–4 行短句，把主歌推到钩子前，可用递进或对仗。

[Chorus]
4–8 行。中心钩子原样重复；不要换钩子的主语或节奏。
提问公式用同一问句；劝慰公式用同一口头禅；思乡公式用同一句拜托。

[Verse 2]
承接副歌，加一层具体细节（车票、薪水、沉默、变了的笑容），不要另起一个故事。
可与主歌一对仗，或做转折。

[Chorus]
与第一段副歌歌词尽量一字不改。

[Bridge]
4 行左右。把心里没说完的限制条件说破（只报平安不报风霜；是你没选我还是我没问破）。
可提问，可决断，不要开新钩子。

[Final Chorus]
钩子仍不变，可加一句收束（等忙完就回乡；你回完这一句我才走得开）。

[Outro]
1–3 行，收回口头禅或呼叫对象，轻轻结束。
```

行与行建议先标明逻辑类型（因果／转折／递进／对仗／问答／场景→情绪／顺承），再填词，避免只堆好句子、接不上。

---

---

## F1　口头禅劝慰钩子 — Style 提示词

（803 字符）把下面整段粘进 Suno 的 Style 框：

```
Laid-back Mandarin folk-pop, about 68 BPM with a relaxed half-time feel (some takes sit near 90 BPM walking pace), 4/4, steady eighth-note acoustic strum or plain quarter-note pulse. Solo vocal, clean studio recording. No choir, no audience, no live big-chorus effect. Acoustic guitar, light piano or plucked strings, soft bass; drums sparse, simple kick and clap only later. Melody stays almost entirely on the major pentatonic scale, mostly stepwise with a few small leaps, comfortable range of about one octave. The oral catchphrase hook repeats with identical melody and rhythm each time and stays in an easy mid register. Vocal close, plain, conversational, never belting. Voice forward, instruments separated, never muddy. Lyrics are spoken comfort about slowing down. Original, imitate no artist.
```

实测：8首均有音频（全曲4/试听4）。BPM 两团：约 68（212、393、439，及 1、168 的半速口径 64.6）与约 89–92（65、330）；律动 8分5首、四分稀疏3首；大/小调 4:4；五声音阶音占比中位 97%（五组最高）；主唱音域中位约 12 半音（可信者）。副歌相对主歌的音高差只有 1 首可信，不足以下结论，Style 里不写抬升幅度。

歌词框按通用结构写。钩子放在副歌首句，每遍重复同一句口语短钩。

---

## F2　他乡托月望故乡 — Style 提示词

（822 字符）把下面整段粘进 Suno 的 Style 框：

```
Mid-tempo Mandarin narrative ballad, about 96 BPM (works from 85 to 104), 4/4 with a steady eighth-note pulse; a gentle 3/4 lilt is also fitting. Minor key, melody built mostly on the pentatonic scale, mostly stepwise, many lines ending on a falling phrase. Solo vocal, slightly husky but clear, clean studio recording. No choir, no audience, no arena effect. About a 15 to 20 second intro on acoustic guitar with a sparing erhu-like or low string line; verse 1 almost no drums, light acoustic drums from verse 2. The chorus sits about two to three semitones higher than the verse, a modest lift, not a key change, addressing the moon as a messenger home, same melody every time. Vocal intimate, controlled reverb. Clear separation, never muddy. Plain rural images, homesickness, not grandeur. Original, imitate no artist.
```

实测：15首有音频（全曲7/试听8）。BPM 中位 95.7（四分位约 85–103）；小调 9、大调 3（可信者）；8分律动 9 首、3/4 两首（87、331）；副歌中位比主歌高 2.35 半音（7首可信，四分位 1.3–7.1）；句尾比句首平均下行 1.9 半音（五组下行最明显）；前奏中位 17 秒。

主歌写离家与车票，副歌对月亮或秋风说话，信息限制写清楚：只报平安，不报风霜。

---

## F3　直球提问钩子 — Style 提示词

（806 字符）把下面整段粘进 Suno 的 Style 框：

```
Slow Mandarin pop ballad, about 64 BPM with a half-time feel (the pulse can read near 120 to 128), 4/4, sparse quarter-note drums with a clear backbeat, no busy hi-hats. Mostly minor key, melody mostly stepwise, a range of a bit over an octave. Solo female or male vocal, clean studio recording. No choir, no audience, no live big-chorus effect. Acoustic guitar and piano base, subtle synth pad only in the chorus, soft drums entering with the hook. The question hook is short and repetitive, sung identically each time, only slightly higher than the verse, about one to two semitones, so it sounds like asking, not shouting; the chorus is a little louder than the verse. Vocal plain, direct, close, slight grain allowed. Intimate lead vocal, instruments distinct, never muddy. Original, imitate no artist.
```

实测：9首有音频（全曲4/试听5），1首未取到。半速口径 BPM 中位 64.6（四分位 61.5–73.8），原始估计多落在 117–123，属双倍拍存疑；四分稀疏律动 7/9；小调 6、大调 3；副歌抬升中位 1.6 半音（5首可信，四分位 0.8–4.9），副歌响度 +2.2 dB（五组最大）。

副歌必须是完整问句，且每遍问句字面相同。主歌只为这句问话做铺垫。

---

## F4　催泪对比翻篇 — Style 提示词

（833 字符）把下面整段粘进 Suno 的 Style 框：

```
Slow Mandarin heartbreak ballad, about 66 BPM with a half-time feel (range roughly 62 to 76), 4/4, sparse quarter-note drums, soft kick only from the second chorus. Major or minor key both fit; melody mostly stepwise with a long build. Solo vocal, clean studio recording. No choir, no audience, no anthemic crowd effect. Acoustic guitar, soft strings, a little piano, light winter-wind pads, not cinematic. Around an 18 second intro. The chorus jumps clearly higher than the verse, about five to seven semitones, with the top notes reaching higher still, so the contrast line lands as a raw high-register cry while staying close and intimate. The hook keeps the same melody each chorus. Voice in front, lush but controlled reverb, clear separation, never muddy. Cold wind, hard liquor, leftover promises. Original, imitate no artist.
```

实测：18首有音频（全曲11/试听7），7首未取到。半速口径 BPM 中位 66.3（四分位 62.3–76.2）；四分稀疏律动 11/18；大调 9、小调 7（调式不偏）；副歌中位比主歌高 6.1 半音（9首可信，四分位 4.0–7.3；高音区90%分位抬升 5.7 半音），是五组里抬升最大的一组；前奏中位 18 秒。

副歌用「说好X却Y」或「最痛不是A是B」这类对比句，不要把钩子写成长叙述。

---

## F5　口语决断与生计墙 — Style 提示词

（845 字符）把下面整段粘进 Suno 的 Style 框：

```
Straight mid-tempo Mandarin pop with a spoken-hook feel, about 96 BPM, 4/4, steady eighth-note groove; a light shuffle or 12/8 swing also fits. Mostly minor key, melody almost all pentatonic and stepwise. Short intro of about 10 seconds, the vocal comes in fast. Solo vocal, clean studio recording. No choir, no audience, no live-concert effect. Tight acoustic guitar or clean electric, simple bass, dry snare and claps, no dense ornament. The chorus decision line is short and punchy, identical each time, only a few semitones above the verse with about the same loudness, so the punch comes from rhythm and repetition, not from volume or high notes. Vocal plain, forward, slightly tough, close to the mic. Dry-to-mild space, instruments distinct, never muddy. Everyday speech about breaking it off or unpaid wages. Original, imitate no artist.
```

实测：12首有音频（全曲3/试听9），1首未取到。BPM 中位 95.7（四分位约 93–104）；小调 8、大调 3；8分律动 6、四分稀疏 4、三连音/摇摆 2（189、375）；五声音阶音占比 92%；前奏中位 12 秒（五组最短）；副歌抬升中位 2.6 半音但只有 3 首可信，副歌响度只比主歌高 0.3 dB。

副歌要短、能跟读。可以说散、说卖、说给不了安稳，但不要写成演讲。

---

## 使用注意

- 不写歌手名，不写「in the style of」。
- 不要为了「大气」加合唱、现场鼓墙或观众噪音。
- 词必须从资料库的公式、词汇和句间逻辑里重组，不要整句搬原词。
- 曲速、调式写的是实测分布的中心，变化不要离开对应公式的四分位范围；标「half-time」的慢歌不要改写成 120+ BPM 的快歌。
