# 源路径与包内路径对照，以及硬编码风险

打包时间：2026-11-17（Asia/Shanghai）
源机工作根：`/workspace/leon/`
本包根：本文件的上一级目录。

**迁移时只改路径配置，不要先改业务逻辑。** 下列脚本多数把绝对路径写死在源码里。若在未改路径的情况下直接运行，可能写回源机 `/workspace/leon/` 下的生产库或榜单 CSV。本包验收只允许运行 `scripts/qa/` 下的只读脚本。

## 危险等级

| 等级 | 含义 |
|---|---|
| 禁止默认跑 | 联网抓取、覆盖主库/展示版/榜单、或 `phase=all` 全流程 |
| 导入即写盘 | 没有 `if __name__ == "__main__"` 保护，import 或直接执行就会写文件；连看源码时也不要用 `python script.py -h` 当安全探路 |
| 可选预览 | 默认只写工作目录预览，带开关才改库 |
| 只读函数库 | 主要是函数，仍须确认调用方 |

## 脚本对照

| 包内路径 | 源路径 | 危险 | 硬编码要点 |
|---|---|---|---|
| `scripts/charts/fetch_top500.py` | `/workspace/leon/_task_work/top500_20261116/fetch_top500.py` | 禁止默认跑（联网+覆盖榜单） | `OUT_DIR=/workspace/leon`，写出 `kugou_top500.csv` 与 `kugou_top500_20261116.csv`；工作目录 `_task_work/top500_20261116` |
| `scripts/library/append_new_xiachen.py` | `_task_work/top500_20261116/append_new_xiachen.py` | 无 `--write` 时写预览；`--write` 会改主库、selection、added、md | `LEON=/workspace/leon`；`main(write=("--write" in sys.argv))` |
| `scripts/library/pipeline.py` 与 `cangsang_pipeline.py`（同一文件两份拷贝） | `cangsang_xiaojie_jie/scripts/pipeline.py` | 禁止默认跑。默认 `phase=all` 会核实歌手、抓目录/歌词/音频、分析并**覆盖**该子库 jsonl/md/csv | `ROOT=/workspace/leon/cangsang_xiaojie_jie`；`TARGET_NAME=沧桑小杰`；`TARGET_SID=18095305` |
| `scripts/library/fetch_renxia.py` | `renxia/scripts/fetch_renxia.py` | 禁止默认跑（联网） | `sys.path.insert(0, '/workspace/leon/cangsang_xiaojie_jie/scripts')` 后 `import pipeline as P`；`ROOT=/workspace/leon/renxia`；`SID=859630`。兼容布局见 `scripts/compat/cangsang_xiaojie_jie/scripts/pipeline.py` |
| `scripts/library/build_renxia.py` | `renxia/scripts/build_renxia.py` | 写任夏子库，不写总库；但读总库 | 同上 path；`LIB=/workspace/leon/zhongxiacheng_lyrics_library.jsonl` |
| `scripts/library/merge_renxia.py` | `renxia/scripts/merge_renxia.py` | **禁止跑**。脚本断言原库恰好 20115 行，是 2026-11-14 那一次合并的一次性程序；当前总库已是 61206 行，断言会失败，但仍是写库脚本 | 合并前备份再 `os.replace` 覆盖总库 |
| `scripts/library/verify_renxia.py` | `renxia/scripts/verify_renxia.py` | 静态审过，仍不要对着生产库盲跑 | 读总库与任夏子库 |
| `scripts/analysis/melody_work/*` | `zhongxiacheng_audio/melody_work/` | `fetch_*.py` 联网取音频；`update_library.py` **改展示版 md**；`aggregate.py` **模块顶层写** `stats.json`；`run_all.sh` 串起全流程 | 路径写死 `/workspace/leon` |
| `scripts/analysis/gen_highfreq.py` | `_task_work/merge568/gen_highfreq.py` | 运行会覆盖 `zhongxiacheng_highfreq_vocab.md`（现文件仍是 568 首口径） | 依赖同目录 `common.py`，包内已另存为 `merge568_common.py`，**不能直接按原相对 import 跑**，需改 import 或按源布局放置 |
| `scripts/analysis/task2_check.py` | `_task_work/rhyme/task2_check.py` | **导入即写盘**：直接覆盖源机 `zhongxiacheng_task2_rhyme_check.csv` | 无 `__main__` 保护 |
| `scripts/analysis/validate_line.py` | `_task_work/validate_line.py` | 本身从 stdin 读，较安全；但 **jieba 加了自定义 DOMAIN 词**，与技能「自定义词典里加的词不算」不一致，不可当官方库外词验收 | 读 `_task_work/hf_set.json`、`vocab_all.json`（568 首时期中间产物） |
| `scripts/analysis/similarity.py` | `_task_work/task2/similarity.py` | 只读函数库，不是完整交稿自检 CLI | `WORK=/workspace/leon/_task_work/task2` |
| `scripts/analysis/parse_and_vocab.py` | `_task_work/parse_and_vocab.py` | **模块顶层写盘** `hf_set.json` / `vocab_all.json` |  |
| `scripts/analysis/reformat_lyrics_tables.py` | `leon/scripts/reformat_lyrics_tables.py` | 运行会改 task2 稿件 md |  |
| `scripts/analysis/gen_library_md.py` | `_task_work/merge568/gen_library_md.py` | 可能重写展示版 md，勿对生产库跑 |  |
| `scripts/history_*` | 当时写稿/修补脚本 | 一律视为一次性历史工具，不要在新环境当流水线入口 | 路径写死源机 |

## 未纳入本包的脚本（混合了中上游）

`/workspace/leon/scripts/build_lyric_rulebook.py` 与 `verify_lyric_rulebook.py` 会快照并统计**下沉库 + 上游库**，自查脚本在模块顶层写 `歌词高频词与句式规则库.md`。按上下游隔离要求，脚本与其 10MB 输出均未打包。源机仍有这些文件，迁移时不要把上游语料并进下沉规则库。

## 建议的新环境布局

```
./xiachen/                          # 你的工作根
  zhongxiacheng_lyrics_library.jsonl
  zhongxiacheng_lyrics_library.md
  kugou_top500.csv
  zhongxiacheng_selection.csv
  scripts/                          # 先改路径再考虑运行
  suno_drafts/
  suno_outputs/
```

把本包 `data/library/` 与 `data/charts/` 的现行文件拷进去作为起点。扩库前先备份 jsonl 与 md，且**不要回退到任夏或 11-16 增补之前的旧库**。
