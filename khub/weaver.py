# -*- coding: utf-8 -*-
"""深度专题聚类与跨界宽度织网引擎（Weaver）：
把散落各平台的数百条碎片自动聚合成「深度专题夹」，并筛选出打破信息茧房的「跨界视野卡」。
"""
from collections import Counter, defaultdict

from . import config
from .store import Store
from .vendor import llm as _llm


def build_topic_clusters(store: Store, min_items: int = 2) -> dict:
    """自动聚合全库高/中密度综合记录（排除独立英语词汇子库），生成「纵向深度专题」与「横向跨界视野池」。"""
    rows = store.list_records(exclude_low=True, vocab_mode="exclude", limit=600)

    by_cat: dict[str, list] = defaultdict(list)
    tag_counter: Counter = Counter()
    tag_map: dict[str, list] = defaultdict(list)
    breadth_gems = []

    for r in rows:
        cat = (r.category or "").strip()
        if cat and cat not in ("未分类", "其他", "无干货/纯画面"):
            by_cat[cat].append(r)
        for t in r.tags or []:
            t = t.strip()
            if len(t) >= 2:
                tag_counter[t] += 1
                tag_map[t].append(r)
        if r.horizon_dim == "breadth" and r.density_score >= 55:
            breadth_gems.append(r)

    clusters = []
    # 1) 按明确分类聚合的专题
    for cat, items in sorted(by_cat.items(), key=lambda kv: len(kv[1]), reverse=True):
        if len(items) < min_items:
            continue
        platforms = sorted({x.platform for x in items})
        avg_score = round(sum(x.density_score for x in items) / len(items))
        clusters.append({
            "topic_key": f"cat:{cat}",
            "name": cat,
            "kind": "category",
            "count": len(items),
            "avg_density": avg_score,
            "platforms": platforms,
            "record_ids": [x.record_id for x in items[:12]],
            "sample_titles": [x.title for x in items[:4]],
        })

    # 2) 按高频标签补充细粒度专题
    existing_names = {c["name"] for c in clusters}
    for tag, cnt in tag_counter.most_common(18):
        if cnt < min_items or tag in existing_names:
            continue
        items = tag_map[tag]
        clusters.append({
            "topic_key": f"tag:{tag}",
            "name": f"#{tag}",
            "kind": "tag",
            "count": len(items),
            "avg_density": round(sum(x.density_score for x in items) / len(items)),
            "platforms": sorted({x.platform for x in items}),
            "record_ids": [x.record_id for x in items[:10]],
            "sample_titles": [x.title for x in items[:4]],
        })

    breadth_gems.sort(key=lambda r: (r.density_score, r.updated_at), reverse=True)
    synth_deliverables = [
        d for d in store.list_deliverables(limit=30) if d.get("action_kind") == "synthesize"
    ]

    return {
        "clusters": clusters[:24],
        "breadth_gems": [r.to_dict(include_transcript=False) for r in breadth_gems[:24]],
        "synthesized_reports": synth_deliverables,
    }


def generate_horizon_digest(store: Store) -> dict:
    """一键生成《业余认知深度与宽度周期简报》，串联近期高密收获与跨界启发。"""
    cfg = config.llm_runtime_cfg()
    if not cfg.get("api_key"):
        raise RuntimeError("尚未配置大模型 API Key，请前往「设置」页填写")

    high_items = store.list_records(tier="high", limit=18)
    med_items = store.list_records(tier="medium", limit=12)
    pool = high_items + [m for m in med_items if m.horizon_dim == "breadth"][:8]
    if not pool:
        pool = store.list_records(exclude_low=True, limit=15)
    if not pool:
        raise ValueError("知识库暂无足够内容生成拓展简报")

    lines = []
    for i, r in enumerate(pool[:20], 1):
        lines.append(
            f"{i}. [{r.horizon_dim}|密度{r.density_score}|{r.platform}] 《{r.title}》：{r.one_liner or (r.summary or r.transcript or '')[:160]}"
        )

    sys_msg = """你是用户的「私人认知策展人」。请根据用户近期沉淀的高密度收藏，撰写一份富有洞察力的《认知深度与视野宽度盘点简报》。
要求输出 JSON：
{
  "title": "简报标题（如：《知枢认知简报：纵向深耕与跨界火花》）",
  "markdown": "精美 Markdown 简报，包含：\\n1. **纵向深度主线**（近期深耕领域串起了哪些关键方法与工具？）\\n2. **横向跨界启发**（不同领域的收藏之间有什么意想不到的奇妙连接？）\\n3. **值得本周末落地的 Top 3 高杠杆行动建议**"
}"""
    raw, _ = _llm.chat(
        cfg,
        [{"role": "system", "content": sys_msg}, {"role": "user", "content": "\n".join(lines)}],
        json_mode=True,
        temperature=0.4,
        max_tokens=2400,
    )
    parsed = _llm.parse_json(raw)
    deliv = store.save_deliverable(
        None,
        "synthesize",
        str(parsed.get("title") or "认知深度与视野宽度简报"),
        str(parsed.get("markdown") or ""),
        sources=[{"title": r.title, "record_id": r.record_id} for r in pool[:12]],
    )
    return {"deliverable": deliv}
