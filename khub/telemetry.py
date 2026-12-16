"""Opt-in, aggressively anonymized local diagnostics."""
import hashlib, json, os, platform, re, threading, urllib.request
from collections import deque
from datetime import datetime, timezone
from . import config
_events = deque(maxlen=50)
_URL = re.compile(r'https?://[^\s"\']+')
_HOME = re.compile(r'(?i)(?:[A-Z]:\\+Users\\+[^\\\s"]+|/home/[^/\s]+|/Users/[^/\s]+)')
_SECRET = re.compile(r'(?i)(?:bearer\s+|(?:api[_-]?key|token|password|secret)\s*[=:]\s*)[^\s,;]+|(?:sk-|ghp_)[A-Za-z0-9_-]+')
_EMAIL = re.compile(r'\b[\w.+-]+@[\w.-]+\.\w+\b'); _PHONE = re.compile(r'(?<!\d)\+?\d[\d\s-]{7,}\d(?!\d)')
def sanitize_event(event):
    raw = json.dumps(event, ensure_ascii=False, default=str)
    raw = _HOME.sub('<USER_HOME>', raw)
    raw = _URL.sub(lambda m: re.sub(r'[?#].*', '', m.group(0)), raw)
    raw = _SECRET.sub('<REDACTED>', raw); raw = _EMAIL.sub('<EMAIL>', raw); raw = _PHONE.sub('<PHONE>', raw)
    try: obj = json.loads(raw)
    except Exception: obj = {"message": raw}
    stack = str(event.get('stack') or event.get('traceback') or event.get('error') or '')
    obj = {"software_version": event.get("software_version", ""), "python_version": platform.python_version(), "os_version": platform.platform(), "exception_type": event.get("exception_type", type(event).__name__), "stack_fingerprint": hashlib.sha256(stack.encode()).hexdigest()[:12], "timestamp": datetime.now(timezone.utc).isoformat(), "detail": obj}
    return obj
def record_event(event): _events.append(sanitize_event(event))
def status():
    s=config.load_settings(); return {"enabled": bool(s.get("telemetry_enabled",False)), "events": len(_events), "diagnostics": list(_events)}
def report():
    s=config.load_settings(); payload={"events":list(_events)}
    if not s.get("telemetry_enabled") or not s.get("telemetry_endpoint"): return {"sent":False,"payload":payload}
    def send():
        try:
            req=urllib.request.Request(s["telemetry_endpoint"], json.dumps(payload).encode(), {"Content-Type":"application/json"}); urllib.request.urlopen(req,timeout=3).read()
        except Exception: pass
    threading.Thread(target=send, daemon=True).start(); return {"sent":True}
