"""用 Seedance 参考图模式逐镜生成视频。会花钱。

  python ark_video.py run episode.json                    写出提示词、检查、报价，不花钱
  python ark_video.py run episode.json --only 02 --yes    提交第 02 镜
  python ark_video.py run episode.json --yes              提交剩下的全部（已有视频的跳过）
  python ark_video.py run episode.json --only 02 --redo --yes   重拍（旧视频改名保留）
  python ark_video.py list                                查最近的任务（只读）
  python ark_video.py attach episode.json 02 <任务ID>      把已建成的任务接回来，等它完成并下载
  python ark_video.py clear episode.json 02               确认任务没建成后，解除锁定

提交只发一次、从不自动重试，因为重新提交就是再付一次钱。提交时断线会锁住这一镜，
要先用 list 查清楚任务有没有建成。任务建好后中断了也不要紧，重新 run 会接着等，不会重复提交。
"""
import argparse
import json
import sys
import time
import urllib.request

from common import ARK, ApiError, Episode, api_key, data_uri, explain, log, read_log, request, sha256

TASKS = f"{ARK}/contents/generations/tasks"
TRUST_DAYS = 30


def build_prompt(ep, shot):
    v, refs = ep.get("video", {}), ep.get("refs", {})
    ref_line = "；".join(f"图片{i} 是{refs[r]['desc']}" for i, r in enumerate(shot["refs"], 1))
    parts = [
        f"【参考图】{ref_line}。人物长相、发型、服装必须和参考图完全一致。",
        f"【画风】{v['style']}",
        f"【镜头】整段 {shot['seconds']} 秒，{shot['camera']}",
        f"【构图】{shot['composition']}",
        "【逐秒】\n" + "\n".join(shot["beats"]),
        f"【声音】{v['sound']}",
        f"【约束】{shot.get('limits') or v['limits']}",
    ]
    return "\n".join(parts)


def trust_problems(ep, names):
    """带人脸的参考图必须是：本工具生成、没带参考图、没改过、30 天以内。提交前查，省得白跑。"""
    made = {r["sha256"]: r for r in read_log(ep.logs / "images.jsonl") if r.get("sha256")}
    out = []
    for n in names:
        ref = ep.get("refs", {})[n]
        f = ep.p(ref["file"])
        if not f.exists():
            out.append(f"{n}：文件不存在 {f}")
            continue
        if not ref.get("face"):
            continue
        rec = made.get(sha256(f))
        if not rec:
            out.append(f"{n}：生成记录里没有这张图，或者图被改过（裁切、压缩、转存都算）")
        elif rec.get("refs"):
            out.append(f"{n}：生成时带了参考图，不是纯文生图")
        else:
            days = (time.time() - rec["ts"]) / 86400
            if days > TRUST_DAYS:
                out.append(f"{n}：已生成 {days:.0f} 天，超过 {TRUST_DAYS} 天信任期")
            elif days > TRUST_DAYS - 5:
                print(f"提醒：{n} 的信任期还剩 {TRUST_DAYS - days:.0f} 天")
    return out


class State:
    def __init__(self, ep):
        self.path = ep.logs / "video_state.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def set(self, shot, value):
        self.data.pop(shot, None) if value is None else self.data.__setitem__(shot, value)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")


def wait_and_save(ep, state, shot, task):
    start = time.time()
    while True:
        try:
            q = request(f"{TASKS}/{task}", timeout=60)
        except ApiError as e:
            sys.exit(explain(e))
        except OSError:
            q = {}  # 查询断线不要紧，接着查
        if q.get("status") in ("succeeded", "failed", "expired", "cancelled"):
            break
        if time.time() - start > 2400:
            sys.exit(f"第 {shot} 镜等了 40 分钟还没好。任务 {task} 已记下，稍后重新 run 会接着等。")
        time.sleep(15)
    log(ep.logs / "videos.jsonl", {"event": q["status"], "shot": shot, "task": task,
                                   "usage": q.get("usage"), "error": q.get("error")})
    if q["status"] != "succeeded":
        state.set(shot, None)
        sys.exit(f"第 {shot} 镜 {q['status']}：{explain(json.dumps(q.get('error'), ensure_ascii=False))}")
    out = ep.videos / f"{shot}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part")
    for _ in range(5):
        try:
            urllib.request.urlretrieve(q["content"]["video_url"], part)
            break
        except OSError:
            time.sleep(10)
    else:
        sys.exit(f"第 {shot} 镜下载失败。链接 24 小时内有效，重新 run 会再下载，不会重复扣费。")
    part.replace(out)
    state.set(shot, None)
    print(f"已保存：{out}", flush=True)


