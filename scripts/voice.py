"""用 Qwen3-TTS 配音。要用装了 qwen-tts 的 Python 运行，安装见 references/audio-setup.md。

  python voice.py design episode.json     每个角色按文字描述生成一段样音，给人试听
  python voice.py speak episode.json      样音定稿后，以它为参考逐句生成台词

先设计、再克隆：样音定下来以后，后面每一集都参照同一段，角色声音才不会变。
样音是模型生成的，不要拿真人录音来克隆，除非声音的主人同意。
模型目录：环境变量 VOICE_MODELS，或者配置里的 voice_models。
"""
import os
import sys
from pathlib import Path

import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel

from common import Episode


def load(ep, name):
    root = os.environ.get("VOICE_MODELS") or ep.get("voice_models")
    if not root:
        sys.exit("没有设置模型目录：环境变量 VOICE_MODELS，或者配置里的 voice_models")
    cuda = torch.cuda.is_available()
    return Qwen3TTSModel.from_pretrained(str(Path(root) / name), device_map="cuda:0" if cuda else "cpu",
                                         dtype=torch.bfloat16 if cuda else torch.float32, attn_implementation="sdpa")


def design(ep):
    ep.samples.mkdir(parents=True, exist_ok=True)
    model = None
    for role, v in ep.get("voices", {}).items():
        out = ep.samples / f"{role}.wav"
        if out.exists():
            print(f"跳过（已存在）：{out.name}。要重做，先把它改名")
            continue
        model = model or load(ep, "Qwen3-TTS-12Hz-1.7B-VoiceDesign")
        wavs, sr = model.generate_voice_design(text=v["sample_text"], language="Chinese", instruct=v["description"])
        sf.write(out, wavs[0], sr)
        out.with_suffix(".txt").write_text(v["sample_text"], encoding="utf-8")
        print(f"已生成样音：{out}（{len(wavs[0]) / sr:.1f} 秒）")


def speak(ep):
    ep.voice.mkdir(parents=True, exist_ok=True)
    model, prompts = None, {}
    for ln in ep.get("lines", []):
        role = ln.get("voice")
        out = ep.voice / f"{ln['id']}.wav" if role else None
        if not role or out.exists():
            continue
        ref = ep.samples / f"{role}.wav"
        if not ref.exists():
            sys.exit(f"缺少样音 {ref}，先运行 design")
        model = model or load(ep, "Qwen3-TTS-12Hz-1.7B-Base")
        if role not in prompts:
            prompts[role] = model.create_voice_clone_prompt(
                ref_audio=str(ref), ref_text=ref.with_suffix(".txt").read_text(encoding="utf-8"),
                x_vector_only_mode=False)
        wavs, sr = model.generate_voice_clone(text=ln["text"], language="Chinese", voice_clone_prompt=prompts[role])
        sf.write(out, wavs[0], sr)
        d, win = len(wavs[0]) / sr, ln["end"] - ln["start"]
        note = "" if d <= win else "，混音时会略微加速" if d <= win * 1.15 else "，太长：要删字或放宽时间窗"
        print(f"{ln['id']} {role} {d:.1f}s / {win:.1f}s{note}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("design", "speak"):
        sys.exit(__doc__)
    {"design": design, "speak": speak}[sys.argv[1]](Episode(sys.argv[2]))
