# 批量歌曲创作任务

你是这个工作流的创作 Agent。先读项目 AGENTS.md，再读取下面各任务的要求与主库原文上下文。每个任务各写一首完整歌词，统一本任务指定韵部。用户锁定的段落逐字保留。

把每个主题写成一个明确的人和处境。生活苦难主题用普通人会说的话，写具体的委屈、硬撑和没有出口的情绪。副歌应有一句能记住、能跟唱的话。沿用用户最新认可的表达尺度，避免说教、泛泛励志和堆砌苦难。其他主题依据歌词分别设计情绪走向。

先读 source_contexts 中的整首上下文，选出原句并记下核心意思，然后复用或改写。source_notes 逐项保留来源、原句、本义和对应新句。续写围绕用户主题及锁定段落展开。只把确实取材于主库的新句标为来源改写。

歌名优先选给定上下文中的现有歌名，加演唱或编曲版本括号。用户指定歌名时使用指定值。

逐首写英文 style_en，写明语言、人声音区与质感、曲风、速度、节拍、主奏乐器、鼓组、副歌旋律和段落动态。下沉中文流行适合直白易唱的短乐句、清晰咬字、熟悉的键盘/吉他/合成弦乐和稳定节奏。根据歌词确定组合与情绪。提示词描述可听见的音乐特征。Avoid 项也写在 style_en 内。style_reason_zh 解释选择如何服务本首歌词。

review 写下实际核对的人物关系、时序、上下文、说教感、句末韵脚和可唱性。数值检测只提供韵脚和字符相似度结果。

输出 JSON 数组，每首具有以下结构。默认四段各4句，fixed_sections 以用户锁定内容为准。

```json
[
  {
    "id": "与任务相同的id",
    "title": "歌曲名（版本）",
    "Verse 1": ["完整主歌第一段"],
    "Verse 2": ["完整主歌第二段"],
    "Chorus 1": ["完整副歌第一段"],
    "Chorus 2": ["完整副歌第二段"],
    "style_en": "Mandarin Chinese ...",
    "style_reason_zh": "依据具体歌词描述编曲选择",
    "source_notes": [
      {
        "source": "源记录中的source",
        "song": "源记录中的song",
        "line_no": 1,
        "original": "源记录中的text，逐字一致",
        "meaning": "原句核心意思",
        "lyric": "本稿实际出现的对应句"
      }
    ],
    "review": "实际做过的语义与演唱检查"
  }
]
```

将结果保存到 JSON 文件，然后执行 `python local.py batch stage 批次目录 成稿.json`。韵脚未通过时先修改报出的新写句。用户锁定原文有韵脚冲突时说明具体句子，由用户决定如何调整。

stage 产生 jobs.json。run 默认处理列表第一首，--limit N 处理前 N 首。后台执行复用原有私人 Suno runner。写词速度、歌曲渲染时间与服务并发限制分别记录。真实试听链接出现后才能说音频已生成，听审需要实际播放。


