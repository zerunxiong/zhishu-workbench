# -*- coding: utf-8 -*-
"""跨视频综合实践方案蒸馏：LLM 可增强，离线结构化合成始终可用。"""
from __future__ import annotations

import json
import re
from urllib.request import Request, urlopen

from . import config


def _strings(value) -> list[str]:
    if isinstance(value, str):
        value = [value]
    return [str(item).strip() for item in (value or []) if str(item).strip()]


def _unique(items, limit=12) -> list[str]:
    output = []
    seen = set()
    for item in items:
        text = re.sub(r"\s+", " ", str(item or "")).strip()
        key = text.casefold()
        if text and key not in seen:
            seen.add(key)
            output.append(text)
        if len(output) >= limit:
            break
    return output


def _record_dict(record) -> dict:
    if isinstance(record, dict):
        return record
    if hasattr(record, "to_dict"):
        return record.to_dict()
    return dict(record)


def _comment_texts(value) -> list[str]:
    output = []
    if isinstance(value, dict):
        for key in ("text", "content", "comment"):
            if value.get(key):
                output.append(str(value[key]).strip())
                break
        for key in ("replies", "children", "comments", "threads"):
            output.extend(_comment_texts(value.get(key)))
    elif isinstance(value, list):
        for item in value:
            output.extend(_comment_texts(item))
    elif isinstance(value, str) and value.strip():
        output.append(value.strip())
    return output


def _material(record) -> dict:
    rec = _record_dict(record)
    extra = rec.get("extra") or {}
    note = extra.get("note") or {}
    board = extra.get("storyboard") or {}
    intent_data = extra.get("user_intent") or {}
    intent = intent_data.get("latest") if isinstance(intent_data, dict) else intent_data
    steps = _strings(rec.get("steps") or note.get("steps"))
    points = _strings(rec.get("key_points") or note.get("points"))
    tools = []
    for tool in rec.get("tools") or note.get("tools") or []:
        if isinstance(tool, dict) and tool.get("name"):
            tools.append({"name": str(tool["name"]).strip(), "use": str(tool.get("use") or "").strip()})
        elif isinstance(tool, str) and tool.strip():
            tools.append({"name": tool.strip(), "use": "按原视频用途纳入实践流程"})
    comments = _unique(_comment_texts(extra.get("comments_threads") or []), limit=10)
    timestamps = _strings(board.get("timestamps"))
    for frame in extra.get("keyframes") or []:
        if not isinstance(frame, dict):
            continue
        label = str(frame.get("ts_label") or "").strip()
        if not label and frame.get("ts") is not None:
            try:
                minutes, seconds = divmod(max(0, int(float(frame["ts"]))), 60)
                label = f"{minutes:02}:{seconds:02}"
            except (TypeError, ValueError, OverflowError):
                label = ""
        if label:
            timestamps.append(label)
    return {
        "record_id": str(rec.get("record_id") or ""),
        "title": str(rec.get("title") or ""),
        "author": str(rec.get("author") or ""),
        "summary": str(rec.get("summary") or rec.get("one_liner") or "").strip(),
        "key_points": points,
        "steps": steps,
        "tools": tools,
        "vision_summary": str(board.get("vision_summary") or "").strip(),
        "comments": comments,
        "timestamps": _unique(timestamps, limit=12),
        "user_intent": str(intent or "").strip(),
    }


def _citation(item: dict) -> dict:
    evidence = _unique(
        [item["summary"], *item["key_points"][:3], item["vision_summary"],
         *[f"热评/楼中楼补充：{x}" for x in item["comments"][:2]],
         f"用户目的：{item['user_intent']}" if item["user_intent"] else ""],
        limit=5,
    )
    return {
        "record_id": item["record_id"],
        "title": item["title"],
        "author": item["author"],
        "evidence": evidence,
    }


def _build_decision_rules(materials: list[dict]) -> list[dict]:
    """把“说过什么”改写成“何时怎么选”，同时保留回查来源。"""
    rules = []
    for item in materials:
        for tool in item["tools"]:
            rules.append({
                "when": f"需要{tool['use'] or '完成对应实践环节'}时",
                "choose": f"优先复用 {tool['name']}，先用一份真实样本跑通并验收",
                "avoid": "未验证输入、备份与回滚条件前，不直接替换现有全流程",
                "evidence_record_ids": [item["record_id"]],
            })
        for comment in item["comments"]:
            rules.append({
                "when": f"实践中可能出现“{comment}”时",
                "choose": "把它当作待核验风险，先备份并做小样本/边界测试，再决定是否扩大使用",
                "avoid": "既不把高赞当事实，也不因单条评论直接否决原方法",
                "evidence_record_ids": [item["record_id"]],
            })
    if not rules:
        rules.append({
            "when": "现有证据不足以支持自动选择时",
            "choose": "先人工核对原记录并用最小样本验证",
            "avoid": "不编造工具、反方或适用结论",
            "evidence_record_ids": [],
        })
    return rules[:16]


