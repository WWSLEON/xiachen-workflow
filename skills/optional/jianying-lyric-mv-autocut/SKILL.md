---
name: jianying-lyric-mv-autocut
description: >-
  剪映歌词短片自动剪辑：用户给一段歌曲音频并说“剪一条/开工”时使用。效率优先：盒子上一条命令
  autocut.sh（裁到开唱—唱完、对齐歌词、按句切镜、用预调色 AI 故事镜头、一次渲染、验收），再交付 NAS。
---
# 剪映歌词短片自动剪辑（v3，2026-11-03）

## 最高原则
- **效率优先**，目标一条几分钟内交付。有相似字体/元素就平替，不花时间找完全一致的。中途不停下确认。
- 交付时报告总用时（北京时间）和积分消耗（即梦/Vidu，不用写 0）。即梦每次 ≤50 积分；Vidu（盒子环境变量 VIDU_API_KEY）一条约 80 积分且效果不如自带 GenerateVideo，默认不用，用前先告知。

## 审美（用户认可的 v4/v5）
- 新海诚风动漫，淡紫/蓝紫低饱和，暗部奶白、柔光、重暗角，每镜缓推+轻移，开头从重模糊渐清晰。
- 全 AI 镜头，同一女主（char_ref.jpg）的连贯故事，统一色调；不混用杂乱素材。
- 歌词：繁体粗黑体（Noto Sans CJK TC Black）纯白无描边、微光，居中大字，随唱逐字弹出、硬切退出，一次一小句。
- 边角文字（简体，Noto Serif CJK SC Bold，白字细黑描边，静止）：顶部引号标题 y≈25；右上两行右对齐歌词摘句；底部两行“-未发行demo-”/“求入股 求取名”。
- 约 1.5 秒一切，每句起唱切镜；硬切为主，情绪高处少量 0.3 秒快速模糊转场。
- 音频从开唱到唱完。横屏 1280×720 30fps。

## 路径
- 盒子流水线：`/workspace/pipeline/`（autocut.sh、pregrade.py、build_lyric_draft.py、style_v4_shinkai.json、style_v1_nightblue.json、cache/graded_v4_shinkai/）。Air 项目 scripts/ 有镜像。
- Air：machineId `61739196-2786-4e0b-bb36-907a1bc6a96b`，项目 `~/Documents/ChatGPT/邦一建 剪映自动剪辑工作流/`；ffmpeg 在 `~/.codex/skills/jianying-editor/bin/`。LEONMBP `d51b6b11-f87c-4961-9635-78304f96d60f` 备用（Air 没挂 NAS 时用它）。
- 素材库 NAS `/Volumes/WWS音频/Mik/剪映保存点/素材/素材/`，AI 镜头在 `AI生成/`，预调色在 `AI生成/graded_v4_shinkai/`；索引 `library_index/index.json` + `pick.py`（优先最少用）。
- 交付 NAS `/Volumes/WWS音频/LEON‘MBP/中上游 30s协作/`（左单引号），否则 Air 桌面 `Mik 30s协作成片/`，都不在线就先放盒子并告知。SHA-256 校验，不覆盖同名文件，新版本加 _vN。

## 流程
1. 记录开始时间。用户给了歌词就以原文为准。
2. `autocut.sh <音频> <lyrics.txt|chunks.json|auto> style_v4_shinkai <标题> [outdir] ["角标行1|行2"] [name]`：盒子上约 45 秒出验收好的 MP4（裁音频、拼音对齐、切句、按标签挑预调色镜头、一次渲染、验收/联系表/预览/SHA/分段计时）。
3. 需要新镜头时：GenerateVideo 并行生成（char_ref.jpg 作参考），`pregrade.py` 调色入缓存并写索引，再重跑渲染。平时可提前批量生成备库。
4. 交付只同步传成片（9MB 分段，Air 上拼回、校验）；草稿生成登记、AI 镜头入 NAS、`pick.py use` 放后台。
5. 草稿：用 draft_plan.json 在 Air 上跑 build_lyric_draft.py（已修帧对齐），正常退出剪映后 `run.sh register`。

## 已知小问题
- 自动切句偶尔拆开词（模/糊），可手写 chunks.json。关键词选镜不如手工贴故事。

## 不要做
- 不改原有剪映工程和素材库原文件；不强杀剪映；不绕过登录/验证码。
