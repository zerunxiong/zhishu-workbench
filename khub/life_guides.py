# -*- coding: utf-8 -*-
"""通用个人生活实践闭环：轻量记录、专属指南蒸馏与买前/做前把关。

本模块只依赖标准库，并直接复用 ``Store.con``。四路证据分别是购买记录、
实操体验、他人建议/足迹，以及知识库内与领域相关的高密度记录。默认所有
判断都在本地完成；可选 LLM 只润色说明文字，不允许改写本地核验的红黑榜。
"""
from __future__ import annotations

import hashlib
import inspect
import json
import re
import sqlite3
import time
import urllib.request
from datetime import datetime
from typing import Any, Callable


DOMAIN_TEMPLATES: dict[str, dict[str, Any]] = {
    "wardrobe": {
        "name": "穿搭与衣橱选品",
        "title": "穿搭指南",
        "fields": ["材质成分", "克重", "版型", "肩宽/尺码", "上身体感", "红黑榜"],
        "keywords": [
            "穿搭", "衣橱", "衣服", "卫衣", "t恤", "面料", "材质", "版型",
            "克重", "肩宽", "尺码", "纯棉", "涤纶", "聚酯纤维",
        ],
        "signal_terms": [
            "重磅纯棉", "精梳棉", "长绒棉", "纯棉", "涤纶", "聚酯纤维", "羊毛",
            "亚麻", "真丝", "氨纶", "锦纶", "莫代尔", "宽松", "修身", "落肩",
        ],
        "default_rules": [
            "下单前核对材质成分、克重、版型与肩宽/尺码，不只看模特图。",
            "优先参考自己的实穿体感；相似面料的负面复盘中提到的场景要重点避开。",
        ],
        "gap_hint": "补充常穿尺码、肩宽和不同季节的上身体感，减少仅凭商品图判断。",
    },
    "fitness": {
        "name": "健身与动作训练",
        "title": "健身指南",
        "fields": ["目标肌群", "器材", "组数/重量", "关节体感", "伤病避坑"],
        "keywords": [
            "健身", "训练", "动作", "目标肌群", "组数", "重量", "器材", "哑铃",
            "深蹲", "硬拉", "卧推", "拉伸", "膝盖", "腰部",
        ],
        "signal_terms": [
            "深蹲", "硬拉", "卧推", "划船", "推举", "平板支撑", "弓步", "哑铃",
            "杠铃", "弹力带", "徒手", "胸肌", "背肌", "臀腿", "核心", "膝盖", "腰部",
        ],
        "default_rules": [
            "训练前确认目标肌群、器材、组数与重量，并先完成针对性热身。",
            "关节刺痛、麻木或动作代偿时立即停止，不用疼痛换取完成组数。",
        ],
        "gap_hint": "补录训练重量、组数及关节体感，下一次才能安全地渐进超负荷。",
    },
    "meal_prep": {
        "name": "减脂餐与饮食做法",
        "title": "减脂餐指南",
        "fields": ["食材", "热量/蛋白配比", "耗时", "口味", "备菜采购清单"],
        "keywords": [
            "减脂餐", "减脂", "饮食", "食谱", "备菜", "食材", "热量", "蛋白",
            "鸡胸肉", "沙拉", "低脂", "卡路里", "采购清单",
        ],
        "signal_terms": [
            "鸡胸肉", "鸡蛋", "牛肉", "鱼", "虾", "豆腐", "西兰花", "燕麦",
            "糙米", "藜麦", "红薯", "玉米", "沙拉", "清蒸", "水煮", "空气炸锅",
            "油炸", "高糖", "低脂", "高蛋白",
        ],
        "default_rules": [
            "做餐前核对食材、估算热量与蛋白质，并确认总耗时可接受。",
            "按实际口味和饱腹感复盘，同时生成下一次备菜采购清单。",
        ],
        "gap_hint": "补齐单餐热量、蛋白质、耗时和口味复盘，避免只看“低脂”标签。",
    },
    "gear": {
        "name": "数码与好物选购",
        "title": "数码与好物选购指南",
        "fields": ["预算", "核心参数", "实测槽点", "替代方案"],
        "keywords": [
            "数码", "好物", "选购", "评测", "参数", "预算", "耳机", "键盘",
            "鼠标", "相机", "手机", "电脑", "显示器", "实测", "替代方案",
        ],
        "signal_terms": [
            "续航", "降噪", "延迟", "重量", "屏幕", "刷新率", "分辨率", "接口",
            "内存", "硬盘", "电池", "散热", "噪音", "保修", "二手", "退货",
        ],
        "default_rules": [
            "先定预算与必需参数，再比较实测槽点，不被用不到的堆料牵着走。",
            "至少保留一个替代方案，并核对退换、保修和长期使用成本。",
        ],
        "gap_hint": "补充预算上限、必需参数和真实使用场景，并记录一个可替代选项。",
    },
}

ENTRY_TYPES = {"purchase", "experience", "advice", "footprint"}
PLATFORMS = {"taobao", "jd", "pdd", "douyin_mall", "manual"}
VERDICTS = {"love", "ok", "avoid"}

_PLATFORM_ALIASES = {
    "淘宝": "taobao", "天猫": "taobao", "taobao": "taobao", "tmall": "taobao",
    "京东": "jd", "jd": "jd", "拼多多": "pdd", "pdd": "pdd",
    "抖音": "douyin_mall", "抖音商城": "douyin_mall", "douyin": "douyin_mall",
    "douyin_mall": "douyin_mall", "手动": "manual", "手工": "manual", "manual": "manual",
}
_TYPE_ALIASES = {
    "purchase": "purchase", "购买": "purchase", "已购": "purchase", "订单": "purchase",
    "experience": "experience", "体验": "experience", "实穿": "experience",
    "实做": "experience", "复盘": "experience", "advice": "advice", "建议": "advice",
    "指导": "advice", "footprint": "footprint", "足迹": "footprint", "浏览": "footprint",
}
_VERDICT_ALIASES = {
    "love": "love", "喜欢": "love", "推荐": "love", "红榜": "love", "好用": "love",
    "ok": "ok", "一般": "ok", "中立": "ok", "尚可": "ok",
    "avoid": "avoid", "避坑": "avoid", "踩雷": "avoid", "黑榜": "avoid", "不喜欢": "avoid",
}