def _build_evidence_ledger(materials: list[dict]) -> list[dict]:
    ledger = []

    def add(item, conclusion, source_type, evidence, status="原记录依据，实践前复核"):
        if not str(conclusion or "").strip() or not str(evidence or "").strip():
            return
        ledger.append({
            "ledger_id": f"L{len(ledger) + 1:03d}",
            "conclusion": str(conclusion).strip(),
            "record_id": item["record_id"],
            "title": item["title"],
            "author": item["author"],
            "timestamps": list(item["timestamps"]),
            "source_type": source_type,
            "evidence": str(evidence).strip(),
            "verification": status,
        })

    for item in materials:
        for point in item["key_points"][:5]:
            add(item, point, "key_point", point)
        for step in item["steps"][:5]:
            add(item, f"行动步骤：{step}", "action_step", step)
        if item["summary"]:
            add(item, item["summary"], "summary", item["summary"])
        if item["vision_summary"]:
            add(item, "画面证据补全实践判断", "storyboard", item["vision_summary"])
        for comment in item["comments"]:
            add(item, "热评提供待核验风险或避坑线索", "comment_thread", comment, "用户评论，必须独立核验")
    return ledger[:60]


def _build_residue_and_boundaries(materials: list[dict]) -> dict:
    deduplicated = []
    for kind, key in (("步骤", "steps"), ("要点", "key_points")):
        grouped = {}
        for item in materials:
            for value in item[key]:
                normalized = re.sub(r"\s+", " ", value).strip().casefold()
                grouped.setdefault(normalized, {"text": value, "record_ids": []})
                if item["record_id"] not in grouped[normalized]["record_ids"]:
                    grouped[normalized]["record_ids"].append(item["record_id"])
        for entry in grouped.values():
            if len(entry["record_ids"]) > 1:
                deduplicated.append({
                    "kind": kind,
                    "item": entry["text"],
                    "record_ids": entry["record_ids"],
                    "resolution": "语义完全重复，只保留一次并合并全部来源",
                })
    pending = [
        {"item": comment, "record_id": item["record_id"], "reason": "热评线索尚未独立验证，不直接写成事实"}
        for item in materials for comment in item["comments"]
    ]
    failure_conditions = [
        f"出现“{comment}”且小样本无法排除时，暂停全量应用并回滚"
        for item in materials for comment in item["comments"]
    ]
    failure_conditions.extend([
        "原始 record_id、画面或热评证据无法回查时，相关结论不得自动执行",
        "真实样本未通过验收、没有可用备份或回滚路径时，本方案失效",
        "实际输入规模、隐私要求或工具版本超出原记录覆盖范围时，必须重新评估软硬件与自研边界",
    ])
    return {
        "deduplicated": deduplicated,
        "rejected": [],
        "rejected_note": "没有足够证据否决原观点时保持为空，不把去重或低赞等同于证伪。",
        "pending_review": pending,
        "failure_conditions": failure_conditions,
    }


def _copywriting_recipe(materials: list[dict]) -> dict | None:
    keywords = ("文案", "爆款", "表达", "脚本", "叙事", "开头", "黄金三秒", "hook", "演讲", "短视频")
    selected = [
        item for item in materials
        if any(keyword in " ".join([
            item["title"], item["summary"], *item["key_points"], *item["steps"]
        ]).casefold() for keyword in keywords)
    ]
    if not selected:
        return None
    hooks = _unique([
        point for item in selected for point in item["key_points"]
        if any(word in point.casefold() for word in ("开头", "hook", "黄金", "第一句", "痛点", "标题"))
    ], limit=4)
    structure = _unique([step for item in selected for step in item["steps"]], limit=8)
    if not structure:
        structure = _unique([point for item in selected for point in item["key_points"]], limit=8)
    return {
        "hook": hooks or ["以目标受众的痛点或结果反差开场；这是综合写作框架，需对照原片复核"],
        "structure": structure or ["Hook → 核心问题 → 证据/演示 → 避坑 → 明确行动"],
        "expression_rhythm": [
            "开头先给结果或冲突，随后一段只表达一个判断",
            "抽象结论后紧跟画面、案例或数字证据，结尾收束为一个可执行动作",
        ],
        "source_record_ids": [item["record_id"] for item in selected],
        "note": "仅对文案/表达/爆款类记录生成；不把通用节奏模板冒充原视频逐字技法。",
    }


