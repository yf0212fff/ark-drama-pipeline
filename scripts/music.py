"""用 ACE-Step 1.5 生成配置里 music_prompts 列出的纯音乐。要用对应环境的 Python 运行。

  python music.py episode.json

环境变量：ACESTEP_ROOT（代码目录）、ACESTEP_CHECKPOINTS_DIR（模型目录）。
"""
import os
import shutil
import sys
import time
from pathlib import Path

os.environ.setdefault("TORCHDYNAMO_DISABLE", "1")
ROOT, CKPT = os.environ.get("ACESTEP_ROOT"), os.environ.get("ACESTEP_CHECKPOINTS_DIR")
if not ROOT or not CKPT:
    sys.exit("先设置环境变量 ACESTEP_ROOT 和 ACESTEP_CHECKPOINTS_DIR，见 references/audio-setup.md")

from acestep.handler import AceStepHandler  # noqa: E402
from acestep.inference import GenerationConfig, GenerationParams, generate_music  # noqa: E402
from acestep.llm_inference import LLMHandler  # noqa: E402

from common import Episode  # noqa: E402


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    ep = Episode(sys.argv[1])
    todo = [x for x in ep.get("music_prompts", []) if not (ep.music / x["file"]).exists()]
    if not todo:
        print("没有要生成的")
        return
    dit, lm = AceStepHandler(), LLMHandler()
    for msg, ok in (
        dit.initialize_service(project_root=ROOT, config_path="acestep-v15-turbo", device="cuda", offload_to_cpu=True),
        lm.initialize(checkpoint_dir=CKPT, lm_model_path="acestep-5Hz-lm-0.6B", backend="pt", device="cuda",
                      offload_to_cpu=True)):
        if not ok:
            sys.exit(msg)
    ep.music.mkdir(parents=True, exist_ok=True)
    tmp = ep.music / "_tmp"
    for x in todo:
        t = time.time()
        params = GenerationParams(task_type="text2music", caption=x["prompt"], lyrics="[Instrumental]",
                                  instrumental=True, duration=x["seconds"], bpm=x.get("bpm"),
                                  keyscale=x.get("key", ""))
        res = generate_music(dit, lm, params, GenerationConfig(batch_size=1, audio_format="wav"), save_dir=str(tmp))
        if not res.success:
            print(f"{x['file']} 失败：{res.error}")
            continue
        shutil.move(str(Path(res.audios[0]["path"])), ep.music / x["file"])
        print(f"已生成 {x['file']}（用时 {time.time() - t:.0f} 秒）", flush=True)
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
