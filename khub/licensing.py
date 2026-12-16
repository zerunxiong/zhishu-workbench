# -*- coding: utf-8 -*-
"""知枢工作台 2.0 商业授权与版本分级引擎（纯标准库、离线可验签、绝不锁死本地数据）。

商业分层：
- community_byok：个人本地免费版（BYOK），本地知识库/脱水/5:5 工作台/GTD/剪贴板桥接 100% 永久可用
- pro_personal：Pro 个人会员版，解锁托管云端中继一键扫码配对、多端 E2EE 端到端加密、批量深度脱水
- studio_team：工作室团队版，支持最多 5 台设备与团队规则热更

注意：正式商业发版时，请通过构建环境注入自定义 `ZHISHU_LICENSE_SECRET` 覆盖开发签名密钥。
"""
from __future__ import annotations

import base64
import datetime as _dt
import hashlib
import hmac
import json
import os
import platform
import re
import uuid

_DEV_DEFAULT_SECRET = "zhishu-v2-community-dev-signing-secret-replace-in-prod"

TIER_CATALOG: dict[str, dict] = {
    "community_byok": {
        "id": "community_byok",
        "label": "个人本地免费版（BYOK）",
        "badge": "免费开源/自填 Key",
        "summary": "全部本地知识库、AI 脱水（自带 API Key）、5:5 工作台、GTD 与 TieZ/搜狗剪贴板桥接永久可用。",
        "max_devices": 1,
        "features": {
            "local_kb": True,
            "byok_ai": True,
            "clipboard_bridge": True,
            "self_hosted_cloudflare": True,
            "managed_cloud_relay": False,
            "e2ee_multi_device": False,
            "priority_diagnostics": False,
            "team_rules_sync": False,
        },
    },
    "pro_personal": {
        "id": "pro_personal",
        "label": "Pro 个人会员版",
        "badge": "Pro",
        "summary": "包含全部本地功能，并解锁托管云端中继一键扫码配对、多端 E2EE 加密同步与高级诊断支持。",
        "max_devices": 3,
        "features": {
            "local_kb": True,
            "byok_ai": True,
            "clipboard_bridge": True,
            "self_hosted_cloudflare": True,
            "managed_cloud_relay": True,
            "e2ee_multi_device": True,
            "priority_diagnostics": True,
            "team_rules_sync": False,
        },
    },
    "studio_team": {
        "id": "studio_team",
        "label": "工作室团队版",
        "badge": "Studio",
        "summary": "面向内容创作者与研究团队，支持最多 5 台设备同步、团队分类词典与采集规则优先热更。",
        "max_devices": 5,
        "features": {
            "local_kb": True,
            "byok_ai": True,
            "clipboard_bridge": True,
            "self_hosted_cloudflare": True,
            "managed_cloud_relay": True,
            "e2ee_multi_device": True,
            "priority_diagnostics": True,
            "team_rules_sync": True,
        },
    },
}

_TIER_PREFIX = {
    "pro_personal": "PRO",
    "studio_team": "TEAM",
}


def _signing_secret(secret: str | None = None) -> bytes:
    val = secret if secret is not None else os.environ.get("ZHISHU_LICENSE_SECRET") or _DEV_DEFAULT_SECRET
    return str(val).encode("utf-8")


def machine_fingerprint() -> str:
    """隐私安全设备指纹（单向 SHA-256 截断 16 位十六进制，绝不暴露用户名或原始 MAC）。"""
    raw = f"{platform.system()}|{platform.machine()}|{uuid.getnode()}|zhishu-v2"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16].upper()


def _sign_token(tier_code: str, payload_b32: str, secret: str | None = None) -> str:
    msg = f"ZHISHU-{tier_code}-{payload_b32}".encode("utf-8")
    return hmac.new(_signing_secret(secret), msg, hashlib.sha256).hexdigest()[:16].upper()


def generate_license_key(
    tier: str,
    holder: str,
    *,
    expires: str = "",
    max_devices: int | None = None,
    issued: str | None = None,
    secret: str | None = None,
) -> str:
    """生成离线可验证的商业授权码（格式：ZHISHU-PRO-<BASE32>-<16HEX>）。"""
    if tier not in _TIER_PREFIX:
        raise ValueError(f"不支持的商业授权等级：{tier}（可选：pro_personal / studio_team）")
    holder_clean = str(holder or "").strip()
    if not holder_clean:
        raise ValueError("持有人名称不能为空")
    exp_clean = str(expires or "").strip()
    if exp_clean:
        _dt.date.fromisoformat(exp_clean)  # 校验 YYYY-MM-DD 格式
    issued_clean = issued or _dt.date.today().isoformat()
    devs = int(max_devices) if max_devices is not None else int(TIER_CATALOG[tier]["max_devices"])
    payload = {
        "t": tier,
        "h": holder_clean,
        "i": issued_clean,
        "e": exp_clean,
        "d": max(1, devs),
    }
    raw_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    payload_b32 = base64.b32encode(raw_json).decode("ascii").rstrip("=")
    tier_code = _TIER_PREFIX[tier]
    sig = _sign_token(tier_code, payload_b32, secret=secret)
    return f"ZHISHU-{tier_code}-{payload_b32}-{sig}"


