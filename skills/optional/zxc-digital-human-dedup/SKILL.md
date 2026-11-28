---
name: zxc-digital-human-dedup
description: >-
  中下沉数字人短视频批量出片：用户给一条即梦成片（口型已对好）作模板，0积分做n条避重变体（换衣服颜色/背景/镜像/调色），先出快速预览图，再按规则导出。用户说“换色/避重/出n条/导出”时使用。
---
# 数字人避重出片（0 积分）

用户给一条即梦成片当模板，口型与音频保持原样，做颜色/镜像变体。禁止 Vidu/付费模型，除非用户明确点名。每条成片目标 ≤5 分钟（不含首次调参）。输出无花屏、闪屏、模糊。结束时报告北京时间总用时与积分（0）。

## 路径

- 工作根：`/workspace/zxc`
- 管线：`pipeline/`
- 输出：`out/`
- SAM2：`/workspace/sam2`，权重 `/workspace/sam2/ck/t.pt`
- 虚拟环境：`/workspace/zxc/venv`

## 快速预览图（先给用户确认，几秒出）

抽一帧（`ffmpeg -ss 2 -i src.mp4 -frames:v 1 frame.png`），用 GenerateImage 带这张帧做参考图，提示里锁死脸/发/手/背景/字幕/其它衣物，只改目标衣服颜色。用户认可再做视频，不要先跑 SAM2 样片。

## 决策表（先看源片再选路）

1. **衣服色相独特**（如紫袍，画面别处没有）：`pipeline/recolor_v3_run.sh <src> none <out> <color>`
   - color：`green|blue|red|yellow|purple|` 或色相角度
   - 可用 `--h0/--h1 --sat --ss/--t`
2. **衣服接近肤色**（如粉袍）：SAM2 追踪外套 → `recolor_dual_v7.py`（外套深绿 + 亮片/胸针深红）或 `silver_swap_v3.py`（银灰）
3. **暖棕衣服（近肤色/背景）改任意色**：见下方「近肤色/暖棕衣服改色一次到位」
4. **黑衣服**：SAM2 追踪 → `recolor_black_v2.py`（深绿+亮片）或黑衣→整件深红（见下方「黑外套→深红」）
5. **多人红衣（红西装/红礼服/红头花，有红唇）改绿**：`venv/bin/python pipeline/recolor_red_v16.py`（色彩选红 + MediaPipe 脸/耳排除 + 近脸肤色保护 + 光流时序平滑，无 SAM2）。v16 验证：用户评「非常好」，全片渲染约 5 分钟。
6. **画面镜像、文字不镜像**：见下方「镜像保字快路径」（禁止整条横带还原）

## 标准命令

```bash
# 紫袍→绿（v13）
cd /workspace/zxc && pipeline/recolor_v3_run.sh work/v13/src.mp4 none out/video_13_green.mp4 green

# 粉袍→银灰（v12）
cd /workspace/zxc && pipeline/silver_v3_run.sh work/v12/src.mp4 work/v12/p_all.json out/video_12_silver_v3.mp4 3 512

# 粉袍→深绿+深红装饰（v14）
cd /workspace/zxc && venv/bin/python pipeline/recolor_dual_v7.py work/v14/src.mp4 out/video_12_silver_v3_masks.npy out/video_14_darkgreen_v5.mp4 --stats out/video_14_darkgreen_v5_stats.json

# 多人红衣→深绿（v16，默认 hue 145 vgain 0.82 crf 16）
cd /workspace/zxc && venv/bin/python pipeline/recolor_red_v16.py work/v16/src.mp4 out/video_16_green.mp4 --stats out/video_16_green_stats.json

# 黑袍→深绿+深红亮片（v15）
cd /workspace/zxc && venv/bin/python pipeline/recolor_black_v2.py work/v15/src.mp4 work/v15/m_full.npy out/video_15_darkgreen_v2.mp4
```

SAM2 追踪：`sam2_track.py`，stride 3，长边 512。提示点 json：源分辨率第 0 帧，衣服正点、脸/手/背景负点。

## 近肤色/暖棕衣服改色一次到位（2026-11-05 棕西装→紫 验证）

1. SAM2 stride3/512 只追目标衣服：正点在衣身两侧，负点放脸、颈、围巾、领带、衬衫、背景、道具。
2. recolor_v3：`--hue 275 --h0 12 --h1 55 --smin 80`（紫，其它色改 hue）。
3. mask 平滑：相邻帧 0.25/0.5/0.25 加权 + 双向 EMA → open → erode(5) → close → 窄羽化(5)。
4. 纯净渲染（`work/v_purple/render_v3_clean.py`）：mask 内加原衣色色相门限（棕约 h14–50），排除红/肤色/近黑；EMA alpha 0.28；m<0.02 像素逐像素回填原帧；锐化仅 mask 内。
5. 质检：meandiff<0.006、p99<0.02，mask 外改变像素 = 0，观众帧不变色。
全片约 4–6 分钟，直接从第 1 步一次跑完，别分多轮修。

## 黑外套→深红（2026-11-05 朱梅玲片验证中）

