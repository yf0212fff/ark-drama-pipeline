"""按配置里的 cut 和 lines 剪出带字幕、没有声音的成片。本地运行，不花钱。

  python cut.py episode.json            输出 output/<名字>_picture.mp4（不覆盖旧版）
  python cut.py episode.json --check    只检查时间轴

做的事：BT.601 转 BT.709、放大、轻微拉齐亮度和彩度（不动色相）、裁切、推近、闪白、片尾定格、烧字幕。
"""
import argparse
import re
import subprocess
import sys

from common import Episode, duration, ffmpeg, need, next_free

STYLES = {  # 名字: (字号比例, 颜色 BGR, 加粗, 对齐, 离边距离比例)
    "narration": (0.052, "00FFFFFF", 0, 2, 0.224),
    "dialogue": (0.054, "00B8E8FF", 1, 2, 0.224),
    "quiet": (0.046, "00B8E8FF", 1, 2, 0.224),
    "title": (0.046, "00FFFFFF", 1, 8, 0.089),
    "preview": (0.057, "00B8E8FF", 1, 2, 0.292),
    "label": (0.026, "60FFFFFF", 0, 9, 0.031),
}


def ts(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def make_ass(ep, w, h, total):
    font = ep.get("font", "Microsoft YaHei")
    head = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 2", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding"]
    for name, (size, color, bold, align, margin) in STYLES.items():
        head.append(f"Style: {name},{font},{round(size * w)},&H{color},&H{color},&H64000000,&H96000000,{bold},0,0,0,"
                    f"100,100,2,0,1,2.2,1.5,{align},{round(w * .08)},{round(w * .08)},{round(margin * h)},1")
    head += ["", "[Events]",
             "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    label = ep.get("ai_label", "本片由AI生成")
    rows = [(0, total, "label", label)] if label else []
    rows += [(x["start"], x["end"], x.get("style", "narration"), x.get("subtitle", x.get("text", "")))
             for x in ep.get("lines", []) + ep.get("captions", [])]
    for a, b, style, text in rows:
        if not text:
            continue
        if style not in STYLES:
            sys.exit(f"没有这种字幕样式：{style}。可用：{'、'.join(STYLES)}")
        text = text.replace("\n", "\\N").replace("{", "（").replace("}", "）")
        fade = "" if style == "label" else "{\\fad(250,250)}"
        head.append(f"Dialogue: 0,{ts(a)},{ts(b)},{style},,0,0,0,,{fade}{text}")
    return "\n".join(head) + "\n"


def measure(path, t):
    r = subprocess.run([need("ffmpeg"), "-v", "error", "-ss", str(t), "-i", str(path), "-frames:v", "6", "-vf",
                        "signalstats,metadata=print:file=-", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")

    def avg(key):
        v = [float(x) for x in re.findall(key + r"=([\d.]+)", r.stdout)]
        return sum(v) / len(v) if v else None
    return avg("YAVG"), avg("SATAVG")


def segment(i, c, src, w, h, fps, grade):
    f = f"[{i}:v]"
    if c.get("crop"):  # zoom 放大倍数；x、y 是取景位置，0 靠左/上，1 靠右/下
        z, x, y = c["crop"]["zoom"], c["crop"].get("x", 0.5), c["crop"].get("y", 0.5)
        f += f"crop=iw/{z}:ih/{z}:(iw-iw/{z})*{x}:(ih-ih/{z})*{y},"
    f += (f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos:"
          f"in_color_matrix=bt601:out_color_matrix=bt709,crop={w}:{h},setsar=1")
    if grade and not c.get("keep_color"):
        luma, sat = measure(src, c.get("from", 0) + c["seconds"] / 2)
        if luma and sat:
            b = max(-0.03, min(0.03, (grade["luma"] - luma) / 255))
            s = max(0.92, min(1.10, grade["saturation"] / sat))
            f += f",eq=brightness={b:.4f}:saturation={s:.3f}"
    if c.get("push"):  # 用代码慢慢推近，x、y 是推向画面的哪个位置
        z, x, y = c["push"].get("zoom", 1.14), c["push"].get("x", 0.5), c["push"].get("y", 0.38)
        n = max(1, int(c["seconds"] * fps))
        f += (f",zoompan=z='1+{z - 1:.4f}*on/{n}':d=1:s={w}x{h}:fps={fps}"
              f":x='iw*{x}-iw/zoom/2':y='ih*{y}-ih/zoom/2'")
    f += ",unsharp=5:5:0.4"
    if c.get("fade_in"):
        f += f",fade=t=in:st=0:d={c['fade_in']['seconds']}:color={c['fade_in'].get('color', 'black')}"
    hold = c.get("hold", 0)
    if hold:
        f += f",tpad=stop_mode=clone:stop_duration={hold}"
    if c.get("fade_out"):
        d = c["fade_out"]["seconds"]
        f += f",fade=t=out:st={c['seconds'] + hold - d}:d={d}:color={c['fade_out'].get('color', 'black')}"
    return f + f",format=yuv420p[v{i}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    ep = Episode(a.episode)
    w, h = ep.get("size", [1080, 1920])
    fps = ep.get("fps", 24)
    cuts = ep.get("cut", [])
    if not cuts:
        sys.exit("配置里没有 cut")

    t, args, parts, bad = 0.0, [], [], []
    for i, c in enumerate(cuts):
        src = ep.p(c["file"]) if c.get("file") else ep.videos / f"{c['shot']}.mp4"
        if not src.exists():
            bad.append(f"缺少视频 {src}")
            continue
        if c.get("from", 0) + c["seconds"] > duration(src) + 0.1:
            bad.append(f"{src.name} 只有 {duration(src):.1f} 秒，不够剪 {c.get('from', 0)}+{c['seconds']} 秒")
        print(f"{t:6.1f}s  {src.name}  {c['seconds']}s" + (f" + 定格 {c['hold']}s" if c.get("hold") else ""))
        t += c["seconds"] + c.get("hold", 0)
        args += ["-ss", c.get("from", 0), "-t", c["seconds"], "-i", src]
    for x in ep.get("lines", []) + ep.get("captions", []):
        if not 0 <= x["start"] < x["end"] <= t + 0.01:
            bad.append(f"字幕超出片长或时间颠倒：{x['start']}–{x['end']} {x.get('text', '')}")
        for row in x.get("subtitle", x.get("text", "")).split("\n"):
            if len(row) > 18:  # 竖屏一行大约放得下 20 个字，字幕不会自动换行
                print(f"提醒：这行字幕有 {len(row)} 个字，可能超出画面，用 \\n 换行：{row}")
    print(f"总长 {t:.1f} 秒")
    if bad:
        sys.exit("\n".join(bad))
    if a.check:
        return

    grade = ep.get("grade", {"luma": 114, "saturation": 20})
    k = 0
    for c in cuts:
        src = ep.p(c["file"]) if c.get("file") else ep.videos / f"{c['shot']}.mp4"
        parts.append(segment(k, c, src, w, h, fps, grade))
        k += 1
    ep.out.mkdir(parents=True, exist_ok=True)
    out = next_free(ep.out / f"{ep.get('name', 'episode')}_picture.mp4")
    ass = out.with_suffix(".ass")
    ass.write_text(make_ass(ep, w, h, t), encoding="utf-8-sig")
    # ass 滤镜对 Windows 盘符和特殊字符很挑剔，所以进到输出目录、用固定的英文文件名
    tmp = ep.out / "_subs.ass"
    tmp.write_bytes(ass.read_bytes())
    graph = ";".join(parts) + ";" + "".join(f"[v{i}]" for i in range(k)) + \
        f"concat=n={k}:v=1:a=0[cat];[cat]ass=_subs.ass[out]"
    ffmpeg([*args, "-filter_complex", graph, "-map", "[out]", "-c:v", "libx264", "-crf", "18", "-preset", "medium",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
            "-movflags", "+faststart", out.name], cwd=ep.out)
    tmp.unlink()
    print(f"已输出：{out}")


if __name__ == "__main__":
    main()