def _local_blueprint(materials: list[dict], scope_label: str, user_goal: str) -> dict:
    points = _unique([point for item in materials for point in item["key_points"]], limit=10)
    summaries = _unique([item["summary"] for item in materials], limit=6)
    steps = _unique([step for item in materials for step in item["steps"]], limit=12)
    visual = _unique([item["vision_summary"] for item in materials], limit=6)
    comments = _unique([text for item in materials for text in item["comments"]], limit=10)
    intents = _unique([item["user_intent"] for item in materials], limit=6)
    goal = user_goal.strip() or ("；".join(intents) if intents else f"把「{scope_label}」的多条内容转成可执行流程")

    route = points or summaries or visual
    route_text = "；".join(route[:4]) if route else "先核对各记录的画面、摘要与步骤，再确定共同主线"
    executive = (
        f"围绕“{goal}”，综合 {len(materials)} 条记录，去除重复观点后形成“目标校准 → 最小试跑 → 反例复核 → 固化 SOP”的路线。"
        f"核心依据：{route_text}。"
    )

    trial_steps = steps[:8] or [f"实践并记录：{point}" for point in route[:6]]
    if not trial_steps:
        trial_steps = ["逐条复核原始记录，写出可复用的输入、处理动作与验收结果"]
    action_plan = [
        {
            "phase": "阶段 1：校准目标与证据",
            "steps": [
                f"明确验收目标：{goal}",
                f"按作者与 record_id 对照 {len(materials)} 条来源，标记重复、互补与冲突信息",
            ],
            "acceptance": "能用一句话说明最终交付物，并能回溯每项关键判断的原记录",
        },
        {
            "phase": "阶段 2：跑通最小实践闭环",
            "steps": trial_steps,
            "acceptance": "用一份真实输入完整跑通一次，并记录耗时、产物与失败点",
        },
        {
            "phase": "阶段 3：复核反例并固化 SOP",
            "steps": [
                f"核验热评线索：{text}" for text in comments[:4]
            ] or ["主动测试边界条件与失败输入；没有反方材料时不虚构反方结论"],
            "acceptance": "形成包含前置条件、操作步骤、避坑项与回滚方法的复用清单",
        },
    ]

    tools = []
    seen_tools = set()
    for item in materials:
        for tool in item["tools"]:
            key = tool["name"].casefold()
            if key in seen_tools:
                continue
            seen_tools.add(key)
            tools.append({
                "name": tool["name"],
                "use": tool["use"] or "承接原记录中的对应操作",
                "source_record_ids": [item["record_id"]],
            })
    if not tools:
        tools = [{
            "name": "现有知识库 + 系统自带自动化/笔记工具",
            "use": "先完成采集、清单执行与复盘，不为追新工具增加迁移成本",
            "source_record_ids": [],
        }]

    hardware = {
        "recommendations": [
            "优先复用现有电脑或手机，先用一份真实样本验证流程，再按瓶颈升级",
            "仅在批量素材处理、本地模型推理或采集接口成为实测瓶颈时，增加内存、存储或采集外设",
        ],
        "zero_hardware_alternative": "零新增硬件方案：使用现有设备与云端/本地现成软件完成小批量验证，以人工触发代替自动采集。",
    }
    buy_or_reuse = [
        f"直接采用/复用 {tool['name']}：{tool['use']}" for tool in tools[:6]
    ]
    build_when = [
        "只有当跨来源字段不统一、隐私要求禁止上传、或重复人工操作已被计时证明是主要瓶颈时，才建议自研适配与编排层",
        "不要重造笔记、播放器或通用模型；自研范围限定为现有工具无法覆盖的转换、规则与验收环节",
    ]
    architecture = [
        "输入适配器：导入所选记录、附件与人工补充，保留 record_id",
        "规范化层：统一标题、步骤、工具、画面摘要和热评证据格式",
        "规则/模型编排层：执行去重、冲突标记与方案生成，模型不可用时走本地规则",
        "验收与人工审核：输出 Markdown/JSON，所有建议回链引用，人工确认后再自动化执行",
    ]
    return {
        "ok": bool(materials),
        "provider": "local_structured",
        "scope_label": scope_label,
        "user_goal": goal,
        "executive_summary": executive,
        "action_plan": action_plan,
        "software_stack": tools,
        "hardware_setup": hardware,
        "build_vs_buy": {
            "buy_or_reuse": buy_or_reuse,
            "build_when_necessary": build_when,
            "minimum_viable_architecture": architecture,
        },
        "decision_rules": _build_decision_rules(materials),
        "evidence_ledger": _build_evidence_ledger(materials),
        "residue_and_boundaries": _build_residue_and_boundaries(materials),
        "copywriting_recipe": _copywriting_recipe(materials),
        "citations": [_citation(item) for item in materials],
    }