1. SAM2 stride3/512 只追黑外套：衣身两侧正点；负点放脸、颈、红内衣/袖口、手、黑钢琴、背景。
2. 上色参数：hue **350**、sat **200**、V=`clip(48+Vb*1.55,0,180)`（整件深红，无绿）；亮片靠 V 保留。
3. mask：nearest gap-fill → 暗像素测地生长 → 排除红/肤/字/钢琴 → 0.25/0.5/0.25 + 双向 EMA → open/erode/close/羽化。
4. **切镜保护**：检测到非主角镜头（乐团等）时该镜头不做换色，只做镜像保字。
5. 袖口/领口/下摆必须覆盖到，不能留黑边。

## 镜像保字快路径（画面镜像、文字正向）

要求：画面水平镜像；烧录标题/字幕保持正向可读。禁止「整条 y 横带」从原帧贴回（会把手/头发残影贴进背景）。

快路径（目标约 1–3 分钟，流式、单进程，避免 ProcessPool OOM）：
1. 换色成片后，对每一帧：`out = frame[:, ::-1]`（等同剪辑一键镜像）。
2. 在原帧上按**字形蒙版**检出文字（黄/白填充 + 黑描边），仅在标题/字幕可能出现的 y 带内检测，再膨胀几像素；没有字的像素一律不贴回。
3. 在镜像帧上擦除被翻转的字迹（inpaint / 行中值），再把原帧字形像素硬贴回原位置。
4. 脚本：优先 `pipeline/mirror_keep_text.py`（已按字形蒙版，`--bands` 只作检测范围上限，不是整带还原）。示例 bands：`0.11-0.28,0.78-0.85`；有斜排标题时临时扩带，但仍只用字形蒙版。
5. 禁止：整带还原、整片读进内存、多进程大池并发解码。质检：每隔约 3s 抽帧，确认无未镜像的手/发残影，文字可读。

## 质检（必做）

- 放大看袖口/领口/手/底带
- 闪屏：mask 帧间变化 mean<0.006、p99<0.02（历史可接受值略高时需写明）
- mask 外像素与原片一致，非衣服元素不得变色；切到观众/乐团镜头不得染红
- 镜像后无残影；文字正向
- 全片 ≤5 分钟；1080×1920 lanczos+轻锐化；音频原样拷贝；帧数与源一致

## 导出（用户说「导出」）

导出目标机器与目录以各 bot 记忆里用户指定的为准；**未指定时不要默认别人的路径，先问用户**。没有指定时历史默认曾是 NAS：`/Volumes/WWS音频/小葵/Bot 数字人成片/<YYYY-MM-DD>/<歌名>.mp4`——仅在本 bot 记忆确认后使用。

规则：
- 用户确认导出后，导出放到后台一次跑完，不因用户中途插话而中断或重来。
- 默认先高质量压缩再传：`ffmpeg -c:v libx264 -preset veryfast -crf 18-20 -c:a copy -movflags +faststart`，画质基本无差、体积小、传得快；用户特别要求时才传原片。
- 命名：`<歌名>_<颜色>_<YYYY-MM-DD>.mp4`，一次多条在末尾加 `_1`/`_2`/`_3`；重名顺延不覆盖。
- 用户已授权直接存到本地目标目录，不再询问确认。
- 用户说先看预览时：只发预览，不 CopyFromBox。

步骤：
1. 压缩（见上）
2. `CopyFromBox` 到目标 Mac 主目录
3. 一条命令 `mkdir -p` 目标文件夹并 `mv` 改名进去
4. 禁止全盘 find；整段 <1 分钟
5. 导出同时把这次验证有效的流程与参数更新进本技能

机器：`61739196-2786-4e0b-bb36-907a1bc6a96b`（Air）、`d51b6b11-f87c-4961-9635-78304f96d60f`（MBP）

## 给其他账号 bot

把 `/workspace/share/zxc_full_kit_v2.zip`（含权重）或 `zxc_full_kit_v2_nocp.zip` + 公开下载的 `sam2.1_hiera_tiny.pt` 交给对方，严格按包内 `00_给Bot的执行指令.md` 安装到固定路径，禁止自创流程。

## 提速守则（2026-11-06 复盘）
- 已有脚本的活（换色/避重）由主 bot 直接一条命令跑，不再另派后台任务，避免两边同时跑、互相覆盖。
- 开跑前先自检环境：`test -x /workspace/zxc/venv/bin/python || (cd /workspace/zxc && python3 -m venv venv && venv/bin/pip -q install opencv-python-headless numpy)`；`mkdir -p /workspace/zxc/out`。
- 解码一律 `-vsync 0`，编码帧率用源的真实平均帧率（帧数/时长），不能用 r_frame_rate；否则手机录的变帧率素材会多出重复帧、处理量变多还卡顿。
- 蓝/灰→黄/红脚本：`cd /workspace/zxc && venv/bin/python pipeline/recolor_blue_gray_to_yellow_red.py <src> <out> --stats <json>`（椅子保护只限画面右侧，不做地面裁剪）。
- 预览图确认后直接出片，先抽 3 帧自检，再交付。
