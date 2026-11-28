这是根据17分42秒参考视频整理的歌曲生产工作流基础版，包含2241首版本的主库、创作Agent任务提示词、批量准备及检查程序、私人Suno适配器、执行台账和本地工坊页面。视频分析与当前待接环节见 `reports/20261123_视频拆解/分析与落地.md`。

在Mac解压项目后，打开 `启动歌曲工坊.command`。启动器使用Python 3.10以上版本，为项目创建独立环境、安装依赖、校验主库，并打开本机工坊页面。也可以在项目目录运行以下命令。

```bash
python3.12 local.py factory
```

页面地址是运行这套程序的电脑上的 `http://127.0.0.1:8765`。程序需要保持运行。

创作调用本机已经登录的Codex CLI。英文提示词按照每首歌词生成，歌词素材来自主库，来源和检查结果可以在页面展开查看。当前云端CLI的实际调用发现登录令牌失效，Mac端需以实际调用结果确认。登录问题须在对应电脑的Codex CLI中恢复。

音乐执行复用原工坊 `~/Library/Application Support/AI音乐批量工坊/factory/runner.py`。在页面点“检查私人Suno连接”读取实际状态。歌词准备好后，选择本次首数再点“提交Suno生成”。默认首数为1。按此前试作安排，先试听通过一首，再运行后续批量。

页面预置了一首基于最新确认副歌的完整稿，标记为歌词已准备。它还没有Suno音频。准备素材及成稿均可打开 `music_jobs/workshop/demo-approved-chorus` 核对。

命令行流程如下。

```bash
python3.12 local.py batch prepare 主题.json --output music_jobs/我的批次
python3.12 local.py batch compose music_jobs/我的批次
python3.12 local.py batch run music_jobs/我的批次 --limit 1
python3.12 local.py batch collect music_jobs/我的批次 --limit 1
python3.12 local.py batch archive music_jobs/我的批次
python3.12 local.py batch status
```

主题JSON使用数组。id在整个项目中唯一，rhyme使用十三辙名称。search可以填写更精确的主库检索词，notes填写创作要求，fixed_sections可以锁定用户确认的完整段落。

```json
[
  {
    "id": "my-song-20261123-01",
    "theme": "独自撑着生活，想有人问问自己怎么熬过",
    "search": "生活 委屈 硬撑",
    "rhyme": "梭波",
    "notes": "口语直接，有真实情绪，副歌容易记住"
  }
]
```

也可以在Codex对话里读取批次的 `agent_prompt.md`，由当前Agent完成成稿，再运行 `batch stage 批次目录 成稿.json`。这支持在对话里执行创作和检查。

台账位于 `local_data/song_workflow/jobs.sqlite`。提交结果不明时，先查看原私人入口记录，取得真实ID后补录并查询。

```bash
python3.12 local.py batch recover 任务ID --suno-id 核实过的作品ID
python3.12 local.py batch collect music_jobs/我的批次 --limit 1
```

真实音频直链会保存到 `downloads/内容哈希/`，元数据包含文件格式、大小和校验值。平台只返回歌曲网页时，可以先打开候选链接试听，音频归档会保留待完成状态。

当前已验证Linux端依赖安装、主库、HTTP页面接口及9项关键回归检查。Mac实际安装和浏览器交互、无人值守CLI创作、Suno成曲尚待对应机器验证。热点同步、封面生成与发行接入仍待连接。


对话创作规则和实际案例见项目 context/马健涛_创作调校与主库接手_20261127.md。指定歌手接入后可用 python3 local.py artists 歌手名核对候选，用 python3 local.py kugou-artist check 核对当前正文库。

中文语义取材使用 python3 local.py semantic search，押韵集使用 python3 local.py rhyme web。每日双榜由 chart-daily 抓榜、chart-screen 筛选和入库，详见 skills/kugou-artist-library/references/当前项目部署.md。