def _post(url, headers, payload, timeout=120):
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _response_text(data) -> str:
    if isinstance(data, str):
        return data
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return ""
    if isinstance(content, list):
        content = "".join(str(part.get("text") or "") for part in content if isinstance(part, dict))
    return str(content or "")


def _parse_json(text: str) -> dict:
    stripped = (text or "").strip().removeprefix("```json").removeprefix("```").removesuffix("```")
    try:
        data = json.loads(stripped)
    except (ValueError, TypeError):
        start, end = stripped.find("{"), stripped.rfind("}")
        if start < 0 or end <= start:
            return {}
        try:
            data = json.loads(stripped[start:end + 1])
        except (ValueError, TypeError):
            return {}
    return data if isinstance(data, dict) else {}


def _normalise_action_plan(value, fallback: list[dict]) -> list[dict]:
    output = []
    for index, phase in enumerate(value or [], 1):
        if isinstance(phase, str) and phase.strip():
            output.append({"phase": f"阶段 {index}", "steps": [phase.strip()], "acceptance": "记录真实产物并复核"})
        elif isinstance(phase, dict):
            steps = _strings(phase.get("steps") or phase.get("actions"))
            if steps:
                output.append({
                    "phase": str(phase.get("phase") or phase.get("name") or f"阶段 {index}"),
                    "steps": steps,
                    "acceptance": str(phase.get("acceptance") or "记录真实产物并复核"),
                })
    return output or fallback


def _source_facts(fallback: dict) -> dict:
    facts = {
        citation["record_id"]: {
            "author": citation["author"], "title": citation["title"],
            "timestamps": set(), "evidence": set(),
        }
        for citation in fallback["citations"]
    }
    for entry in fallback["evidence_ledger"]:
        if entry["record_id"] in facts:
            facts[entry["record_id"]]["timestamps"].update(entry["timestamps"])
            facts[entry["record_id"]]["evidence"].add(entry["evidence"])
    return facts


def _normalise_decision_rules(value, fallback: list[dict], known_ids: set[str]) -> list[dict]:
    output = []
    for rule in value or []:
        if isinstance(rule, str) and rule.strip():
            output.append({
                "when": "需要作出实践选择时", "choose": rule.strip(),
                "avoid": "无证据时不自动执行", "evidence_record_ids": [],
            })
        elif isinstance(rule, dict) and (rule.get("choose") or rule.get("rule")):
            output.append({
                "when": str(rule.get("when") or rule.get("scenario") or "需要作出实践选择时"),
                "choose": str(rule.get("choose") or rule.get("rule")),
                "avoid": str(rule.get("avoid") or rule.get("pitfall") or "无证据时不自动执行"),
                "evidence_record_ids": [
                    rid for rid in _strings(rule.get("evidence_record_ids") or rule.get("record_ids"))
                    if rid in known_ids
                ],
            })
    return output or fallback


def _normalise_evidence_ledger(value, fallback: list[dict], facts: dict) -> list[dict]:
    output = []
    for entry in value or []:
        if not isinstance(entry, dict):
            continue
        rid = str(entry.get("record_id") or "")
        if rid not in facts or not str(entry.get("evidence") or "").strip():
            continue
        source = facts[rid]
        evidence = str(entry["evidence"]).strip()
        if evidence not in source["evidence"]:
            continue
        output.append({
            "ledger_id": f"L{len(output) + 1:03d}",
            "conclusion": str(entry.get("conclusion") or entry["evidence"]).strip(),
            "record_id": rid,
            "title": source["title"],
            "author": source["author"],
            "timestamps": [
                ts for ts in _strings(entry.get("timestamps") or entry.get("timestamp"))
                if ts in source["timestamps"]
            ],
            "source_type": str(entry.get("source_type") or "llm_synthesis"),
            "evidence": evidence,
            "verification": str(entry.get("verification") or "原记录依据，实践前复核"),
        })
    return output or fallback


