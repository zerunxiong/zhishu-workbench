import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import cv2
import numpy as np
from PIL import Image

from khub import media_frames as media
from khub.schema import Segment


def write_scenes(path):
    code = np.full((240, 320, 3), 32, np.uint8)
    for row, line in enumerate(["def draw(x):", "    if x > 2:", "        return x", "    return 0"]):
        cv2.putText(code, line, (8, 40 + row * 32), 0, 0.65, (220, 235, 150), 2)
    chart = np.full_like(code, 245)
    for x in range(20, 300, 30):
        cv2.rectangle(chart, (x, 210 - x // 2), (x + 16, 210), (160, 80, 10), -1)
    diagram = np.full_like(code, 240)
    for x, y in [(160, 45), (50, 180), (265, 180)]:
        cv2.line(diagram, (160, 120), (x, y), (30, 30, 30), 4)
        cv2.circle(diagram, (x, y), 34, (60, 90, 120), -1)
    duplicate = code.copy()
    duplicate[5:8, 5:8] = 180
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 4, (320, 240))
    assert writer.isOpened()
    try:
        for scene in [code, duplicate, cv2.GaussianBlur(code, (61, 61), 20), chart, diagram]:
            for _ in range(16):
                writer.write(scene)
    finally:
        writer.release()


class MediaFramesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "vault" / "assets"

    def test_video(self):
        video = self.root.parents[1] / "sample.mp4"
        write_scenes(video)
        frames = media.extract_video_keyframes(
            video, "note", target_timestamps=[2.5, 10], assets_root=self.root
        )
        self.assertEqual([int(f["ts"]) // 4 for f in frames], [0, 3, 4])
        self.assertEqual(frames[0]["ts"], 2.5)
        with patch.dict("sys.modules", {"av": None}):
            fallback = media.extract_video_keyframes(video, "cv2", max_frames=2, assets_root=self.root)
        self.assertEqual(len(fallback), 2)
        video.unlink()
        for index, frame in enumerate(frames, 1):
            self.assertEqual(frame["index"], index)
            self.assertGreater(frame["sharpness"], 12)
            self.assertNotIn("\\", frame["rel_vault_path"])
            path = media.resolve_vault_asset_path("note", frame["filename"], assets_root=self.root)
            self.assertEqual(path, self.root / "note" / frame["filename"])
            with Image.open(path) as image:
                image.verify()
        md = media.inject_frames_into_transcript_md([Segment(0, 3, "开场"), dict(start=7, text="后文")], frames)
        embed = f"![[00:02] 关键画面](../{frames[0]['rel_vault_path']})"
        self.assertIn(embed, md)
        self.assertLess(md.index("开场"), md.index(embed))
        self.assertLess(md.index(embed), md.index("后文"))

    def test_images_referer_and_ssrf_guard(self):
        original = self.root.parents[1] / "local.png"
        Image.new("RGB", (200, 100), "blue").save(original)
        raw_bytes = original.read_bytes()

        def _fake_dns(host, *args, **kwargs):
            if host in ("mmbiz.qpic.cn", "sns-img-qc.xhscdn.com"):
                return [(media.socket.AF_INET, media.socket.SOCK_STREAM, 6, "", ("183.3.226.35", 0))]
            raise OSError(f"unexpected DNS lookup: {host}")

        with patch.object(media.socket, "getaddrinfo", side_effect=_fake_dns), patch.object(
            media, "urlopen", side_effect=[io.BytesIO(raw_bytes), io.BytesIO(raw_bytes)]
        ) as get, patch.object(media.features, "check", return_value=False):
            items = media.persist_record_images(
                [
                    str(original),
                    "https://mmbiz.qpic.cn/abc",
                    "https://sns-img-qc.xhscdn.com/xyz",
                    "http://127.0.0.1:8080/secret.png",
                    "http://169.254.169.254/latest/meta-data",
                    "file:///etc/passwd",
                    "javascript:alert(1)",
                ],
                "note",
                max_width=100,
                assets_root=self.root,
            )
        # Only the 2 safe public HTTPS URLs hit urlopen; private/loopback/scheme URLs are blocked.
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].args[0].get_header("Referer"), "https://mp.weixin.qq.com/")
        self.assertEqual(get.call_args_list[1].args[0].get_header("Referer"), "https://www.xiaohongshu.com/")
        original.unlink()
        self.assertEqual(len(items), 3)
        for i, item in enumerate(items, 1):
            name = f"img_{i:02}.jpg"
            self.assertEqual(item["api_url"], f"/api/assets/note/{name}")
            self.assertEqual(item["rel_vault_path"], f"assets/note/{name}")
            with Image.open(item["abs_path"]) as image:
                self.assertEqual(image.size, (100, 50))
            self.assertIn(f"![配图 {i}](../assets/note/{name})", media.build_rich_markdown_gallery([], items))

    def test_asset_paths(self):
        folder = media.safe_asset_dir("../../outside", assets_root=self.root)
        self.assertEqual(folder.parent, self.root)
        for bad in ["../etc/passwd", "../other/img_01.jpg", r"..\outside.jpg", "C:foo.jpg", "CON.jpg"]:
            self.assertIsNone(media.resolve_vault_asset_path("note", bad, assets_root=self.root))
        self.assertIsNone(media.resolve_vault_asset_path("../note", "img_01.jpg", assets_root=self.root))


if __name__ == "__main__":
    unittest.main()