def verify_license_key(
    key: str,
    *,
    today: str | None = None,
    secret: str | None = None,
) -> dict:
    """离线校验商业授权码；非法或过期时清晰返回原因，绝不抛未捕获异常。"""
    cleaned = re.sub(r"\s+", "", str(key or "")).upper()
    default_tier = TIER_CATALOG["community_byok"]
    base_fail = {
        "valid": False,
        "reason": "未输入授权码",
        "tier": "community_byok",
        "tier_label": default_tier["label"],
        "badge": default_tier["badge"],
        "holder": "",
        "issued": "",
        "expires": "",
        "expired": False,
        "max_devices": default_tier["max_devices"],
        "features": dict(default_tier["features"]),
        "machine_id": machine_fingerprint(),
    }
    if not cleaned:
        return base_fail

    parts = cleaned.split("-")
    if len(parts) != 4 or parts[0] != "ZHISHU" or parts[1] not in ("PRO", "TEAM"):
        return {**base_fail, "reason": "授权码格式不正确（应以 ZHISHU-PRO- 或 ZHISHU-TEAM- 开头）"}

    _, tier_code, payload_b32, sig = parts
    expected_sig = _sign_token(tier_code, payload_b32, secret=secret)
    if not hmac.compare_digest(sig, expected_sig):
        return {**base_fail, "reason": "授权码签名校验失败（可能输入有误或已被篡改）"}

    try:
        pad = "=" * ((8 - len(payload_b32) % 8) % 8)
        payload = json.loads(base64.b32decode((payload_b32 + pad).encode("ascii")).decode("utf-8"))
    except Exception:
        return {**base_fail, "reason": "授权码载荷损坏，无法解析"}

    tier = str(payload.get("t") or "")
    if tier not in TIER_CATALOG or _TIER_PREFIX.get(tier) != tier_code:
        return {**base_fail, "reason": "授权码版本等级不匹配"}

    expires = str(payload.get("e") or "").strip()
    ref_day = _dt.date.fromisoformat(today) if today else _dt.date.today()
    expired = False
    if expires:
        try:
            if ref_day > _dt.date.fromisoformat(expires):
                expired = True
        except ValueError:
            return {**base_fail, "reason": "授权码有效期格式无效"}

    if expired:
        return {
            **base_fail,
            "reason": f"授权已于 {expires} 到期，本地知识库仍可继续免费使用（BYOK 模式）",
            "holder": str(payload.get("h") or ""),
            "issued": str(payload.get("i") or ""),
            "expires": expires,
            "expired": True,
        }

    meta = TIER_CATALOG[tier]
    return {
        "valid": True,
        "reason": "授权有效",
        "tier": tier,
        "tier_label": meta["label"],
        "badge": meta["badge"],
        "holder": str(payload.get("h") or ""),
        "issued": str(payload.get("i") or ""),
        "expires": expires or "永久有效",
        "expired": False,
        "max_devices": int(payload.get("d") or meta["max_devices"]),
        "features": dict(meta["features"]),
        "machine_id": machine_fingerprint(),
    }


def get_license_status(
    settings: dict | None = None,
    *,
    today: str | None = None,
    secret: str | None = None,
) -> dict:
    """从 settings.json 读取当前授权状态；未激活时回退为个人本地免费版（BYOK）。"""
    cfg = settings or {}
    raw_key = str(cfg.get("license_key") or "").strip()
    if not raw_key:
        meta = TIER_CATALOG["community_byok"]
        return {
            "activated": False,
            "valid": True,
            "reason": "当前运行于个人本地免费版（BYOK），全部本地功能不受限制",
            "tier": "community_byok",
            "tier_label": meta["label"],
            "badge": meta["badge"],
            "holder": "",
            "issued": "",
            "expires": "永久免费",
            "expired": False,
            "max_devices": meta["max_devices"],
            "features": dict(meta["features"]),
            "machine_id": machine_fingerprint(),
            "catalog": TIER_CATALOG,
        }
    res = verify_license_key(raw_key, today=today, secret=secret)
    return {
        "activated": bool(res["valid"]),
        **res,
        "catalog": TIER_CATALOG,
    }
