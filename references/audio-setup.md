# 本地配音、音效、配乐

三个都是开源模型，写作时查到的许可证都允许商用。正式商用前请自己再核对一次官方仓库。

| 用途 | 模型 | 许可证 | 环境 + 模型大小 | RTX 4060 8GB 实测 |
|---|---|---|---|---|
| 配音 | Qwen3-TTS 1.7B（VoiceDesign + Base） | Apache-2.0 | 5 + 9 GB | 十几句台词几分钟 |
| 音效 | MOSS-SoundEffect v2.0 | Apache-2.0 | 5 + 11 GB | 短音效 1.5 分钟，30 秒环境音 10 分钟 |
| 配乐 | ACE-Step 1.5（代码 MIT） | MIT | 6 + 11 GB | 96 秒音乐不到 1 分钟 |

只要配音，就只装第一个。没有独立显卡时，音效和配乐不建议本地跑。

安装前把大小和位置列给用户，同意后再下载。三套依赖互相冲突，要分开建环境。**路径用纯英文**，含中文的路径容易让 PyTorch 加载失败。下面以 Windows、Python 3.12 为例，`D:\ai` 换成用户选的位置。

## 配音

```powershell
python -m venv D:\ai\voice-env
D:\ai\voice-env\Scripts\python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu124
D:\ai\voice-env\Scripts\python -m pip install -U qwen-tts modelscope soundfile
D:\ai\voice-env\Scripts\modelscope download --model Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign --local_dir D:\ai\voice-models\Qwen3-TTS-12Hz-1.7B-VoiceDesign
D:\ai\voice-env\Scripts\modelscope download --model Qwen/Qwen3-TTS-12Hz-1.7B-Base --local_dir D:\ai\voice-models\Qwen3-TTS-12Hz-1.7B-Base
```

运行前设置 `VOICE_MODELS=D:\ai\voice-models`，再用 `D:\ai\voice-env\Scripts\python scripts\voice.py ...`。

不需要装 flash-attn，脚本用的是 PyTorch 自带的 sdpa。

## 音效

代码要从 GitHub 下载（`OpenMOSS/MOSS-TTS`，没有 git 就下 zip），再在 `moss_soundeffect_v2` 目录里安装：

```powershell
python -m venv D:\ai\sfx-env
D:\ai\sfx-env\Scripts\python -m pip install --extra-index-url https://download.pytorch.org/whl/cu128 -e ".[torch-cu128]"
D:\ai\sfx-env\Scripts\python -m pip install modelscope soundfile
D:\ai\sfx-env\Scripts\modelscope download --model openmoss/MOSS-SoundEffect-v2.0 --local_dir D:\ai\models\MOSS-SoundEffect-v2.0
```

运行前设置 `SFX_MODEL`。生成的声音普遍偏小，混音时用 `gain_db` 调大，常见是 +9 到 +22。

## 配乐

代码从 GitHub 下载（`ACE-Step/ACE-Step-1.5`）。官方的 `uv sync` 会去拉一个第三方个人仓库编译的 flash-attn 安装包，它只在 Python 3.11 下需要。用 Python 3.12 按下面装就不会碰到它：

```powershell
python -m pip install uv
python -m uv venv D:\ai\music-env --python 3.12
cd ACE-Step-1.5
python -m uv pip install --python D:\ai\music-env\Scripts\python.exe -e . -e .\acestep\third_parts\nano-vllm
D:\ai\music-env\Scripts\acestep-download --dir D:\ai\models\acestep
D:\ai\music-env\Scripts\acestep-download --dir D:\ai\models\acestep --skip-main --model acestep-5Hz-lm-0.6B
```

运行前设置 `ACESTEP_ROOT`（代码目录）和 `ACESTEP_CHECKPOINTS_DIR`（模型目录）。

## 国内网络

- PyTorch 官方源常断线。可以先从阿里云镜像装好 torch，再装其他依赖：`pip install -f https://mirrors.aliyun.com/pytorch-wheels/cu128/ "torch==2.9.0+cu128"`。uv 要加 `--no-sources`，否则仍会走官方源。
- 模型优先从 ModelScope 下载。
- PowerShell 脚本里不要设 `$ErrorActionPreference = 'Stop'`，pip 的普通提示会被当成错误而中断。

## 混音经验

- 台词放最前，配乐基础音量 0.4，有人说话时自动再压低。
- 环境音全程循环铺底。
- 你听不到声音，只能测响度和时间点。平衡得好不好，必须请用户听。