def _normalise_residue(value, fallback: dict) -> dict:
    if not isinstance(value, dict):
        return fallback
    result = dict(fallback)
    for key in ("deduplicated", "rejected", "pending_review", "failure_conditions"):
        entries = value.get(key)
        if isinstance(entries, list) and entries:
            result[key] = entries
    if str(value.get("rejected_note") or "").strip():
        result["rejected_note"] = str(value["rejected_note"]).strip()
    return result


def _normalise_copywriting(value, fallback: dict | None, known_ids: set[str]) -> dict | None:
    if not isinstance(value, dict):
        return fallback
    recipe = {
        "hook": _strings(value.get("hook")),
        "structure": _strings(value.get("structure")),
        "expression_rhythm": _strings(value.get("expression_rhythm") or value.get("pacing")),
        "source_record_ids": [rid for rid in _strings(value.get("source_record_ids")) if rid in known_ids],
        "note": str(value.get("note") or "LLM 归纳，需对照原片复核"),
    }
    if not recipe["hook"] and not recipe["structure"]:
        return fallback
    if not recipe["expression_rhythm"]:
        recipe["expression_rhythm"] = (fallback or {}).get("expression_rhythm") or [
            "抽象结论后紧跟证据，结尾收束为一个行动"
        ]
    return recipe


def _normalise_llm(data: dict, fallback: dict) -> dict:
    if not data:
        return fallback
    result = dict(fallback)
    result["provider"] = "openai_compatible"
    if str(data.get("executive_summary") or "").strip():
        result["executive_summary"] = str(data["executive_summary"]).strip()
    result["action_plan"] = _normalise_action_plan(data.get("action_plan"), fallback["action_plan"])

    software = []
    for tool in data.get("software_stack") or []:
        if isinstance(tool, str) and tool.strip():
            software.append({"name": tool.strip(), "use": "按方案承担对应环节", "source_record_ids": []})
        elif isinstance(tool, dict) and tool.get("name"):
            software.append({
                "name": str(tool["name"]),
                "use": str(tool.get("use") or tool.get("purpose") or "按方案承担对应环节"),
                "source_record_ids": _strings(tool.get("source_record_ids")),
            })
    if software:
        result["software_stack"] = software

    hardware = data.get("hardware_setup")
    if isinstance(hardware, dict):
        result["hardware_setup"] = {
            "recommendations": _strings(hardware.get("recommendations") or hardware.get("items"))
            or fallback["hardware_setup"]["recommendations"],
            "zero_hardware_alternative": str(
                hardware.get("zero_hardware_alternative") or fallback["hardware_setup"]["zero_hardware_alternative"]
            ),
        }
    elif _strings(hardware):
        result["hardware_setup"] = {
            "recommendations": _strings(hardware),
            "zero_hardware_alternative": fallback["hardware_setup"]["zero_hardware_alternative"],
        }

    bvb = data.get("build_vs_buy")
    if isinstance(bvb, dict):
        result["build_vs_buy"] = {
            key: _strings(bvb.get(key)) or fallback["build_vs_buy"][key]
            for key in ("buy_or_reuse", "build_when_necessary", "minimum_viable_architecture")
        }
    facts = _source_facts(fallback)
    known_ids = set(facts)
    result["decision_rules"] = _normalise_decision_rules(
        data.get("decision_rules"), fallback["decision_rules"], known_ids
    )
    result["evidence_ledger"] = _normalise_evidence_ledger(
        data.get("evidence_ledger"), fallback["evidence_ledger"], facts
    )
    result["residue_and_boundaries"] = _normalise_residue(
        data.get("residue_and_boundaries"), fallback["residue_and_boundaries"]
    )
    result["copywriting_recipe"] = _normalise_copywriting(
        data.get("copywriting_recipe"), fallback["copywriting_recipe"], known_ids
    )
    # 引用身份只接受输入中真实存在的记录，避免模型编造来源。
    result["citations"] = fallback["citations"]
    return result


