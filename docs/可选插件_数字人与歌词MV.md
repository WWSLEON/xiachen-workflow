# 可选插件：数字人与歌词 MV

这两条线与「中下沉」受众有关，但**不是**本歌曲工作流已经接通的最后一公里。本包只收技能原文，不收账号、成片和素材大目录。

## 调研中的关系

下沉④调研文档讨论了数字人对口型、AI 标识、矩阵限制等，作为推广参考。这不等于已经用本包里的某首 Suno 歌曲跑通过数字人出片。

## zxc 数字人避重出片（可选）

- 技能：`skills/optional/zxc-digital-human-bundle/SKILL.md`（入口），细节在 `zxc-digital-human-dedup`（以及技能中提到、本包未附的 `clothing-recolor`、`image-to-video`）。
- 源机工作根：`/workspace/zxc`；管线 `pipeline/`；venv `/workspace/zxc/venv`；SAM2 权重 `/workspace/sam2/ck/t.pt`。
- 硬性指令（源机，未打包）：`/workspace/share/kit_split/zxc_full_kit_v2/00_给Bot的执行指令.md`；完整包 `/workspace/share/zxc_full_kit_v2.zip`。
- 业务形态：用户提供一条即梦口型成片，0 积分做换色/镜像变体；先出预览图再出视频。禁止擅自使用付费视频模型。
- 即梦版本与账号状态：**未核实**。
- 未把该目录整棵复制，避免夹带素材与环境。要在 Codex 复用需另取 kit 并重建依赖。

## 剪映歌词短片（可选）

- 技能：`skills/optional/jianying-lyric-mv-autocut/SKILL.md`
- 形态：给歌曲音频后自动裁到开唱—唱完、对齐歌词、按句切镜、渲染。审美默认是新海诚风横屏短片，交付路径在技能里指向其他项目（如「礼伊凉」），与本包三首下沉试唱没有已核验的绑定。
- 依赖盒子脚本 `autocut.sh`、即梦/视频积分等，本包未带。

## 明确不作为本包核心的其他技能

合唱团切片（`choir-audio-cut`）、强对标歌词 MV（`strong-match-lyric-mv`）属于用户名下其他业务，未打包。

若要把某首下沉新歌做成数字人或歌词 MV，应另开任务、确认素材与授权，并遵守相应技能，而不是假设解压本包就能出片。