def submit(ep, state, shot, prompt):
    v = ep.get("video", {})
    refs = ep.get("refs", {})
    body = {
        "model": ep.get("models", {})["video"],
        "content": [{"type": "text", "text": prompt}] + [
            {"type": "image_url", "image_url": {"url": data_uri(ep.p(refs[r]["file"]))}, "role": "reference_image"}
            for r in shot["refs"]],
        "resolution": v.get("resolution", "720p"), "ratio": v.get("ratio", "9:16"),
        "duration": shot["seconds"], "generate_audio": False, "watermark": False,
    }
    api_key()
    state.set(shot["id"], {"status": "submitting"})
    try:
        task = request(TASKS, body)["id"]
    except ApiError as e:
        if e.status < 500:
            state.set(shot["id"], None)  # 明确被拒，没有建任务，也不扣费
        sys.exit(f"第 {shot['id']} 镜提交失败。{explain(e)}")
    except OSError as e:
        sys.exit(f"第 {shot['id']} 镜提交时断线（{type(e).__name__}），不知道任务建成没有，已锁定。\n"
                 "先运行 list 查一下：建成了用 attach 接回来，没建成用 clear 解锁后重跑。")
    state.set(shot["id"], {"status": "submitted", "task": task})
    log(ep.logs / "videos.jsonl", {"event": "submit", "shot": shot["id"], "task": task, "seconds": shot["seconds"]})
    print(f"第 {shot['id']} 镜已提交：{task}", flush=True)
    return task


def run(a):
    ep = Episode(a.episode)
    state = State(ep)
    model = ep.get("models", {}).get("video", "")
    longest = 30 if "2-5" in model else 15
    todo = []
    for s in ep.get("shots", []):
        if a.only and s["id"] not in a.only:
            continue
        if not 4 <= s["seconds"] <= longest:
            sys.exit(f"第 {s['id']} 镜 {s['seconds']} 秒，这个模型只接受 4–{longest} 秒")
        if not 1 <= len(s["refs"]) <= 9:
            sys.exit(f"第 {s['id']} 镜参考图要 1–9 张")
        prompt = build_prompt(ep, s)
        pf = ep.logs / "prompts" / f"{s['id']}.txt"
        pf.parent.mkdir(parents=True, exist_ok=True)
        pf.write_text(prompt, encoding="utf-8")
        if (ep.videos / f"{s['id']}.mp4").exists() and not a.redo:
            print(f"跳过（已有视频）：{s['id']}")
            continue
        todo.append((s, prompt))
    if not todo:
        return

    names = sorted({r for s, _ in todo for r in s["refs"]})
    missing = [n for n in names if n not in ep.get("refs", {})]
    if missing:
        sys.exit("镜头里用到但 refs 没定义：" + "、".join(missing))
    problems = trust_problems(ep, names)
    for p in problems:
        print("参考图问题 ·", p)

    new = [s for s, _ in todo if state.data.get(s["id"], {}).get("status") != "submitted"]
    sec = sum(s["seconds"] for s in new)
    price = ep.get("video", {}).get("price_per_second")
    cost = f"，约 ¥{sec * price:.0f}（按配置单价估算，以账单为准）" if price else "（配置里没写单价）"
    print(f"要新提交 {len(new)} 镜、{sec} 秒{cost}。提示词在 {ep.logs / 'prompts'}")
    if not a.yes:
        print("这是预览，没有花钱。确认后加 --yes。")
        return
    if problems and not a.skip_trust_check:
        sys.exit("参考图有问题，没有提交。确实要试，加 --skip-trust-check。")

    for s, prompt in todo:
        st = state.data.get(s["id"], {})
        if st.get("status") == "submitting":
            sys.exit(f"第 {s['id']} 镜上次提交断线、结果不明，已锁定。先用 list 查清楚，再 attach 或 clear。")
        old = ep.videos / f"{s['id']}.mp4"
        if st.get("status") == "submitted":
            task = st["task"]
            print(f"第 {s['id']} 镜接着等上次的任务 {task}", flush=True)
        else:
            task = submit(ep, state, s, prompt)
        if old.exists():
            n = 1
            while (ep.videos / f"{s['id']}_old{n}.mp4").exists():
                n += 1
            old.rename(ep.videos / f"{s['id']}_old{n}.mp4")
        wait_and_save(ep, state, s["id"], task)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("episode")
    r.add_argument("--only", nargs="*")
    r.add_argument("--redo", action="store_true")
    r.add_argument("--yes", action="store_true", help="确认花钱")
    r.add_argument("--skip-trust-check", action="store_true")
    sub.add_parser("list")
    t = sub.add_parser("attach")
    t.add_argument("episode"), t.add_argument("shot"), t.add_argument("task")
    c = sub.add_parser("clear")
    c.add_argument("episode"), c.add_argument("shot")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a)
    elif a.cmd == "list":
        try:
            res = request(f"{TASKS}?page_num=1&page_size=20", timeout=60)
        except ApiError as e:
            sys.exit(explain(e))
        for x in res.get("items", []):
            when = time.strftime("%m-%d %H:%M", time.localtime(x.get("created_at", 0)))
            print(x.get("id"), when, x.get("status"), f"{x.get('duration')}秒")
        print("共", res.get("total"), "个")
    else:
        ep = Episode(a.episode)
        state = State(ep)
        if a.cmd == "clear":
            state.set(a.shot, None)
            print(f"已解锁 {a.shot}")
        else:
            state.set(a.shot, {"status": "submitted", "task": a.task})
            wait_and_save(ep, state, a.shot, a.task)


if __name__ == "__main__":
    main()
