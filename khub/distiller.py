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
    # 引用身份只接受输入中真实存在的记录，避免模型编造来源。
    result["citations"] = fallback["citations"]
    return result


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
    return "\n".join(lines).strip() + "\n"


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
            + (f"\n用户总目标：{user_goal.strip()}" if user_goal.strip() else "")
            + "\n严格输出 JSON，字段为 executive_summary(字符串)、action_plan(数组，每项含 phase/steps/acceptance)、"
              "software_stack(数组，每项含 name/use/source_record_ids)、"
              "hardware_setup(含 recommendations 数组和 zero_hardware_alternative)、"
              "build_vs_buy(含 buy_or_reuse/build_when_necessary/minimum_viable_architecture 数组)、citations。"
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