_TITLE_KEYS = ("title", "name", "product_title", "item_title", "标题", "名称", "商品名称")
_NOTE_KEYS = ("notes", "note", "review", "comment", "feedback", "备注", "复盘", "体感", "评价")
_PRICE_KEYS = ("price", "amount", "paid", "价格", "实付", "付款金额")
_EXTERNAL_ID_KEYS = ("external_id", "order_id", "item_id", "product_id", "entry_id", "id", "订单号", "商品id")
_URL_KEYS = ("source_url", "url", "link", "链接", "商品链接")
_ATTR_KEYS = ("attributes", "attrs", "attributes_json", "规格参数", "属性")
_KNOWN_ATTR_KEYS = {
    "material", "composition", "材质", "成分", "面料", "size", "尺码", "肩宽",
    "shoulder_width", "weight", "克重", "版型", "fit", "食材", "配料", "ingredients",
    "calories", "热量", "protein", "蛋白质", "prep_time", "耗时", "口味", "taste",
    "器材", "equipment", "目标肌群", "target_muscle", "组数", "sets", "重量",
    "参数", "specs", "核心参数", "预算", "budget", "替代方案", "alternative",
}
_META_KEYS = set(
    _TITLE_KEYS + _NOTE_KEYS + _PRICE_KEYS + _EXTERNAL_ID_KEYS + _URL_KEYS + _ATTR_KEYS
) | {
    "domain", "platform", "source", "平台", "entry_type", "type", "记录类型",
    "verdict", "结论", "红黑榜", "record_id", "created_at", "created", "时间",
}

_NEGATIVE_CUES = (
    "踩雷", "避坑", "避开", "不要", "不推荐", "不喜欢", "闷热", "不透气", "起球",
    "刺痛", "疼痛", "伤膝", "伤腰", "受伤", "不适", "拉肚子", "油腻", "难吃",
    "饥饿", "噪音", "断连", "卡顿", "发热", "缺点", "槽点", "智商税", "翻车",
)
_POSITIVE_CUES = (
    "喜欢", "推荐", "好穿", "透气", "舒服", "舒适", "挺括", "好用", "稳定",
    "好吃", "饱腹", "高蛋白", "低脂", "省力", "顺滑", "清晰", "耐用", "值得",
)

_MATERIAL_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*[%％]\s*)?"
    r"(?:重磅|精梳|长绒|有机)?(?:纯棉|涤纶|聚酯纤维|羊毛|亚麻|真丝|氨纶|锦纶|莫代尔|棉)"
    r"(?:\s*\d+(?:\.\d+)?\s*[%％])?",
    re.I,
)
_WEIGHT_RE = re.compile(r"(?:克重\s*)?\d{2,4}\s*(?:g|克)(?![\w])", re.I)
_MEASURE_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:kcal|千卡|大卡|卡路里|克蛋白质|分钟|小时|gb|tb|mah|hz|英寸|元)",
    re.I,
)


def _connection(store: Any) -> sqlite3.Connection:
    if isinstance(store, sqlite3.Connection):
        return store
    con = getattr(store, "con", None)
    if isinstance(con, sqlite3.Connection):
        return con
    raise TypeError("store 必须是 Store 或 sqlite3.Connection")


def _rows(cursor: sqlite3.Cursor) -> list[dict]:
    names = [d[0] for d in cursor.description or ()]
    return [dict(row) if isinstance(row, sqlite3.Row) else dict(zip(names, row)) for row in cursor.fetchall()]


def _json_dict(raw: Any) -> dict:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str) and raw.strip():
        try:
            value = json.loads(raw)
            return value if isinstance(value, dict) else {"text": raw}
        except (TypeError, ValueError):
            return {"text": raw}
    return {}


def _clean_domain(domain: str) -> str:
    value = re.sub(r"\s+", "_", (domain or "").strip().lower())
    if not value:
        raise ValueError("domain 不能为空")
    return value


