# 下沉完整工作流迁移包

- 打包时间：2026-11-17（Asia/Shanghai）
- 本目录是予铭要求的可迁移文件包，供在 Codex 上复用「中下沉」歌曲工作流：酷狗 TOP500 公开抓取 → 中下沉筛选 → 取词与扩库（酷狗入选曲 + 沧桑小杰 + 任夏）→ 分析 / 公式 / 高频词 → 选完整蓝本写词与对照自检 → Suno 准备与已核实的生成状态 → 抖音推广调研。
- 先读 `CODEX_START_HERE.md`（新拟执行提示词，不是历史聊天记录），再读本 README 和 `完整工作流手册.md`。
- 只含已核实的业务文件、脚本、最新总库、用户业务技能与操作说明。**不包含**隐藏系统/开发者指令、内部架构、内部模型配置和推理、账号密码、cookie、令牌、汽水实名材料。未访问、未复制 `/workspace/leon/qishui/`。
- **与中上游严格隔离。** 本包只带下沉总库与下沉脚本，不带 `/workspace/leon/shangyou/` 数据。不要把上游的 4+4+2 结构或上游库并进来。
- 本包是迁移起点，**不是**业务生产已全验收通过的证明。

## 先读这几份

| 顺序 | 文件 | 用途 |
|---|---|---|
| 1 | 本 README | 入口、目录、主库规模、未含内容、危险脚本 |
| 2 | `CODEX_START_HERE.md` | 可直接贴给 Codex 的新拟迁移/复用提示词 |
| 3 | `完整工作流手册.md` | 独立完整手册，按环节写清流程、接口、规则、产物与缺口 |
| 4 | `docs/03_接口与脚本说明.md` | 已有脚本的公开接口、字段、参数、输入输出 |
| 5 | `docs/04_规则规范与脚本实际实现.md` | 技能规则 vs 脚本真实能力，避免虚报自检通过 |
| 6 | `docs/07_真实缺口.md` | 未找到 / 未核实 / 未实现 |
| 7 | `docs/架构与接口.md`、`docs/审批与状态.md`、`docs/资料索引.md` | 角色分工、审批门槛、文件索引 |
| 8 | `docs/06_运行前检查与验收.md` | 跑任何原脚本前的检查；默认只跑包内只读冒烟测试 |
| 9 | `scripts/SOURCES_AND_PATHS.md` | 源路径映射与写盘风险 |
| 10 | `skills/` | 用户业务技能原文 |
| 11 | `data/library/` | 最新总库与入选表 |
| 12 | `requirements.txt` | 按脚本实际 import 整理的依赖 |

## 四角色（创建说明来自各 bot 业务简介，2026-11-14）

协调者在业务上是 LEON（id `83b857ca-c975-4d08-8d83-904d7dee4229`）。Codex 不自带这套平台分工，可用等价角色或同一助手分步完成，但职责不要混，也不要冒称一键端到端。

| 角色 | id | 职责 | 主要产物（源机） |
|---|---|---|---|
| 下沉①酷狗抓取 | `afd40135-5156-4c89-a148-3a7509fadda9` | 抓酷狗 TOP500（rankid 8888，官方公开页/接口，不登录），筛面向三四五线及县乡的中下沉歌曲 | `kugou_top500.csv`、`zhongxiacheng_selection.csv` |
| 下沉②歌词分析建库 | `0f749811-3da1-4392-b32b-65720abbe2ee` | 取全文、拆解、旋律分析、公式、Suno 模板、维护总库；按交替模式从完整蓝本写词 | 总库 jsonl/md、子库、`suno_prompt_templates.md`、`suno_drafts/` |
| 下沉③Suno生成 | `5e68c2c8-1bd8-4e16-9c7d-421fd427461c` | 把定稿歌词和提示词提交 Suno；**必须予铭本人确认积分和数量**；不发布 | `suno_outputs/`（有试听链接记录，MP3 因 Premier 未下载） |
| 下沉④抖音推歌调研 | `d71d37a9-210f-4ea4-8729-4bc56b1e1093` | 调研中下沉推歌玩法，结论附来源；只调研不登录不发布 | `research/douyin_xiachen_music_promo_research.md` |

## 当前总库（已当场只读核实）

