---
name: ark-drama-pipeline
description: 用火山方舟 Seedream 和 Seedance 制作竖屏 AI 短剧的执行流程，从角色设定图、逐镜视频、剪辑字幕，到本地开源模型配音、配乐、音效和混音，最后输出成片。只要用户想用 Seedance、Seedream、火山方舟或豆包视频模型出片，遇到“输入图片可能含真人”被拒、角色长相不一致、提交断线怕重复扣费，或者想给 AI 短片加可商用的配音、配乐、环境音，就使用本 skill，即使没有说“短剧”。不负责写小说或剧本正文。
---

# 方舟短剧制作流程

把一集写好的故事做成带声音的成片。你当导演：写提示词、跑脚本、看图检查；用户定方向、批准花钱、看动态、听声音。

一集的全部内容写在一个 `episode.json` 里，脚本都从它读取。从 `assets/episode.example.json` 复制一份开始改，字段说明见 `references/episode-format.md`。

## 开工前

1. 问清片长、画幅、预算、画风、要不要配音和配乐。先用“总秒数 × 每秒单价”算一遍，超预算就当场说，不要等拍了一半再说。
2. 检查 `ffmpeg -version`、`python --version`（3.9 以上），以及环境变量 `ARK_API_KEY` 有没有设置。key 由用户自己设置，不要让用户发到聊天里，也不要打印。
3. 模型 ID 和单价会变，以用户控制台里的为准，示例配置里的只是写作时能用的值。

## 核心原则：错误挡在花钱之前

改文字不花钱，重画一张图几毛钱，重拍一镜要几块钱。所以能在文字里发现的错，不留到图上；能在图上发现的错，不留到视频里。

- 图片和视频脚本默认只预览和报价，加 `--yes` 才会花钱。先把报价告诉用户，得到同意再加。
- 新做法先拿一两个最难的镜头试拍，行得通再拍全部。
- 提交视频前另开一个 agent 审核提示词，只给它材料，不给结论。审核清单见 `references/review.md`。没有子 agent 时就自己按清单逐条查。
- 新版本存新文件，旧的不删。

## 流程

### 1. 故事定稿，写分镜

故事由用户提供，或者由其他写作类 skill 完成。先拆成逐镜头表给用户确认，确认前不画图。每镜写清：秒数（4–15 秒）、景别、机位、谁往哪边走、什么在动、字幕。

参考 `references/prompts.md` 里的镜头规则。最容易出错的是左右：**正对着一个人拍，他的左手边在画面右边**。先写死“从正面拍时窗户在画面哪边”，再逐镜核对。

### 2. 人物图和场景图

```
python scripts/ark_image.py episode.json          # 看计划
python scripts/ark_image.py episode.json --yes    # 用户同意后生成
```

写实人物有一条硬限制：**人物图必须是纯文生图，不带参考图，生成后不做任何改动，并且在 30 天内使用**，否则 Seedance 会以“可能含真人”拒收。原因和其他做法见 `references/ark-rules.md`，动手画人物之前先读它。场景图没有人脸，不受限制。

生成后放大看脸，请用户确认长相，再往下走。

### 3. 试拍，再拍全部

```
python scripts/ark_video.py run episode.json                     # 写出提示词、检查参考图、报价
python scripts/ark_video.py run episode.json --only 02 --yes     # 试拍最难的一镜
python scripts/ark_video.py run episode.json --yes               # 用户同意后拍剩下的
```

提交时断线，脚本会锁住这一镜。**不要直接重跑**，先用 `list` 看任务有没有建成，再用 `attach` 接回或用 `clear` 解锁。因为重新提交就是再付一次钱。

### 4. 抽帧检查

```
python scripts/frames.py videos/01.mp4 videos/02.mp4 --out check.png
```

看长相是否一致、左右和光线方向、人数、有没有凭空出现的东西或文字。你看不到真正的动态，也听不到声音，要明确告诉用户哪些得由他自己确认。

发现问题先想能不能剪掉、裁掉或改字幕，修不了再改提示词重拍那一镜（`--redo`）。

### 5. 剪辑和字幕

```
python scripts/cut.py episode.json --check
python scripts/cut.py episode.json
```

输出没有声音的 `_picture.mp4`。默认在右上角标“本片由AI生成”，国内平台要求标注，不要擅自去掉。

### 6. 声音（可选）

配音、音效、配乐各用一套独立的 Python 环境，一共要下载大约 40 GB。**先读 `references/audio-setup.md`，把要下载的东西、大小、位置列给用户，同意后再装。**

1. `voice.py design` 给每个角色生成样音，请用户试听定稿。样音决定后面每一集的声音。
2. `voice.py speak` 逐句配音，`sfx.py` 生成环境音和音效，`music.py` 生成几版配乐让用户挑。
3. 混音：`python scripts/mix.py episode.json output/xxx_picture.mp4`

### 7. 全片复核

另开一个 agent，只给它成片，让它先说看懂了什么故事，再挑错（清单在 `references/review.md`）。改完交给用户完整看一遍、听一遍。

## 涉及未成年角色时

只写牵手、并肩、递东西这类日常动作，不写身体描写和亲密戏。用户的原文里有也一样，改编时去掉并告诉用户。

## 不要做的事

- 不充值、不买额度。接口返回欠费就停，用已有的片段先粗剪。
- 不用真人照片冒充生成图，也不想办法绕过人脸审核。
- 不克隆真人的声音，除非声音的主人同意。