def ensure_life_tables(store: Any) -> sqlite3.Connection:
    """在现有连接上幂等建表，不修改 Store 的全局 SCHEMA。"""
    con = _connection(store)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS life_entries (
          id TEXT PRIMARY KEY,
          domain TEXT,
          entry_type TEXT,
          platform TEXT,
          title TEXT,
          price REAL,
          attributes_json TEXT,
          verdict TEXT,
          notes TEXT,
          record_id TEXT,
          created_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_life_entries_domain
          ON life_entries(domain, created_at DESC, id);
        CREATE TABLE IF NOT EXISTS life_guides (
          domain TEXT PRIMARY KEY,
          title TEXT,
          guide_json TEXT,
          markdown TEXT,
          updated_at REAL
        );
        """
    )
    con.commit()
    return con


def list_domain_templates() -> list[dict]:
    """返回内置和运行时注册的领域模板副本。"""
    return [
        {"domain": domain, **json.loads(json.dumps(template, ensure_ascii=False))}
        for domain, template in DOMAIN_TEMPLATES.items()
    ]


def get_domain_template(domain: str) -> dict:
    key = _clean_domain(domain)
    if key in DOMAIN_TEMPLATES:
        return {"domain": key, **json.loads(json.dumps(DOMAIN_TEMPLATES[key], ensure_ascii=False))}
    return {
        "domain": key,
        "name": key,
        "title": f"{key}实践指南",
        "fields": ["目标", "关键参数", "实操体感", "红黑榜"],
        "keywords": [key],
        "signal_terms": [],
        "default_rules": ["先核对关键参数与自身目标，小成本实践后再复盘，不盲目照搬。"],
        "gap_hint": "补充一条真实实践复盘和关键参数，让后续判断有更可靠的依据。",
        "custom": True,
    }


def register_domain_template(domain: str, template: dict | None = None, **kwargs) -> dict:
    """注册轻量自定义领域；未注册的新领域也可直接使用通用模板。"""
    key = _clean_domain(domain)
    data = dict(template or {})
    data.update(kwargs)
    base = get_domain_template(key)
    base.pop("domain", None)
    base.pop("custom", None)
    for field in ("name", "title", "gap_hint"):
        if data.get(field):
            base[field] = str(data[field]).strip()
    for field in ("fields", "keywords", "signal_terms", "default_rules"):
        if field in data:
            value = data[field]
            if not isinstance(value, (list, tuple)):
                raise TypeError(f"{field} 必须是列表")
            base[field] = [str(x).strip() for x in value if str(x).strip()]
    DOMAIN_TEMPLATES[key] = base
    return get_domain_template(key)


def _first(item: dict, keys: tuple[str, ...], default: Any = "") -> Any:
    for key in keys:
        value = item.get(key)
        if value is not None and value != "":
            return value
    return default


def _price(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))
    return float(match.group(0)) if match else None


def _timestamp(value: Any) -> float:
    if isinstance(value, (int, float)) and value > 0:
        return float(value)
    raw = str(value or "").strip()
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
        except ValueError:
            pass
    return time.time()


def _normalise_item(domain: str, item: dict) -> dict:
    if not isinstance(item, dict):
        raise ValueError("记录必须是 JSON 对象")
    title = str(_first(item, _TITLE_KEYS, "")).strip()
    if not title:
        raise ValueError("缺少标题/名称")

    raw_platform = str(_first(item, ("platform", "source", "平台"), "manual")).strip().lower()
    platform = _PLATFORM_ALIASES.get(raw_platform, raw_platform)
    if platform not in PLATFORMS:
        platform = "manual"
    raw_type = str(_first(item, ("entry_type", "type", "记录类型"), "purchase")).strip().lower()
    entry_type = _TYPE_ALIASES.get(raw_type, raw_type)
    if entry_type not in ENTRY_TYPES:
        entry_type = "purchase"
    raw_verdict = str(_first(item, ("verdict", "结论", "红黑榜"), "ok")).strip().lower()
    verdict = _VERDICT_ALIASES.get(raw_verdict, raw_verdict)
    if verdict not in VERDICTS:
        verdict = "ok"

    attributes = _json_dict(_first(item, _ATTR_KEYS, {}))
    for key, value in item.items():
        if key not in _META_KEYS and (key in _KNOWN_ATTR_KEYS or key not in attributes):
            if value is not None and value != "":
                attributes[key] = value
    source_url = str(_first(item, _URL_KEYS, "")).strip()
    external_id = str(_first(item, _EXTERNAL_ID_KEYS, "")).strip()
    if source_url:
        attributes["source_url"] = source_url
    if external_id:
        attributes["external_id"] = external_id

    notes = str(_first(item, _NOTE_KEYS, "")).strip()
    record_id = str(item.get("record_id") or "").strip()
    identity = (
        f"external:{entry_type}:{platform}:{external_id}" if external_id
        else f"url:{entry_type}:{source_url}" if source_url
        else "content:" + json.dumps(
            [entry_type, platform, title.casefold(), _price(_first(item, _PRICE_KEYS)), attributes, notes, record_id],
            ensure_ascii=False, sort_keys=True, default=str,
        )
    )
    digest = hashlib.sha256(f"{domain}|{identity}".encode("utf-8")).hexdigest()[:24]
    return {
        "id": f"life_{digest}",
        "domain": domain,
        "entry_type": entry_type,
        "platform": platform,
        "title": title,
        "price": _price(_first(item, _PRICE_KEYS)),
        "attributes": attributes,
        "verdict": verdict,
        "notes": notes,
        "record_id": record_id,
        "created_at": _timestamp(_first(item, ("created_at", "created", "时间"))),
    }


def import_lightweight_records(store: Any, domain: str, items: list[dict]) -> dict:
    """导入订单、足迹或手动复盘；稳定内容哈希与 ``INSERT OR IGNORE`` 双重去重。"""
    key = _clean_domain(domain)
    if not isinstance(items, list):
        raise TypeError("items 必须是 list[dict]")
    con = ensure_life_tables(store)
    imported_ids: list[str] = []
    duplicates = 0
    errors: list[dict] = []
    seen: set[str] = set()
    sql = (
        "INSERT OR IGNORE INTO life_entries"
        "(id,domain,entry_type,platform,title,price,attributes_json,verdict,notes,record_id,created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)"
    )
    with con:
        for index, raw in enumerate(items):
            try:
                item = _normalise_item(key, raw)
                if item["id"] in seen:
                    duplicates += 1
                    continue
                seen.add(item["id"])
                cur = con.execute(
                    sql,
                    (
                        item["id"], item["domain"], item["entry_type"], item["platform"],
                        item["title"], item["price"],
                        json.dumps(item["attributes"], ensure_ascii=False, sort_keys=True, default=str),
                        item["verdict"], item["notes"], item["record_id"], item["created_at"],
                    ),
                )
                if cur.rowcount == 1:
                    imported_ids.append(item["id"])
                else:
                    duplicates += 1
            except (TypeError, ValueError) as exc:
                errors.append({"index": index, "error": str(exc)})
    return {
        "domain": key,
        "total": len(items),
        "imported": len(imported_ids),
        "duplicates": duplicates,
        "failed": len(errors),
        "skipped": duplicates + len(errors),
        "entry_ids": imported_ids,
        "errors": errors,
    }


def list_life_entries(store: Any, domain: str, *, limit: int = 500) -> list[dict]:
    con = ensure_life_tables(store)
    rows = _rows(con.execute(
        "SELECT * FROM life_entries WHERE domain=? ORDER BY created_at DESC, id LIMIT ?",
        (_clean_domain(domain), max(1, min(5000, int(limit)))),
    ))
    for row in rows:
        row["attributes"] = _json_dict(row.pop("attributes_json", "{}"))
    return rows


def _flatten_text(value: Any, prefix: str = "") -> list[str]:
    out: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key) in {"source_url", "external_id"}:
                continue
            out.extend(_flatten_text(item, f"{prefix}{key}: "))
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            out.extend(_flatten_text(item, prefix))
    elif value is not None and str(value).strip():
        out.append(f"{prefix}{value}")
    return out


def _knowledge_records(store: Any, template: dict) -> list[dict]:
    con = _connection(store)
    domain_key = str(template.get("domain") or "").strip().lower()
    try:
        rows = _rows(con.execute(
            "SELECT record_id,platform,title,author,source_url,media_type,density_score,density_tier,"
            "one_liner,summary,key_points_json,tags_json,transcript,images_json,extra_json,created_at FROM records "
            "WHERE density_tier IN ('high','medium') OR COALESCE(density_score,0)>=45 "
            "ORDER BY density_score DESC, updated_at DESC LIMIT 800"
        ))
    except (sqlite3.Error, AttributeError):
        return []
    keywords = [str(x).casefold() for x in template.get("keywords") or [] if str(x).strip()]
    out = []
    for row in rows:
        extra = _json_dict(row.get("extra_json"))
        row["extra"] = extra
        explicit_domain = str(extra.get("life_domain") or "").strip().lower()
        text = "\n".join(str(row.get(k) or "") for k in (
            "title", "one_liner", "summary", "key_points_json", "tags_json", "transcript"
        ))
        subcat = str(extra.get("subcategory") or "")
        dm_note = str(extra.get("dm_note") or "")
        combined = f"{text}\n{subcat}\n{dm_note}".casefold()
        if explicit_domain == domain_key or any(keyword in combined for keyword in keywords):
            row["text"] = text
            out.append(row)
    return out


def _canonical_term(term: str) -> str:
    value = re.sub(r"\s+", " ", term.strip().casefold()).replace("％", "%")
    compact = re.sub(r"\s+", "", value)
    if "聚酯纤维" in compact or "涤纶" in compact:
        return "涤纶"
    if "重磅" in compact and "棉" in compact:
        return "重磅纯棉"
    if "精梳棉" in compact:
        return "精梳棉"
    if "长绒棉" in compact:
        return "长绒棉"
    if "纯棉" in compact or re.search(r"(?:^|\d|%)棉$", compact):
        return "纯棉"
    if compact in {"棉", "100%棉"} or re.fullmatch(
        r"(?:\d+(?:\.\d+)?%棉|棉\d+(?:\.\d+)?%)", compact
    ):
        return "纯棉"
    return value


def _term_aliases(term: str) -> set[str]:
    canonical = _canonical_term(term)
    aliases = {canonical}
    if canonical == "涤纶":
        aliases |= {"聚酯纤维", "涤纶"}
    elif canonical == "纯棉":
        aliases |= {"纯棉", "100%棉", "棉"}
    else:
        aliases.add(term)
    return {re.sub(r"\s+", "", x.casefold()) for x in aliases if x}


def _classify_text(text: str) -> str:
    value = text or ""
    positive_text = value
    for phrase in ("不闷热", "不疼痛", "不难受", "不过敏", "不卡顿"):
        positive_text = positive_text.replace(phrase, "舒适")
    negative_text = re.sub(r"不闷热|不疼痛|不难受|不过敏|不卡顿", "", positive_text)
    if any(cue in negative_text for cue in _NEGATIVE_CUES):
        return "avoid"
    positive_text = positive_text.replace("不推荐", "").replace("不喜欢", "")
    if any(cue in positive_text for cue in _POSITIVE_CUES):
        return "love"
    return ""


def _extract_terms(domain: str, title: str, attributes: dict, notes: str) -> list[str]:
    template = get_domain_template(domain)
    attr_parts = _flatten_text(attributes)
    attr_text = "\n".join(attr_parts)
    full_text = "\n".join([title, attr_text, notes])
    found: list[str] = []

    def add(term: Any):
        value = re.sub(r"\s+", " ", str(term or "")).strip(" ,，。;；:：")
        if not value or len(value) > 48:
            return
        canonical = _canonical_term(value)
        if canonical and all(_canonical_term(old) != canonical for old in found):
            found.append(value)

    if domain == "wardrobe" or any(k in attr_text for k in ("材质", "成分", "面料")):
        for match in _MATERIAL_RE.finditer(full_text):
            add(match.group(0))
        for match in _WEIGHT_RE.finditer(full_text):
            add(match.group(0))
    for match in _MEASURE_RE.finditer(full_text):
        add(match.group(0))
    for term in template.get("signal_terms") or []:
        if str(term).casefold() in full_text.casefold():
            add(term)

    # 自定义领域及结构化参数保留短值；价格、链接、订单号不是可复用偏好。
    for key, value in (attributes or {}).items():
        if str(key) in {"price", "amount", "budget", "预算", "source_url", "external_id"}:
            continue
        for part in re.split(r"[/、,，;；|]+", str(value)):
            part = part.strip()
            if not part or len(part) > 32:
                continue
            before = len(found)
            for match in _MATERIAL_RE.finditer(part):
                add(match.group(0))
            for term in template.get("signal_terms") or []:
                if str(term).casefold() in part.casefold():
                    add(term)
            if len(found) == before and (key in _KNOWN_ATTR_KEYS or domain not in DOMAIN_TEMPLATES):
                add(part)
    return found[:24]


def _entry_signals(entry: dict) -> list[dict]:
    domain = entry["domain"]
    attributes = entry.get("attributes") or {}
    notes = entry.get("notes") or ""
    title = entry.get("title") or ""
    terms = _extract_terms(domain, title, attributes, notes)
    verdict = entry.get("verdict") or ""
    clauses = [x.strip() for x in re.split(r"[。！？!?；;，,\n]+", "\n".join([title, notes])) if x.strip()]
    source_id = entry.get("id") or entry.get("record_id") or ""
    signals: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for raw_term in terms:
        canonical = _canonical_term(raw_term)
        if verdict in ("love", "avoid"):
            polarity = verdict
            reason = notes or ("历史标记为喜欢" if verdict == "love" else "历史标记为踩雷")
        else:
            related = [c for c in clauses if any(alias in re.sub(r"\s+", "", c.casefold()) for alias in _term_aliases(raw_term))]
            context = "；".join(related) or notes or title
            polarity = _classify_text(context)
            reason = "；".join(related) or context
        if not polarity or (polarity, canonical) in seen:
            continue
        seen.add((polarity, canonical))
        signals.append({
            "polarity": polarity, "term": canonical, "sample": raw_term,
            "reason": reason[:180], "source_id": source_id,
        })
    return signals


def _knowledge_entry(record: dict, domain: str) -> dict:
    return {
        "id": "", "record_id": record.get("record_id") or "", "domain": domain,
        "title": record.get("title") or "", "notes": record.get("text") or "",
        "attributes": {}, "verdict": "", "entry_type": "advice",
    }


def _aggregate_signals(entries: list[dict], knowledge: list[dict], domain: str) -> tuple[list[dict], list[dict]]:
    buckets: dict[tuple[str, str], dict] = {}
    all_entries = entries + [_knowledge_entry(record, domain) for record in knowledge]
    for entry in all_entries:
        for signal in _entry_signals(entry):
            key = (signal["polarity"], signal["term"])
            bucket = buckets.setdefault(key, {
                "term": signal["term"], "count": 0, "reasons": [],
                "samples": [], "entry_ids": [], "record_ids": [],
            })
            bucket["count"] += 1
            if signal["reason"] and signal["reason"] not in bucket["reasons"]:
                bucket["reasons"].append(signal["reason"])
            if signal["sample"] and signal["sample"] not in bucket["samples"]:
                bucket["samples"].append(signal["sample"])
            source_id = signal.get("source_id") or ""
            if source_id.startswith("life_"):
                bucket["entry_ids"].append(source_id)
            elif source_id and source_id not in bucket["record_ids"]:
                bucket["record_ids"].append(source_id)

    lists = {"love": [], "avoid": []}
    for (polarity, _), bucket in buckets.items():
        bucket["evidence_count"] = bucket["count"]
        bucket["reason"] = bucket["reasons"][0] if bucket["reasons"] else ""
        bucket["entry_ids"] = list(dict.fromkeys(bucket["entry_ids"]))
        lists[polarity].append(bucket)
    for values in lists.values():
        values.sort(key=lambda x: (-x["count"], x["term"]))
    return lists["love"][:24], lists["avoid"][:24]


def _entry_citation(entry: dict) -> dict:
    attrs = entry.get("attributes") or {}
    excerpt = entry.get("notes") or "；".join(_flatten_text(attrs))
    return {
        "id": f"entry:{entry['id']}", "source_type": entry["entry_type"],
        "entry_id": entry["id"], "record_id": entry.get("record_id") or "",
        "title": entry.get("title") or "", "platform": entry.get("platform") or "manual",
        "verdict": entry.get("verdict") or "ok", "excerpt": excerpt[:240],
    }


def _knowledge_citation(record: dict) -> dict:
    return {
        "id": f"record:{record.get('record_id') or ''}", "source_type": "knowledge",
        "entry_id": "", "record_id": record.get("record_id") or "",
        "title": record.get("title") or "", "platform": record.get("platform") or "",
        "media_type": record.get("media_type") or "", "density_score": record.get("density_score") or 0,
        "excerpt": (record.get("one_liner") or record.get("summary") or record.get("text") or "")[:240],
    }


def _default_http_post(url: str, headers: dict, payload: dict, timeout: int = 30) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers}, method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _invoke_post(fn: Callable, url: str, headers: dict, payload: dict) -> Any:
    """兼容项目内两种测试桩：(url, headers, payload) 与 (url, payload, headers)。"""
    try:
        signature = inspect.signature(fn)
        params = list(signature.parameters.values())
        names = [p.name for p in params]
        if len(params) >= 2 and names[1] in {"payload", "body", "data"}:
            return fn(url, payload, headers)
        if "timeout" in names or len(params) >= 4:
            return fn(url, headers, payload, timeout=30)
        return fn(url, headers, payload)
    except (ValueError, TypeError):
        return fn(url, headers, payload)


def _parse_llm_json(response: Any) -> dict:
    if isinstance(response, dict) and "choices" in response:
        response = response["choices"][0]["message"]["content"]
    elif isinstance(response, dict) and isinstance(response.get("content"), list):
        response = "".join(
            block.get("text", "") for block in response["content"]
            if isinstance(block, dict) and block.get("type") == "text"
        )
    if isinstance(response, dict):
        return response
    if isinstance(response, (bytes, bytearray)):
        response = response.decode("utf-8")
    text = str(response or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    try:
        value = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("LLM 未返回 JSON")
        value = json.loads(text[start:end + 1])
    if not isinstance(value, dict):
        raise ValueError("LLM JSON 顶层不是对象")
    return value


def _polish_guide(guide: dict, settings: dict | None, http_post: Callable | None) -> tuple[dict, str]:
    cfg = settings or {}
    api_key = str(cfg.get("llm_api_key") or cfg.get("api_key") or cfg.get("openai_api_key") or "").strip()
    if not api_key or cfg.get("llm_polish") is False:
        return guide, "local"
    base_url = str(cfg.get("llm_base_url") or cfg.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    model = str(cfg.get("llm_model") or cfg.get("model") or "gpt-4o-mini")
    url = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
    local_payload = {
        "domain": guide["domain"], "title": guide["title"], "user_goal": guide["user_goal"],
        "red_list": guide["red_list"], "black_list": guide["black_list"],
        "hard_rules": guide["hard_rules"], "next_actions": guide["next_actions"],
    }
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": (
                "你是个人生活实践指南编辑。只能依据输入证据润色，禁止新增事实、数字或推荐。"
                "严格输出 JSON：{\"overview\":\"一句话摘要\",\"hard_rules\":[\"...\"],"
                "\"next_actions\":[\"...\"]}。红黑榜由本地系统保管，不需要输出。"
            )},
            {"role": "user", "content": json.dumps(local_payload, ensure_ascii=False)},
        ],
        "temperature": 0.2,
        "max_tokens": 1000,
        "response_format": {"type": "json_object"},
    }
    try:
        response = _invoke_post(
            http_post or _default_http_post, url, {"Authorization": f"Bearer {api_key}"}, body
        )
        polished = _parse_llm_json(response)
        for field in ("hard_rules", "next_actions"):
            values = polished.get(field)
            if isinstance(values, list):
                cleaned = [str(x).strip() for x in values if str(x).strip()][:12]
                if cleaned:
                    guide[field] = cleaned
        overview = str(polished.get("overview") or "").strip()
        if overview:
            guide["overview"] = overview[:500]
        guide["generated_by"] = "llm_polished"
        return guide, "ok"
    except Exception as exc:
        guide["polish_error"] = type(exc).__name__
        return guide, "fallback_local"


def _render_markdown(guide: dict) -> str:
    lines = [f"# {guide['title']}", ""]
    if guide.get("user_goal"):
        lines += [f"> 当前目标：{guide['user_goal']}", ""]
    lines += [
        guide.get("overview") or "只相信自己的真实实践与可回溯证据：红榜优先复用，黑榜提前拦截，缺口继续补录。",
        "", "## 红榜｜已验证喜欢", "",
    ]
    if guide["red_list"]:
        for item in guide["red_list"]:
            lines.append(f"- **{item['term']}**（{item['count']} 条依据）：{item.get('reason') or '历史体验良好'}")
    else:
        lines.append("- 暂无，先补一条真实喜欢且可复用的体验。")
    lines += ["", "## 黑榜｜已踩雷避坑", ""]
    if guide["black_list"]:
        for item in guide["black_list"]:
            lines.append(f"- **{item['term']}**（{item['count']} 条依据）：{item.get('reason') or '历史体验不佳'}")
    else:
        lines.append("- 暂无历史踩雷记录。")
    lines += ["", "## 下次执行硬指标", ""]
    lines += [f"- {rule}" for rule in guide["hard_rules"]]
    lines += ["", "## 当前缺口与下一步", ""]
    lines += [f"- {action}" for action in guide["next_actions"]]
    counts = guide["source_counts"]
    lines += [
        "", "## 引用依据", "",
        f"购买 {counts['purchases']} 条｜实操体验 {counts['experiences']} 条｜"
        f"建议/足迹 {counts['advice']} 条｜高密知识 {counts['knowledge']} 条", "",
    ]
    for citation in guide["citations"]:
        lines.append(
            f"- [{citation['source_type']}] {citation['title']}（{citation['id']}）：{citation.get('excerpt') or ''}"
        )
    lines += ["", f"_生成方式：{guide.get('generated_by', 'local')}；更新时间：{guide['updated_at']:.0f}_", ""]
    return "\n".join(lines)


def build_domain_guide(
    store: Any,
    domain: str,
    *,
    user_goal: str = "",
    settings: dict | None = None,
    http_post: Callable | None = None,
) -> dict:
    """融合购买、体验、建议/足迹与高密知识，生成并持久化个人专属指南。"""
    key = _clean_domain(domain)
    con = ensure_life_tables(store)
    template = get_domain_template(key)
    entries = list_life_entries(store, key)
    knowledge = _knowledge_records(store, template)
    red_list, black_list = _aggregate_signals(entries, knowledge, key)
    source_counts = {
        "purchases": sum(x["entry_type"] == "purchase" for x in entries),
        "experiences": sum(x["entry_type"] == "experience" for x in entries),
        "advice": sum(x["entry_type"] in ("advice", "footprint") for x in entries),
        "knowledge": len(knowledge),
    }
    hard_rules = list(template.get("default_rules") or [])
    if user_goal.strip():
        hard_rules.insert(0, f"所有选择先服务于当前目标：{user_goal.strip()}")
    for item in black_list[:5]:
        hard_rules.append(f"避开 {item['term']}：{item.get('reason') or '已有负面历史'}。")
    for item in red_list[:3]:
        hard_rules.append(f"同等条件下优先 {item['term']}，但仍需核对本次具体参数。")
    hard_rules = list(dict.fromkeys(hard_rules))

    next_actions = []
    if not source_counts["purchases"]:
        next_actions.append("补录一条已购/候选记录，建立可对照的样本。")
    if not source_counts["experiences"]:
        next_actions.append("完成一次实穿、实做或实测复盘，别只停留在收藏和下单。")
    if not source_counts["advice"]:
        next_actions.append("补充一条他人建议或浏览足迹，并标记可验证的关键点。")
    if not source_counts["knowledge"]:
        next_actions.append(f"收录一条与{template['name']}相关的高密视频或图文，补足外部方法依据。")
    if not any((x.get("attributes") or {}) for x in entries):
        next_actions.append(template["gap_hint"])
    if not next_actions:
        next_actions.append("本周按硬指标再实践一次，并补具体参数与体感，让指南继续迭代。")
        next_actions.append(template["gap_hint"])

    now = time.time()
    guide = {
        "domain": key, "title": f"个人专属{template['title']}", "user_goal": user_goal.strip(),
        "red_list": red_list, "black_list": black_list, "hard_rules": hard_rules,
        "next_actions": next_actions,
        "citations": [_entry_citation(x) for x in entries] + [_knowledge_citation(x) for x in knowledge],
        "source_counts": source_counts, "entry_count": len(entries),
        "knowledge_count": len(knowledge), "generated_by": "local", "updated_at": now,
    }
    guide, polish_status = _polish_guide(guide, settings, http_post)
    guide["polish_status"] = polish_status
    markdown = _render_markdown(guide)
    with con:
        con.execute(
            "INSERT OR REPLACE INTO life_guides(domain,title,guide_json,markdown,updated_at) VALUES(?,?,?,?,?)",
            (key, guide["title"], json.dumps(guide, ensure_ascii=False), markdown, now),
        )
    return {**guide, "markdown": markdown}


def get_domain_guide(store: Any, domain: str) -> dict | None:
    con = ensure_life_tables(store)
    rows = _rows(con.execute("SELECT * FROM life_guides WHERE domain=?", (_clean_domain(domain),)))
    if not rows:
        return None
    row = rows[0]
    try:
        guide = json.loads(row.get("guide_json") or "{}")
    except ValueError:
        return None
    guide["markdown"] = row.get("markdown") or ""
    guide["updated_at"] = row.get("updated_at") or guide.get("updated_at") or 0
    return guide


def _candidate_text(candidate: dict) -> str:
    ignored = {"source_url", "url", "link", "链接"}
    parts = []
    for key, value in (candidate or {}).items():
        if key not in ignored:
            parts.extend(_flatten_text(value))
    return "\n".join(parts)


def _matches(signal: dict, text: str) -> bool:
    compact = re.sub(r"\s+", "", text.casefold()).replace("％", "%")
    terms = set(_term_aliases(signal.get("term") or ""))
    # 匹配规范化术语而非完整样本，因此涤纶 35% 与聚酯纤维 40% 能互相召回。
    for alias in terms:
        if not alias:
            continue
        if alias.isascii() and alias.isalnum():
            # 防止尺码 M 误中 48cm、420g 误中 1420g。
            if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", compact):
                return True
        elif alias in compact:
            return True
    return False


def _risk_text(domain: str, item: dict) -> str:
    reason = item.get("reason") or "历史体验不佳"
    count = int(item.get("count") or item.get("evidence_count") or 1)
    sample = next((x for x in item.get("samples") or [] if x), item.get("term") or "")
    if domain == "wardrobe" and _canonical_term(sample) in {"涤纶", "纯棉", "精梳棉", "长绒棉"}:
        return f"含{sample}：历史记录 {count} 次反馈{reason}"
    return f"命中历史踩雷「{item.get('term')}」：历史记录 {count} 次反馈{reason}"


def _strength_text(item: dict) -> str:
    count = int(item.get("count") or item.get("evidence_count") or 1)
    return f"命中已验证偏好「{item.get('term')}」：{item.get('reason') or '历史体验良好'}（{count} 条依据）"


def _as_signal(item: Any) -> dict | None:
    if isinstance(item, str) and item.strip():
        return {"term": item.strip(), "count": 1, "reason": "", "samples": [item.strip()]}
    if isinstance(item, dict) and str(item.get("term") or item.get("item") or "").strip():
        value = dict(item)
        value["term"] = str(value.get("term") or value.get("item")).strip()
        return value
    return None


def _candidate_fields(candidate: dict) -> dict[str, Any]:
    fields: dict[str, Any] = {}

    def walk(value: Any):
        if isinstance(value, dict):
            for key, item in value.items():
                fields[str(key).casefold()] = item
                walk(item)
    walk(candidate)
    return fields


def _number(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d+(?:\.\d+)?", str(value or "").replace(",", ""))
    return float(match.group(0)) if match else None


def _check_structured_rule(rule: dict, candidate: dict, text: str) -> tuple[str, str]:
    """返回 (violation, warning)，缺失信息只警告，不武断判 avoid。"""
    field = str(rule.get("field") or "").strip().casefold()
    op = str(rule.get("operator") or rule.get("op") or "required").strip().lower()
    expected = rule.get("value", rule.get("expected"))
    label = str(rule.get("label") or rule.get("rule") or f"{field} {op} {expected}")
    fields = _candidate_fields(candidate)
    aliases = {
        "price": ("price", "价格", "amount"), "material": ("material", "材质", "成分", "面料"),
        "calories": ("calories", "热量"), "protein": ("protein", "蛋白质"),
    }
    actual = None
    for key in aliases.get(field, (field,)):
        if key in fields and not isinstance(fields[key], (dict, list)):
            actual = fields[key]
            break
    if op in {"required", "present"}:
        return "", "" if actual not in (None, "") else f"缺少「{label}」所需信息"
    if actual in (None, ""):
        return "", f"无法核验硬指标「{label}」"
    if op in {"<=", "lte", "max", "不超过", ">=", "gte", "min", "至少", "<", ">"}:
        left, right = _number(actual), _number(expected)
        if left is None or right is None:
            return "", f"无法核验硬指标「{label}」"
        okay = {
            "<=": left <= right, "lte": left <= right, "max": left <= right, "不超过": left <= right,
            ">=": left >= right, "gte": left >= right, "min": left >= right, "至少": left >= right,
            "<": left < right, ">": left > right,
        }[op]
        return ("" if okay else f"硬指标未满足：{label}（实际 {actual}）"), ""
    if op in {"contains", "包含"}:
        haystack = str(actual) if actual is not None else text
        return ("" if str(expected).casefold() in haystack.casefold() else f"硬指标未满足：{label}"), ""
    if op in {"not_contains", "exclude", "禁止"}:
        return (f"硬指标未满足：{label}" if str(expected).casefold() in text.casefold() else ""), ""
    return "", ""


def evaluate_candidate(store: Any, domain: str, candidate: dict) -> dict:
    """以已保存指南为基准做一秒把关；尚无指南时先做一次纯本地构建。"""
    key = _clean_domain(domain)
    if not isinstance(candidate, dict):
        raise TypeError("candidate 必须是 dict")
    guide = get_domain_guide(store, key) or build_domain_guide(store, key)
    text = _candidate_text(candidate)
    matched_risks: list[str] = []
    matched_strengths: list[str] = []
    matched_entry_ids: list[str] = []
    matched_record_ids: list[str] = []
    risk_count = 0
    strength_count = 0

    for raw in guide.get("black_list") or []:
        signal = _as_signal(raw)
        if signal and _matches(signal, text):
            matched_risks.append(_risk_text(key, signal))
            risk_count += int(signal.get("count") or 1)
            matched_entry_ids.extend(signal.get("entry_ids") or [])
            matched_record_ids.extend(signal.get("record_ids") or [])
    for raw in guide.get("red_list") or []:
        signal = _as_signal(raw)
        if signal and _matches(signal, text):
            matched_strengths.append(_strength_text(signal))
            strength_count += int(signal.get("count") or 1)
            matched_entry_ids.extend(signal.get("entry_ids") or [])
            matched_record_ids.extend(signal.get("record_ids") or [])

    warnings: list[str] = []
    hard_rule_violations: list[str] = []
    for raw_rule in guide.get("hard_rules") or []:
        if isinstance(raw_rule, dict):
            violation, warning = _check_structured_rule(raw_rule, candidate, text)
            if violation:
                hard_rule_violations.append(violation)
                matched_risks.append(violation)
            if warning:
                warnings.append(warning)
        else:
            rule = str(raw_rule)
            budget = re.search(r"预算(?:不超过|<=|≤)\s*(\d+(?:\.\d+)?)", rule)
            if budget and _price(candidate.get("price")) is not None:
                if float(candidate["price"]) > float(budget.group(1)):
                    violation = f"硬指标未满足：预算不超过 {budget.group(1)} 元"
                    hard_rule_violations.append(violation)
                    matched_risks.append(violation)

    score = 72
    score -= min(60, risk_count * 32)
    score += min(25, strength_count * 12)
    score -= len(hard_rule_violations) * 20
    if not text.strip():
        score = min(score, 40)
        warnings.append("候选信息为空")
    score = max(0, min(100, int(round(score))))
    if matched_risks:
        verdict = "avoid"
        advice = f"别急着下手：{matched_risks[0]}。这次直接跳过更省心。"
    elif matched_strengths and not warnings:
        verdict = "recommend"
        advice = f"可以优先考虑：{matched_strengths[0]}。下单/执行前再核对本次价格与具体参数。"
    else:
        verdict = "caution"
        reason = warnings[0] if warnings else "尚未命中足够的个人正向证据"
        advice = f"先别冲动：{reason}，补齐关键参数后再和历史红黑榜对照。"
    return {
        "domain": key, "verdict": verdict, "score": score,
        "matched_risks": matched_risks, "matched_strengths": matched_strengths,
        "hard_rule_violations": hard_rule_violations, "warnings": warnings,
        "matched_entry_ids": list(dict.fromkeys(matched_entry_ids)),
        "matched_record_ids": list(dict.fromkeys(matched_record_ids)),
        "advice": advice, "suggestion": advice,
    }


def load_custom_domains(store: Any) -> list[dict]:
    """从 meta 表加载用户自定义的实践栏目并同步注册到内存模板表。"""
    if store is None or not hasattr(store, "get_meta"):
        return []
    try:
        raw = store.get_meta("custom_life_domains")
        arr = json.loads(raw) if isinstance(raw, str) and raw else []
    except Exception:
        return []
    loaded = []
    for item in arr:
        if not isinstance(item, dict) or not item.get("domain"):
            continue
        try:
            tpl = register_domain_template(str(item["domain"]), item)
            loaded.append(tpl)
        except Exception:
            continue
    return loaded


def save_custom_domain(store: Any, domain_key: str, *, name: str, keywords: list[str],
                       fields: list[str] | None = None, title: str = "") -> dict:
    """新建并持久化一个自定义实践栏目（如 摄影剪辑 / AI工程 等）。"""
    slug = re.sub(r"[^a-z0-9_]+", "_", str(domain_key or "").strip().lower()).strip("_")
    if not slug:
        slug = "custom_" + hashlib.sha1(str(name or time.time()).encode("utf-8")).hexdigest()[:8]
    clean_name = str(name or "").strip()
    if not clean_name:
        raise ValueError("栏目名称不能为空")
    clean_kws = [str(k).strip() for k in (keywords or []) if str(k).strip()]
    if not clean_kws:
        clean_kws = [clean_name]
    clean_fields = [str(f).strip() for f in (fields or []) if str(f).strip()] or ["核心要点", "适用条件", "避坑点", "实操步骤"]
    spec = {
        "domain": slug,
        "name": clean_name,
        "title": str(title or f"{clean_name}实战指南").strip(),
        "fields": clean_fields,
        "keywords": clean_kws,
        "signal_terms": clean_kws[:12],
        "default_rules": [f"执行「{clean_name}」前先对照库内高密实操视频与个人复盘，再落地动手。"],
        "gap_hint": f"继续补充「{clean_name}」实操复盘与个人体感，让指南越来越准。",
        "custom": True,
    }
    tpl = register_domain_template(slug, spec)
    if store is not None and hasattr(store, "get_meta") and hasattr(store, "set_meta"):
        try:
            raw = store.get_meta("custom_life_domains")
            existing = json.loads(raw) if isinstance(raw, str) and raw else []
        except Exception:
            existing = []
        by_key = {str(x.get("domain") or ""): x for x in existing if isinstance(x, dict) and x.get("domain")}
        by_key[slug] = spec
        store.set_meta("custom_life_domains", json.dumps(list(by_key.values()), ensure_ascii=False))
    return tpl


def list_domain_study_videos(store: Any, domain: str, *, limit: int = 24) -> dict:
    """返回该实践栏目下可直接拿去学习/照着做的库内视频清单，以及识别到的穿搭/好物单品清单。"""
    load_custom_domains(store)
    key = _clean_domain(domain)
    tpl = get_domain_template(key)
    rows = _knowledge_records(store, tpl)
    videos = []
    shop_items = []
    seen_shop = set()
    for row in rows[: max(1, min(100, int(limit or 24)))]:
        extra = row.get("extra") if isinstance(row.get("extra"), dict) else _json_dict(row.get("extra_json"))
        cover = str(extra.get("cover") or "")
        kfs = list(extra.get("keyframes") or [])
        if not cover and kfs and isinstance(kfs[0], dict):
            cover = str(kfs[0].get("api_url") or "")
        if not cover:
            vimgs = list(extra.get("vault_images") or [])
            if vimgs and isinstance(vimgs[0], dict):
                cover = str(vimgs[0].get("api_url") or "")
        raw_shop = extra.get("shop_items") if isinstance(extra.get("shop_items"), list) else []
        item_shops = []
        for si in raw_shop:
            if not isinstance(si, dict):
                continue
            sname = str(si.get("name") or si.get("title") or "").strip()
            if not sname:
                continue
            entry = {
                "name": sname,
                "shop": str(si.get("shop") or "").strip(),
                "price": str(si.get("price") or "").strip(),
                "material_or_fit": str(si.get("material_or_fit") or si.get("spec") or "").strip(),
                "search_query": str(si.get("search_query") or sname).strip(),
                "record_id": str(row.get("record_id") or ""),
                "record_title": str(row.get("title") or ""),
                "source_url": str(row.get("source_url") or ""),
            }
            item_shops.append(entry)
            dedup = (sname.casefold(), entry["shop"].casefold())
            if dedup not in seen_shop:
                seen_shop.add(dedup)
                shop_items.append(entry)
        kps = []
        try:
            kps = [str(x).strip() for x in json.loads(row.get("key_points_json") or "[]") if str(x).strip()][:3]
        except Exception:
            kps = []
        videos.append({
            "record_id": str(row.get("record_id") or ""),
            "title": str(row.get("title") or ""),
            "author": str(row.get("author") or ""),
            "one_liner": str(extra.get("tldr_one_liner") or row.get("one_liner") or row.get("summary") or "")[:180],
            "density_score": int(row.get("density_score") or 0),
            "source_url": str(row.get("source_url") or ""),
            "cover": cover,
            "dm_note": str(extra.get("dm_note") or ""),
            "key_points": kps,
            "shop_items": item_shops,
        })
    return {"domain": key, "name": tpl.get("name", key), "videos": videos, "shop_items": shop_items}


def export_domain_skill_markdown(store: Any, domain: str) -> str:
    """将个人实战指南 + 红黑榜 + 真实视频出处一键导出为标准 SKILL.md，供外部 AI 直接读取执行。"""
    load_custom_domains(store)
    key = _clean_domain(domain)
    tpl = get_domain_template(key)
    guide = get_domain_guide(store, key) or build_domain_guide(store, key)
    study = list_domain_study_videos(store, key, limit=18)
    lines = [
        "---",
        f"name: zhishu-{key}-practice",
        f"description: 基于个人真实收藏视频与体验复盘生成的「{tpl.get('name', key)}」可执行实战指南，回答建议前必须优先遵循本文件准则与红黑榜。",
        "---",
        "",
        f"# {tpl.get('title') or tpl.get('name') or key}（实战技能包）",
        "",
        "## 执行铁律（禁止浮于理论）",
    ]
    for r in (guide.get("rules") or tpl.get("default_rules") or []):
        lines.append(f"- {r}")
    red = guide.get("red_list") or []
    black = guide.get("black_list") or []
    if red:
        lines.extend(["", "## 个人红榜（实测适合 / 优先选）"])
        for x in red:
            lines.append(f"- {x.get('term') or x.get('label') or x}" if isinstance(x, dict) else f"- {x}")
    if black:
        lines.extend(["", "## 个人黑榜（实测踩雷 / 直接避开）"])
        for x in black:
            lines.append(f"- {x.get('term') or x.get('label') or x}" if isinstance(x, dict) else f"- {x}")
    if guide.get("guide_markdown"):
        lines.extend(["", "## 完整实践指南", str(guide["guide_markdown"]).strip()])
    if study.get("videos"):
        lines.extend(["", "## 可直接学习与引用的真实收藏视频"])
        for v in study["videos"][:15]:
            lines.append(f"- 《{v['title']}》（{v.get('author') or '收藏'} · 密度 {v['density_score']}）：{v['one_liner']}")
    if study.get("shop_items"):
        lines.extend(["", "## 实拍清单 / 待选同款单品"])
        for si in study["shop_items"][:20]:
            meta = " / ".join(x for x in (si.get("shop"), si.get("price"), si.get("material_or_fit")) if x)
            lines.append(f"- {si['name']}" + (f"（{meta}）" if meta else ""))
    return "\n".join(lines).strip() + "\n"


__all__ = [
    "DOMAIN_TEMPLATES", "ENTRY_TYPES", "PLATFORMS", "VERDICTS",
    "ensure_life_tables", "list_domain_templates", "get_domain_template",
    "register_domain_template", "load_custom_domains", "save_custom_domain",
    "list_domain_study_videos", "export_domain_skill_markdown",
    "import_lightweight_records", "list_life_entries",
    "build_domain_guide", "get_domain_guide", "evaluate_candidate",
]
