# -*- coding: utf-8 -*-
"""Two-way Cloudflare Relay client with authenticated R2 asset download and ack safety."""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import quote

_MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
_SAFE_KEY_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$")


class CloudSyncClient:
    def __init__(self, worker_url: str, api_token: str, timeout: int = 20):
        self.worker_url = (worker_url or "").strip().rstrip("/")
        self.api_token = (api_token or "").strip()
        self.timeout = int(timeout)

    def is_configured(self) -> bool:
        return bool(self.worker_url and self.api_token)

    def _headers(self, *, json_body: bool = True) -> dict[str, str]:
        h = {"Authorization": f"Bearer {self.api_token}", "User-Agent": "khub-sync/2.0"}
        if json_body:
            h["Content-Type"] = "application/json"
        return h

    def _req(self, path: str, method: str = "GET", data: dict | None = None) -> dict:
        if not self.is_configured():
            raise RuntimeError("CloudSyncClient is not configured")
        req = urllib.request.Request(
            self.worker_url + path,
            method=method,
            headers=self._headers(json_body=True),
        )
        req.data = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def _download_asset(self, item: dict, download_dir: Path) -> str | None:
        key = str(item.get("image_r2_key") or "").strip()
        rel_url = str(item.get("image_url") or "").strip()
        if not key and not rel_url:
            return None
        if not rel_url:
            rel_url = f"/api/asset/{quote(key)}"
        full_url = rel_url if rel_url.startswith(("http://", "https://")) else f"{self.worker_url}{rel_url}"
        req = urllib.request.Request(full_url, method="GET", headers=self._headers(json_body=False))
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            raw = resp.read(_MAX_DOWNLOAD_BYTES + 1)
        if len(raw) > _MAX_DOWNLOAD_BYTES:
            raise ValueError("Remote R2 asset exceeds 20 MiB limit")

        download_dir.mkdir(parents=True, exist_ok=True)
        fname = Path(key).name if key and _SAFE_KEY_RE.fullmatch(Path(key).name) else ""
        if not fname:
            fname = f"relay_{hashlib.sha256((key or full_url).encode('utf-8')).hexdigest()[:16]}.bin"
        dest = download_dir / fname
        with NamedTemporaryFile(dir=download_dir, delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            tmp_path.write_bytes(raw)
            tmp_path.replace(dest)
        finally:
            tmp_path.unlink(missing_ok=True)
        return str(dest)

    def health_check(self) -> dict:
        return self._req("/api/health", method="GET")

    def pull_pending_items(self, download_dir: str | Path | None = None) -> list[dict]:
        data = self._req("/api/pull", method="GET")
        items = list(data.get("items") or [])
        if download_dir is not None:
            dest_dir = Path(download_dir)
            for item in items:
                if item.get("image_r2_key") or item.get("image_url"):
                    try:
                        local_path = self._download_asset(item, dest_dir)
                        if local_path:
                            item["local_image_path"] = local_path
                    except Exception as exc:
                        item["image_error"] = f"{type(exc).__name__}: {exc}"
        return items

    def ack_items(self, item_ids: list[str]) -> bool:
        ids = [str(x).strip() for x in (item_ids or []) if str(x).strip()]
        if not ids:
            return True
        try:
            return bool(self._req("/api/ack", method="POST", data={"ids": ids}).get("ok"))
        except Exception:
            return False

    def push_snapshot(self, cards: list[dict], schedules: list[dict]) -> dict:
        return self._req("/api/sync/snapshot", method="POST", data={"cards": cards, "schedules": schedules})

    def sync_pending_with_handler(self, handler_fn, *, download_dir: str | Path | None = None) -> dict:
        """Pull pending items, process locally via handler_fn, and ack ONLY succeeded IDs."""
        items = self.pull_pending_items(download_dir=download_dir)
        succeeded_ids: list[str] = []
        ok_records: list[dict] = []
        failed: list[dict] = []
        for item in items:
            iid = str(item.get("id") or "")
            try:
                res = handler_fn(item)
                if iid:
                    succeeded_ids.append(iid)
                ok_records.append({"id": iid, "result": res})
            except Exception as exc:
                failed.append({"id": iid, "error": f"{type(exc).__name__}: {exc}"})
        acked = self.ack_items(succeeded_ids) if succeeded_ids else True
        return {
            "pulled": len(items),
            "succeeded": len(ok_records),
            "acked": acked,
            "failed": failed,
            "ok": ok_records,
        }
