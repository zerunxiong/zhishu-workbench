# -*- coding: utf-8 -*-
"""JSON-compatible settings descriptions, validation, and lossless legacy bundle handling."""
from __future__ import annotations

from copy import deepcopy

from .config import DEFAULT_SETTINGS
from .taxonomy import DEFAULT_TAXONOMY, ENTERTAINMENT_CATEGORY, ENTERTAINMENT_KEYWORDS, ISOLATED_VOCAB_CATEGORY


def field(kind: str, default, **constraints) -> dict:
    return dict(type=kind, default=default, **constraints)


def obj(**properties) -> dict:
    return field("object", {k: deepcopy(f["default"]) for k, f in properties.items()}, properties=properties)


def string(default: str = "") -> dict:
    return field("string", default)


def flag(default: bool = True) -> dict:
    return field("boolean", default)


def integer(default: int, minimum: int, maximum: int) -> dict:
    return field("integer", default, minimum=minimum, maximum=maximum)


def choice(default: str, *others: str) -> dict:
    return field("string", default, enum=[default, *others])


def array(items: dict, default=None) -> dict:
    return field("array", deepcopy(default) if default is not None else [], items=items)


words = array(field("string", "", minLength=1))
category = obj(
    id=field("string", "", minLength=1),
    name=field("string", "", minLength=1),
    icon=string(),
    color=string(),
    keywords=words,
    pinned=flag(False),
    sort_order=integer(0, 0, 1000000),
    subcategories=array(obj(name=field("string", "", minLength=1), keywords=words)),
)
category["required"] = list(category["properties"])
category["properties"]["subcategories"]["items"]["required"] = ["name", "keywords"]
route = obj(category_id=field("string", "", minLength=1), keywords=words, subcategory=string())
route["required"] = ["category_id", "keywords"]

platforms = {}
dm_rule = choice("manual", "auto", "ignore")
session_rules = field("object", {}, additionalProperties=dm_rule)
for _key, _channels in {
    "douyin": ["collection", "like", "dm"],
    "bilibili": ["favorites", "toview"],
    "xiaohongshu": ["favorites", "like"],
    "zhihu": ["favorites", "following"],
    "wechat": ["mp", "favorites"],
    "youtube": ["rss", "watchlater"],
    "x": ["bookmarks", "like"],
    "facebook": ["saved", "feed"],
}.items():
    fields = dict(
        enabled=flag(),
        limit=integer(40 if _key == "bilibili" else 20, 1, 1000),
        proxy=choice("inherit", "direct", "proxy"),
        channels=obj(**{c: flag(c not in ("like", "watchlater")) for c in _channels}),
    )
    if _key == "douyin":
        fields.update(
            collection_destination=choice("main", "preview"),
            like_destination=choice("preview", "main"),
            dm_whitelist=words,
            dm_rules=session_rules,
        )
    if _key == "wechat":
        fields.update(wechat_session_rules=session_rules)
    if _key == "bilibili":
        fields.update(favorites_whitelist=words)
    platforms[_key] = obj(**fields)

