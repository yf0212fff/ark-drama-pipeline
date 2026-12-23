"""模拟接口，不联网、不花钱。重点验证：任何情况下都不会重复提交。"""
import contextlib
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import ark_video  # noqa: E402
from common import ApiError, Episode, log, sha256  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "hero.png").write_bytes(b"fake image")
        cfg = {
            "models": {"video": "doubao-seedance-2-0-mini-x"},
            "refs": {"hero": {"file": "hero.png", "face": True, "desc": "主角"}},
            "video": {"style": "s", "sound": "s", "limits": "l", "price_per_second": 0.5},
            "shots": [{"id": i, "seconds": 5, "refs": ["hero"], "camera": "c", "composition": "c", "beats": ["b"]}
                      for i in ("01", "02")]}
        self.cfg = self.root / "episode.json"
        self.cfg.write_text(json.dumps(cfg), encoding="utf-8")
        self.ep = Episode(self.cfg)
        self.record()
        self.posts = 0
        self.on_post = None
        for p in (mock.patch.object(ark_video, "request", self.fake), mock.patch.object(ark_video, "api_key"),
                  mock.patch.object(ark_video.time, "sleep"),
                  mock.patch.object(ark_video.urllib.request, "urlretrieve",
                                    lambda url, to: Path(to).write_bytes(b"video"))):
            p.start()
            self.addCleanup(p.stop)

    def record(self, refs=(), age_days=0):
        path = self.ep.logs / "images.jsonl"
        path.unlink(missing_ok=True)
        log(path, {"file": "hero.png", "sha256": sha256(self.root / "hero.png"), "refs": list(refs),
                   "ts": int(time.time() - age_days * 86400)})

    def fake(self, url, body=None, timeout=0):
        if body is None:
            return {"status": "succeeded", "content": {"video_url": "http://x"}}
        self.posts += 1
        if self.on_post:
            raise self.on_post
        return {"id": f"task{self.posts}"}

    def run_cli(self, **kw):
        a = SimpleNamespace(**{"episode": self.cfg, "only": None, "redo": False, "yes": True,
                               "skip_trust_check": False, **kw})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            ark_video.run(a)
        return out.getvalue()

    def state(self):
        return json.loads((self.ep.logs / "video_state.json").read_text(encoding="utf-8"))

    def test_preview_does_not_submit(self):
        out = self.run_cli(yes=False)
        self.assertEqual(self.posts, 0)
        self.assertIn("2 镜、10 秒，约 ¥5", out)

    def test_run_then_rerun_submits_once(self):
        self.run_cli()
        self.run_cli()
        self.assertEqual(self.posts, 2)
        self.assertTrue((self.ep.videos / "01.mp4").exists())

    def test_disconnect_locks_shot(self):
        self.on_post = ConnectionResetError()
        with self.assertRaises(SystemExit):
            self.run_cli()
        self.on_post = None
        with self.assertRaises(SystemExit) as e:
            self.run_cli()
        self.assertIn("已锁定", str(e.exception))
        self.assertEqual(self.posts, 1)

    def test_rejection_unlocks_shot(self):
        self.on_post = ApiError(400, "PrivacyInformation")
        with self.assertRaises(SystemExit):
            self.run_cli()
        self.assertEqual(self.state(), {})

    def test_interrupted_task_is_resumed(self):
        ark_video.State(self.ep).set("01", {"status": "submitted", "task": "old"})
        self.run_cli(only=["01"])
        self.assertEqual(self.posts, 0)
        self.assertTrue((self.ep.videos / "01.mp4").exists())

    def test_redo_keeps_old_video(self):
        self.run_cli(only=["01"])
        self.run_cli(only=["01"], redo=True)
        self.assertEqual(self.posts, 2)
        self.assertTrue((self.ep.videos / "01_old1.mp4").exists())

    def test_untrusted_faces_are_stopped(self):
        for label, change in {
            "带参考图": lambda: self.record(refs=["x.png"]),
            "超过30天": lambda: self.record(age_days=31),
            "改过": lambda: (self.record(), (self.root / "hero.png").write_bytes(b"edited")),
        }.items():
            with self.subTest(label):
                change()
                with self.assertRaises(SystemExit):
                    self.run_cli()
        self.assertEqual(self.posts, 0)


if __name__ == "__main__":
    unittest.main()