- 源路径：`/workspace/leon/zhongxiacheng_lyrics_library.jsonl`
- 本包：`data/library/zhongxiacheng_lyrics_library.jsonl`（展示版同目录 `.md`）
- 规模：**1,565 首**（按 `song` 字段，格式多为「歌手 - 歌名」）、**61,206 行**
- 字段均存在：`song, rank, section, line_no, text, rhyme, link_to_prev, theme_tags, source`（无独立 `singer` 字段）
- 来源分行 / 分首：酷狗TOP500中下沉 **2,928 行 / 77 首**；沧桑小杰 **17,400 行 / 497 首**；任夏 **40,878 行 / 991 首**
- SHA256：`4245362fff852ba4785087fb98aba13181a0dbc4d9b6313bb4793ce65db1acc5`
- 源文件 mtime：2026-11-16 09:12:13（Asia/Shanghai）。这是 11-16 榜单巡检追加 6 首酷狗中下沉之后的最新总库。
- 历史口径不要当作当前库：隔离报告（11-14 16:43）为 1,559 首 / 60,993 行（当时酷狗 71 首）；再早的 568 首 / 20,115 行是任夏并入前。新增歌手后不得回退旧库。

## 当前歌词与 Suno 状态（只记录，本包未新写歌、未交 Suno）

已在 2026-11-14 由予铭确认积分后生成（模型记录为 Suno v6，账号记录为 `wwsleontop1`；**当前登录与余额未核实**）：

- 《一句再见成了永远》两版试听链接见 `examples/suno_outputs/records_20261114.md`
- 《一张车票盼来团圆》两版
- 《一张车票一场团圆》（v4 新结构）两版

MP3 需 Premier，记录写明未下载、未发布。其后 `suno_drafts/想尽孝也没顾好.md` 按最新固定结构写了交替模式稿，**记录中未见提交 Suno**。历史改写稿、task2 批量稿都不是用户已批准发表的定稿。词曲文件按予铭要求应署名顾娜；**现有稿件中未检索到该署名，本包未改原稿**。

## 目录结构

```
README.md
CODEX_START_HERE.md
完整工作流手册.md
FILE_MANIFEST.txt
requirements.txt
docs/          说明、缺口、审批、索引
scripts/       原脚本拷贝 + qa 只读测试 + 路径说明
skills/        用户业务技能；optional/ 为相关但未接到本流水线生产的插件技能
data/          总库、榜单、子库、旋律分析结果、LRC、音视频索引
templates/     Suno 业务模板
research/      抖音调研
examples/      历史稿件与已提交歌词/Style 文本
```

## 安全约定（必须先读）

- **不要运行**原抓榜 / 建库 / 合并 / 旋律更新 / 规则库生成脚本，尤其不要用 `-h` 去“探路”。已核实多份脚本在模块顶层写盘，或默认覆盖总库、展示版、榜单 CSV。
- 源机曾出现过：重建类脚本直接覆盖扩库结果；统计/自查脚本无 `__main__` 保护。本包只静态审过这些代码。
- 允许运行：`python3 scripts/qa/smoke_test_readonly.py`（只读复制件，临时文件写在系统临时目录）。
- 禁止把本包资料说成「自检已按技能全部通过」。技能要求最高全库相似度 <0.5、无库外词、统一韵部、结构规整；现有脚本只部分覆盖，且部分口径不一致（见 `docs/04_规则规范与脚本实际实现.md`）。
- 草稿须等用户确认后再生成 Suno，不得自行花积分。

## 未纳入本包的内容（明确排除）

- `/workspace/leon/qishui/` 及汽水/番茄相关行动计划、账单、登录日志、浏览器配置、cookie/token/密码/私钥
- 中上游库与 `/workspace/leon/shangyou/` 全部数据、上游脚本与混合规则库（`lyric_rulebook_data.json`、`歌词高频词与句式规则库.md` 及会快照上游的生成/自查脚本）
- 备份文件（`*.bak*`、任夏/沧桑并入前的旧总库、`_rulebook_snapshots` 中的上游快照、11-16 追加前的 bak）
- 大体积音视频：酷狗入选曲 MP3 / Demucs 分轨（约 766MB）、沧桑小杰音频（约 788MB）、Suno 简谱测试用 wav/mp3/pdf 等；见 `data/audio_index/media_not_packed.csv`。已打包对应 LRC
- 虚拟环境（`melody_venv`、`rulebook_venv`、`_task_work/venv`）
- 数字人账号素材大目录（`/workspace/zxc`、`/workspace/share/kit_split/zxc_full_kit_v2/` 等）整棵树；仅在 `skills/optional/` 放入技能原文与入口说明
- 其他项目（灰姑娘 briefing、饭庄/浩然同步、发票等）
- Cursor 管理平台技能、隐藏系统提示、内部模型配置
- 本包不声称已核验 Suno/即梦当前账号状态或版本

## 最小验收

在本包根目录：

```bash
python3 scripts/qa/smoke_test_readonly.py
```

通过只表示复制件完整、主库哈希与规模一致、脚本可编译、无符号链接。然后按 `docs/06_运行前检查与验收.md` 做人工阅读验收。