```json
{
  "library_sha256": "2d86e9bb7bc3c1710bf6372f0f0a873ae5f210719af1582d411ed965df6a2f6c",
  "tasks": [
    {
      "id": "xiachen-20261123-demo-01",
      "theme": "生活苦难，白天独自硬撑，夜里希望有人真的在乎。使用用户认可的副歌力度。",
      "search": "月亮求你抱抱我 谁不是一边崩溃一边自愈",
      "rhyme": "梭波",
      "fixed_sections": {
        "Chorus 1": [
          "我快撑不住了谁真的在乎我",
          "问一句这些年是怎么熬过",
          "多少次笑着把委屈带过",
          "转过身眼泪却止不住地落"
        ],
        "Chorus 2": [
          "我也想找个地方躲一躲",
          "不用再装作什么都扛得过",
          "可天一亮还得四处奔波",
          "连崩溃都怕耽误了生活"
        ]
      },
      "passages": [
        {
          "source": "任夏",
          "song": "任夏 - 错就错了吧",
          "section": "Verse 1",
          "rows": [
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 13,
              "text": "谁不是一边崩溃一边自愈",
              "rhyme": "v",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 14,
              "text": "错就错了吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 15,
              "text": "别再后悔了",
              "rhyme": "e",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            }
          ],
          "last_line_final": "e"
        },
        {
          "source": "任夏",
          "song": "任夏 - 谁不是一边崩溃一边自愈",
          "section": "Verse 2",
          "rows": [
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 29,
              "text": "别想太多也许走着走着",
              "rhyme": "e",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 30,
              "text": "就会有着落",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            }
          ],
          "last_line_final": "uo"
        },
        {
          "source": "任夏",
          "song": "任夏 - 谁不是一边崩溃一边自愈",
          "section": "Bridge",
          "rows": [
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Bridge",
              "line_no": 35,
              "text": "谁不是一边跌倒一边往前的生活",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Bridge",
              "line_no": 36,
              "text": "心里太多委屈无力再说",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            }
          ],
          "last_line_final": "uo"
        },
        {
          "source": "任夏",
          "song": "任夏 - 谁不是一边崩溃一边自愈",
          "section": "Outro",
          "rows": [
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Outro",
              "line_no": 37,
              "text": "成年人的世界 没有容易两字",
              "rhyme": "i",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Outro",
              "line_no": 38,
              "text": "别想太多也许走着走着",
              "rhyme": "e",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Outro",
              "line_no": 39,
              "text": "就会有着落",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            }
          ],
          "last_line_final": "uo"
        },
        {
          "source": "任夏",
          "song": "任夏 - 错就错了吧",
          "section": "Verse 2",
          "rows": [
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 28,
              "text": "还没哭到夜深",
              "rhyme": "en",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 29,
              "text": "谁还没热闹过后又独自一人",
              "rhyme": "en",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 30,
              "text": "是爱情 是生活 是无能为力",
              "rhyme": "i",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 31,
              "text": "谁不是一边崩溃一边自愈",
              "rhyme": "v",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            }
          ],
          "last_line_final": "v"
        },
        {
          "source": "任夏",
          "song": "任夏 - 谁不是一边崩溃一边自愈",
          "section": "Verse 2",
          "rows": [
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 17,
              "text": "就会有着落",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 18,
              "text": "我见过事业有成的人",
              "rhyme": "en",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 19,
              "text": "最后一无所有那种狼狈",
              "rhyme": "ei",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 20,
              "text": "我们都是扮演不同角色的人",
              "rhyme": "en",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            }
          ],
          "last_line_final": "en"
        },
        {
          "source": "任夏",
          "song": "任夏 - 谁不是一边崩溃一边自愈",
          "section": "Chorus",
          "rows": [
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 9,
              "text": "谁不是一边崩溃一边自愈的生活",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 10,
              "text": "就算天大的事自己扛着",
              "rhyme": "e",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 11,
              "text": "一半柴米油盐 一半爱过错过",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 12,
              "text": "再找不回那份简单的快乐",
              "rhyme": "e",
              "link_to_prev": "递进",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            }
          ],
          "last_line_final": "e"
        },
        {
          "source": "任夏",
          "song": "任夏 - 谁不是一边崩溃一边自愈",
          "section": "Verse 1",
          "rows": [
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 1,
              "text": "我见过滴酒不沾的人",
              "rhyme": "en",
              "link_to_prev": "起句",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 2,
              "text": "为了几两碎银满身酒味",
              "rhyme": "uei",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 3,
              "text": "我见过情绪稳定的人",
              "rhyme": "en",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 4,
              "text": "也在某个角落偷偷流泪",
              "rhyme": "ei",
              "link_to_prev": "递进",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            }
          ],
          "last_line_final": "ei"
        }
      ],
      "source_contexts": [
        {
          "source": "任夏",
          "song": "任夏 - 错就错了吧",
          "rows": [
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 1,
              "text": "错就错了吧",
              "rhyme": "a",
              "link_to_prev": "起句",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 2,
              "text": "别再后悔了",
              "rhyme": "e",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 3,
              "text": "生活还要你继续向前走啊",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 4,
              "text": "谁还没走错的路",
              "rhyme": "u",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 5,
              "text": "还没爱错的人",
              "rhyme": "en",
              "link_to_prev": "场景→情绪",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 6,
              "text": "谁还没撞过南墙转身忘了疼",
              "rhyme": "eng",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 7,
              "text": "是冲动 是天真 是奋不顾身",
              "rhyme": "en",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 8,
              "text": "一点一点让我变成大人",
              "rhyme": "en",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 9,
              "text": "谁还没醉过几次",
              "rhyme": "i",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 10,
              "text": "还没哭到夜深",
              "rhyme": "en",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 11,
              "text": "谁还没热闹过后又独自一人",
              "rhyme": "en",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 12,
              "text": "是爱情 是生活 是无能为力",
              "rhyme": "i",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 13,
              "text": "谁不是一边崩溃一边自愈",
              "rhyme": "v",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 14,
              "text": "错就错了吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 1",
              "line_no": 15,
              "text": "别再后悔了",
              "rhyme": "e",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 16,
              "text": "生活还要你继续向前走啊",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 17,
              "text": "痛就痛了吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 18,
              "text": "别再回头看",
              "rhyme": "an",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 19,
              "text": "世上还有很多爱你的人呐",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 20,
              "text": "错就错了吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 21,
              "text": "别再去想他",
              "rhyme": "a",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 22,
              "text": "上天在帮你淘汰错的人啊",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 23,
              "text": "想哭就哭吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 24,
              "text": "哭完就长大",
              "rhyme": "a",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 25,
              "text": "眼泪总比勇敢来的更快",
              "rhyme": "uai",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 26,
              "text": "你别怕",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 27,
              "text": "谁还没醉过几次",
              "rhyme": "i",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 28,
              "text": "还没哭到夜深",
              "rhyme": "en",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 29,
              "text": "谁还没热闹过后又独自一人",
              "rhyme": "en",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 30,
              "text": "是爱情 是生活 是无能为力",
              "rhyme": "i",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 31,
              "text": "谁不是一边崩溃一边自愈",
              "rhyme": "v",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 32,
              "text": "错就错了吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 33,
              "text": "别再后悔了",
              "rhyme": "e",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 34,
              "text": "生活还要你继续向前走啊",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 35,
              "text": "痛就痛了吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 36,
              "text": "别再回头看",
              "rhyme": "an",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 37,
              "text": "世上还有很多爱你的人呐",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 38,
              "text": "错就错了吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 39,
              "text": "别再去想他",
              "rhyme": "a",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 40,
              "text": "上天在帮你淘汰错的人啊",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 41,
              "text": "想哭就哭吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 42,
              "text": "哭完就长大",
              "rhyme": "a",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 43,
              "text": "眼泪总比勇敢来的更快",
              "rhyme": "uai",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 44,
              "text": "你别怕",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 45,
              "text": "错就错了吧",
              "rhyme": "a",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Verse 2",
              "line_no": 46,
              "text": "别再后悔了",
              "rhyme": "e",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 47,
              "text": "生活还要你继续向前走啊",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 48,
              "text": "痛就痛了吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 49,
              "text": "别再回头看",
              "rhyme": "an",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Chorus",
              "line_no": 50,
              "text": "世上还有很多爱你的人呐",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Bridge",
              "line_no": 51,
              "text": "错就错了吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Bridge",
              "line_no": 52,
              "text": "别再去想他",
              "rhyme": "a",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Bridge",
              "line_no": 53,
              "text": "上天在帮你淘汰错的人啊",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Bridge",
              "line_no": 54,
              "text": "想哭就哭吧",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Outro",
              "line_no": 55,
              "text": "哭完就长大",
              "rhyme": "a",
              "link_to_prev": "对仗",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Outro",
              "line_no": 56,
              "text": "眼泪总比勇敢来的更快",
              "rhyme": "uai",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            },
            {
              "song": "任夏 - 错就错了吧",
              "rank": 349,
              "section": "Outro",
              "line_no": 57,
              "text": "你别怕",
              "rhyme": "a",
              "link_to_prev": "顺承",
              "theme_tags": "酒与深夜,爱情纠葛,人生劝慰",
              "source": "任夏"
            }
          ]
        },
        {
          "source": "任夏",
          "song": "任夏 - 谁不是一边崩溃一边自愈",
          "rows": [
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 1,
              "text": "我见过滴酒不沾的人",
              "rhyme": "en",
              "link_to_prev": "起句",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 2,
              "text": "为了几两碎银满身酒味",
              "rhyme": "uei",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 3,
              "text": "我见过情绪稳定的人",
              "rhyme": "en",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 4,
              "text": "也在某个角落偷偷流泪",
              "rhyme": "ei",
              "link_to_prev": "递进",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 5,
              "text": "我见过事业有成的人",
              "rhyme": "en",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 6,
              "text": "最后一无所有那种狼狈",
              "rhyme": "ei",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 7,
              "text": "我们都是扮演不同角色的人",
              "rhyme": "en",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 1",
              "line_no": 8,
              "text": "各有各的苦衷和疲惫",
              "rhyme": "ei",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 9,
              "text": "谁不是一边崩溃一边自愈的生活",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 10,
              "text": "就算天大的事自己扛着",
              "rhyme": "e",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 11,
              "text": "一半柴米油盐 一半爱过错过",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 12,
              "text": "再找不回那份简单的快乐",
              "rhyme": "e",
              "link_to_prev": "递进",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 13,
              "text": "谁不是一边跌倒一边往前的生活",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 14,
              "text": "心里太多委屈无力再说",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 15,
              "text": "成年人的世界 没有容易两字",
              "rhyme": "i",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 16,
              "text": "别想太多也许走着走着",
              "rhyme": "e",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 17,
              "text": "就会有着落",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 18,
              "text": "我见过事业有成的人",
              "rhyme": "en",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 19,
              "text": "最后一无所有那种狼狈",
              "rhyme": "ei",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 20,
              "text": "我们都是扮演不同角色的人",
              "rhyme": "en",
              "link_to_prev": "对仗",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 21,
              "text": "各有各的苦衷和疲惫",
              "rhyme": "ei",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 22,
              "text": "谁不是一边崩溃一边自愈的生活",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 23,
              "text": "就算天大的事自己扛着",
              "rhyme": "e",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 24,
              "text": "一半柴米油盐 一半爱过错过",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 25,
              "text": "再找不回那份简单的快乐",
              "rhyme": "e",
              "link_to_prev": "递进",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 26,
              "text": "谁不是一边跌倒一边往前的生活",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 27,
              "text": "心里太多委屈无力再说",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 28,
              "text": "成年人的世界 没有容易两字",
              "rhyme": "i",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 29,
              "text": "别想太多也许走着走着",
              "rhyme": "e",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Verse 2",
              "line_no": 30,
              "text": "就会有着落",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 31,
              "text": "谁不是一边崩溃一边自愈的生活",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 32,
              "text": "就算天大的事自己扛着",
              "rhyme": "e",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 33,
              "text": "一半柴米油盐 一半爱过错过",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Chorus",
              "line_no": 34,
              "text": "再找不回那份简单的快乐",
              "rhyme": "e",
              "link_to_prev": "递进",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Bridge",
              "line_no": 35,
              "text": "谁不是一边跌倒一边往前的生活",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Bridge",
              "line_no": 36,
              "text": "心里太多委屈无力再说",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Outro",
              "line_no": 37,
              "text": "成年人的世界 没有容易两字",
              "rhyme": "i",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Outro",
              "line_no": 38,
              "text": "别想太多也许走着走着",
              "rhyme": "e",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            },
            {
              "song": "任夏 - 谁不是一边崩溃一边自愈",
              "rank": 90,
              "section": "Outro",
              "line_no": 39,
              "text": "就会有着落",
              "rhyme": "uo",
              "link_to_prev": "顺承",
              "theme_tags": "遗憾错过",
              "source": "任夏"
            }
          ]
        }
      ]
    }
  ],
  "retrieval_seconds": 0.1233,
  "status": "awaiting_agent_drafts"
}
```
