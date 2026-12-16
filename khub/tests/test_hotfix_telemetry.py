import hashlib, hmac, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from khub import adapter_updater, telemetry

class HotfixTelemetryTests(unittest.TestCase):
    def test_sanitize(self):
        e = telemetry.sanitize_event({'stack': r'C:\Users\alice\x.py sk-test', 'url':'https://x.test/a?token=secret', 'email':'a@example.com'})
        text = json.dumps(e)
        self.assertNotIn('alice', text); self.assertNotIn('sk-test', text); self.assertNotIn('secret', text); self.assertNotIn('a@example.com', text)
    def test_signed_local_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            old = adapter_updater.config.DATA_DIR; adapter_updater.config.DATA_DIR = Path(d)
            rules = {'version':'1.0','platforms':{}}
            data = json.dumps(rules, separators=(',',':')).encode(); os.environ['KHUB_ADAPTER_HMAC_KEY']='k'
            manifest = {'rules':rules, 'sha256':hashlib.sha256(data).hexdigest(), 'signature':hmac.new(b'k',data,hashlib.sha256).hexdigest()}
            class R:
                def __enter__(self): return self
                def __exit__(self,*a): pass
                def read(self): return json.dumps(manifest).encode()
            with patch('urllib.request.urlopen', return_value=R()): self.assertEqual(adapter_updater.check('http://local')['version'], '1.0')
            adapter_updater.config.DATA_DIR = old

if __name__ == '__main__': unittest.main()