def _rule_lines(rules: list) -> list[str]:
    lines = []
    for rule in rules:
        if isinstance(rule, dict):
            lines.append(f"### 场景：{rule.get('when') or '需要作出选择时'}")
            lines.append(f"- 选择：{rule.get('choose') or rule.get('rule') or '先核验再行动'}")
            lines.append(f"- 避坑：{rule.get('avoid') or '无证据时不自动执行'}")
            ids = rule.get("evidence_record_ids") or []
            if ids:
                lines.append("- 来源：" + "、".join(f"`{rid}`" for rid in ids))
        else:
            lines.append(f"- {rule}")
        lines.append("")
    return lines


def _ledger_lines(entries: list) -> list[str]:
    lines = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        timestamp = "、".join(entry.get("timestamps") or []) or "无帧时间"
        lines.append(
            f"- **{entry.get('ledger_id') or 'LEDGER'}｜{entry.get('conclusion') or entry.get('evidence')}**"
        )
        lines.append(
            f"  - 来源：`{entry.get('record_id') or ''}`｜{entry.get('author') or '未知作者'}"
            f"｜{entry.get('title') or '未命名记录'}｜时间：{timestamp}"
        )
        lines.append(f"  - 依据（{entry.get('source_type') or 'record'}）：{entry.get('evidence') or ''}")
        lines.append(f"  - 核验状态：{entry.get('verification') or '实践前复核'}")
    return lines


def _residue_item_text(entry) -> str:
    if isinstance(entry, dict):
        item = entry.get("item") or entry.get("conclusion") or entry.get("text") or "未命名项"
        reason = entry.get("resolution") or entry.get("reason") or "需人工复核"
        rid = entry.get("record_id")
        ids = entry.get("record_ids") or ([rid] if rid else [])
        source = f"｜来源：{'、'.join(ids)}" if ids else ""
        return f"{item}｜{reason}{source}"
    return str(entry)


def _render_markdown(result: dict) -> str:
    lines = [
        f"# {result['scope_label']}｜综合实际实践方案",
        "",
        f"> 目标：{result['user_goal'] or '综合所选记录形成可执行方案'}",
        "",
        "## 1. 综合目标与核心路线",
        "",
        result["executive_summary"],
        "",
        "## 2. 分阶段行动计划",
        "",
    ]
    for phase in result["action_plan"]:
        lines.extend([f"### {phase['phase']}", ""])
        lines.extend(f"- [ ] {step}" for step in phase["steps"])
        lines.extend(["", f"**验收：** {phase['acceptance']}", ""])
    lines.extend(["## 3. 软件与开源工具搭配", ""])
    for tool in result["software_stack"]:
        lines.append(f"- **{tool['name']}**：{tool['use']}")
    lines.extend(["", "## 4. 硬件配置与零硬件替代", ""])
    lines.extend(f"- {item}" for item in result["hardware_setup"]["recommendations"])
    lines.extend(["", f"**零新增硬件：** {result['hardware_setup']['zero_hardware_alternative']}", ""])
    lines.extend(["## 5. 买/用现成与必要自研", "", "### 优先买或用现成", ""])
    lines.extend(f"- {item}" for item in result["build_vs_buy"]["buy_or_reuse"])
    lines.extend(["", "### 何时值得自研", ""])
    lines.extend(f"- {item}" for item in result["build_vs_buy"]["build_when_necessary"])
    lines.extend(["", "### 最小可行自研架构", ""])
    lines.extend(f"{index}. {item}" for index, item in enumerate(result["build_vs_buy"]["minimum_viable_architecture"], 1))
    lines.extend(["", "## 6. 原视频引用与依据", ""])
    for citation in result["citations"]:
        label = citation["title"] or citation["record_id"] or "未命名记录"
        lines.append(f"### {label}（{citation['author'] or '未知作者'}）")
        lines.append(f"- record_id：`{citation['record_id']}`")
        lines.extend(f"- 依据：{evidence}" for evidence in citation["evidence"])
        lines.append("")
    lines.extend(["## 7. 核心判断准则：何时怎么选", ""])
    lines.extend(_rule_lines(result["decision_rules"]))
    lines.extend(["## 8. 可回查证据账本", ""])
    lines.extend(_ledger_lines(result["evidence_ledger"]))
    residue = result["residue_and_boundaries"]
    lines.extend(["", "## 9. 淘汰项与适用边界", "", "### 去重合并", ""])
    deduplicated = residue.get("deduplicated") or []
    lines.extend(
        [f"- {_residue_item_text(entry)}" for entry in deduplicated]
        or ["- 未发现可确认的重复项"]
    )
    lines.extend(["", "### 否决与未采纳", ""])
    rejected = residue.get("rejected") or []
    lines.extend(
        [f"- {_residue_item_text(entry)}" for entry in rejected]
        or [f"- {residue.get('rejected_note') or '没有足够证据否决原观点'}"]
    )
    lines.extend(["", "### 待核验线索", ""])
    pending = residue.get("pending_review") or []
    lines.extend(
        [f"- {_residue_item_text(entry)}" for entry in pending]
        or ["- 无"]
    )
    lines.extend(["", "### 方案失效/停止条件", ""])
    lines.extend(f"- {condition}" for condition in residue.get("failure_conditions") or [])
    recipe = result.get("copywriting_recipe")
    if recipe:
        lines.extend(["", "## 10. 文案 Hook / 结构 / 表达节奏", "", "### Hook", ""])
        lines.extend(f"- {item}" for item in recipe.get("hook") or [])
        lines.extend(["", "### 内容结构", ""])
        lines.extend(f"{index}. {item}" for index, item in enumerate(recipe.get("structure") or [], 1))
        lines.extend(["", "### 表达节奏", ""])
        lines.extend(f"- {item}" for item in recipe.get("expression_rhythm") or [])
        lines.extend(["", recipe.get("note") or ""])
    return "\n".join(lines).strip() + "\n"