CUSTOM_SETTINGS_SCHEMA = dict(
    taxonomy=obj(
        categories=array(category, DEFAULT_TAXONOMY),
        keyword_rules=array(route),
        entertainment_keywords=array(words["items"], ENTERTAINMENT_KEYWORDS),
        auto_classify=flag(),
        preview_unmatched_likes=flag(),
    ),
    platform_rules=obj(**platforms),
    media_frames=obj(
        enabled=flag(),
        adaptive=flag(),
        min_frames=integer(1, 1, 9),
        max_frames=integer(5, 3, 8),
        adaptive_max_frames=integer(9, 1, 9),
        prefer_slides_over_faces=flag(),
        dedupe_hamming=integer(10, 0, 64),
        min_interval_sec=integer(5, 1, 3600),
        image_quality=integer(85, 1, 100),
        keep_original_media_days=integer(0, 0, 3650),
    ),
    ai_routing=obj(
        fast_model=string(),
        strong_model=string(),
        low_max=integer(34, 0, 99),
        high_min=integer(70, 1, 100),
        prompts=obj(
            dehydrate=string("提取核心结论并评估信息密度。"),
            verify=string("按 5:5 呈现支持与反对证据，说明适用边界。"),
            decompose=string("拆解可执行步骤。"),
            schedule=string("安排任务日期与提醒。"),
        ),
    ),
    ui_preferences=obj(
        theme=choice("system", "light", "dark"),
        theme_preset=choice("default", "scheme_a", "scheme_b", "scheme_c", "scheme_d", "scheme_e", "scheme_f"),
        default_home=string("library"),
        default_view=choice("rich", "compact"),
        page_size=integer(30, 1, 200),
        card_fields=obj(
            **{
                k: flag()
                for k in ["source_breadcrumb", "keyframes", "category", "original_link", "density_score"]
            }
        ),
    ),
    cloud_mobile=obj(
        worker_url=string(),
        bearer_token=string(),
        sync_enabled=flag(False),
        push_schedule=flag(False),
        bark=obj(enabled=flag(False), url=string()),
        feishu=obj(enabled=flag(False), webhook=string(), secret=string()),
        clipboard_sync=obj(
            enabled=flag(True),
            read_tiez=flag(True),
            read_windows_clipboard=flag(True),
            sogou_only=flag(False),
            record_ephemeral_as_ignored=flag(True),
            auto_ingest_links=flag(False),
            tiez_db_path=string(""),
            ignored_domains=words,
        ),
    ),
)

# V2.1 foundation policies are validated here but deliberately kept out of the
# original six-section UI schema. Existing settings frontends therefore remain
# compatible while newer clients can use these keys through the settings API.
FOUNDATION_SETTINGS_SCHEMA = dict(
    collection_policy=obj(
        mode=choice("latest_n", "recent_days", "full_history"),
        recent_days=integer(30, 1, 3650),
        daily_index_limit=integer(100, 0, 1000000),
        daily_deep_limit=integer(20, 0, 100000),
    ),
    multimodal=obj(
        vision_upload_enabled=flag(False),
        vision_model=string(),
        storyboard_max_frames=integer(6, 1, 60),
    ),
    comments_policy=obj(
        enabled=flag(True),
        max_threads=integer(5, 0, 1000),
        max_replies_per_thread=integer(3, 0, 1000),
        min_quality_score=integer(40, 0, 100),
    ),
    cruise_policy=obj(
        enabled=flag(False),
        daily_minutes=integer(15, 0, 1440),
        daily_max_items=integer(10, 0, 100000),
        whitelist_sources=array(field("string", "", minLength=1), ["douyin_following", "bilibili_following"]),
        read_only=flag(True),
    ),
)
SETTINGS_PATCH_SCHEMA = {**CUSTOM_SETTINGS_SCHEMA, **FOUNDATION_SETTINGS_SCHEMA}
DEFAULT_CUSTOM_SETTINGS = {k: deepcopy(v["default"]) for k, v in SETTINGS_PATCH_SCHEMA.items()}


