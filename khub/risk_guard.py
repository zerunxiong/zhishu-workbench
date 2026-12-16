# -*- coding: utf-8 -*-
"""V2.1 统一防风控限流器：人工间隔、持久熔断与本地每日用量账本。"""
from __future__ import annotations

import json
import random
import threading
import time
from datetime import datetime

from . import config
from .store import Store, _lock as _store_lock


class RiskGuard:
    """Thread-safe risk budget persisted in ``Store.meta``.

    Explicit challenges/HTTP 403/429 normally use no cooldown and require a
    manual clear. Three consecutive network errors use an automatic 30-minute
    cooldown. All limits come from user settings, not platform credentials.
    """

    STATE_KEY = "v21_risk_guard_state"
    LEDGER_KEY = "v21_risk_daily_usage"
    COUNT_KEYS = ("index_count", "deep_count", "cruise_minutes", "cruise_items", "vlm_calls")

    def __init__(
        self,
        store: Store,
        settings: dict | None = None,
        *,
        rng=None,
        clock=None,
        today=None,
    ):
        self.store = store
        self.settings = settings if settings is not None else config.load_settings()
        self.rng = rng or random.Random()
        self._clock = clock or time.time
        self._today = today or (lambda: datetime.now().date().isoformat())
        self._lock = threading.RLock()
        with self._lock, _store_lock:
            self._state = self._read_state_locked()
            self._ledger = self._read_ledger_locked()
            self._refresh_locked()

    @staticmethod
    def _default_state() -> dict:
        return {
            "paused": False,
            "reason": "",
            "triggered_at": None,
            "cooldown_until": None,
            "network_errors": 0,
        }

    def _empty_ledger(self) -> dict:
        return {"date": str(self._today()), **{key: 0.0 if key == "cruise_minutes" else 0 for key in self.COUNT_KEYS}}

    def _read_state_locked(self) -> dict:
        row = self.store.con.execute("SELECT v FROM meta WHERE k=?", (self.STATE_KEY,)).fetchone()
        try:
            raw = json.loads(row["v"] or "{}") if row else {}
        except (TypeError, ValueError):
            raw = {}
        state = self._default_state()
        if isinstance(raw, dict):
            state.update({key: raw.get(key, state[key]) for key in state})
        state["paused"] = bool(state["paused"])
        state["network_errors"] = max(0, int(state["network_errors"] or 0))
        return state

    def _read_ledger_locked(self) -> dict:
        row = self.store.con.execute("SELECT v FROM meta WHERE k=?", (self.LEDGER_KEY,)).fetchone()
        try:
            raw = json.loads(row["v"] or "{}") if row else {}
        except (TypeError, ValueError):
            raw = {}
        if not isinstance(raw, dict) or raw.get("date") != str(self._today()):
            return self._empty_ledger()
        ledger = self._empty_ledger()
        for key in self.COUNT_KEYS:
            try:
                value = float(raw.get(key, 0)) if key == "cruise_minutes" else int(raw.get(key, 0))
            except (TypeError, ValueError):
                value = 0
            ledger[key] = max(0, value)
        return ledger

    def _write_meta_locked(self, key: str, value: dict):
        with self.store.con:
            self.store.con.execute(
                "INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)",
                (key, json.dumps(value, ensure_ascii=False, sort_keys=True)),
            )

    def _refresh_locked(self):
        if self._ledger.get("date") != str(self._today()):
            self._ledger = self._empty_ledger()
            self._write_meta_locked(self.LEDGER_KEY, self._ledger)
        until = self._state.get("cooldown_until")
        if self._state.get("paused") and until is not None and float(until) <= float(self._clock()):
            self._state = self._default_state()
            self._write_meta_locked(self.STATE_KEY, self._state)

    def _limits(self) -> dict:
        collection = self.settings.get("collection_policy") or {}
        cruise = self.settings.get("cruise_policy") or {}
        return {
            "index_count": max(0, int(collection.get("daily_index_limit", 100))),
            "deep_count": max(0, int(collection.get("daily_deep_limit", 20))),
            "cruise_minutes": max(0, int(cruise.get("daily_minutes", 15))),
            "cruise_items": max(0, int(cruise.get("daily_max_items", 10))),
            "vlm_calls": None,
        }

    @staticmethod
    def _action(action: str) -> str:
        normalized = (action or "index").strip().lower()
        aliases = {
            "index": "index",
            "deep": "deep",
            "cruise": "cruise",
            "cruise_item": "cruise",
            "cruise_minutes": "cruise_minutes",
            "vlm": "vlm",
            "vision": "vlm",
            "vlm_calls": "vlm",
        }
        if normalized not in aliases:
            raise ValueError(f"unknown risk action: {action}")
        return aliases[normalized]

    def can_proceed(self, action: str = "index") -> tuple[bool, str]:
        kind = self._action(action)
        with self._lock, _store_lock:
            self._refresh_locked()
            if self._state["paused"]:
                return False, f"circuit_breaker: {self._state['reason'] or 'paused'}"
            limits = self._limits()
            if kind in ("index", "deep", "vlm"):
                key = {"index": "index_count", "deep": "deep_count", "vlm": "vlm_calls"}[kind]
                limit = limits[key]
                if limit is not None and self._ledger[key] >= limit:
                    return False, f"daily_limit: {key}"
            elif kind == "cruise_minutes":
                if self._ledger["cruise_minutes"] >= limits["cruise_minutes"]:
                    return False, "daily_limit: cruise_minutes"
            else:
                if self._ledger["cruise_items"] >= limits["cruise_items"]:
                    return False, "daily_limit: cruise_items"
                if self._ledger["cruise_minutes"] >= limits["cruise_minutes"]:
                    return False, "daily_limit: cruise_minutes"
            return True, "ok"

    def record_usage(self, action: str, count: int = 1, minutes: float = 0.0) -> dict:
        kind = self._action(action)
        count = int(count)
        minutes = float(minutes)
        if count < 0 or minutes < 0:
            raise ValueError("usage count and minutes must be nonnegative")
        with self._lock, _store_lock:
            self._refresh_locked()
            if kind == "index":
                self._ledger["index_count"] += count
            elif kind == "deep":
                self._ledger["deep_count"] += count
            elif kind == "vlm":
                self._ledger["vlm_calls"] += count
            elif kind == "cruise_minutes":
                self._ledger["cruise_minutes"] += minutes
            else:
                self._ledger["cruise_items"] += count
                self._ledger["cruise_minutes"] += minutes
            self._write_meta_locked(self.LEDGER_KEY, self._ledger)
            return dict(self._ledger)

    def trigger_circuit_breaker(self, reason: str, cooldown_sec: int | None = None):
        with self._lock, _store_lock:
            self._state.update(
                paused=True,
                reason=str(reason or "manual"),
                triggered_at=float(self._clock()),
                cooldown_until=(float(self._clock()) + max(0, int(cooldown_sec))) if cooldown_sec is not None else None,
            )
            self._write_meta_locked(self.STATE_KEY, self._state)

    def clear_circuit_breaker(self):
        with self._lock, _store_lock:
            self._state = self._default_state()
            self._write_meta_locked(self.STATE_KEY, self._state)

    def record_network_error(self, reason: str = "network_error") -> bool:
        """Count a network failure; the third consecutive one pauses for 30 minutes."""
        with self._lock, _store_lock:
            self._state["network_errors"] = int(self._state.get("network_errors") or 0) + 1
            if self._state["network_errors"] >= 3:
                self._state.update(
                    paused=True,
                    reason=reason or "network_error",
                    triggered_at=float(self._clock()),
                    cooldown_until=float(self._clock()) + 1800,
                )
            self._write_meta_locked(self.STATE_KEY, self._state)
            return bool(self._state["paused"])

    def record_success(self):
        with self._lock, _store_lock:
            if self._state.get("network_errors"):
                self._state["network_errors"] = 0
                self._write_meta_locked(self.STATE_KEY, self._state)

    def human_delay_seconds(self, step_index: int = 0) -> float:
        with self._lock:
            if int(step_index) > 0 and int(step_index) % 10 == 0:
                return float(self.rng.uniform(120, 300))
            return float(self.rng.uniform(8, 20))

    def status(self) -> dict:
        with self._lock, _store_lock:
            self._refresh_locked()
            used = {key: self._ledger[key] for key in self.COUNT_KEYS}
            limits = self._limits()
            remaining = {
                key: None if limits[key] is None else max(0, limits[key] - used[key])
                for key in self.COUNT_KEYS
            }
            return {
                "date": self._ledger["date"],
                "paused": bool(self._state["paused"]),
                "reason": self._state["reason"],
                "pause_reason": self._state["reason"],
                "triggered_at": self._state["triggered_at"],
                "cooldown_until": self._state["cooldown_until"],
                "consecutive_network_errors": self._state["network_errors"],
                "used": used,
                "limits": limits,
                "remaining": remaining,
            }