def export_skill_markdown(blueprint: dict) -> str:
    """把实践蓝图导出为带 frontmatter 的 Agent SKILL.md，不写磁盘、不产生副作用。"""
    scope = str(blueprint.get("scope_label") or "跨视频实践").strip()
    slug = re.sub(r"[^a-z0-9]+", "-", scope.casefold()).strip("-")[:64] or "distilled-practice"
    description = re.sub(
        r"\s+", " ",
        f"当需要实践“{scope}”或评估相关方法时，按决策准则、原视频证据和停止边界执行。",
    ).strip()
    goal = str(blueprint.get("user_goal") or "形成可验证的实践结果").strip()
    lines = [
        "---",
        f"name: {slug}",
        "description: " + json.dumps(description, ensure_ascii=False),
        "---",
        "",
        f"# {scope} Practice Skill",
        "",
        "## Purpose",
        "",
        goal,
        "",
        str(blueprint.get("executive_summary") or ""),
        "",
        "## When to use",
        "",
        f"- 用户要求实施、比较或复盘“{scope}”相关方法时使用。",
        "- 需要把多条视频的观点转为有出处、可停止、可验收的行动时使用。",
        "- 原始证据无法回查，或用户只要逐字稿而不要实践建议时，不直接执行本 Skill。",
        "",
        "## Required inputs",
        "",
        "- 用户的具体目标、输入样本与可用软硬件约束。",
        "- 下方证据账本中的 record_id；执行前必须能回查原记录。",
        "- 涉及数据修改时，必须先确认备份与回滚路径。",
        "",
        "## Decision rules",
        "",
    ]
    lines.extend(_rule_lines(blueprint.get("decision_rules") or []))
    lines.extend(["## Execution procedure", ""])
    for phase in blueprint.get("action_plan") or []:
        lines.append(f"### {phase.get('phase') or '执行阶段'}")
        lines.append("")
        lines.extend(f"- [ ] {step}" for step in phase.get("steps") or [])
        lines.extend(["", f"验收：{phase.get('acceptance') or '记录真实产物并复核'}", ""])
    lines.extend(["## Software / hardware / build choices", ""])
    for tool in blueprint.get("software_stack") or []:
        lines.append(f"- 软件：**{tool.get('name')}** — {tool.get('use')}")
    hardware = blueprint.get("hardware_setup") or {}
    lines.extend(f"- 硬件：{item}" for item in hardware.get("recommendations") or [])
    if hardware.get("zero_hardware_alternative"):
        lines.append(f"- 零硬件替代：{hardware['zero_hardware_alternative']}")
    bvb = blueprint.get("build_vs_buy") or {}
    lines.extend(f"- 现成优先：{item}" for item in bvb.get("buy_or_reuse") or [])
    lines.extend(f"- 自研边界：{item}" for item in bvb.get("build_when_necessary") or [])
    lines.extend(["", "## Evidence protocol", "", "每个关键判断必须引用 ledger_id 与 record_id；热评只能作为待核验线索。", ""])
    lines.extend(_ledger_lines(blueprint.get("evidence_ledger") or []))
    residue = blueprint.get("residue_and_boundaries") or {}
    lines.extend(["", "## Residue and stop conditions", "", "### Deduplicated / rejected", ""])
    lines.extend(
        f"- {_residue_item_text(entry)}"
        for entry in [*(residue.get("deduplicated") or []), *(residue.get("rejected") or [])]
    )
    if not residue.get("deduplicated") and not residue.get("rejected"):
        lines.append(f"- {residue.get('rejected_note') or '无可确认的淘汰项'}")
    lines.extend(["", "### Stop and re-evaluate when", ""])
    lines.extend(f"- {condition}" for condition in residue.get("failure_conditions") or [])
    recipe = blueprint.get("copywriting_recipe")
    if recipe:
        lines.extend(["", "## Optional copywriting recipe", ""])
        lines.extend(f"- Hook：{item}" for item in recipe.get("hook") or [])
        lines.extend(f"- 结构：{item}" for item in recipe.get("structure") or [])
        lines.extend(f"- 节奏：{item}" for item in recipe.get("expression_rhythm") or [])
    lines.extend([
        "",
        "## Output contract",
        "",
        "输出实际产物、已执行步骤、验收结果、失败/回滚情况，并附上使用的 ledger_id 与 record_id。",
        "无法核验的内容明确标为 pending，不得把高赞、去重或模型推断写成已证实事实。",
        "",
    ])
    return "\n".join(lines)


