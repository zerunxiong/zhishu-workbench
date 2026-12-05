# -*- coding: utf-8 -*-
"""闲鱼商品监控与条件触发提醒引擎（借鉴 ai-goofish-monitor 快照+条件评估模式）。

支持两种统一投递方式：
1) 直接投递闲鱼链接/分享口令（m.tb.cn / goofish.com / 2.taobao.com / 含“闲鱼”的口令）
2) 自然语言购买条件（例如：“索尼 ZV-E10 相机预算 2000 元，95新以上有合适的再提醒我”）
每次抓取/登记都保存完整挂牌快照（规格/成色/挂牌价/观察时间/原链接），
命中预算与成色条件时自动触发提醒并推入 GTD 高优待办！
"""
import html as _html
import re
import urllib.request
from datetime import datetime

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")

_XIANYU_URL_RE = re.compile(
    r"https?://[^\s\u3000-\u303f\uff00-\uffef<>\"')）】]*?(?:goofish\.com|2\.taobao\.com|m\.tb\.cn|market\.m\.taobao\.com/app/idleFish)[^\s\u3000-\u303f\uff00-\uffef<>\"')）】]*",
    re.I,
)
_PRICE_RE = re.compile(r"(?:¥|￥|预算|不超过|低于|<=|≤|价格|卖|出)\s*(\d{2,6}(?:\.\d{1,2})?)\s*(?:元|块)?|(\d{2,6}(?:\.\d{1,2})?)\s*(?:元|块|以内|以下)")
_COND_RE = re.compile(r"(全新未拆|全新|99新|98新|95新|9成新|九五新|九成新|准新|箱说全|在保|国行|无拆修|无暗病)")


def is_xianyu_input(raw_text: str) -> bool:
    t = (raw_text or "").strip()
    if not t:
        return False
    if _XIANYU_URL_RE.search(t):
        return True
    if any(w in t for w in ("闲鱼", "goofish", "闲置监控", "二手监控")):
        return True
    # 自然语言购机/买物预算条件
    if ("预算" in t or "合适" in t and "提醒" in t) and _PRICE_RE.search(t):
        return True
    return False


def parse_xianyu_input(raw_text: str) -> dict:
    """从闲鱼分享口令、链接或自然语言购买条件提取：item_url, keyword/title, target_price, current_price, condition_req, spec_notes。"""
    t = (raw_text or "").strip()
    um = _XIANYU_URL_RE.search(t)
    url = um.group(0) if um else ""

    # 识别价格：区分“预算/低于/以内”为 target_price，其它 ¥ 价格为 current_price
    target_price = None
    current_price = None
    for m in _PRICE_RE.finditer(t):
        val = float(m.group(1) or m.group(2))
        span = t[max(0, m.start() - 6): min(len(t), m.end() + 4)]
        if any(k in span for k in ("预算", "以内", "以下", "低于", "不超过", "<=", "≤")):
            target_price = val
        elif current_price is None:
            current_price = val
    if target_price is None and current_price is not None and not url:
        target_price = current_price
        current_price = None

    conds = list(dict.fromkeys(_COND_RE.findall(t)))

    # 清理标题/关键词
    clean = _XIANYU_URL_RE.sub("", t)
    clean = re.sub(r"【闲鱼】|快来捡漏.*$|复制这条信息.*$|打开闲鱼.*$", "", clean)
    clean = re.sub(r"[，,。！!；;].*?(?:提醒我|预算|以内|以下).*$", "", clean)
    clean = re.sub(r"\s+", " ", clean).strip(" ：:，,。")
    if not clean:
        clean = "闲鱼关注商品"

    return {
        "source_url": url,
        "title": clean[:60],
        "keyword": clean[:40],
        "target_price": target_price,
        "current_price": current_price,
        "condition_req": " / ".join(conds),
        "raw_text": t,
    }


def fetch_xianyu_snapshot(url: str) -> dict:
    """尝试轻量读取闲鱼链接公开标题与挂牌价快照；遇风控拦截时优雅返回部分信息不报错崩溃。"""
    snap = {
        "source_url": url,
        "title": "",
        "price": None,
        "condition_text": "",
        "spec_text": "",
        "seller": "",
        "observed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "fetch_note": "",
    }
    if not url:
        return snap
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(url, headers={
            "User-Agent": UA,
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        with opener.open(req, timeout=15) as r:
            final_url = r.geturl()
            ht = r.read(1024 * 1024).decode("utf-8", "replace")
        snap["source_url"] = final_url or url
        mt = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', ht, re.I)
        if not mt:
            mt = re.search(r"<title[^>]*>(.*?)</title>", ht, re.I | re.S)
        if mt:
            snap["title"] = re.sub(r"\s*[-_]\s*(闲鱼|淘宝).*$", "", _html.unescape(mt.group(1))).strip()
        mp = re.search(r'"(?:soldPrice|price|oriPrice)"\s*:\s*"?(\d+(?:\.\d{1,2})?)"?', ht)
        if not mp:
            mp = re.search(r"[¥￥]\s*(\d{2,6}(?:\.\d{1,2})?)", ht)
        if mp:
            snap["price"] = float(mp.group(1))
        conds = list(dict.fromkeys(_COND_RE.findall(ht[:50000])))
        if conds:
            snap["condition_text"] = " / ".join(conds[:4])
        if not snap["title"] and snap["price"] is None:
            snap["fetch_note"] = "闲鱼页面受登录/风控限制，已保留原链接与监控条件，可手动补录当前挂牌价或等待下次巡检"
    except Exception as e:
        snap["fetch_note"] = f"在线抓取受限（{type(e).__name__}），已保存监控规则与原链接"
    return snap


def evaluate_watch_match(watch: dict, snapshot_price: float | None, snapshot_text: str = "") -> tuple[bool, str]:
    """判断一次闲鱼挂牌快照是否命中用户的预算与成色条件。"""
    target = watch.get("target_price")
    cond_req = (watch.get("condition_req") or "").strip()

    reasons = []
    price_ok = True
    if target is not None and snapshot_price is not None:
        if float(snapshot_price) <= float(target):
            reasons.append(f"挂牌价 ¥{snapshot_price:g} ≤ 预算 ¥{target:g}")
        else:
            price_ok = False
    elif target is not None and snapshot_price is None:
        price_ok = False

    cond_ok = True
    if cond_req and snapshot_text:
        reqs = [c.strip() for c in re.split(r"[/、,\s]+", cond_req) if c.strip()]
        if reqs:
            hits = [c for c in reqs if c in snapshot_text]
            if hits:
                reasons.append(f"成色/规格命中：{'、'.join(hits)}")
            else:
                cond_ok = False

    if price_ok and cond_ok and (snapshot_price is not None or reasons):
        return True, "；".join(reasons) or "满足全部预设条件"
    return False, ""
