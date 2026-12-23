"""把视频抽帧拼成一张图，给只能看图的 agent 检查。

  python frames.py 视频.mp4 [更多视频] --out sheet.png [--fps 1] [--at 3.5 7 12]

每个视频一行；--at 只取指定的几秒，适合检查切点和字幕位置。
"""
import argparse
import math
import tempfile
from pathlib import Path

from common import duration, ffmpeg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--fps", type=float, default=1)
    ap.add_argument("--at", type=float, nargs="*")
    ap.add_argument("--width", type=int, default=200)
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    cols = len(a.at) if a.at else min(16, max(math.ceil(duration(v) * a.fps) for v in a.videos))
    with tempfile.TemporaryDirectory() as tmp:
        rows = []
        for i, v in enumerate(a.videos):
            row = Path(tmp) / f"r{i}.png"
            tile = f"scale={a.width}:-2,tile={cols}x1:padding=3:color=0x1e1e1e"
            if a.at:
                ins = [x for t in a.at for x in ("-ss", t, "-t", 0.2, "-i", v)]
                pre = "".join(f"[{k}:v]trim=end_frame=1,setpts={k}/TB[f{k}];" for k in range(cols))
                ffmpeg([*ins, "-filter_complex", pre + "".join(f"[f{k}]" for k in range(cols)) +
                        f"concat=n={cols}:v=1:a=0,{tile}", "-frames:v", "1", row])
            else:
                rowsn = math.ceil(duration(v) * a.fps / cols)
                ffmpeg(["-i", v, "-vf", f"fps={a.fps},scale={a.width}:-2,tile={cols}x{rowsn}:padding=3:color=0x1e1e1e",
                        "-frames:v", "1", row])
            rows.append(row)
        if len(rows) == 1:
            out.write_bytes(rows[0].read_bytes())
        else:
            ffmpeg([x for r in rows for x in ("-i", r)] +
                   ["-filter_complex", "".join(f"[{i}:v]" for i in range(len(rows))) + f"vstack=inputs={len(rows)}", out])
    print(f"已输出：{out}")


if __name__ == "__main__":
    main()