def distill_practice_blueprint(
    records: list[dict],
    *,
    scope_label: str,
    user_goal: str = "",
    settings: dict | None = None,
    http_post=None,
) -> dict:
    """将同板块/博主/多选记录蒸馏成有出处的综合实践蓝图。"""
    materials = [_material(record) for record in (records or [])]
    scope = str(scope_label or "跨视频实践").strip()
    result = _local_blueprint(materials, scope, user_goal)
    s = settings if settings is not None else config.load_settings()
    api_key = str(s.get("llm_api_key") or "").strip()
    base_url = str(s.get("llm_base_url") or "").strip().rstrip("/")
    model = str(s.get("llm_model") or "").strip()

    if materials and api_key and base_url and model:
        prompt = (
            "你是实践经验总编辑。把同一板块、博主或用户多选的视频记录合成一份真正可执行的综合方案。"
            "去除重复路线，保留互补步骤；热评只是待核验的反例/避坑线索，高赞不等于事实，不得虚构反方。"
            "软件、硬件建议必须说明适用条件；优先现成工具，只有现成方案无法覆盖且有明确收益时才建议自研，"
            "并给出最小架构。只能引用输入里的 record_id，不得捏造来源。"
            "除总结外必须提炼决策准则（何时怎么选/怎么避坑）、证据账本（结论对应 record_id/作者/已有时间戳/热评原文）"
            "以及淘汰与边界（重复项、确有依据的否决项、失效条件）；不能把去重当成证伪。"
            "仅当材料属于文案/表达/爆款类时生成 copywriting_recipe，否则返回 null。"
            + (f"\n用户总目标：{user_goal.strip()}" if user_goal.strip() else "")
            + "\n严格输出 JSON，字段为 executive_summary(字符串)、action_plan(数组，每项含 phase/steps/acceptance)、"
              "software_stack(数组，每项含 name/use/source_record_ids)、"
              "hardware_setup(含 recommendations 数组和 zero_hardware_alternative)、"
              "build_vs_buy(含 buy_or_reuse/build_when_necessary/minimum_viable_architecture 数组)、"
              "decision_rules(数组，每项含 when/choose/avoid/evidence_record_ids)、"
              "evidence_ledger(数组，每项含 conclusion/record_id/timestamps/source_type/evidence/verification)、"
              "residue_and_boundaries(含 deduplicated/rejected/pending_review/failure_conditions)、"
              "copywriting_recipe(含 hook/structure/expression_rhythm/source_record_ids 或 null)、citations。"
        )
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(
                    {"scope_label": scope, "records": materials}, ensure_ascii=False
                )},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "stream": False,
        }
        try:
            post = http_post or _post
            url = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
            response = post(url, {"Authorization": f"Bearer {api_key}"}, payload, timeout=120)
            data = _parse_json(_response_text(response))
            if data:
                result = _normalise_llm(data, result)
        except Exception as exc:
            result["llm_error"] = f"{type(exc).__name__}: {exc}"[:500]

    result["markdown"] = _render_markdown(result)
    return result
