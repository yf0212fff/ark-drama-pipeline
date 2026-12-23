# ark-drama-pipeline

一个给 Claude Code 用的 skill：用火山方舟的 Seedream、Seedance 出画面，用本地开源模型配音、配乐、做音效，把一集写好的故事做成竖屏短剧成片。

*A Claude Code skill for producing vertical AI short dramas with Volcengine Ark (Seedream / Seedance) and local open-source audio models. Docs are in Chinese.*

## 它解决什么问题

- **写实人物被拒**：Seedance 会以“可能含真人”拒收人物图。这里写清了什么样的图能过，提交前自动检查。
- **重复扣费**：提交时断线会锁住这一镜，查清楚再继续，不会自动重新提交。
- **先报价再花钱**：付费脚本默认只预览，加 `--yes` 才执行。
- **声音**：角色配音、环境音、纯音乐都在本地生成，按时间轴混好，有人说话时配乐自动压低。

## 安装

把整个文件夹放到 `~/.claude/skills/ark-drama-pipeline`（Windows 是 `C:\Users\你的用户名\.claude\skills\ark-drama-pipeline`），重新打开 Claude Code，然后说“用 Seedance 把这个故事做成短剧”。

需要：

- Python 3.9 以上，出图、出视频、剪辑只用标准库，不用装别的包
- ffmpeg（含 ffprobe 和 libass）
- 火山方舟账号，开通 Seedream 和 Seedance，把 key 存到环境变量 `ARK_API_KEY`
- 配音配乐可选，需要 NVIDIA 显卡和约 40 GB 空间，见 [audio-setup.md](references/audio-setup.md)

## 单独使用脚本

```
python scripts/ark_image.py episode.json            # 看计划
python scripts/ark_video.py run episode.json        # 写提示词、检查、报价
python scripts/frames.py videos/*.mp4 --out check.png
python scripts/cut.py episode.json                  # 剪辑 + 字幕
python scripts/mix.py episode.json output/ep01_picture.mp4
```

从 [episode.example.json](assets/episode.example.json) 开始改，字段说明在 [episode-format.md](references/episode-format.md)。

## 测试情况

- 流程完整做出过一集 95 秒的写实短剧，环境是 Windows 11、RTX 4060 8GB。
- 这里的脚本是在那之后整理成通用版的。剪辑、混音和抽帧用那一集的素材重新跑过；付费脚本只做了预览和模拟接口的自动测试，还没有用通用版真实提交过；配音、音效、配乐脚本只确认能在各自环境里启动，没有重新生成过声音。
- macOS 和 Linux 没有测过。

运行自动测试：`python -m unittest discover tests`

## 注意

- 模型、价格、审核规则会变，以火山方舟的官方文档和账单为准。
- 各个模型有自己的许可证，商用前请自己核对。
- 发布时请按平台要求标明是 AI 生成。
- 不要用来冒充真人，也不要在没有同意的情况下克隆别人的声音。

## 许可证

代码和文档用 [MIT](LICENSE) 许可证，不包含任何模型权重。
