"""用火山方舟 Seedream 生成配置里 images 列出的图。会花钱。

  python ark_image.py episode.json                 只看计划，不花钱
  python ark_image.py episode.json --yes           生成全部（已存在的跳过）
  python ark_image.py episode.json --only hero --yes

人物图不要写 refs：带了参考图就不再是“纯文生图原图”，Seedance 会拒收。
"""
import argparse
import base64
import sys

from common import ARK, ApiError, Episode, data_uri, explain, ffmpeg, log, request, sha256


def shrink(ep, src):
    """参考图压成长边 1536 的 JPEG。原图直接塞进请求体会有几十 MB，容易被服务器断开。"""
    out = ep.logs / "_refs" / f"{src.stem}.jpg"
    if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
        out.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg(["-i", src, "-vf", "scale='min(1536,iw)':'min(1536,ih)':force_original_aspect_ratio=decrease",
                "-q:v", "2", "-frames:v", "1", out])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--yes", action="store_true", help="确认花钱")
    a = ap.parse_args()
    ep = Episode(a.episode)
    model = ep.get("models", {}).get("image")
    if not model:
        sys.exit("配置里缺少 models.image")

    todo = []
    for im in ep.get("images", []):
        if a.only and im["id"] not in a.only:
            continue
        if ep.p(im["file"]).exists():
            print(f"跳过（已存在）：{im['file']}")
        else:
            todo.append(im)
    for im in todo:
        if im.get("face") and im.get("refs"):
            sys.exit(f"{im['id']} 标了 face 又带 refs：这样生成的人物图 Seedance 会拒收，请去掉 refs。")
        print(f"将生成 {im['id']} → {im['file']}（{im.get('size', '1440x2560')}，参考图 {len(im.get('refs', []))} 张）")
    if not todo:
        return
    if not a.yes:
        print(f"共 {len(todo)} 张。单价看方舟控制台。确认后加 --yes。")
        return

    for im in todo:
        body = {"model": model, "prompt": im["prompt"], "size": im.get("size", "1440x2560"),
                "response_format": "b64_json", "watermark": False}
        refs = [data_uri(shrink(ep, ep.p(r))) for r in im.get("refs", [])]
        if refs:
            body["image"] = refs if len(refs) > 1 else refs[0]
        base = {"id": im["id"], "model": model, "refs": im.get("refs", [])}
        try:
            res = request(f"{ARK}/images/generations", body)
        except ApiError as e:
            sys.exit(explain(e))
        except OSError as e:
            log(ep.logs / "images.jsonl", {**base, "error": type(e).__name__})
            sys.exit(f"{im['id']} 连接断开（{type(e).__name__}）。服务器可能已经出图并计费，所以不自动重试；"
                     "先对一下账单，再决定是否重跑。")
        out = ep.p(im["file"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base64.b64decode(res["data"][0]["b64_json"]))
        log(ep.logs / "images.jsonl", {**base, "file": im["file"], "sha256": sha256(out), "usage": res.get("usage")})
        print(f"已保存：{out}")


if __name__ == "__main__":
    main()
