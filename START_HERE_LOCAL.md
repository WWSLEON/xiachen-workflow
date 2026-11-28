完整本地部署接手入口

本次完整包包含当前歌词主库2241首歌曲／版本、81669行，完整项目源码、采集与建库流程、分级索引、原始采集快照、缺失清单、备份、历史草稿、英文提示词、最新歌曲工坊、上下文接手文件、6个项目技能、私人媒体插件源码和2个技能，以及25份可读取的云端技能说明。

先读context/本地Agent接手.md、context/歌词建库与抓取规则.md、context/项目对话与决策纪要.md，再看AGENTS.md、data/library/library_state.json和WORKFLOW_START_HERE.md。

完整解压外层部署包后，打开安装到本机.command。安装器校验所有打包文件、建立Mac本地项目环境、校验主库、注册8个本地技能、发现并检查原私人Suno入口，并生成桌面打开歌曲工坊.command和中下沉本地项目位置.txt。安装结果以本机安装结果.json为准。

项目安装到Library/Application Support/XiachenWorkflow/releases的独立版本目录。已有项目的local_data、任务台账和downloads由本机目录连接复用。原有本机技能与私人音乐工坊在本机保存快照。源码与插件工具包在本次ZIP内，模型和平台运行依赖按各自脚本在本机准备。

python local.py factory打开新歌曲工坊。python local.py collect、merge提供歌手采集与入库，charts、chart提供榜单快照，check校验当前主库。python local.py batch提供准备、写词、检查、Suno提交记录、按ID查回、归档和恢复入口。

当前没有本轮新Suno音频。云端Codex CLI实际请求返回令牌失效，原私人factory.runner位于Mac。Mac实际安装、账号连接和真实成曲需要在目标机器验证。热点同步、自动封面、发行及数据回传的待接入项保留在视频拆解与上下文文档中。

原始上传文档和ZIP放在original_uploads。参考视频、压缩版与过程材料放在work/video_reference，拆解报告在reports/20261123_视频拆解。历史START_HERE_LOCAL文档保留在context/history。

原始SOURCE_HASHES、README和手册中1565首的记录属于初始迁移快照，当前主库状态以library_state.json和实际check为准。历史脚本中的旧机器路径仅供追溯，日常使用当前local.py和deploy入口。
