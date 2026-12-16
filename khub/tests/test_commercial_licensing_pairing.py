# -*- coding: utf-8 -*-
import json
import sys
import threading
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import config, licensing, pairing, server


class CommercialLicensingAndPairingTests(unittest.TestCase):
    def test_license_default_activate_tamper_and_expiry(self):
        st0 = licensing.get_license_status({})
        self.assertEqual(st0["tier"], "community_byok")
        self.assertTrue(st0["valid"])
        self.assertFalse(st0["activated"])
        self.assertTrue(st0["features"]["local_kb"])
        self.assertTrue(st0["features"]["byok_ai"])

        key = licensing.generate_license_key("pro_personal", "Boss-Test", expires="2028-12-31", max_devices=3)
        self.assertTrue(key.startswith("ZHISHU-PRO-"))
        ver = licensing.verify_license_key(key, today="2026-12-16")
        self.assertTrue(ver["valid"])
        self.assertEqual(ver["tier"], "pro_personal")
        self.assertEqual(ver["holder"], "Boss-Test")
        self.assertTrue(ver["features"]["managed_cloud_relay"])

        # Expired key falls back cleanly to community_byok without crashing
        exp = licensing.verify_license_key(key, today="2029-01-01")
        self.assertFalse(exp["valid"])
        self.assertTrue(exp["expired"])
        self.assertEqual(exp["tier"], "community_byok")

        # Tampered signature rejected
        bad = key[:-1] + ("0" if key[-1] != "0" else "1")
        tampered = licensing.verify_license_key(bad)
        self.assertFalse(tampered["valid"])

    def test_pairing_uri_and_real_qr_svg(self):
        uri = pairing.build_pairing_uri(
            "https://khub-relay.zerunxiong.workers.dev/",
            "cab1e77e9e4ed0eb472ffa88c308ab7138d0d31a9c21a9cf",
            mode="cloudflare",
        )
        self.assertTrue(uri.startswith("zhishu://pair?data="))
        parsed = pairing.parse_pairing_uri(uri)
        self.assertEqual(parsed["worker_url"], "https://khub-relay.zerunxiong.workers.dev")
        self.assertEqual(parsed["bearer_token"], "cab1e77e9e4ed0eb472ffa88c308ab7138d0d31a9c21a9cf")
        self.assertEqual(parsed["mode"], "cloudflare")

        with self.assertRaises(ValueError):
            pairing.build_pairing_uri("javascript:alert(1)", "tok")

        mat = pairing.encode_qr_matrix(uri)
        n = len(mat)
        self.assertGreaterEqual(n, 29)
        self.assertEqual(len(mat[0]), n)
        # Verify 7x7 finder corners are dark at top-left, top-right, bottom-left
        self.assertTrue(mat[0][0] and mat[3][3] and mat[0][n - 1] and mat[n - 1][0])

        svg = pairing.render_qr_svg(uri, size=200)
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("<path ", svg)

    def test_http_license_and_pairing_endpoints(self):
        with TemporaryDirectory() as tmp:
            td = Path(tmp)
            saved = {k: getattr(config, k) for k in dir(config) if k.isupper()}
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
            config.LOG_PATH = td / "server.log"
            config.LEGACY_MKB_DB = td / "missing_legacy.db"
            config.LEGACY_MKB_SETTINGS = td / "missing_mkb.json"
            config.LEGACY_DY_SETTINGS = td / "missing_dy.json"
            config.ensure_dirs()
            server.close_all_stores()
            config.save_settings(
                {
                    "cloud_mobile": {
                        "worker_url": "https://relay.example.dev",
                        "bearer_token": "tok_test_1234567890",
                    }
                }
            )

            httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.KHubHandler)
            base = f"http://127.0.0.1:{httpd.server_address[1]}"
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            try:
                def call(path, data=None):
                    req = urllib.request.Request(
                        base + path,
                        data=json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None,
                        headers={"Content-Type": "application/json"} if data is not None else {},
                        method="POST" if data is not None else "GET",
                    )
                    with urllib.request.urlopen(req, timeout=10) as r:
                        return r.status, json.loads(r.read().decode("utf-8"))

                code, qr = call("/api/cloud/pairing_qr")
                self.assertEqual(code, 200)
                self.assertTrue(qr["ok"])
                self.assertTrue(qr["uri"].startswith("zhishu://pair?data="))
                self.assertIn("<svg ", qr["svg"])

                code, ls0 = call("/api/license/status")
                self.assertEqual(code, 200)
                self.assertEqual(ls0["tier"], "community_byok")

                pro_key = licensing.generate_license_key("studio_team", "Studio-A")
                code, ls1 = call("/api/license/activate", {"license_key": pro_key})
                self.assertEqual(code, 200)
                self.assertTrue(ls1["activated"])
                self.assertEqual(ls1["tier"], "studio_team")

                code, ls2 = call("/api/license/deactivate", {})
                self.assertEqual(code, 200)
                self.assertFalse(ls2["activated"])
                self.assertEqual(ls2["tier"], "community_byok")
            finally:
                httpd.shutdown()
                httpd.server_close()
                server.close_all_stores()
                for k, v in saved.items():
                    setattr(config, k, v)


if __name__ == "__main__":
    unittest.main()
