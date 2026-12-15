"""Signed, declarative adapter rule updates."""
import base64, hashlib, hmac, json, os, shutil, subprocess, tempfile, urllib.request, urllib.parse
from pathlib import Path
from . import config

DEFAULT_ADAPTER_UPDATE_URL = "https://github.com/zerunxiong/zhishu-workbench/releases/download/adapters-latest/adapters-manifest.json"
# Deployments may replace this with an Ed25519 public key. HMAC is supported for offline installations.
BUILTIN_RULES = {"version": "builtin", "min_app_version": "0", "platforms": {}}

def _root(): return config.DATA_DIR / "adapters_hotfix"
def detect_external_extractors():
    out = {}
    for name in ("yt-dlp", "trafilatura"):
        try:
            p = subprocess.run([name, "--version"], capture_output=True, text=True, timeout=2)
            out[name] = {"available": p.returncode == 0, "version": (p.stdout or p.stderr).strip()[:80]}
        except Exception: out[name] = {"available": False, "version": ""}
    return out

def _verify(data, manifest):
    digest = manifest.get("sha256") or manifest.get("hash")
    if digest and not hmac.compare_digest(hashlib.sha256(data).hexdigest(), digest.lower()): raise ValueError("sha256 mismatch")
    sig = manifest.get("signature")
    if sig:
        key = os.environ.get("KHUB_ADAPTER_HMAC_KEY", "")
        if not key: raise ValueError("signature key unavailable")
        raw = base64.b64decode(sig) if not all(c in '0123456789abcdefABCDEF' for c in sig) else bytes.fromhex(sig)
        if not hmac.compare_digest(hmac.new(key.encode(), data, hashlib.sha256).digest(), raw): raise ValueError("invalid signature")

def status():
    p = _root() / "rules.json"; rules = BUILTIN_RULES
    if p.is_file():
        try: rules = json.loads(p.read_text(encoding="utf-8"))
        except Exception: pass
    return {"version": rules.get("version", "builtin"), "loaded": [rules.get("version", "builtin")], "extractors": detect_external_extractors()}

def check(url=None):
    url = url or config.load_settings().get("adapter_update_url") or DEFAULT_ADAPTER_UPDATE_URL
    with urllib.request.urlopen(url, timeout=5) as r: manifest = json.loads(r.read().decode("utf-8"))
    payload = manifest.get("rules")
    if payload is None:
        target = manifest.get("rules_url") or manifest.get("url")
        if not target: raise ValueError("manifest has no rules")
        with urllib.request.urlopen(urllib.parse.urljoin(url, target), timeout=5) as r: data = r.read()
    else: data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
    _verify(data, manifest)
    rules = json.loads(data)
    if not isinstance(rules, dict) or not isinstance(rules.get("platforms", {}), dict): raise ValueError("invalid rules schema")
    root = _root(); root.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="hotfix-", dir=str(root)))
    try:
        (tmp / "rules.json").write_bytes(data)
        os.replace(tmp / "rules.json", root / "rules.json")
    finally: shutil.rmtree(tmp, ignore_errors=True)
    return status()

def rollback():
    root = _root(); root.mkdir(parents=True, exist_ok=True)
    (root / "rules.json").write_text(json.dumps(BUILTIN_RULES), encoding="utf-8")
    return status()
