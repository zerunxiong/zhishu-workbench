import json
import sys
import threading
import unittest
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub.cloud_sync import CloudSyncClient
from khub.secretary import (
    EmailImapFetcher,
    FeishuGroupClient,
    OneBotReadonlyBridge,
    WeChatMergedTextParser,
    export_ics,
    synthesize_context_schedule,
)


class CloudSecretaryTests(unittest.TestCase):
    def test_schedule_sunday_reschedule_and_prep_separation(self):
        # 2026-12-07 is Monday; "周天" MUST resolve to Sunday 2026-12-13 (not Monday 2026-12-07!)
        sun_res = synthesize_context_schedule(
            [{"speaker": "班长", "text": "周天上午10:00开全员组会，地点A302"}],
            ref_date=date(2026, 12, 7),
        )
        self.assertEqual(len(sun_res["events"]), 1)
        self.assertTrue(sun_res["events"][0]["start_at"].startswith("2026-12-13T10:00"))
        self.assertEqual(sun_res["events"][0]["location"], "A302")

        # Next week + reschedule + distinct prep deadline
        turns = [
            {"speaker": "导师", "text": "上午说周四14:00答辩"},
            {"speaker": "导师", "text": "下午改期周五09:30，并且要求周四18:00前把PPT上传群文件"},
        ]
        x = synthesize_context_schedule(turns, ref_date=date(2026, 12, 7))
        self.assertEqual(len(x["events"]), 1)
        self.assertEqual(x["events"][0]["start_at"], "2026-12-11T09:30:00")
        self.assertEqual(x["events"][0]["title"], "答辩")
        self.assertEqual(len(x["superseded_times"]), 1)
        self.assertEqual(x["superseded_times"][0]["start_at"], "2026-12-10T14:00:00")
        self.assertEqual(len(x["prep_tasks"]), 1)
        self.assertEqual(x["prep_tasks"][0]["due_at"], "2026-12-10T18:00:00")

    def test_ics_rfc5545_and_parsers(self):
        ics = export_ics(
            [
                {
                    "start_at": "2026-12-11T09:30:00",
                    "title": "项目答辩,第一场;重点",
                    "location": "主楼\\301",
                    "evidence_quote": "请提前到场\n带好材料" + ("测试长文本" * 20),
                }
            ]
        )
        self.assertIn("BEGIN:VCALENDAR", ics)
        self.assertIn("CALSCALE:GREGORIAN", ics)
        self.assertIn("DTSTAMP:", ics)
        self.assertIn("DTEND:20261211T103000", ics)
        self.assertIn(r"SUMMARY:项目答辩\,第一场\;重点", ics)
        self.assertIn(r"LOCATION:主楼\\301", ics)
        # RFC-5545 line folding: no line exceeds 75 UTF-8 bytes
        for ln in ics.strip("\r\n").split("\r\n"):
            self.assertLessEqual(len(ln.encode("utf-8")), 75)

        parsed_wc = WeChatMergedTextParser().parse("———— 张三的聊天记录 ————\n张三 10:00：你好\n补充第二行")
        self.assertEqual(len(parsed_wc), 2)
        self.assertEqual(parsed_wc[0]["speaker"], "张三")

        bridge = OneBotReadonlyBridge()
        self.assertTrue(bridge.readonly)
        bridge.guard_action("get_group_msg_history")
        with self.assertRaises(PermissionError):
            bridge.guard_action("send_group_msg")
        msgs = bridge.parse([{"user_id": 100, "time": 1796600000, "message": [{"type": "text", "data": {"text": "收到"}}]}])
        self.assertEqual(msgs[0]["text"], "收到")

    def test_feishu_and_imap_cleanup(self):
        fake_resp = MagicMock()
        fake_resp.__enter__.return_value.read.side_effect = [
            json.dumps({"tenant_access_token": "t-tok"}).encode("utf-8"),
            json.dumps({"data": {"items": [{"chat_id": "oc_1", "name": "课题组"}]}}).encode("utf-8"),
            json.dumps({"data": {"items": [{"message_id": "om_1", "create_time": "1700000", "sender": {"id": "ou_1"}, "body": {"content": '{"text":"周五开会"}'}}]}}).encode("utf-8"),
        ]
        client = FeishuGroupClient(app_id="cli_a", app_secret="sec_b")
        with patch("urllib.request.urlopen", return_value=fake_resp):
            chats = client.list_chats()
            msgs = client.list_messages("oc_1")
        self.assertEqual(chats[0]["chat_id"], "oc_1")
        self.assertEqual(msgs[0]["text"], "周五开会")
        ev = client.build_feishu_calendar_event({"title": "答辩", "start_at": "2026-12-11T09:30:00"})
        self.assertTrue(ev["start_time"]["timestamp"].isdigit())
        self.assertTrue(ev["end_time"]["timestamp"].isdigit())

        # IMAP always calls logout() even on exception inside fetch
        mock_imap = MagicMock()
        mock_imap.select.return_value = ("OK", [b"1"])
        mock_imap.uid.side_effect = [("OK", [b"10"]), RuntimeError("network drop")]
        fetcher = EmailImapFetcher("imap.example.com", "u", "p")
        with patch.object(fetcher, "_conn", return_value=mock_imap):
            with self.assertRaises(RuntimeError):
                fetcher.list_recent_threads()
        mock_imap.logout.assert_called_once()

    def test_cloud_sync_http_roundtrip_and_image_download(self):
        state = {"acked": [], "snapshot": None, "img_bytes": b"\x89PNG\r\n\x1a\nMOCKPNG"}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _auth_ok(self):
                return self.headers.get("Authorization") == "Bearer test-token-123"

            def do_GET(self):
                if not self._auth_ok():
                    self.send_response(401)
                    self.end_headers()
                    return
                if self.path == "/api/health":
                    body = json.dumps({"ok": True}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == "/api/pull":
                    items = [
                        {"id": "item-1", "kind": "image", "payload_text": "图1", "image_r2_key": "item-1.png", "image_url": "/api/asset/item-1.png", "source_app": "ios_shortcut"},
                        {"id": "item-2", "kind": "text", "payload_text": "fail-me", "image_r2_key": None, "image_url": None, "source_app": "pwa"},
                    ]
                    body = json.dumps({"ok": True, "items": items}).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == "/api/asset/item-1.png":
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.end_headers()
                    self.wfile.write(state["img_bytes"])

            def do_POST(self):
                if not self._auth_ok():
                    self.send_response(401)
                    self.end_headers()
                    return
                n = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(n).decode("utf-8"))
                if self.path == "/api/ack":
                    state["acked"].extend(data["ids"])
                    resp = {"ok": True, "acked": len(data["ids"])}
                elif self.path == "/api/sync/snapshot":
                    state["snapshot"] = data
                    resp = {"ok": True, "cards": len(data.get("cards", [])), "schedules": len(data.get("schedules", []))}
                else:
                    resp = {"ok": False}
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(resp).encode("utf-8"))

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}"
            cli = CloudSyncClient(url, "test-token-123")
            self.assertTrue(cli.health_check()["ok"])
            with TemporaryDirectory() as td:
                def handle(it):
                    if it["payload_text"] == "fail-me":
                        raise ValueError("local ingest error")
                    self.assertTrue(Path(it["local_image_path"]).is_file())
                    self.assertEqual(Path(it["local_image_path"]).read_bytes(), state["img_bytes"])
                    return {"saved": True}

                res = cli.sync_pending_with_handler(handle, download_dir=Path(td))
                self.assertEqual(res["pulled"], 2)
                self.assertEqual(res["succeeded"], 1)
                self.assertEqual(len(res["failed"]), 1)
                # Only item-1 was acked; item-2 stays un-acked on cloud
                self.assertEqual(state["acked"], ["item-1"])

            snap_res = cli.push_snapshot([{"record_id": "r1", "title": "测试"}], [{"id": "s1", "title": "答辩"}])
            self.assertEqual(snap_res["cards"], 1)
            self.assertEqual(state["snapshot"]["schedules"][0]["title"], "答辩")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
