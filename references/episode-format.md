# episode.json 字段

相对路径都以 `episode.json` 所在文件夹为准。完整例子见 `assets/episode.example.json`。

## 基本

| 字段 | 说明 |
|---|---|
| `name` | 输出文件名前缀，用英文 |
| `size`、`fps` | 成片尺寸和帧率，默认 1080×1920、24 |
| `font` | 字幕字体，默认微软雅黑；macOS 可用 `PingFang SC`，Linux 可用 `Noto Sans CJK SC` |
| `ai_label` | 右上角的 AI 标识 |
| `models.image`、`models.video` | 方舟的 Model ID 或接入点 ID |
| `dirs` | 可选，改默认文件夹：`videos` `voice` `samples` `sfx` `music` `output` `logs` |

## 图和视频

- `images[]`：`id`、`file`、`prompt`、`size`；有人脸的写 `"face": true`，并且不能写 `refs`。
- `refs{}`：镜头里能引用的图。`file`、`desc`（拼进提示词的描述）、`face`。
- `video`：`style`、`sound`、`limits` 是每镜共用的文字；`price_per_second` 用来报价。
- `shots[]`：`id`、`seconds`、`refs`（顺序就是图片1、图片2……）、`camera`、`composition`、`beats[]`，可选 `limits`。

## 剪辑

`cut[]` 按顺序拼接：

| 字段 | 说明 |
|---|---|
| `shot` 或 `file` | 用哪段视频 |
| `from`、`seconds` | 从第几秒开始，用多长 |
| `crop` | `{"zoom": 1.5, "x": 0.5, "y": 1}`，放大裁切。x、y 是取景位置，0 靠左/上，1 靠右/下 |
| `push` | `{"zoom": 1.14, "x": 0.46, "y": 0.34}`，慢慢推近，x、y 是目标点 |
| `fade_in`、`fade_out` | `{"seconds": 0.6, "color": "white"}` |
| `hold` | 最后一帧定格几秒 |
| `keep_color` | `true` 时不参与拉齐亮度，适合有意偏暗的特写 |

`grade`：全片目标亮度和彩度，默认 `{"luma": 114, "saturation": 20}`，写 `null` 关闭。

## 字幕和声音

- `lines[]`：一条台词同时管字幕和配音。`id`、`start`、`end`、`text`、`subtitle`（和 text 不同时才写，`\n` 换行）、`style`、`voice`（不写就只有字幕）。
- `captions[]`：只有字幕没有配音的文字，比如片名、下集预告。
- `style` 可选：`narration` `dialogue` `quiet` `title` `preview`。
- `voices{}`：每个角色的 `description`（声音描述）和 `sample_text`（样音台词）。
- `sfx_prompts[]`、`music_prompts[]`：要生成的音效和配乐。
- `audio.music`：`file`、`volume`、`fade_in`、`fade_out`。
- `audio.ambience[]`：循环铺底。`file`、`gain_db`，可选 `boost: {"between": [28, 35], "gain_db": 6}`。
- `audio.hits[]`：单个音效。`file`、`at`（秒）、`gain_db`。