def _merge(base: dict, patch: dict) -> dict:
    result = deepcopy(base)
    for key, value in (patch or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def merge_with_legacy_settings(raw_settings: dict | None) -> dict:
    merged = _merge({**DEFAULT_SETTINGS, **DEFAULT_CUSTOM_SETTINGS}, raw_settings or {})
    # Cruising is an observation-only feature; no imported bundle may enable writes.
    if not isinstance(merged.get("cruise_policy"), dict):
        merged["cruise_policy"] = deepcopy(DEFAULT_SETTINGS["cruise_policy"])
    merged["cruise_policy"]["read_only"] = True
    return merged


def get_settings_schema_meta() -> list[dict]:
    labels = ["基础分类", "平台规则", "媒体抽帧", "模型路由", "界面偏好", "云端与移动端"]
    return [dict(id=k, label=label, **deepcopy(v)) for (k, v), label in zip(CUSTOM_SETTINGS_SCHEMA.items(), labels)]


def validate_settings_patch(patch: dict) -> tuple[dict, list[str]]:
    errors: list[str] = []
    invalid = object()

    def clean(value, spec, path):
        kind = spec["type"]
        expected = dict(object=dict, array=list, boolean=bool, integer=int, string=str)[kind]
        if type(value) is not expected:
            errors.append(f"{path}: expected {kind}")
            return invalid
        if kind == "object":
            if set(spec.get("required", [])) - value.keys():
                errors.append(f"{path}: missing required fields")
                return invalid
            result = {}
            dynamic_spec = spec.get("additionalProperties")
            if isinstance(dynamic_spec, dict) and not spec.get("properties"):
                for k, v in value.items():
                    item = clean(v, dynamic_spec, f"{path}.{k}")
                    if item is not invalid:
                        result[str(k)] = item
                return result
            for k, v in value.items():
                if k not in spec["properties"]:
                    errors.append(f"{path}.{k}: unknown field")
                    continue
                item = clean(v, spec["properties"][k], f"{path}.{k}")
                if item is not invalid:
                    result[k] = item
            return result
        if kind == "array":
            before = len(errors)
            result = [clean(v, spec["items"], f"{path}[{i}]") for i, v in enumerate(value)]
            if len(errors) != before:
                return invalid
            if path == "settings.taxonomy.categories":
                ids = [v["id"] for v in result]
                if (
                    len(set(ids)) != len(ids)
                    or {"vocab", "entertainment"}.intersection(ids)
                    or any(v["name"] in (ISOLATED_VOCAB_CATEGORY, ENTERTAINMENT_CATEGORY) for v in result)
                ):
                    errors.append(f"{path}: duplicate or reserved category")
                    return invalid
            return result
        if kind == "integer":
            clipped = max(spec["minimum"], min(spec["maximum"], value))
            if clipped != value:
                errors.append(f"{path}: clipped to {clipped}")
            return clipped
        if ("enum" in spec and value not in spec["enum"]) or (spec.get("minLength") and not value.strip()):
            errors.append(f"{path}: invalid value")
            return invalid
        return value

    result = clean(patch, {"type": "object", "properties": SETTINGS_PATCH_SCHEMA}, "settings")
    if result is invalid:
        return {}, errors

    ai = result.get("ai_routing")
    if isinstance(ai, dict) and ("low_max" in ai or "high_min" in ai):
        low = ai.get("low_max", DEFAULT_CUSTOM_SETTINGS["ai_routing"]["low_max"])
        high = ai.get("high_min", DEFAULT_CUSTOM_SETTINGS["ai_routing"]["high_min"])
        if low >= high:
            errors.append("settings.ai_routing: low_max must be less than high_min")
            ai.pop("low_max", None)
            ai.pop("high_min", None)
    cruise = result.get("cruise_policy")
    if isinstance(cruise, dict) and cruise.get("read_only") is False:
        errors.append("settings.cruise_policy.read_only: read-only mode is mandatory")
        cruise["read_only"] = True
    return result, errors


def _public(value):
    if isinstance(value, list):
        return [_public(item) for item in value]
    if isinstance(value, dict):
        return {
            k: _public(v)
            for k, v in value.items()
            if not any(part in k.lower() for part in ("token", "cookie", "secret", "api_key", "password", "webhook"))
            and k != "bark"
        }
    return deepcopy(value)


def export_settings_bundle(settings: dict, *, include_secrets: bool = False) -> dict:
    return {"version": 1, "settings": deepcopy(settings) if include_secrets else _public(settings)}


def import_settings_bundle(bundle: dict, current_settings: dict) -> dict:
    if not isinstance(bundle, dict) or bundle.get("version") != 1 or not isinstance(bundle.get("settings"), dict):
        raise ValueError("Invalid settings bundle")
    raw = deepcopy(bundle["settings"])
    # Do not erase existing secrets when importing sanitized or blank credential fields.
    for key in list(raw.keys()):
        if any(part in key.lower() for part in ("token", "cookie", "secret", "api_key", "password")):
            if not str(raw.get(key) or "").strip():
                raw.pop(key, None)
    custom, errors = validate_settings_patch({k: v for k, v in raw.items() if k in SETTINGS_PATCH_SCHEMA})
    if errors:
        raise ValueError(", ".join(errors))
    result = _merge(merge_with_legacy_settings(current_settings), {**raw, **custom})
    if result["ai_routing"]["low_max"] >= result["ai_routing"]["high_min"]:
        raise ValueError("Density thresholds overlap")
    return result
