# -*- coding: utf-8 -*-
"""商业级桌面动态端口握手、X-Zhishu-Token 恒定时序鉴权、局域网开关与优雅退出回归测试。"""
import json
import os
import sys
import threading
import time
import unittest
import unittest.mock
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config, server


class CommercialPortHandshakeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        td = Path(self._tmp.name)
        self.td = td

        self._saved_cfg = {
            "DATA_DIR": config.DATA_DIR,
            "DB_PATH": config.DB_PATH,
            "SETTINGS_PATH": config.SETTINGS_PATH,
            "MEDIA_DIR": config.MEDIA_DIR,
            "INBOX_DIR": config.INBOX_DIR,
            "INBOX_DONE_DIR": config.INBOX_DONE_DIR,
            "INBOX_FAILED_DIR": config.INBOX_FAILED_DIR,
            "VAULT_DIR": config.VAULT_DIR,
            "VAULT_ASSETS_DIR": config.VAULT_ASSETS_DIR,
            "DOCS_DIR": config.DOCS_DIR,
            "TOPICS_DIR": config.TOPICS_DIR,
            "DELIVERABLES_DIR": config.DELIVERABLES_DIR,
            "BACKUPS_DIR": config.BACKUPS_DIR,
            "BILI_BROWSER_DIR": config.BILI_BROWSER_DIR,
            "SOCIAL_BROWSER_DIR": config.SOCIAL_BROWSER_DIR,
            "X_BROWSER_DIR": config.X_BROWSER_DIR,
            "FB_BROWSER_DIR": config.FB_BROWSER_DIR,
            "ZHIHU_BROWSER_DIR": config.ZHIHU_BROWSER_DIR,
            "APP_WINDOW_DIR": config.APP_WINDOW_DIR,
            "LOG_PATH": config.LOG_PATH,
            "LEGACY_MKB_DB": config.LEGACY_MKB_DB,
            "LEGACY_MKB_SETTINGS": config.LEGACY_MKB_SETTINGS,
            "LEGACY_DY_SETTINGS": config.LEGACY_DY_SETTINGS,
        }
        config.DATA_DIR = td
        config.DB_PATH = td / "khub.db"
        config.SETTINGS_PATH = td / "settings.json"
        config.MEDIA_DIR = td / "media"
        config.INBOX_DIR = td / "inbox"
        config.INBOX_DONE_DIR = td / "inbox" / "done"
        config.INBOX_FAILED_DIR = td / "inbox" / "failed"
        config.VAULT_DIR = td / "vault"
        config.VAULT_ASSETS_DIR = td / "vault" / "assets"
        config.DOCS_DIR = td / "vault" / "docs"
        config.TOPICS_DIR = td / "vault" / "topics"
        config.DELIVERABLES_DIR = td / "vault" / "deliverables"
        config.BACKUPS_DIR = td / "backups"
        config.BILI_BROWSER_DIR = td / "browser_bili"
        config.SOCIAL_BROWSER_DIR = td / "browser_xhs"
        config.X_BROWSER_DIR = td / "browser_x"
        config.FB_BROWSER_DIR = td / "browser_fb"
        config.ZHIHU_BROWSER_DIR = td / "browser_zhihu"
        config.APP_WINDOW_DIR = td / "app_window"
        config.LOG_PATH = td / "server.log"
        config.LEGACY_MKB_DB = td / "missing_legacy.db"
        config.LEGACY_MKB_SETTINGS = td / "missing_mkb.json"
        config.LEGACY_DY_SETTINGS = td / "missing_dy.json"
        config.ensure_dirs()

        self._saved_env = {
            "ZHISHU_IPC_TOKEN": os.environ.get("ZHISHU_IPC_TOKEN"),
            "ZHISHU_HANDSHAKE_FILE": os.environ.get("ZHISHU_HANDSHAKE_FILE"),
        }
        self._saved_srv = (
            server._actual_port,
            server._actual_lan_access,
            server._httpd,
            server._ipc_token,
            server._handshake_file,
        )
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self):
        if server._httpd is not None:
            try:
                server._httpd.shutdown()
            except Exception:
                pass
            try:
                server._httpd.server_close()
            except Exception:
                pass
        server._stop_event.set()
        server._wake.set()
        server.close_all_stores()

        for k, val in self._saved_env.items():
            if val is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = val
        (
            server._actual_port,
            server._actual_lan_access,
            server._httpd,
            server._ipc_token,
            server._handshake_file,
        ) = self._saved_srv
        server._stop_event.clear()

        for k, v in self._saved_cfg.items():
            setattr(config, k, v)

    def _http(self, base: str, path: str, token: str | None = None, body: dict | None = None):
        headers = {}
        if token is not None:
            headers["X-Zhishu-Token"] = token
        raw = None
        method = "GET"
        if body is not None:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
            method = "POST"
        req = urllib.request.Request(base + path, data=raw, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            payload = err.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(payload)
            except Exception:
                parsed = {"raw": payload}
            return err.code, parsed

    def _wait_handshake(self, hs_path: Path, timeout: float = 8.0) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if hs_path.is_file():
                raw = hs_path.read_text(encoding="utf-8")
                if raw.strip():
                    return json.loads(raw)
            time.sleep(0.03)
        self.fail(f"Timed out waiting for handshake file {hs_path}")

    def test_loopback_dynamic_port_handshake_token_auth_and_graceful_shutdown(self):
        # Default settings must default lan_access to False
        s = config.load_settings()
        self.assertIs(s["lan_access"], False)
        config.save_settings({"lan_access": False, "poll_minutes": 0})

        token = "a1b2c3d4e5f6" * 5 + "0123"
        hs_path = self.td / "zhishu_hs_test_loopback.json"
        os.environ["ZHISHU_IPC_TOKEN"] = token
        os.environ["ZHISHU_HANDSHAKE_FILE"] = str(hs_path)

        srv_thread = threading.Thread(
            target=server.run_server, kwargs={"port": 0, "open_window": False}, daemon=True
        )
        with unittest.mock.patch(
            "os._exit", side_effect=AssertionError("os._exit must never be called")
        ):
            srv_thread.start()
            hs = self._wait_handshake(hs_path)

            # 1) Atomic write leaves no .tmp file and records real non-zero port + identity
            self.assertFalse(hs_path.with_suffix(hs_path.suffix + ".tmp").exists())
            self.assertEqual(hs["app"], "zhishu")
            self.assertEqual(hs["protocol"], 1)
            self.assertEqual(hs["pid"], os.getpid())
            self.assertEqual(hs["bind_host"], "127.0.0.1")
            self.assertIs(hs["lan_access"], False)
            port = int(hs["port"])
            self.assertGreater(port, 0)

            base = f"http://127.0.0.1:{port}"

            # 2) Missing token or wrong token -> 403
            code, _ = self._http(base, "/api/ping", token=None)
            self.assertEqual(code, 403)
            code, _ = self._http(base, "/api/ping", token="wrong-token-value")
            self.assertEqual(code, 403)
            code, _ = self._http(base, "/api/shutdown", token=None, body={})
            self.assertEqual(code, 403)

            # 3) Correct X-Zhishu-Token -> 200 with full ping identity fingerprint
            code, ping = self._http(base, "/api/ping", token=token)
            self.assertEqual(code, 200)
            self.assertIs(ping["ok"], True)
            self.assertEqual(ping["app"], "zhishu")
            self.assertEqual(ping["protocol"], 1)
            self.assertEqual(ping["pid"], os.getpid())
            self.assertEqual(ping["port"], port)
            self.assertIs(ping["lan_access"], False)

            code, summ = self._http(base, "/api/summary", token=token)
            self.assertEqual(code, 200)
            self.assertEqual(summ["lan_url"], "")

            # 4) Valid token /api/shutdown exits run_server cleanly without os._exit
            code, shut = self._http(base, "/api/shutdown", token=token, body={})
            self.assertEqual(code, 200)
            self.assertIs(shut.get("shutting_down"), True)

            srv_thread.join(timeout=5.0)
            self.assertFalse(srv_thread.is_alive(), "run_server thread did not exit gracefully")

    def test_lan_access_allows_normal_requests_but_protects_shutdown(self):
        config.save_settings({"lan_access": True, "port": 0, "poll_minutes": 0})
        token = "f0e1d2c3b4a5" * 5 + "9876"
        hs_path = self.td / "zhishu_hs_test_lan.json"
        os.environ["ZHISHU_IPC_TOKEN"] = token
        os.environ["ZHISHU_HANDSHAKE_FILE"] = str(hs_path)

        srv_thread = threading.Thread(
            target=server.run_server, kwargs={"port": 0, "open_window": False}, daemon=True
        )
        with unittest.mock.patch(
            "os._exit", side_effect=AssertionError("os._exit must never be called")
        ):
            srv_thread.start()
            hs = self._wait_handshake(hs_path)
            port = int(hs["port"])
            self.assertGreater(port, 0)
            self.assertIs(hs["lan_access"], True)

            base = f"http://127.0.0.1:{port}"

            # 1) Normal requests without X-Zhishu-Token succeed when lan_access=True
            code, ping = self._http(base, "/api/ping", token=None)
            self.assertEqual(code, 200)
            self.assertEqual(ping["app"], "zhishu")
            self.assertEqual(ping["port"], port)
            self.assertIs(ping["lan_access"], True)

            code, summ = self._http(base, "/api/summary", token=None)
            self.assertEqual(code, 200)
            self.assertTrue(summ["lan_url"].startswith("http://"))
            self.assertIn(f":{port}/", summ["lan_url"])

            # 2) /api/shutdown without token or with wrong token is STILL rejected with 403
            code, _ = self._http(base, "/api/shutdown", token=None, body={})
            self.assertEqual(code, 403)
            code, _ = self._http(base, "/api/shutdown", token="forged-lan-token", body={})
            self.assertEqual(code, 403)

            # 3) /api/shutdown with valid token gracefully stops server
            code, shut = self._http(base, "/api/shutdown", token=token, body={})
            self.assertEqual(code, 200)
            self.assertIs(shut.get("shutting_down"), True)

            srv_thread.join(timeout=5.0)
            self.assertFalse(srv_thread.is_alive(), "LAN server thread did not exit gracefully")


if __name__ == "__main__":
    unittest.main()
