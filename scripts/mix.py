"""把配音、配乐、环境音、音效混进成片。本地运行，不花钱。

  python mix.py episode.json output/xxx_picture.mp4

配乐在有人说话时自动压低。没有配乐或音效也能混，缺哪层就跳过哪层。
"""
import argparse
import sys
from pathlib import Path

from common import Episode, duration, ffmpeg, next_free


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("video")
    a = ap.parse_args()
    ep = Episode(a.episode)
    video = Path(a.video).resolve()
    total = duration(video)
    au = ep.get("audio", {})
    args, f, labels = ["-i", video], [], []
    n = 1

    def add(path, loop=False):
        nonlocal n
        if not path.exists():
            sys.exit(f"缺少音频：{path}")
        args.extend((["-stream_loop", "-1"] if loop else []) + ["-i", path])
        n += 1
        return n - 1

    voices = []
    for ln in ep.get("lines", []):
        if not ln.get("voice"):
            continue
        wav = ep.voice / f"{ln['id']}.wav"
        i = add(wav)
        d, win = duration(wav), ln["end"] - ln["start"]
        if d > win * 1.15:
            sys.exit(f"{ln['id']} 配音 {d:.1f} 秒，时间窗只有 {win:.1f} 秒：删几个字，或者放宽时间窗。")
        ms = round(ln["start"] * 1000)
        f.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,atempo={max(1, d / win):.3f},"
                 f"adelay={ms}|{ms}[l{i}]")
        voices.append(f"[l{i}]")
    if voices:
        f.append("".join(voices) + f"amix=inputs={len(voices)}:normalize=0:duration=longest,"
                 f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,apad,atrim=0:{total},asplit=2[vo][key]")
        labels.append("[vo]")

    mu = au.get("music")
    if mu:
        i = add(ep.music / mu["file"])
        f.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,volume={mu.get('volume', 0.4)},"
                 f"apad,atrim=0:{total},afade=t=in:d={mu.get('fade_in', 2)},"
                 f"afade=t=out:st={max(0, total - mu.get('fade_out', 4))}:d={mu.get('fade_out', 4)}[mu0]")
        if voices:
            f.append("[mu0][key]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=600[mu]")
            labels.append("[mu]")
        else:
            labels.append("[mu0]")
    elif voices:
        f.append("[key]anullsink")

    for x in au.get("ambience", []):
        i = add(ep.sfx / x["file"], loop=True)
        chain = f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total},volume={x.get('gain_db', 0)}dB"
        if x.get("boost"):
            s, e = x["boost"]["between"]
            chain += f",volume={x['boost']['gain_db']}dB:enable='between(t,{s},{e})'"
        f.append(chain + f"[x{i}]")
        labels.append(f"[x{i}]")
    for x in au.get("hits", []):
        i = add(ep.sfx / x["file"])
        ms = round(x["at"] * 1000)
        f.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,volume={x.get('gain_db', 0)}dB,"
                 f"adelay={ms}|{ms}[x{i}]")
        labels.append(f"[x{i}]")
    if not labels:
        sys.exit("没有任何声音可混：lines 里没有 voice，audio 里也是空的。")

    f.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0:duration=longest,apad,atrim=0:{total},"
             "loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[out]")
    out = next_free(ep.out / f"{ep.get('name', 'episode')}_final.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg([*args, "-filter_complex", ";".join(f), "-map", "0:v", "-map", "[out]", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-t", total, "-movflags", "+faststart", out])
    print(f"已输出：{out}")


if __name__ == "__main__":
    main()
