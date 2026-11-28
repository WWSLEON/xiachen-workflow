---
name: kugou-artist-library
description: 从酷狗为指定歌手采集公开歌词和歌曲收藏数，核对完整目录及搜索补漏，保存来源并备份增量建库。用于歌手扩库或迁移现有采集工具，不用于下载歌曲音频或生成音乐。
---

# 酷狗指定歌手建库

脚本均相对于本技能目录。Python 3.10+，支持 Mac/Linux。首次执行 `python3 scripts/setup.py`，后续用 `.venv/bin/python scripts/kugou.py`。运行入口会使用 Mac 可信证书，保留 HTTPS 验证。

`--root` 指定主库根目录，放在子命令前。默认是本包的 `workspace`，可从空库开始；用户已有主库时明确传入真实根目录，避免误建第二份。不要把安装机器的旧路径当作当前机器路径。

本机马健涛项目使用 [当前项目部署与待补目录](references/当前项目部署.md)。日常从聊天目录运行 `python3 local.py kugou-artist ...`，入口绑定本机现有主库。取材读已合并正文；只含目录与收藏数的记录用于待补索引。抓榜先独立保存快照，按榜期和页序核对。

## 使用

```bash
# 核实身份；名字与 ID 必须完全一致。
.venv/bin/python scripts/kugou.py find 王睿卓

# 指定完整主库根目录；采集并预览，不写入主库。
.venv/bin/python scripts/kugou.py --root /绝对路径/歌词项目 collect 王睿卓 --artist-id 90915 --run /绝对路径/王睿卓批次

# 用户要求“加入主库”时，已经授权该范围内的入库，不必再次确认。
.venv/bin/python scripts/kugou.py --root /绝对路径/歌词项目 merge --run /绝对路径/王睿卓批次 --write

# 从空库直接采集并入库。
.venv/bin/python scripts/kugou.py --root /绝对路径/新歌词项目 collect 村口吴老二 --artist-id 22821916 --write
```

先用 `find` 验证唯一歌手及 ID。重名或找不到精确匹配时不猜 ID。批量前可用 `engine/kugou_collect.py` 的 `collect_lyric` 对一首代表作做样例；有可验证原始快照时可直接复用。

主入口完成歌手页完整分页、搜索完整分页、精确歌手 ID 补漏、各版本收藏数、歌词匹配、制作署名清理、缺失清单及合并预览。`--write` 会备份 JSONL、Markdown、分级索引和状态，再写入并校验。复用同一 `--run` 断点续采；重新抓最新快照用新目录。只补查缺失时加 `--refresh-missing`，避免无效反复重试。

## 数据规则

- 保留原始目录、搜索、歌词响应与版本 ID，不把搜索条数当作歌手真实作品数。
- 歌词核对歌手、歌名、时长；纯音乐、空歌词及身份不匹配保留缺失原因。获得歌词不等于已经独立证明无删节。
- 歌词保留重复段和原始顺序；段落、韵母及主题标签是算法推断。保留 LRC 以便检查清理是否误删。
- 同名且正文相同可复用；同名正文不同保留为独立版本。不得静默覆盖旧库。
- 收藏数按录音版本单独记录，不加总；S>500000，A=100000至500000，B=50000至99999，C=10000至49999。低于10000不分级，缺失记未知。不以搜索 OwnerCount 或评论点赞替代。
- 网络异常按有限重试结果处理；安全验证、账号要求等真实障碍如实报告，不绕过。此包调用公开客户端端点，不是已购买的官方开发者 API，也不保证端点永久稳定。

产物位于目标根目录 `data/library/`、`data/kugou_runs/`、`backups/`。检查用 `scripts/kugou.py --root ... check`。交付说明实际检索范围、成功数、去重后新增数、行数、缺失数和校验结果，不把暂存写成入库成功。

详细端点、字段和已验证用例见 [接入方式](references/接入方式.txt)。

## 本机与超大型歌手采集入口

- 日常项目根目录入口：`.venv/bin/python local.py kugou-artist ...`（内置绑定当前项目根目录）、`chart-daily`、`chart-screen`、`check`、`semantic build`。
- 独立脚本入口：`skills/kugou-artist-library/.venv/bin/python scripts/kugou.py --root <项目绝对路径> ...`。
- 若遇作品超过 5,000 首导致单排序分页第 51 页触发 `code=20010` 上限的歌手（如烟嗓船长），使用多排序合并采集器：
  `skills/kugou-artist-library/.venv/bin/python skills/kugou-artist-library/scripts/collect_large_artist.py --root <项目绝对路径> "<歌手姓名>" --artist-id <ID> --write`。
