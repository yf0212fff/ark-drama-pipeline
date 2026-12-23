"""用 MOSS-SoundEffect v2.0 生成配置里 sfx_prompts 列出的环境音和音效。要用对应环境的 Python 运行。

  python sfx.py episode.json [--only 文件名.wav ...]

模型目录：环境变量 SFX_MODEL，或者配置里的 sfx_model。
显存 8GB 也能跑：模型先放内存，文本编码器和主体轮流进显卡，只是慢。
"""
import argparse
import os
import sys
import time

os.environ.setdefault("TORCHDYNAMO_DISABLE", "1")
import soundfile as sf  # noqa: E402
import torch  # noqa: E402
from moss_soundeffect_v2 import MossSoundEffectPipeline  # noqa: E402

from common import Episode  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--steps", type=int, default=25)
    a = ap.parse_args()
    ep = Episode(a.episode)
    todo = [x for x in ep.get("sfx_prompts", [])
            if (not a.only or x["file"] in a.only) and not (ep.sfx / x["file"]).exists()]
    if not todo:
        print("没有要生成的")
        return
    root = os.environ.get("SFX_MODEL") or ep.get("sfx_model")
    if not root:
        sys.exit("没有设置模型目录：环境变量 SFX_MODEL，或者配置里的 sfx_model")
    ep.sfx.mkdir(parents=True, exist_ok=True)
    pipe = MossSoundEffectPipeline.from_pretrained(root, torch_dtype=torch.bfloat16, device="cpu")
    pipe.engine.device = "cuda"
    pipe.engine.enable_cpu_offload()
    for x in todo:
        t = time.time()
        # 模型默认总按 30 秒算，短音效改成按 10 秒算，快好几倍
        audio = pipe(prompt=x["prompt"], seconds=x["seconds"], num_inference_steps=a.steps, cfg_scale=4.0,
                     seed=x.get("seed", 7), max_inference_seconds=10 if x["seconds"] <= 10 else 30)
        # 自带的 save_audio 依赖 torchcodec，在 Windows 上常缺运行库，所以用 soundfile
        sf.write(str(ep.sfx / x["file"]), audio[0].float().cpu().numpy().T, pipe.sample_rate)
        print(f"已生成 {x['file']}（用时 {time.time() - t:.0f} 秒）", flush=True)


if __name__ == "__main__":
    main()
