"""各脚本共用：读配置、解析路径、取 key、发请求、记日志。只用标准库。"""
import base64
import hashlib
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ARK = "https://ark.cn-beijing.volces.com/api/v3"

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


class Episode:
    """一集的配置。配置里的相对路径都以配置文件所在文件夹为准。"""

    def __init__(self, path):
        self.path = Path(path).resolve()
        if not self.path.exists():
            sys.exit(f"找不到配置文件：{self.path}")
        self.cfg = json.loads(self.path.read_text(encoding="utf-8-sig"))
        self.root = self.path.parent
        dirs = self.cfg.get("dirs", {})
        self.videos = self.p(dirs.get("videos", "videos"))
        self.voice = self.p(dirs.get("voice", "voice"))
        self.samples = self.p(dirs.get("samples", "voice/samples"))
        self.sfx = self.p(dirs.get("sfx", "sfx"))
        self.music = self.p(dirs.get("music", "music"))
        self.out = self.p(dirs.get("output", "output"))
        self.logs = self.p(dirs.get("logs", "logs"))

    def p(self, value):
        q = Path(value)
        return q if q.is_absolute() else self.root / q

    def get(self, key, default=None):
        return self.cfg.get(key, default)


def api_key():
    """只从环境变量读取，从不打印。Windows 上顺带读用户环境变量，免得改完还要重启终端。"""
    key = os.environ.get("ARK_API_KEY")
    if not key and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = winreg.QueryValueEx(k, "ARK_API_KEY")[0]
        except OSError:
            key = None
    if not key:
        sys.exit("没有找到环境变量 ARK_API_KEY。请自己在系统里设置，不要发到聊天里。")
    if not key.isascii():
        sys.exit("ARK_API_KEY 含有中文，多半是把示例占位文字原样存进去了。")
    return key.strip()


class ApiError(Exception):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}：{body}")
        self.status, self.body = status, body


def request(url, body=None, timeout=300):
    """发一次请求，不重试。HTTP 错误抛 ApiError，断线抛 OSError，由调用方决定怎么办。"""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url, data=data, method="POST" if data else "GET",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key()}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ApiError(e.code, e.read().decode("utf-8", "replace")) from None


def explain(err):
    """把常见接口错误翻译成下一步该做什么。"""
    tips = {
        "ModelNotOpen": "模型还没开通：到方舟控制台的“开通管理”里开通。",
        "InvalidEndpointOrModel": "模型 ID 不对：要用全小写、带日期的 Model ID，不是页面上的显示名称。",
        "AccessDenied": "这个 key 没有权限：检查 key 的模型范围，以及 key 和模型是否在同一个项目。",
        "PrivacyInformation": "人脸审核没过：人物图必须是 Seedream 5.0 纯文生图原图，见 references/ark-rules.md。",
        "Overdue": "账户欠费：停下来，不要自动充值。",
    }
    text = str(err)
    return text + "".join(f"\n→ {tip}" for k, tip in tips.items() if k in text)


def data_uri(path):
    path = Path(path)
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def log(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "ts": int(time.time()), **record}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_log(path):
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def next_free(path):
    """文件已存在就换成 _v2、_v3……，从不覆盖。"""
    path = Path(path)
    if not path.exists():
        return path
    n = 2
    while path.with_name(f"{path.stem}_v{n}{path.suffix}").exists():
        n += 1
    return path.with_name(f"{path.stem}_v{n}{path.suffix}")


def need(tool):
    found = shutil.which(tool)
    if not found:
        sys.exit(f"找不到 {tool}。请先安装 ffmpeg（自带 ffprobe）并重开终端。")
    return found


def ffmpeg(args, cwd=None):
    r = subprocess.run([need("ffmpeg"), "-v", "error", "-y", *map(str, args)], cwd=cwd)
    if r.returncode:
        sys.exit("ffmpeg 执行失败，错误见上。")


def duration(path):
    r = subprocess.run([need("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)
