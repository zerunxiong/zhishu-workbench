"use strict";
/* ==========================================================================
   知枢工作台 V2.2 · 前端独立高审美视图渲染器
   挂载对象：window.ZhishuV22
   涵盖能力：
     - 方向 A：Ctrl+K 混合语义检索辅助
     - 方向 B：微信 / QQ 本地只读导入与会话规则折叠面板
     - 方向 C：算法透明度 & 反向飞轮审计面板（100% 只读）
     - 方向 D：生活实践闭环（穿搭 / 健身 / 减脂餐 / 选购）与一秒把关
     - 方向 E：纯美学剪辑原片永久留存内嵌播放器
   安全约束：全量原生 DOM 构建（createElement / textContent），零未转义 innerHTML
   ========================================================================== */
(function (global) {
  const SVG_NS = "http://www.w3.org/2000/svg";

  /* ============================== 0. 基础工具与安全 DOM 原语 ============================== */
  function isObj(v) {
    return v !== null && typeof v === "object" && !Array.isArray(v);
  }

  function safeUrl(u) {
    const raw = String(u || "").trim();
    if (!raw) return "";
    if (raw.startsWith("/") && !raw.startsWith("//")) return raw;
    try {
      const parsed = new URL(raw, typeof window !== "undefined" ? window.location.href : "http://localhost");
      return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.href : "";
    } catch (_) {
      return "";
    }
  }

  function safeVaultVideoUrl(rawPath) {
    const clean = String(rawPath || "").trim().replace(/\\/g, "/").replace(/^\/+/, "");
    if (!clean || clean.includes("..") || clean.includes(":")) return "";
    const parts = clean.split("/").filter(Boolean);
    if (!parts.length) return "";
    const encoded = parts.map((seg) => encodeURIComponent(seg)).join("/");
    if (parts[0] === "vault") return "/" + encoded;
    return "/vault/" + encoded;
  }

  function appendChildren(parent, list) {
    for (let i = 0; i < list.length; i += 1) {
      const c = list[i];
      if (c === null || c === undefined || c === false || c === true) continue;
      if (Array.isArray(c)) appendChildren(parent, c);
      else if (c instanceof Node) parent.appendChild(c);
      else parent.appendChild(document.createTextNode(String(c)));
    }
  }

  function h(tag, props, ...children) {
    const el = document.createElement(tag);
    if (props && isObj(props)) {
      Object.keys(props).forEach((k) => {
        const v = props[k];
        if (v === undefined || v === null || v === false) {
          if (k === "disabled" || k === "checked" || k === "hidden" || k === "open" || k === "selected") el[k] = false;
          return;
        }
        if (k === "class" || k === "className") el.className = v;
        else if (k === "text") el.textContent = String(v);
        else if (k === "style" && isObj(v)) Object.assign(el.style, v);
        else if (k === "dataset" && isObj(v)) {
          Object.keys(v).forEach((dk) => {
            if (v[dk] !== undefined && v[dk] !== null) el.dataset[dk] = String(v[dk]);
          });
        } else if (k.startsWith("on") && typeof v === "function") {
          el.addEventListener(k.slice(2).toLowerCase(), v);
        } else if (
          k === "value" || k === "checked" || k === "disabled" ||
          k === "hidden" || k === "open" || k === "readOnly" || k === "selected"
        ) {
          el[k] = v;
        } else {
          el.setAttribute(k, v === true ? "" : String(v));
        }
      });
    } else if (props !== undefined && props !== null) {
      children.unshift(props);
    }
    appendChildren(el, children);
    return el;
  }

  function svgEl(tag, attrs, ...children) {
    const el = document.createElementNS(SVG_NS, tag);
    if (attrs && isObj(attrs)) {
      Object.keys(attrs).forEach((k) => {
        if (attrs[k] !== undefined && attrs[k] !== null) el.setAttribute(k, String(attrs[k]));
      });
    }
    appendChildren(el, children);
    return el;
  }

  function makeIcon(symbolId, cls) {
    return svgEl(
      "svg",
      { class: cls || "ic ic-sm", "aria-hidden": "true", focusable: "false" },
      svgEl("use", { href: "#" + symbolId })
    );
  }

  function makePlatformIcon(platform, size) {
    const icons = typeof window !== "undefined" && window.ZhishuIcons;
    if (icons && typeof icons.platformLogoNode === "function") {
      const node = icons.platformLogoNode(platform, size || 16);
      if (node) return node;
    }
    return h("span", { class: "v22-plat-fallback", text: String(platform || "W").slice(0, 1).toUpperCase() });
  }

  function platformLabel(platform) {
    const icons = typeof window !== "undefined" && window.ZhishuIcons;
    if (icons && typeof icons.platformLabel === "function") return icons.platformLabel(platform);
    const map = {
      douyin: "抖音",
      bilibili: "B站",
      xiaohongshu: "小红书",
      zhihu: "知乎",
      x: "X",
      facebook: "Facebook",
      youtube: "YouTube",
      wechat: "公众号",
      xianyu: "闲鱼",
      web: "网页",
      all: "跨平台",
    };
    const key = String(platform || "web").trim().toLowerCase();
    return map[key] || platform || "网页";
  }

  function clearAndMount(container, ...nodes) {
    if (!container) return null;
    container.replaceChildren();
    appendChildren(container, nodes);
    return container;
  }

  function cleanTitle(item) {
    if (!item) return "未命名记录";
    const v21 = typeof window !== "undefined" && window.ZhishuV21;
    const raw = item.short_title || item.title || "";
    const snippet = item.snippet || item.one_liner || item.summary || "";
    if (v21 && typeof v21.cleanEditorialTitle === "function") {
      return v21.cleanEditorialTitle(raw, snippet) || raw || "未命名记录";
    }
    return String(raw || snippet || "未命名记录").trim().slice(0, 40);
  }

  function fmtPct(rate) {
    const n = Number(rate);
    if (!Number.isFinite(n)) return "0%";
    const val = n <= 1 && n >= 0 ? Math.round(n * 100) : Math.round(n);
    return Math.max(0, Math.min(100, val)) + "%";
  }

  function fmtDateShort(ts) {
    if (!ts) return "";
    if (typeof ts === "number") {
      const ms = ts > 1e12 ? ts : ts * 1000;
      const d = new Date(ms);
      if (!Number.isNaN(d.getTime())) {
        const pad = (x) => String(x).padStart(2, "0");
        return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
      }
    }
    return String(ts).replace("T", " ").slice(0, 16);
  }

  function defaultApi(url, opts) {
    const cfg = opts || {};
    const method = cfg.method || (cfg.body !== undefined ? "POST" : "GET");
    const fetchOpts = { method, headers: {} };
    if (cfg.body !== undefined) {
      fetchOpts.headers["Content-Type"] = "application/json";
      fetchOpts.body = JSON.stringify(cfg.body);
    }
    return fetch(url, fetchOpts).then(async (res) => {
      const text = await res.text();
      let data = {};
      try { data = text ? JSON.parse(text) : {}; } catch (_) { data = { raw: text }; }
      if (!res.ok) {
        const err = new Error((data && (data.error || data.detail || data.message)) || `请求失败 (${res.status})`);
        err.status = res.status;
        throw err;
      }
      return data;
    });
  }

  function notify(opts, msg, type) {
    if (opts && typeof opts.toast === "function") {
      opts.toast(msg, type || "ok");
    }
  }

  function copyText(text, opts, okMsg) {
    const val = String(text || "");
    if (!val) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(val).then(
        () => notify(opts, okMsg || "已复制到剪贴板", "ok"),
        () => notify(opts, "复制失败，请手动选中复制", "warn")
      );
    } else {
      notify(opts, "当前环境不支持一键复制，请手动复制", "warn");
    }
  }

  /* ============================== 1. 方向 A：Ctrl+K 语义直搜辅助 ============================== */
  function normalizeSearchHits(res) {
    if (Array.isArray(res)) return res;
    if (isObj(res)) {
      if (Array.isArray(res.items)) return res.items;
      if (Array.isArray(res.results)) return res.results;
      if (Array.isArray(res.hits)) return res.hits;
    }
    return [];
  }

  function isSemanticHitMode(mode) {
    const m = String(mode || "").toLowerCase();
    return m === "hybrid" || m === "semantic" || m === "vector";
  }

  function buildSemanticPaletteItems(hits, opts) {
    const cbs = opts || {};
    const list = normalizeSearchHits(hits);
    return list.map((hit) => {
      const semantic = isSemanticHitMode(hit.match_mode);
      const title = cleanTitle(hit);
      const snippet = String(hit.snippet || hit.one_liner || "").replace(/\s+/g, " ").trim();
      const plat = hit.platform ? platformLabel(hit.platform) : "";
      const density = Number(hit.density_score || 0);
      const hintParts = [plat, density > 0 ? `密度 ${density}` : ""].filter(Boolean);
      return {
        group: "语义 / 模糊命中馆藏",
        isSemanticHit: true,
        matchMode: semantic ? "semantic" : "fuzzy",
        matchLabel: semantic ? "语义命中" : "模糊命中",
        title,
        snippet: snippet.length > 78 ? snippet.slice(0, 77).trimEnd() + "…" : snippet,
        hint: hintParts.join(" · "),
        recordId: hit.record_id || "",
        ic: semantic ? "spark" : "search",
        run: () => {
          if (typeof cbs.onOpenRecord === "function" && hit.record_id) {
            cbs.onOpenRecord(hit.record_id, hit);
          }
        },
      };
    });
  }

  /* ============================== 2. 方向 B：微信 / QQ 本地只读导入折叠面板 ============================== */
  const IM_SAMPLE_TEXT = [
    "————— 2026-12-06 —————",
    "班长 14:00:00",
    "【学院演出通知】冬季音乐会将于 12月15日 19:30 在大礼堂举行，请有意参加的同学于 12月11日（本周五）18:00 前提交报名表。",
    "",
    "我 15:00:00",
    "[链接] 深度拆解本地知识库混合检索架构",
    "https://mp.weixin.qq.com/s/zhishu_v22_demo",
    "",
    "我 15:01:20",
    "[公众号名片] 机器之心 (gh_almosthuman2014) 简介：专业人工智能媒体与产业服务平台",
  ].join("\n");

  const IM_SAMPLE_WEFLOW = JSON.stringify(
    {
      sessions: [
        {
          wxid: "filehelper",
          displayName: "文件传输助手",
          messages: [
            {
              isSend: 1,
              formattedTime: "2026-12-06 11:00:00",
              text: "[公众号名片] 少数派 | gh_sspai_life | 高效工作与品质生活",
            },
            {
              isSend: 1,
              formattedTime: "2026-12-06 11:05:00",
              text: "本地大模型最佳实践 https://mp.weixin.qq.com/s/local_rag_2026",
            },
          ],
        },
        {
          wxid: "492817263@chatroom",
          displayName: "研究生教务通知群",
          messages: [
            {
              senderName: "教务老师",
              formattedTime: "2026-12-06 14:30:00",
              text: "【中期答辩通知】中期答辩将于 12月20日 09:00 在主楼302举行，请于 12月12日 17:00 前提交开题终稿。",
            },
          ],
        },
      ],
    },
    null,
    2
  );

  const imPanelState = {
    open: false,
    format: "text",
    chatName: "",
    chatType: "group",
    autoCreateGtd: false,
    content: "",
    busy: false,
    result: null,
    error: "",
    rulesLoaded: false,
    rulesLoading: false,
    rules: [],
    newRuleChatName: "",
    newRuleChatId: "",
    newRuleChatType: "group",
    newRulePolicy: "manual",
    gtdAddedMap: {},
    ingestedUrlMap: {},
  };

  function unwrapImRules(res) {
    if (Array.isArray(res)) return res;
    if (isObj(res)) {
      if (Array.isArray(res.rules)) return res.rules;
      if (Array.isArray(res.items)) return res.items;
    }
    return [];
  }

  function renderImImportPanel(container, opts) {
    if (!container) return null;
    const apiFn = (opts && opts.api) || defaultApi;

    async function loadRules(force) {
      if (imPanelState.rulesLoading) return;
      if (imPanelState.rulesLoaded && !force) return;
      imPanelState.rulesLoading = true;
      paint();
      try {
        const res = await apiFn("/api/im/rules");
        imPanelState.rules = unwrapImRules(res);
        imPanelState.rulesLoaded = true;
      } catch (e) {
        imPanelState.rulesLoaded = true;
      } finally {
        imPanelState.rulesLoading = false;
        paint();
      }
    }

    async function saveRule(payload) {
      try {
        await apiFn("/api/im/rules", { body: payload });
        notify(opts, `已更新会话规则：${payload.chat_name || payload.chat_id}`, "ok");
        await loadRules(true);
      } catch (e) {
        notify(opts, e.message || "保存会话规则失败", "err");
      }
    }

    async function runImport() {
      const raw = String(imPanelState.content || "").trim();
      if (!raw) {
        notify(opts, "请先粘贴微信 / QQ 导出文本或 WeFlow JSON", "info");
        return;
      }
      imPanelState.busy = true;
      imPanelState.error = "";
      paint();
      try {
        const res = await apiFn("/api/im/import", {
          body: {
            format: imPanelState.format,
            content: raw,
            chat_name: imPanelState.chatName.trim(),
            chat_type: imPanelState.chatType,
            auto_create_gtd: Boolean(imPanelState.autoCreateGtd),
          },
          timeout: 60000,
        });
        imPanelState.result = (isObj(res) && (res.result || res.data)) || res;
        const pTodos = ((imPanelState.result && imPanelState.result.pending_todos) || []).length;
        const cTodos = ((imPanelState.result && imPanelState.result.created_todos) || []).length;
        const arts = ((imPanelState.result && imPanelState.result.mp_articles) || []).length;
        const cards = ((imPanelState.result && imPanelState.result.mp_cards) || []).length;
        notify(
          opts,
          `解析完成：待办 ${pTodos + cTodos} 条 · 公众号文章 ${arts} 篇 · 名片 ${cards} 张`,
          "ok"
        );
        if (cTodos > 0 && opts && typeof opts.onGtdChanged === "function") opts.onGtdChanged();
      } catch (e) {
        imPanelState.error = e.message || "解析失败，请确认后端 IM 导入接口已就绪";
        notify(opts, imPanelState.error, "err");
      } finally {
        imPanelState.busy = false;
        paint();
      }
    }

    async function addTodoToGtd(todo, key) {
      try {
        const due = todo.primary_due_date || todo.deadline_date || "";
        const line = `${todo.title || "群通知待办"}${due ? " due:" + String(due).slice(0, 10) : ""}`;
        const notes = [
          todo.source_chat ? `来源会话：${todo.source_chat}${todo.sender ? "（" + todo.sender + "）" : ""}` : "",
          todo.evidence_quote ? `原文依据：${todo.evidence_quote}` : "",
          todo.event_date ? `活动日期：${todo.event_date}` : "",
          todo.location ? `地点：${todo.location}` : "",
        ].filter(Boolean).join("\n");
        await apiFn("/api/gtd/quick_add", { body: { input: line, notes, status: "inbox" } });
        imPanelState.gtdAddedMap[key] = true;
        notify(opts, "已送入 GTD 收集箱", "ok");
        if (opts && typeof opts.onGtdChanged === "function") opts.onGtdChanged();
        paint();
      } catch (e) {
        notify(opts, e.message || "加入 GTD 失败", "err");
      }
    }

    async function ingestArticleUrl(art) {
      const url = safeUrl(art && art.url);
      if (!url) return;
      try {
        await apiFn("/api/ingest", { body: { input: url, source: "im_bridge" }, timeout: 60000 });
        imPanelState.ingestedUrlMap[url] = true;
        notify(opts, "已投递到知枢脱水漏斗", "ok");
        paint();
      } catch (e) {
        notify(opts, e.message || "投递失败", "err");
      }
    }

    function paint() {
      const res = imPanelState.result;
      const pendingTodos = (res && Array.isArray(res.pending_todos) && res.pending_todos) || [];
      const createdTodos = (res && Array.isArray(res.created_todos) && res.created_todos) || [];
      const allTodos = [
        ...createdTodos.map((t) => Object.assign({}, t, { _autoCreated: true })),
        ...pendingTodos.map((t) => Object.assign({}, t, { _autoCreated: false })),
      ];
      const mpArticles = (res && Array.isArray(res.mp_articles) && res.mp_articles) || [];
      const mpCards = (res && Array.isArray(res.mp_cards) && res.mp_cards) || [];

      const chatTypeLabel = { self: "发给自己", alt: "小号", group: "群聊" };
      const ruleLabel = { auto: "自动", manual: "手动", ignore: "忽略" };

      const details = h(
        "details",
        {
          class: "v22-card v22-fold v22-im-fold",
          open: imPanelState.open,
          onToggle: (e) => {
            imPanelState.open = e.currentTarget.open;
            if (imPanelState.open && !imPanelState.rulesLoaded) {
              loadRules(false);
            }
          },
        },
        h(
          "summary",
          { class: "v22-fold-sum" },
          h(
            "div",
            { class: "v22-fold-head" },
            h(
              "div",
              { class: "v22-fold-title-row" },
              makeIcon("upload", "ic ic-sm"),
              h("strong", { class: "v22-card-title", text: "微信 / QQ 本地只读导入" }),
              h("span", { class: "v22-pill v22-pill-ok" }, makeIcon("shield", "ic ic-xs"), "纯本地只读 · 零风控注入")
            ),
            h("span", {
              class: "v22-sub",
              text: "粘贴聊天文本导出或 WeFlow JSON，一键提取群待办 DDL、公众号文章链接与公众号名片。",
            })
          ),
          h("span", { class: "v22-fold-chevron", "aria-hidden": "true" }, makeIcon("chevron-down", "ic ic-sm"))
        ),

        h(
          "div",
          { class: "v22-fold-body" },
          // 1. 格式与会话元信息控件
          h(
            "div",
            { class: "v22-im-toolbar" },
            h(
              "div",
              { class: "v22-seg", role: "tablist", "aria-label": "导入格式" },
              [
                { key: "text", label: "文本导出" },
                { key: "weflow_json", label: "WeFlow JSON" },
              ].map((m) =>
                h("button", {
                  type: "button",
                  class: "v22-seg-btn" + (imPanelState.format === m.key ? " is-active" : ""),
                  text: m.label,
                  onClick: () => {
                    imPanelState.format = m.key;
                    paint();
                  },
                })
              )
            ),
            h("input", {
              type: "text",
              class: "input input-sm v22-im-chatname",
              placeholder: "会话名（如：学院通知群 / 文件传输助手）",
              value: imPanelState.chatName,
              onInput: (e) => { imPanelState.chatName = e.target.value; },
            }),
            h(
              "select",
              {
                class: "select v22-im-chattype",
                "aria-label": "会话类型",
                onChange: (e) => { imPanelState.chatType = e.target.value; },
              },
              [
                { v: "self", t: "发给自己" },
                { v: "alt", t: "小号" },
                { v: "group", t: "群聊" },
              ].map((opt) =>
                h("option", { value: opt.v, selected: imPanelState.chatType === opt.v, text: opt.t })
              )
            ),
            h(
              "label",
              { class: "check check-sm" },
              h("input", {
                type: "checkbox",
                checked: imPanelState.autoCreateGtd,
                onChange: (e) => { imPanelState.autoCreateGtd = e.target.checked; },
              }),
              h("span", { text: "按规则自动入 GTD" })
            )
          ),

          // 2. 输入框与提交
          h("textarea", {
            class: "textarea v22-im-ta",
            rows: 6,
            value: imPanelState.content,
            placeholder:
              imPanelState.format === "weflow_json"
                ? "粘贴 WeFlow 导出的 JSON 内容（支持单会话 HTTP 响应或 sessions 多会话数组）…"
                : "粘贴微信 / QQ 导出的聊天文本（支持日期分隔线、公众号文章链接、[公众号名片] 与群通知）…",
            onInput: (e) => { imPanelState.content = e.target.value; },
          }),

          h(
            "div",
            { class: "v22-action-bar" },
            h(
              "div",
              { class: "btn-row" },
              h("button", {
                type: "button",
                class: "btn btn-xs btn-ghost",
                text: "填入示例",
                onClick: () => {
                  if (imPanelState.format === "weflow_json") {
                    imPanelState.content = IM_SAMPLE_WEFLOW;
                    imPanelState.chatName = "WeFlow 导出";
                  } else {
                    imPanelState.content = IM_SAMPLE_TEXT;
                    imPanelState.chatName = "学院通知群";
                    imPanelState.chatType = "group";
                  }
                  paint();
                },
              }),
              h("button", {
                type: "button",
                class: "btn btn-xs btn-ghost",
                text: "清空",
                onClick: () => {
                  imPanelState.content = "";
                  imPanelState.result = null;
                  imPanelState.error = "";
                  paint();
                },
              })
            ),
            h(
              "button",
              {
                type: "button",
                class: "btn btn-primary" + (imPanelState.busy ? " is-busy" : ""),
                disabled: imPanelState.busy,
                onClick: runImport,
              },
              makeIcon("spark", "ic ic-sm"),
              imPanelState.busy ? "解析中…" : "解析预览"
            )
          ),

          imPanelState.error
            ? h("div", { class: "v22-alert v22-alert-danger", role: "alert" }, makeIcon("alert", "ic ic-sm"), imPanelState.error)
            : null,

          // 3. 解析预览结果
          res
            ? h(
                "div",
                { class: "v22-im-results" },
                h(
                  "div",
                  { class: "v22-stat-strip" },
                  h("span", { class: "v22-stat-chip num", text: `新处理 ${res.processed || 0} 条` }),
                  h("span", { class: "v22-stat-chip num", text: `幂等跳过 ${res.skipped_dupes || 0} 条` }),
                  h("span", { class: "v22-stat-chip num", text: `规则忽略 ${res.skipped_ignored || 0} 条` }),
                  h("span", { class: "v22-stat-chip v22-stat-brand num", text: `待办 ${allTodos.length}` }),
                  h("span", { class: "v22-stat-chip num", text: `文章 ${mpArticles.length}` }),
                  h("span", { class: "v22-stat-chip num", text: `名片 ${mpCards.length}` })
                ),

                h(
                  "div",
                  { class: "v22-im-grid" },
                  // 待办 DDL 候选
                  h(
                    "div",
                    { class: "v22-subcard" },
                    h(
                      "div",
                      { class: "v22-subcard-head" },
                      h("h4", { text: `待办 DDL 候选（${allTodos.length}）` }),
                      h("span", { class: "v22-meta", text: "附原文依据 · 防误判活动日" })
                    ),
                    allTodos.length
                      ? h(
                          "div",
                          { class: "v22-list" },
                          allTodos.map((t, idx) => {
                            const key = t.msg_hash || `todo_${idx}`;
                            const added = Boolean(t._autoCreated || t.gtd_task_id || imPanelState.gtdAddedMap[key]);
                            return h(
                              "article",
                              { class: "v22-item-card" },
                              h(
                                "div",
                                { class: "v22-item-top" },
                                t.primary_due_date
                                  ? h("span", { class: "v22-pill v22-pill-warn num", text: `DDL ${t.primary_due_date}` })
                                  : h("span", { class: "v22-pill", text: "待确认" }),
                                t.event_date && t.event_date !== t.primary_due_date
                                  ? h("span", { class: "v22-pill v22-pill-brand num", text: `活动日 ${t.event_date}` })
                                  : null,
                                t.source_chat ? h("span", { class: "v22-meta", text: t.source_chat }) : null
                              ),
                              h("strong", { class: "v22-item-title", text: t.title || "群通知待办" }),
                              t.evidence_quote
                                ? h("blockquote", { class: "v22-quote", text: t.evidence_quote })
                                : null,
                              h(
                                "div",
                                { class: "v22-item-foot" },
                                t.location ? h("span", { class: "v22-meta", text: `地点：${t.location}` }) : h("span"),
                                added
                                  ? h("span", { class: "v22-pill v22-pill-ok" }, makeIcon("check", "ic ic-xs"), "已入 GTD")
                                  : h(
                                      "button",
                                      {
                                        type: "button",
                                        class: "btn btn-xs btn-secondary",
                                        onClick: () => addTodoToGtd(t, key),
                                      },
                                      makeIcon("plus", "ic ic-xs"),
                                      "一键入 GTD"
                                    )
                              )
                            );
                          })
                        )
                      : h("p", { class: "v22-empty-inline", text: "本批消息未检出带截止日或动作要求的待办。" })
                  ),

                  // 公众号文章 & 公众号名片
                  h(
                    "div",
                    { class: "v22-im-side-col" },
                    h(
                      "div",
                      { class: "v22-subcard" },
                      h("div", { class: "v22-subcard-head" }, h("h4", { text: `公众号文章链接（${mpArticles.length}）` })),
                      mpArticles.length
                        ? h(
                            "div",
                            { class: "v22-list" },
                            mpArticles.map((art) => {
                              const href = safeUrl(art.url);
                              const done = Boolean(href && imPanelState.ingestedUrlMap[href]);
                              return h(
                                "div",
                                { class: "v22-compact-row" },
                                h(
                                  "div",
                                  { class: "v22-compact-main" },
                                  href
                                    ? h("a", {
                                        class: "v22-link-title",
                                        href,
                                        target: "_blank",
                                        rel: "noopener noreferrer",
                                        text: art.title || href,
                                      })
                                    : h("span", { class: "v22-link-title", text: art.title || art.url || "文章链接" }),
                                  h("span", {
                                    class: "v22-meta",
                                    text: [art.source_chat, art.sender].filter(Boolean).join(" · "),
                                  })
                                ),
                                done
                                  ? h("span", { class: "v22-pill v22-pill-ok", text: "已投递" })
                                  : h("button", {
                                      type: "button",
                                      class: "btn btn-xs btn-ghost",
                                      text: "收录",
                                      onClick: () => ingestArticleUrl(art),
                                    })
                              );
                            })
                          )
                        : h("p", { class: "v22-empty-inline", text: "未检测到公众号文章链接。" })
                    ),

                    h(
                      "div",
                      { class: "v22-subcard" },
                      h("div", { class: "v22-subcard-head" }, h("h4", { text: `公众号名片（${mpCards.length}）` })),
                      mpCards.length
                        ? h(
                            "div",
                            { class: "v22-list" },
                            mpCards.map((card) =>
                              h(
                                "div",
                                { class: "v22-compact-row" },
                                h(
                                  "div",
                                  { class: "v22-compact-main" },
                                  h(
                                    "div",
                                    { class: "v22-inline-tags" },
                                    h("strong", { text: card.name || "公众号" }),
                                    card.gh_id ? h("code", { class: "v22-code-pill", text: card.gh_id }) : null
                                  ),
                                  card.desc ? h("span", { class: "v22-meta", text: card.desc }) : null
                                ),
                                card.source_chat ? h("span", { class: "v22-meta", text: card.source_chat }) : null
                              )
                            )
                          )
                        : h("p", { class: "v22-empty-inline", text: "未检测到公众号名片。" })
                    )
                  )
                )
              )
            : null,

          // 4. 会话规则管理（自动 / 手动 / 忽略）
          h(
            "div",
            { class: "v22-rules-box" },
            h(
              "div",
              { class: "v22-subcard-head" },
              h("h4", { text: `会话白名单与过滤规则（${imPanelState.rules.length}）` }),
              h(
                "button",
                {
                  type: "button",
                  class: "btn btn-xs btn-ghost",
                  onClick: () => loadRules(true),
                },
                makeIcon("refresh", "ic ic-xs"),
                "刷新规则"
              )
            ),
            h(
              "div",
              { class: "v22-rule-add-row" },
              h("input", {
                type: "text",
                class: "input input-sm",
                placeholder: "会话名（如：实验室通知群）",
                value: imPanelState.newRuleChatName,
                onInput: (e) => { imPanelState.newRuleChatName = e.target.value; },
              }),
              h("input", {
                type: "text",
                class: "input input-sm",
                placeholder: "会话 ID（选填，留空自动生成）",
                value: imPanelState.newRuleChatId,
                onInput: (e) => { imPanelState.newRuleChatId = e.target.value; },
              }),
              h(
                "select",
                {
                  class: "select",
                  "aria-label": "规则会话类型",
                  onChange: (e) => { imPanelState.newRuleChatType = e.target.value; },
                },
                ["group", "self", "alt"].map((ct) =>
                  h("option", { value: ct, selected: imPanelState.newRuleChatType === ct, text: chatTypeLabel[ct] })
                )
              ),
              h(
                "select",
                {
                  class: "select",
                  "aria-label": "规则策略",
                  onChange: (e) => { imPanelState.newRulePolicy = e.target.value; },
                },
                ["auto", "manual", "ignore"].map((rp) =>
                  h("option", { value: rp, selected: imPanelState.newRulePolicy === rp, text: ruleLabel[rp] })
                )
              ),
              h("button", {
                type: "button",
                class: "btn btn-sm btn-secondary",
                text: "保存规则",
                onClick: () => {
                  const cname = imPanelState.newRuleChatName.trim();
                  const cid = imPanelState.newRuleChatId.trim() || cname;
                  if (!cid) {
                    notify(opts, "请填写会话名或会话 ID", "info");
                    return;
                  }
                  saveRule({
                    chat_id: cid,
                    chat_name: cname || cid,
                    chat_type: imPanelState.newRuleChatType,
                    rule: imPanelState.newRulePolicy,
                  }).then(() => {
                    imPanelState.newRuleChatName = "";
                    imPanelState.newRuleChatId = "";
                    paint();
                  });
                },
              })
            ),
            imPanelState.rules.length
              ? h(
                  "div",
                  { class: "v22-rules-list" },
                  imPanelState.rules.map((r) => {
                    const cur = String(r.rule || "manual").toLowerCase();
                    return h(
                      "div",
                      { class: "v22-rule-row" },
                      h(
                        "div",
                        { class: "v22-rule-info" },
                        h("strong", { text: r.chat_name || r.chat_id }),
                        h("span", {
                          class: "v22-meta",
                          text: [chatTypeLabel[r.chat_type] || r.chat_type || "", r.chat_id !== r.chat_name ? r.chat_id : ""]
                            .filter(Boolean)
                            .join(" · "),
                        })
                      ),
                      h(
                        "div",
                        { class: "v22-seg v22-seg-xs" },
                        ["auto", "manual", "ignore"].map((policy) =>
                          h("button", {
                            type: "button",
                            class:
                              "v22-seg-btn" +
                              (cur === policy ? ` is-active is-policy-${policy}` : ""),
                            text: ruleLabel[policy],
                            onClick: () => {
                              if (cur === policy) return;
                              saveRule({
                                chat_id: r.chat_id,
                                chat_name: r.chat_name || r.chat_id,
                                chat_type: r.chat_type || "group",
                                rule: policy,
                              });
                            },
                          })
                        )
                      )
                    );
                  })
                )
              : h("p", {
                  class: "v22-empty-inline",
                  text: imPanelState.rulesLoading
                    ? "正在读取会话规则…"
                    : "尚未配置会话规则：默认人工预览确认。可按需设为「自动 / 手动 / 忽略」。",
                })
          )
        )
      );

      clearAndMount(container, details);
    }

    paint();
    return { refresh: () => loadRules(true) };
  }

  /* ============================== 3. 方向 C：算法透明度 & 反向飞轮审计面板 ============================== */
  function buildDriftGauge(score, level) {
    const val = Math.max(0, Math.min(100, Math.round(Number(score) || 0)));
    const r = 46;
    const cx = 60;
    const cy = 58;
    const semiLen = Math.PI * r;
    const dashOffset = semiLen * (1 - val / 100);
    const tone = level === "high" || val >= 60 ? "danger" : level === "medium" || val >= 30 ? "warn" : "ok";
    const levelText = tone === "danger" ? "明显偏航" : tone === "warn" ? "轻度偏移" : "视野健康";

    const svg = svgEl(
      "svg",
      { class: `v22-gauge-svg is-${tone}`, viewBox: "0 0 120 72", role: "img", "aria-label": `算法偏差度 ${val} 分，${levelText}` },
      svgEl("path", {
        class: "v22-gauge-track",
        d: `M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`,
        fill: "none",
        "stroke-width": "9",
        "stroke-linecap": "round",
      }),
      svgEl("path", {
        class: "v22-gauge-arc",
        d: `M ${cx - r} ${cy} A ${r} ${r} 0 0 1 ${cx + r} ${cy}`,
        fill: "none",
        "stroke-width": "9",
        "stroke-linecap": "round",
        "stroke-dasharray": semiLen.toFixed(2),
        "stroke-dashoffset": dashOffset.toFixed(2),
      })
    );

    return h(
      "div",
      { class: "v22-gauge-wrap" },
      svg,
      h(
        "div",
        { class: "v22-gauge-readout" },
        h("span", { class: "v22-gauge-num num", text: String(val) }),
        h("span", { class: "v22-gauge-unit", text: "/ 100" })
      ),
      h("span", { class: `v22-pill v22-pill-${tone}`, text: levelText })
    );
  }

  function renderAlgoFlywheelPanel(container, opts) {
    if (!container) return null;
    const apiFn = (opts && opts.api) || defaultApi;
    const state = {
      days: Number((opts && opts.days) || 30),
      loading: true,
      error: "",
      report: null,
      obsPlatform: "douyin",
      obsTopic: "",
      obsAuthor: "",
      obsTitle: "",
      obsAction: "skipped",
      obsDensity: "20",
      obsBusy: false,
    };

    async function loadAudit() {
      state.loading = true;
      state.error = "";
      paint();
      try {
        const res = await apiFn(`/api/algo/audit?days=${encodeURIComponent(state.days)}`);
        state.report = (isObj(res) && (res.report || res.audit || res.data)) || res;
      } catch (e) {
        state.error = e.message || "算法审计数据加载失败";
      } finally {
        state.loading = false;
        paint();
      }
    }

    async function submitObservation() {
      if (!state.obsTopic.trim() && !state.obsTitle.trim()) {
        notify(opts, "请至少填写曝光主题或标题", "info");
        return;
      }
      state.obsBusy = true;
      paint();
      try {
        await apiFn("/api/algo/observe", {
          body: {
            platform: state.obsPlatform,
            topic: state.obsTopic.trim() || "未分类",
            author: state.obsAuthor.trim(),
            title: state.obsTitle.trim(),
            action: state.obsAction,
            density_score: Number(state.obsDensity) || 0,
          },
        });
        state.obsTopic = "";
        state.obsAuthor = "";
        state.obsTitle = "";
        notify(opts, "已记录只读曝光样本，正在重算算法偏差度", "ok");
        await loadAudit();
      } catch (e) {
        notify(opts, e.message || "记录曝光失败", "err");
      } finally {
        state.obsBusy = false;
        paint();
      }
    }

    function paint() {
      const rep = state.report || {};
      const summary = isObj(rep.summary) ? rep.summary : {};
      const driftScore = rep.drift_score !== undefined ? rep.drift_score : summary.drift_score || 0;
      const driftLevel = rep.drift_level || summary.drift_level || "low";
      const sampleSize = Number(rep.sample_size !== undefined ? rep.sample_size : summary.sample_size || 0);
      const platMap = isObj(rep.platform_health) ? rep.platform_health : {};
      const platforms = Object.values(platMap).sort((a, b) => (b.total_samples || 0) - (a.total_samples || 0));
      const alerts = Array.isArray(rep.bubble_alerts) ? rep.bubble_alerts : [];
      const actions = Array.isArray(rep.steering_actions) ? rep.steering_actions : [];

      const actionKindLabel = {
        search_and_watch: "主动搜索完播",
        mark_not_interested: "手动点不感兴趣",
        whitelist_cruise_priority: "白名单巡航调优",
      };

      const section = h(
        "section",
        { class: "v22-card v22-algo-panel", "aria-label": "算法透明度与反向飞轮审计" },
        // 顶栏
        h(
          "div",
          { class: "v22-panel-head" },
          h(
            "div",
            { class: "v22-panel-head-main" },
            h(
              "div",
              { class: "v22-fold-title-row" },
              makeIcon("target", "ic ic-sm"),
              h("h3", { class: "v22-card-title", text: "算法透明度 & 反向飞轮审计" }),
              h("span", { class: "v22-pill v22-pill-ok" }, makeIcon("shield", "ic ic-xs"), "100% 只读 · 无自动点赞 / 关注风险")
            ),
            h("p", {
              class: "v22-sub",
              text: "对比近阶段推荐流暴露与你的目标认知画像，量化平台信噪比，只提供需本人确认的手动引导清单。",
            })
          ),
          h(
            "div",
            { class: "v22-head-controls" },
            h(
              "div",
              { class: "v22-seg v22-seg-xs", role: "group", "aria-label": "统计窗口" },
              [7, 30, 90].map((d) =>
                h("button", {
                  type: "button",
                  class: "v22-seg-btn" + (state.days === d ? " is-active" : ""),
                  text: `${d} 天`,
                  onClick: () => {
                    if (state.days === d) return;
                    state.days = d;
                    loadAudit();
                  },
                })
              )
            ),
            h(
              "button",
              {
                type: "button",
                class: "btn btn-xs btn-ghost",
                disabled: state.loading,
                onClick: loadAudit,
              },
              makeIcon("refresh", "ic ic-xs"),
              "重算"
            )
          )
        ),

        state.loading && !state.report
          ? h("div", { class: "v22-loading-box", text: "正在审计跨平台算法偏差度与信息茧房信号…" })
          : state.error
            ? h(
                "div",
                { class: "v22-alert v22-alert-warn" },
                makeIcon("alert", "ic ic-sm"),
                h("span", { text: state.error }),
                h("button", { type: "button", class: "btn btn-xs btn-ghost", text: "重试", onClick: loadAudit })
              )
            : [
                // Bento 顶排：左偏差度仪表 + 右各平台干货率 vs 噪音率对比条
                h(
                  "div",
                  { class: "v22-algo-bento" },
                  h(
                    "div",
                    { class: "v22-subcard v22-gauge-card" },
                    h("div", { class: "v22-eyebrow", text: `近 ${rep.window_days || state.days} 天算法偏差度` }),
                    buildDriftGauge(driftScore, driftLevel),
                    h(
                      "div",
                      { class: "v22-kpi-mini-row" },
                      h(
                        "div",
                        { class: "v22-kpi-mini" },
                        h("span", { class: "v22-meta", text: "样本量" }),
                        h("strong", { class: "num", text: `${sampleSize} 条` })
                      ),
                      h(
                        "div",
                        { class: "v22-kpi-mini" },
                        h("span", { class: "v22-meta", text: "总干货率" }),
                        h("strong", { class: "num v22-text-ok", text: fmtPct(summary.overall_quality_rate || 0) })
                      ),
                      h(
                        "div",
                        { class: "v22-kpi-mini" },
                        h("span", { class: "v22-meta", text: "总噪音率" }),
                        h("strong", { class: "num v22-text-danger", text: fmtPct(summary.overall_noise_rate || 0) })
                      )
                    )
                  ),

                  h(
                    "div",
                    { class: "v22-subcard v22-plat-health-card" },
                    h(
                      "div",
                      { class: "v22-subcard-head" },
                      h("h4", { text: "各平台干货率 vs 噪音率" }),
                      h(
                        "div",
                        { class: "v22-legend" },
                        h("span", { class: "v22-legend-item" }, h("i", { class: "v22-dot-ok" }), "干货率"),
                        h("span", { class: "v22-legend-item" }, h("i", { class: "v22-dot-danger" }), "噪音率")
                      )
                    ),
                    platforms.length
                      ? h(
                          "div",
                          { class: "v22-plat-bars" },
                          platforms.map((ph) => {
                            const qPct = Math.round((Number(ph.quality_rate) || 0) * 100);
                            const nPct = Math.round((Number(ph.noise_rate) || 0) * 100);
                            const grade = String(ph.grade || "B").toUpperCase();
                            const gradeTone =
                              grade === "S" || grade === "A" ? "ok" : grade === "B" ? "brand" : "danger";
                            return h(
                              "div",
                              { class: "v22-plat-bar-row" },
                              h(
                                "div",
                                { class: "v22-plat-bar-head" },
                                h(
                                  "div",
                                  { class: "v22-inline-tags" },
                                  makePlatformIcon(ph.platform, 15),
                                  h("strong", { text: ph.platform_label || platformLabel(ph.platform) }),
                                  h("span", { class: `v22-pill v22-pill-${gradeTone} num`, text: `${grade} 级` }),
                                  h("span", { class: "v22-meta num", text: `${ph.total_samples || 0} 条 · 均密 ${ph.avg_density || 0}` })
                                ),
                                h(
                                  "div",
                                  { class: "v22-plat-bar-nums num" },
                                  h("span", { class: "v22-text-ok", text: `干货 ${qPct}%` }),
                                  h("span", { class: "v22-meta", text: " / " }),
                                  h("span", { class: "v22-text-danger", text: `噪音 ${nPct}%` })
                                )
                              ),
                              h(
                                "div",
                                { class: "v22-dual-bar", role: "img", "aria-label": `干货 ${qPct}%，噪音 ${nPct}%` },
                                h("span", { class: "v22-dual-fill-ok", style: { width: `${qPct}%` } }),
                                h("span", { class: "v22-dual-fill-danger", style: { width: `${nPct}%` } })
                              ),
                              ph.verdict ? h("div", { class: "v22-meta", text: ph.verdict }) : null
                            );
                          })
                        )
                      : h("p", {
                          class: "v22-empty-inline",
                          text: "近阶段暂无跨平台曝光观测样本，收录或跳过内容后会自动累计，也可在下方手动记一条。",
                        })
                  )
                ),

                // 信息茧房告警
                h(
                  "div",
                  { class: "v22-subcard" },
                  h(
                    "div",
                    { class: "v22-subcard-head" },
                    h("h4", { text: `信息茧房与回流告警（${alerts.length}）` }),
                    !alerts.length ? h("span", { class: "v22-pill v22-pill-ok", text: "无异常茧房" }) : null
                  ),
                  alerts.length
                    ? h(
                        "div",
                        { class: "v22-alert-list" },
                        alerts.map((al) => {
                          const sev = al.severity === "high" ? "danger" : "warn";
                          return h(
                            "article",
                            { class: `v22-alert-card is-${sev}` },
                            h(
                              "div",
                              { class: "v22-item-top" },
                              h("span", { class: `v22-pill v22-pill-${sev}`, text: sev === "danger" ? "高优告警" : "留意偏移" }),
                              al.platform_label ? h("span", { class: "v22-pill", text: al.platform_label }) : null,
                              al.topic ? h("span", { class: "v22-meta", text: `#${al.topic}` }) : null
                            ),
                            h("strong", { class: "v22-item-title", text: al.title || "算法偏移提醒" }),
                            al.detail ? h("p", { class: "v22-body-text", text: al.detail }) : null
                          );
                        })
                      )
                    : h("p", {
                        class: "v22-empty-inline",
                        text: "当前各平台推荐流未触发低质泛滥、噪音茧房或屏蔽回流告警。",
                      })
                ),

                // 可执行的跨平台偏好引导建议清单
                h(
                  "div",
                  { class: "v22-subcard" },
                  h(
                    "div",
                    { class: "v22-subcard-head" },
                    h("h4", { text: `可执行的跨平台偏好引导建议（${actions.length}）` }),
                    h("span", { class: "v22-meta", text: "均需你本人手动确认操作 · 知枢绝不代点任何互动" })
                  ),
                  actions.length
                    ? h(
                        "div",
                        { class: "v22-steer-grid" },
                        actions.map((act) => {
                          const kws = Array.isArray(act.keywords) ? act.keywords : [];
                          const auths = Array.isArray(act.authors) ? act.authors : (Array.isArray(act.trusted_authors) ? act.trusted_authors : []);
                          const kindTxt = actionKindLabel[act.action_type] || "偏好校准";
                          const pri = act.priority === "high" ? "warn" : "brand";
                          return h(
                            "article",
                            { class: "v22-steer-card" },
                            h(
                              "div",
                              { class: "v22-item-top" },
                              h("span", { class: `v22-pill v22-pill-${pri}`, text: kindTxt }),
                              act.platform_label ? h("span", { class: "v22-pill", text: act.platform_label }) : null
                            ),
                            h("strong", { class: "v22-item-title", text: act.title || "偏好引导建议" }),
                            act.detail ? h("p", { class: "v22-body-text", text: act.detail }) : null,
                            kws.length || auths.length
                              ? h(
                                  "div",
                                  { class: "v22-chip-row" },
                                  kws.map((kw) => h("span", { class: "v22-chip", text: kw })),
                                  auths.map((au) => h("span", { class: "v22-chip v22-chip-brand", text: `@${au}` }))
                                )
                              : null,
                            h(
                              "div",
                              { class: "v22-item-foot" },
                              h("span", { class: "v22-readonly-note" }, makeIcon("shield", "ic ic-xs"), "100% 只读建议 · 手动执行"),
                              kws.length
                                ? h("button", {
                                    type: "button",
                                    class: "btn btn-xs btn-ghost",
                                    text: "复制关键词",
                                    onClick: () => copyText(kws.join(" "), opts, "已复制引导关键词"),
                                  })
                                : null
                            )
                          );
                        })
                      )
                    : h("p", {
                        class: "v22-empty-inline",
                        text: "目前画像与曝光基本对齐，继续保持日常高密收藏即可。",
                      })
                ),

                // 可选：记录一次推荐流曝光（折叠微表单）
                h(
                  "details",
                  { class: "v22-mini-fold" },
                  h("summary", { text: "手动补充一条推荐流曝光记录（只读观测）" }),
                  h(
                    "div",
                    { class: "v22-obs-form" },
                    h(
                      "select",
                      {
                        class: "select",
                        "aria-label": "平台",
                        onChange: (e) => { state.obsPlatform = e.target.value; },
                      },
                      ["douyin", "bilibili", "xiaohongshu", "zhihu", "youtube", "x"].map((p) =>
                        h("option", { value: p, selected: state.obsPlatform === p, text: platformLabel(p) })
                      )
                    ),
                    h("input", {
                      type: "text",
                      class: "input input-sm",
                      placeholder: "主题（如：AI编程 / 搞笑段子）",
                      value: state.obsTopic,
                      onInput: (e) => { state.obsTopic = e.target.value; },
                    }),
                    h("input", {
                      type: "text",
                      class: "input input-sm",
                      placeholder: "标题（选填）",
                      value: state.obsTitle,
                      onInput: (e) => { state.obsTitle = e.target.value; },
                    }),
                    h(
                      "select",
                      {
                        class: "select",
                        "aria-label": "行为类型",
                        onChange: (e) => { state.obsAction = e.target.value; },
                      },
                      [
                        { v: "exposed", t: "曝光浏览" },
                        { v: "skipped", t: "划走跳过" },
                        { v: "ingested", t: "已收录高密" },
                        { v: "blocked", t: "拉黑/排斥" },
                      ].map((a) => h("option", { value: a.v, selected: state.obsAction === a.v, text: a.t }))
                    ),
                    h("input", {
                      type: "number",
                      class: "input input-sm v22-num-in",
                      min: "0",
                      max: "100",
                      placeholder: "密度",
                      value: state.obsDensity,
                      onInput: (e) => { state.obsDensity = e.target.value; },
                    }),
                    h("button", {
                      type: "button",
                      class: "btn btn-sm btn-secondary",
                      disabled: state.obsBusy,
                      text: state.obsBusy ? "记录中…" : "记一条",
                      onClick: submitObservation,
                    })
                  )
                ),
              ]
      );

      clearAndMount(container, section);
    }

    loadAudit();
    return { refresh: loadAudit };
  }

  /* ============================== 4. 方向 D：生活实践指南与一秒把关 ============================== */
  const DEFAULT_LIFE_DOMAINS = [
    {
      domain: "wardrobe",
      short: "穿搭",
      name: "穿搭与衣橱选品",
      title: "穿搭指南",
      attrLabel: "材质 / 克重 / 版型",
      attrPlaceholder: "如：棉 65%，涤纶 35% 或 100%重磅纯棉 420g",
      evalTitlePlaceholder: "如：新款夏季通勤 T 恤",
      sampleJson: [
        {
          platform: "淘宝",
          entry_type: "purchase",
          title: "夏季涤纶通勤 T 恤",
          price: 129,
          attributes: { 材质: "涤纶 35%", 尺码: "M" },
          verdict: "avoid",
          notes: "夏天闷热不透气",
        },
        {
          platform: "抖音商城",
          entry_type: "purchase",
          title: "420g 重磅纯棉 T 恤",
          price: 159,
          attributes: { 材质: "100%重磅纯棉", 克重: "420g", 版型: "宽松" },
          verdict: "love",
          notes: "透气挺括，上身舒服",
        },
      ],
    },
    {
      domain: "fitness",
      short: "健身",
      name: "健身与动作训练",
      title: "健身指南",
      attrLabel: "目标肌群 / 器材 / 重量",
      attrPlaceholder: "如：臀腿 · 杠铃深蹲 60kg 4x8",
      evalTitlePlaceholder: "如：高容量哑铃保加利亚分腿蹲",
      sampleJson: [
        {
          platform: "manual",
          entry_type: "experience",
          title: "杠铃深蹲 4x8 训练复盘",
          attributes: { 目标肌群: "臀腿", 器材: "杠铃", 重量: "60kg" },
          verdict: "love",
          notes: "核心稳定，发力清晰",
        },
      ],
    },
    {
      domain: "meal_prep",
      short: "减脂餐",
      name: "减脂餐与饮食做法",
      title: "减脂餐指南",
      attrLabel: "食材 / 热量 / 蛋白质 / 耗时",
      attrPlaceholder: "如：鸡胸肉+西兰花 · 480 kcal · 42g 蛋白 · 25分钟",
      evalTitlePlaceholder: "如：空气炸锅香煎鸡胸糙米便当",
      sampleJson: [
        {
          platform: "manual",
          entry_type: "experience",
          title: "鸡胸肉糙米便当复盘",
          attributes: { 食材: "鸡胸肉、西兰花、糙米", 热量: "480 kcal", 蛋白质: "42克" },
          verdict: "love",
          notes: "高蛋白饱腹，备菜方便",
        },
      ],
    },
    {
      domain: "gear",
      short: "选购",
      name: "数码与好物选购",
      title: "数码与好物选购指南",
      attrLabel: "核心参数 / 实测槽点",
      attrPlaceholder: "如：热插拔机械键盘 · 续航 120h · 无线低延迟",
      evalTitlePlaceholder: "如：新款降噪头戴耳机",
      sampleJson: [
        {
          platform: "京东",
          entry_type: "purchase",
          title: "客制化三模机械键盘",
          price: 399,
          attributes: { 参数: "热插拔 续航 120h" },
          verdict: "love",
          notes: "手感顺滑稳定，性价比高",
        },
      ],
    },
  ];

  const lifePanelState = {
    domains: DEFAULT_LIFE_DOMAINS.slice(),
    domainsLoaded: false,
    activeDomain: "wardrobe",
    loading: false,
    guide: null,
    entries: [],
    studyVideos: [],
    shopItems: [],
    error: "",
    userGoal: "",
    building: false,
    exportingSkill: false,
    showNewDomainForm: false,
    newDomainName: "",
    newDomainKeywords: "",
    creatingDomain: false,
    // 买前/做前一秒把关
    evalTitle: "",
    evalAttrs: "",
    evalPrice: "",
    evalNotes: "",
    evalBusy: false,
    evalResult: null,
    // 快速录入
    entryMode: "single", // single | json
    entryType: "purchase",
    entryPlatform: "manual",
    entryTitle: "",
    entryPrice: "",
    entryAttrs: "",
    entryVerdict: "love",
    entryNotes: "",
    entryJson: "",
    entryBusy: false,
  };

  function getDomainMeta(domainKey) {
    const fallback = DEFAULT_LIFE_DOMAINS.find((d) => d.domain === domainKey) || DEFAULT_LIFE_DOMAINS[0];
    const loaded = lifePanelState.domains.find((d) => d.domain === domainKey);
    return Object.assign({}, fallback, loaded || {});
  }

  function parseLooseAttrs(str, domainKey) {
    const raw = String(str || "").trim();
    if (!raw) return {};
    const out = {};
    const parts = raw.split(/[;；\n]+/).map((s) => s.trim()).filter(Boolean);
    const defaultAttrKey = {
      wardrobe: "材质",
      fitness: "参数",
      meal_prep: "食材与营养",
      gear: "核心参数",
    }[domainKey] || "参数";
    parts.forEach((p, idx) => {
      const m = p.match(/^([^:：=]{1,16})[:：=](.+)$/);
      if (m) out[m[1].trim()] = m[2].trim();
      else out[idx === 0 ? defaultAttrKey : `参数${idx + 1}`] = p;
    });
    return out;
  }

  function renderLifeGuidesPanel(container, opts) {
    if (!container) return null;
    const apiFn = (opts && opts.api) || defaultApi;

    async function loadDomainsOnce() {
      if (lifePanelState.domainsLoaded) return;
      try {
        const res = await apiFn("/api/life/domains");
        const list = Array.isArray(res) ? res : (res && (res.domains || res.items)) || [];
        if (list.length) {
          lifePanelState.domains = list.map((d) => {
            const base = DEFAULT_LIFE_DOMAINS.find((x) => x.domain === d.domain) || {};
            return Object.assign({}, base, d);
          });
        }
        lifePanelState.domainsLoaded = true;
      } catch (_) {
        lifePanelState.domainsLoaded = true;
      }
    }

    async function loadGuide(domainKey) {
      lifePanelState.activeDomain = domainKey || lifePanelState.activeDomain;
      lifePanelState.loading = true;
      lifePanelState.error = "";
      lifePanelState.evalResult = null;
      paint();
      await loadDomainsOnce();
      try {
        const res = await apiFn(`/api/life/guide?domain=${encodeURIComponent(lifePanelState.activeDomain)}`);
        if (isObj(res)) {
          lifePanelState.guide = res.guide !== undefined ? res.guide : (res.red_list || res.hard_rules ? res : null);
          lifePanelState.entries = Array.isArray(res.entries) ? res.entries : [];
          lifePanelState.studyVideos = Array.isArray(res.study_videos) ? res.study_videos : [];
          lifePanelState.shopItems = Array.isArray(res.shop_items) ? res.shop_items : [];
        } else {
          lifePanelState.guide = null;
          lifePanelState.entries = [];
          lifePanelState.studyVideos = [];
          lifePanelState.shopItems = [];
        }
        if (lifePanelState.guide && lifePanelState.guide.user_goal) {
          lifePanelState.userGoal = lifePanelState.guide.user_goal;
        }
      } catch (e) {
        lifePanelState.error = e.message || "生活实践指南加载失败";
      } finally {
        lifePanelState.loading = false;
        paint();
      }
    }

    async function buildGuideNow() {
      lifePanelState.building = true;
      paint();
      try {
        const res = await apiFn("/api/life/guide/build", {
          body: {
            domain: lifePanelState.activeDomain,
            user_goal: lifePanelState.userGoal.trim(),
          },
          timeout: 60000,
        });
        lifePanelState.guide = (isObj(res) && (res.guide || res.data)) || res;
        notify(opts, "已生成并保存个人专属执行指南", "ok");
      } catch (e) {
        notify(opts, e.message || "生成指南失败", "err");
      } finally {
        lifePanelState.building = false;
        paint();
      }
    }

    async function exportSkillNow() {
      lifePanelState.exportingSkill = true;
      paint();
      try {
        const res = await apiFn(`/api/life/export_skill?domain=${encodeURIComponent(lifePanelState.activeDomain)}`);
        const md = String((res && res.markdown) || "").trim();
        const fname = String((res && res.filename) || `zhishu-${lifePanelState.activeDomain}-SKILL.md`);
        if (!md) throw new Error("暂无可导出的指南内容");
        try {
          if (navigator && navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(md);
          }
        } catch (_) {}
        try {
          const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = fname;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(url), 1000);
        } catch (_) {}
        notify(opts, `已复制并下载 ${fname}，可直接喂给外部 AI`, "ok");
      } catch (e) {
        notify(opts, e.message || "导出 SKILL.md 失败", "err");
      } finally {
        lifePanelState.exportingSkill = false;
        paint();
      }
    }

    async function createCustomDomainNow() {
      const name = String(lifePanelState.newDomainName || "").trim();
      if (!name) {
        notify(opts, "请填写新栏目名称（如：摄影剪辑 / 咖啡手冲）", "info");
        return;
      }
      lifePanelState.creatingDomain = true;
      paint();
      try {
        const res = await apiFn("/api/life/domains", {
          body: { name, keywords: lifePanelState.newDomainKeywords.trim() || name },
        });
        const created = (res && res.domain) || {};
        lifePanelState.showNewDomainForm = false;
        lifePanelState.newDomainName = "";
        lifePanelState.newDomainKeywords = "";
        lifePanelState.domainsLoaded = false;
        await loadDomainsOnce();
        if (created.domain) await loadGuide(created.domain);
        notify(opts, `已新建实践栏目「${name}」`, "ok");
      } catch (e) {
        notify(opts, e.message || "新建栏目失败", "err");
      } finally {
        lifePanelState.creatingDomain = false;
        paint();
      }
    }

    async function evaluateNow() {
      const title = lifePanelState.evalTitle.trim();
      const attrsRaw = lifePanelState.evalAttrs.trim();
      if (!title && !attrsRaw) {
        notify(opts, "请先填写新品标题或核心材质/参数", "info");
        return;
      }
      lifePanelState.evalBusy = true;
      paint();
      try {
        const candidate = {
          title: title || attrsRaw,
          attributes: parseLooseAttrs(attrsRaw, lifePanelState.activeDomain),
          notes: lifePanelState.evalNotes.trim(),
        };
        if (lifePanelState.evalPrice.trim()) {
          const pNum = Number(lifePanelState.evalPrice.trim());
          candidate.price = Number.isFinite(pNum) ? pNum : lifePanelState.evalPrice.trim();
        }
        const res = await apiFn("/api/life/evaluate", {
          body: {
            domain: lifePanelState.activeDomain,
            candidate,
          },
        });
        lifePanelState.evalResult = (isObj(res) && (res.result || res.evaluation)) || res;
      } catch (e) {
        notify(opts, e.message || "买前把关失败", "err");
      } finally {
        lifePanelState.evalBusy = false;
        paint();
      }
    }

    async function submitEntries() {
      let items = [];
      if (lifePanelState.entryMode === "json") {
        const raw = lifePanelState.entryJson.trim();
        if (!raw) {
          notify(opts, "请先粘贴 JSON 数组或点击「填入示例」", "info");
          return;
        }
        try {
          const parsed = JSON.parse(raw);
          items = Array.isArray(parsed) ? parsed : [parsed];
        } catch (_) {
          notify(opts, "JSON 格式无效，请检查括号与引号", "err");
          return;
        }
      } else {
        const title = lifePanelState.entryTitle.trim();
        if (!title) {
          notify(opts, "请填写商品 / 动作 / 菜品标题", "info");
          return;
        }
        const item = {
          entry_type: lifePanelState.entryType,
          platform: lifePanelState.entryPlatform,
          title,
          attributes: parseLooseAttrs(lifePanelState.entryAttrs, lifePanelState.activeDomain),
          verdict: lifePanelState.entryVerdict,
          notes: lifePanelState.entryNotes.trim(),
        };
        if (lifePanelState.entryPrice.trim()) {
          const pNum = Number(lifePanelState.entryPrice.trim());
          item.price = Number.isFinite(pNum) ? pNum : lifePanelState.entryPrice.trim();
        }
        items = [item];
      }

      lifePanelState.entryBusy = true;
      paint();
      try {
        const res = await apiFn("/api/life/entries", {
          body: {
            domain: lifePanelState.activeDomain,
            items,
          },
        });
        const imp = Number((res && res.imported) || 0);
        const dup = Number((res && res.duplicates) || 0);
        notify(
          opts,
          dup > 0 ? `已收录 ${imp} 条（自动跳过 ${dup} 条重复）` : `已收录 ${imp || items.length} 条实践记录`,
          "ok"
        );
        if (lifePanelState.entryMode === "single") {
          lifePanelState.entryTitle = "";
          lifePanelState.entryPrice = "";
          lifePanelState.entryAttrs = "";
          lifePanelState.entryNotes = "";
        } else {
          lifePanelState.entryJson = "";
        }
        await loadGuide(lifePanelState.activeDomain);
      } catch (e) {
        notify(opts, e.message || "录入失败", "err");
      } finally {
        lifePanelState.entryBusy = false;
        paint();
      }
    }

    function renderVerdictBox(ev) {
      if (!ev) return null;
      const v = String(ev.verdict || "caution").toLowerCase();
      const map = {
        recommend: { tone: "ok", label: "推荐下手 / 执行", icon: "check" },
        caution: { tone: "warn", label: "谨慎核验", icon: "alert" },
        avoid: { tone: "danger", label: "建议避雷", icon: "ban" },
      };
      const meta = map[v] || map.caution;
      const risks = Array.isArray(ev.matched_risks) ? ev.matched_risks : [];
      const strengths = Array.isArray(ev.matched_strengths) ? ev.matched_strengths : [];
      const warnings = Array.isArray(ev.warnings) ? ev.warnings : [];

      return h(
        "div",
        { class: `v22-verdict-box is-${meta.tone}`, role: "status" },
        h(
          "div",
          { class: "v22-verdict-head" },
          h(
            "div",
            { class: "v22-inline-tags" },
            makeIcon(meta.icon, "ic ic-sm"),
            h("strong", { class: "v22-verdict-label", text: meta.label })
          ),
          h("span", { class: `v22-pill v22-pill-${meta.tone} num`, text: `匹配分 ${Math.round(Number(ev.score) || 0)} / 100` })
        ),
        ev.advice ? h("p", { class: "v22-verdict-advice", text: ev.advice }) : null,
        risks.length
          ? h(
              "div",
              { class: "v22-verdict-group" },
              h("span", { class: "v22-eyebrow v22-text-danger", text: "历史踩雷与硬指标依据" }),
              h("ul", { class: "v22-bullet-list" }, risks.map((r) => h("li", { text: r })))
            )
          : null,
        strengths.length
          ? h(
              "div",
              { class: "v22-verdict-group" },
              h("span", { class: "v22-eyebrow v22-text-ok", text: "命中已验证红榜偏好" }),
              h("ul", { class: "v22-bullet-list" }, strengths.map((s) => h("li", { text: s })))
            )
          : null,
        warnings.length
          ? h(
              "div",
              { class: "v22-verdict-group" },
              h("span", { class: "v22-eyebrow v22-text-warn", text: "待补齐核验项" }),
              h("ul", { class: "v22-bullet-list" }, warnings.map((w) => h("li", { text: w })))
            )
          : null
      );
    }

    function paint() {
      const meta = getDomainMeta(lifePanelState.activeDomain);
      const guide = lifePanelState.guide;
      const redList = (guide && Array.isArray(guide.red_list) && guide.red_list) || [];
      const blackList = (guide && Array.isArray(guide.black_list) && guide.black_list) || [];
      const hardRules = (guide && Array.isArray(guide.hard_rules) && guide.hard_rules) || [];
      const nextActions = (guide && Array.isArray(guide.next_actions) && guide.next_actions) || [];
      const srcCounts = (guide && isObj(guide.source_counts) && guide.source_counts) || {};

      const wrap = h(
        "div",
        { class: "v22-life-wrap" },
        // 1. 实践栏目胶囊切换条 + 新建自定义栏目 + 导出 SKILL.md
        h(
          "div",
          { class: "v22-domain-bar", role: "tablist", "aria-label": "生活实践领域" },
          lifePanelState.domains.map((d) => {
            const active = d.domain === lifePanelState.activeDomain;
            return h(
              "button",
              {
                type: "button",
                role: "tab",
                "aria-selected": String(active),
                class: "v22-domain-pill" + (active ? " is-active" : ""),
                onClick: () => {
                  if (!active) loadGuide(d.domain);
                },
              },
              h("span", { class: "v22-domain-pill-title", text: d.name || d.title || d.domain })
            );
          }),
          h(
            "button",
            {
              type: "button",
              class: "v22-domain-pill v22-domain-add",
              onClick: () => {
                lifePanelState.showNewDomainForm = !lifePanelState.showNewDomainForm;
                paint();
              },
            },
            makeIcon("plus", "ic ic-xs"),
            "新建栏目"
          ),
          h(
            "button",
            {
              type: "button",
              class: "btn btn-xs btn-secondary v22-export-skill-btn" + (lifePanelState.exportingSkill ? " is-busy" : ""),
              disabled: lifePanelState.exportingSkill,
              title: "导出为标准 SKILL.md 技能包，喂给 DeepSeek / Claude / ChatGPT 等任意 AI 直接按你的实战库给建议",
              onClick: exportSkillNow,
            },
            makeIcon("download", "ic ic-xs"),
            lifePanelState.exportingSkill ? "导出中…" : "导出 SKILL.md（喂给 AI）"
          )
        ),

        lifePanelState.showNewDomainForm
          ? h(
              "div",
              { class: "v22-card v22-new-domain-box" },
              h("input", {
                type: "text",
                class: "input input-sm",
                placeholder: "新栏目名称（如：摄影剪辑 / 咖啡手冲 / 护肤）",
                value: lifePanelState.newDomainName,
                onInput: (e) => { lifePanelState.newDomainName = e.target.value; },
              }),
              h("input", {
                type: "text",
                class: "input input-sm",
                placeholder: "匹配关键词（逗号分隔，如：摄影,构图,调色,剪辑）",
                value: lifePanelState.newDomainKeywords,
                onInput: (e) => { lifePanelState.newDomainKeywords = e.target.value; },
              }),
              h(
                "button",
                {
                  type: "button",
                  class: "btn btn-sm btn-primary",
                  disabled: lifePanelState.creatingDomain,
                  onClick: createCustomDomainNow,
                },
                lifePanelState.creatingDomain ? "创建中…" : "保存栏目"
              )
            )
          : null,

        // 2. Hero 卡片：买前 / 做前一秒把关
        h(
          "section",
          { class: "v22-card v22-guard-hero" },
          h(
            "div",
            { class: "v22-panel-head" },
            h(
              "div",
              { class: "v22-panel-head-main" },
              h(
                "div",
                { class: "v22-fold-title-row" },
                makeIcon("shield", "ic ic-sm"),
                h("h3", { class: "v22-card-title", text: `买前 / 做前一秒把关 · ${meta.name}` }),
                h("span", { class: "v22-pill v22-pill-brand", text: "本地红黑榜实时对照" })
              ),
              h("p", {
                class: "v22-sub",
                text: "输入准备下单的商品、训练动作或减脂方案，一秒检索你的历史踩雷记录与硬指标，给出翠绿 / 琥珀 / 避雷裁决。",
              })
            )
          ),
          h(
            "div",
            { class: "v22-guard-form" },
            h("input", {
              type: "text",
              class: "input",
              placeholder: meta.evalTitlePlaceholder || "输入候选商品 / 动作 / 方案标题…",
              value: lifePanelState.evalTitle,
              onInput: (e) => { lifePanelState.evalTitle = e.target.value; },
            }),
            h("input", {
              type: "text",
              class: "input",
              placeholder: meta.attrPlaceholder || "核心材质 / 参数 / 配比…",
              value: lifePanelState.evalAttrs,
              onInput: (e) => { lifePanelState.evalAttrs = e.target.value; },
            }),
            h("input", {
              type: "text",
              class: "input v22-price-in",
              placeholder: "价格 / 预算（选填）",
              value: lifePanelState.evalPrice,
              onInput: (e) => { lifePanelState.evalPrice = e.target.value; },
            }),
            h(
              "button",
              {
                type: "button",
                class: "btn btn-primary" + (lifePanelState.evalBusy ? " is-busy" : ""),
                disabled: lifePanelState.evalBusy,
                onClick: evaluateNow,
              },
              makeIcon("bolt", "ic ic-sm"),
              lifePanelState.evalBusy ? "核验中…" : "一秒把关"
            )
          ),
          renderVerdictBox(lifePanelState.evalResult)
        ),

        // 3. 双栏 Bento：左《个人专属执行指南》，右「快速录入 & 轻量 JSON 批量导入」
        h(
          "div",
          { class: "v22-life-bento" },
          // 左栏：个人专属执行指南
          h(
            "section",
            { class: "v22-card v22-guide-card" },
            h(
              "div",
              { class: "v22-panel-head" },
              h(
                "div",
                { class: "v22-panel-head-main" },
                h("h3", { class: "v22-card-title", text: (guide && guide.title) || `个人专属${meta.title}` }),
                h(
                  "div",
                  { class: "v22-stat-strip" },
                  h("span", { class: "v22-stat-chip num", text: `已购 ${srcCounts.purchases || 0}` }),
                  h("span", { class: "v22-stat-chip num", text: `复盘 ${srcCounts.experiences || 0}` }),
                  h("span", { class: "v22-stat-chip num", text: `建议 ${srcCounts.advice || 0}` }),
                  h("span", { class: "v22-stat-chip v22-stat-brand num", text: `高密知识 ${srcCounts.knowledge || 0}` })
                )
              )
            ),

            h(
              "div",
              { class: "v22-goal-bar" },
              h("input", {
                type: "text",
                class: "input input-sm",
                placeholder: "当前阶段目标（选填，如：夏季通勤透气不闷热 / 工作日带饭高蛋白）",
                value: lifePanelState.userGoal,
                onInput: (e) => { lifePanelState.userGoal = e.target.value; },
              }),
              h(
                "button",
                {
                  type: "button",
                  class: "btn btn-sm btn-secondary" + (lifePanelState.building ? " is-busy" : ""),
                  disabled: lifePanelState.building,
                  onClick: buildGuideNow,
                },
                makeIcon("spark", "ic ic-xs"),
                lifePanelState.building ? "生成中…" : guide ? "刷新专属指南" : "一键生成专属指南"
              )
            ),

            lifePanelState.loading && !guide
              ? h("div", { class: "v22-loading-box", text: "正在读取个人专属指南…" })
              : lifePanelState.error
                ? h("div", { class: "v22-alert v22-alert-warn" }, makeIcon("alert", "ic ic-sm"), lifePanelState.error)
                : !guide
                  ? h(
                      "div",
                      { class: "v22-empty-card" },
                      h("strong", { text: `尚未生成《个人专属${meta.title}》` }),
                      h("p", {
                        class: "v22-meta",
                        text: "在右侧录入 1–2 条购买或体感复盘，或直接点击「一键生成专属指南」，即可自动融合知识库高密馆藏生成你的红黑榜。",
                      })
                    )
                  : h(
                      "div",
                      { class: "v22-guide-sections" },
                      guide.overview ? h("p", { class: "v22-guide-overview", text: guide.overview }) : null,

                      // 红黑榜双列
                      h(
                        "div",
                        { class: "v22-rb-grid" },
                        h(
                          "div",
                          { class: "v22-rb-col is-red" },
                          h("h4", { text: `红榜 · 已验证偏好（${redList.length}）` }),
                          redList.length
                            ? h(
                                "div",
                                { class: "v22-signal-list" },
                                redList.map((item) =>
                                  h(
                                    "div",
                                    { class: "v22-signal-item" },
                                    h(
                                      "div",
                                      { class: "v22-signal-top" },
                                      h("strong", { text: item.term || item }),
                                      item.count ? h("span", { class: "v22-pill v22-pill-ok num", text: `${item.count} 次` }) : null
                                    ),
                                    item.reason ? h("span", { class: "v22-meta", text: item.reason }) : null
                                  )
                                )
                              )
                            : h("p", { class: "v22-empty-inline", text: "暂无正向红榜样本。" })
                        ),

                        h(
                          "div",
                          { class: "v22-rb-col is-black" },
                          h("h4", { text: `黑榜 · 历史避雷（${blackList.length}）` }),
                          blackList.length
                            ? h(
                                "div",
                                { class: "v22-signal-list" },
                                blackList.map((item) =>
                                  h(
                                    "div",
                                    { class: "v22-signal-item" },
                                    h(
                                      "div",
                                      { class: "v22-signal-top" },
                                      h("strong", { text: item.term || item }),
                                      item.count ? h("span", { class: "v22-pill v22-pill-danger num", text: `${item.count} 次` }) : null
                                    ),
                                    item.reason ? h("span", { class: "v22-meta", text: item.reason }) : null
                                  )
                                )
                              )
                            : h("p", { class: "v22-empty-inline", text: "暂无黑榜踩雷样本。" })
                        )
                      ),

                      // 硬指标
                      hardRules.length
                        ? h(
                            "div",
                            { class: "v22-guide-block" },
                            h("h4", { text: "硬指标与个人铁律" }),
                            h(
                              "ol",
                              { class: "v22-num-list" },
                              hardRules.map((rule) => {
                                const text = isObj(rule)
                                  ? rule.label || rule.rule || `${rule.field || ""} ${rule.operator || ""} ${rule.value ?? ""}`.trim()
                                  : String(rule);
                                return h("li", { text });
                              })
                            )
                          )
                        : null,

                      // 缺口与下一步
                      nextActions.length
                        ? h(
                            "div",
                            { class: "v22-guide-block" },
                            h("h4", { text: "当前缺口与下一步" }),
                            h("ul", { class: "v22-bullet-list" }, nextActions.map((a) => h("li", { text: a })))
                          )
                        : null,

                      guide.markdown
                        ? h(
                            "details",
                            { class: "v22-mini-fold" },
                            h("summary", { text: "查看完整 Markdown 指南" }),
                            h(
                              "div",
                              { class: "v22-md-actions" },
                              h("button", {
                                type: "button",
                                class: "btn btn-xs btn-ghost",
                                text: "复制 Markdown",
                                onClick: () => copyText(guide.markdown, opts, "已复制个人专属指南 Markdown"),
                              })
                            ),
                            h("pre", { class: "v22-md-pre", text: guide.markdown })
                          )
                        : null
                    )
          ),

          // 右栏：快速录入购买 / 材质 / 体验复盘 + JSON 批量导入
          h(
            "section",
            { class: "v22-card v22-entry-card" },
            h(
              "div",
              { class: "v22-subcard-head" },
              h("h3", { class: "v22-card-title", text: "录入实践样本" }),
              h(
                "div",
                { class: "v22-seg v22-seg-xs" },
                [
                  { k: "single", t: "单条快录" },
                  { k: "json", t: "JSON 批量" },
                ].map((m) =>
                  h("button", {
                    type: "button",
                    class: "v22-seg-btn" + (lifePanelState.entryMode === m.k ? " is-active" : ""),
                    text: m.t,
                    onClick: () => {
                      lifePanelState.entryMode = m.k;
                      paint();
                    },
                  })
                )
              )
            ),

            lifePanelState.entryMode === "single"
              ? h(
                  "div",
                  { class: "v22-entry-form" },
                  h(
                    "div",
                    { class: "v22-form-row-2" },
                    h(
                      "label",
                      { class: "field" },
                      h("span", { class: "field-label", text: "记录类型" }),
                      h(
                        "select",
                        {
                          class: "select",
                          onChange: (e) => { lifePanelState.entryType = e.target.value; },
                        },
                        [
                          { v: "purchase", t: "已购订单" },
                          { v: "experience", t: "实穿 / 实做复盘" },
                          { v: "advice", t: "他人建议" },
                          { v: "footprint", t: "浏览足迹" },
                        ].map((x) => h("option", { value: x.v, selected: lifePanelState.entryType === x.v, text: x.t }))
                      )
                    ),
                    h(
                      "label",
                      { class: "field" },
                      h("span", { class: "field-label", text: "来源平台" }),
                      h(
                        "select",
                        {
                          class: "select",
                          onChange: (e) => { lifePanelState.entryPlatform = e.target.value; },
                        },
                        [
                          { v: "manual", t: "手动录入" },
                          { v: "taobao", t: "淘宝 / 天猫" },
                          { v: "jd", t: "京东" },
                          { v: "douyin_mall", t: "抖音商城" },
                          { v: "pdd", t: "拼多多" },
                        ].map((x) => h("option", { value: x.v, selected: lifePanelState.entryPlatform === x.v, text: x.t }))
                      )
                    )
                  ),
                  h(
                    "label",
                    { class: "field" },
                    h("span", { class: "field-label", text: "标题" }),
                    h("input", {
                      type: "text",
                      class: "input input-sm",
                      placeholder: meta.evalTitlePlaceholder || "如：420g 重磅纯棉 T 恤",
                      value: lifePanelState.entryTitle,
                      onInput: (e) => { lifePanelState.entryTitle = e.target.value; },
                    })
                  ),
                  h(
                    "div",
                    { class: "v22-form-row-2" },
                    h(
                      "label",
                      { class: "field" },
                      h("span", { class: "field-label", text: meta.attrLabel || "关键参数" }),
                      h("input", {
                        type: "text",
                        class: "input input-sm",
                        placeholder: meta.attrPlaceholder || "材质 / 参数…",
                        value: lifePanelState.entryAttrs,
                        onInput: (e) => { lifePanelState.entryAttrs = e.target.value; },
                      })
                    ),
                    h(
                      "label",
                      { class: "field" },
                      h("span", { class: "field-label", text: "实付价格（选填）" }),
                      h("input", {
                        type: "text",
                        class: "input input-sm",
                        placeholder: "如：159",
                        value: lifePanelState.entryPrice,
                        onInput: (e) => { lifePanelState.entryPrice = e.target.value; },
                      })
                    )
                  ),
                  h(
                    "div",
                    { class: "field" },
                    h("span", { class: "field-label", text: "真实体验结论" }),
                    h(
                      "div",
                      { class: "v22-verdict-pills" },
                      [
                        { v: "love", t: "红榜 · 喜欢回购", cls: "is-ok" },
                        { v: "ok", t: "中立 · 一般尚可", cls: "is-neutral" },
                        { v: "avoid", t: "黑榜 · 踩雷避坑", cls: "is-danger" },
                      ].map((opt) =>
                        h("button", {
                          type: "button",
                          class:
                            `v22-choice-pill ${opt.cls}` +
                            (lifePanelState.entryVerdict === opt.v ? " is-active" : ""),
                          text: opt.t,
                          onClick: () => {
                            lifePanelState.entryVerdict = opt.v;
                            paint();
                          },
                        })
                      )
                    )
                  ),
                  h(
                    "label",
                    { class: "field" },
                    h("span", { class: "field-label", text: "体感与复盘备注" }),
                    h("textarea", {
                      class: "textarea",
                      rows: 3,
                      placeholder: "写下最真实的一句感受（如：夏天闷热不透气 / 透气挺括洗三次不变形）…",
                      value: lifePanelState.entryNotes,
                      onInput: (e) => { lifePanelState.entryNotes = e.target.value; },
                    })
                  ),
                  h(
                    "button",
                    {
                      type: "button",
                      class: "btn btn-primary btn-block" + (lifePanelState.entryBusy ? " is-busy" : ""),
                      disabled: lifePanelState.entryBusy,
                      onClick: submitEntries,
                    },
                    makeIcon("plus", "ic ic-sm"),
                    lifePanelState.entryBusy ? "保存中…" : "录入并沉淀到本领域"
                  )
                )
              : h(
                  "div",
                  { class: "v22-entry-form" },
                  h("p", {
                    class: "v22-meta",
                    text: "支持直接粘贴淘宝 / 京东 / 拼多多 / 抖音商城轻量导出 JSON 数组，重复订单号会自动幂等去重。",
                  }),
                  h("textarea", {
                    class: "textarea v22-json-ta",
                    rows: 8,
                    placeholder: '[{"platform":"淘宝","title":"夏季 T 恤","price":129,"attributes":{"材质":"涤纶 35%"},"verdict":"avoid","notes":"夏天闷热"}]',
                    value: lifePanelState.entryJson,
                    onInput: (e) => { lifePanelState.entryJson = e.target.value; },
                  }),
                  h(
                    "div",
                    { class: "v22-action-bar" },
                    h("button", {
                      type: "button",
                      class: "btn btn-xs btn-ghost",
                      text: "填入示例 JSON",
                      onClick: () => {
                        lifePanelState.entryJson = JSON.stringify(meta.sampleJson || [], null, 2);
                        paint();
                      },
                    }),
                    h(
                      "button",
                      {
                        type: "button",
                        class: "btn btn-primary" + (lifePanelState.entryBusy ? " is-busy" : ""),
                        disabled: lifePanelState.entryBusy,
                        onClick: submitEntries,
                      },
                      makeIcon("upload", "ic ic-sm"),
                      lifePanelState.entryBusy ? "导入中…" : "批量导入"
                    )
                  )
                ),

            // 最近录入摘要
            lifePanelState.entries.length
              ? h(
                  "div",
                  { class: "v22-recent-entries" },
                  h("div", { class: "v22-eyebrow", text: `最近录入（${lifePanelState.entries.length}）` }),
                  h(
                    "div",
                    { class: "v22-list" },
                    lifePanelState.entries.slice(0, 6).map((ent) => {
                      const vTone = ent.verdict === "love" ? "ok" : ent.verdict === "avoid" ? "danger" : "neutral";
                      const vLbl = ent.verdict === "love" ? "红榜" : ent.verdict === "avoid" ? "避坑" : "一般";
                      return h(
                        "div",
                        { class: "v22-compact-row" },
                        h(
                          "div",
                          { class: "v22-compact-main" },
                          h("strong", { class: "v22-compact-title", text: ent.title || "未命名" }),
                          h("span", {
                            class: "v22-meta",
                            text: [ent.notes || "", ent.price ? `¥${ent.price}` : "", fmtDateShort(ent.created_at)]
                              .filter(Boolean)
                              .join(" · "),
                          })
                        ),
                        h("span", { class: `v22-pill v22-pill-${vTone}`, text: vLbl })
                      );
                    })
                  )
                )
              : null
          )
        ),

        // 4. 实战视频学习架 + 识别到的单品找同款区（让建议从真实收藏视频里长出来）
        lifePanelState.shopItems.length
          ? h(
              "section",
              { class: "v22-card v22-shop-section" },
              h(
                "div",
                { class: "v22-panel-head" },
                h("h3", { class: "v22-card-title", text: `识别到的实战单品清单 · 一键把关 & 找同款（${lifePanelState.shopItems.length}）` }),
                h("span", { class: "v22-pill v22-pill-brand", text: "来自收藏视频 / 实拍订单截图" })
              ),
              h(
                "div",
                { class: "v22-shop-grid" },
                lifePanelState.shopItems.slice(0, 18).map((si) => {
                  const q = encodeURIComponent(si.search_query || si.name || "");
                  return h(
                    "div",
                    { class: "v22-shop-card" },
                    h(
                      "div",
                      { class: "v22-shop-main" },
                      h("strong", { class: "v22-shop-name", text: si.name }),
                      h("div", {
                        class: "v22-meta",
                        text: [si.shop, si.price, si.material_or_fit].filter(Boolean).join(" · ") || `出自《${si.record_title || "收藏"}》`,
                      })
                    ),
                    h(
                      "div",
                      { class: "v22-shop-actions" },
                      h("button", {
                        type: "button",
                        class: "btn btn-xs btn-secondary",
                        text: "测适不适合我",
                        onClick: () => {
                          lifePanelState.evalTitle = si.name || "";
                          lifePanelState.evalAttrs = si.material_or_fit || "";
                          lifePanelState.evalPrice = String(si.price || "").replace(/[^\d.]/g, "");
                          evaluateNow();
                        },
                      }),
                      h("a", {
                        class: "btn btn-xs btn-primary src-link",
                        href: `https://s.taobao.com/search?q=${q}`,
                        target: "_blank",
                        rel: "noopener noreferrer",
                        text: "淘宝找同款",
                      }),
                      h("a", {
                        class: "btn btn-xs btn-ghost src-link",
                        href: `https://search.jd.com/Search?keyword=${q}`,
                        target: "_blank",
                        rel: "noopener noreferrer",
                        text: "京东搜",
                      }),
                      h("button", {
                        type: "button",
                        class: "btn btn-xs btn-ghost",
                        text: "复制品名",
                        onClick: async () => {
                          try {
                            await navigator.clipboard.writeText(si.search_query || si.name || "");
                            notify(opts, "已复制单品关键词，可直接去拼多多/淘宝粘贴搜索", "ok");
                          } catch (_) {}
                        },
                      })
                    )
                  );
                })
              )
            )
          : null,

        h(
          "section",
          { class: "v22-card v22-study-section" },
          h(
            "div",
            { class: "v22-panel-head" },
            h("h3", { class: "v22-card-title", text: `可直接拿去学的实战视频（${lifePanelState.studyVideos.length} 条）` }),
            h("span", { class: "v22-meta", text: "按实操密度排序 · 点击进入工作台查看分镜与行动清单" })
          ),
          lifePanelState.studyVideos.length
            ? h(
                "div",
                { class: "v22-study-grid" },
                lifePanelState.studyVideos.slice(0, 18).map((v) =>
                  h(
                    "article",
                    {
                      class: "v22-study-card",
                      onClick: () => {
                        if (opts && typeof opts.onOpenRecord === "function" && v.record_id) {
                          opts.onOpenRecord(v.record_id);
                        } else if (v.record_id) {
                          location.hash = `#workbench/${encodeURIComponent(v.record_id)}`;
                        }
                      },
                    },
                    h(
                      "div",
                      { class: "v22-study-head" },
                      h("strong", { class: "v22-study-title", text: v.title || "未命名视频" }),
                      v.density_score ? h("span", { class: "v22-pill v22-pill-ok num", text: `${v.density_score}` }) : null
                    ),
                    v.one_liner ? h("p", { class: "v22-study-desc", text: v.one_liner }) : null,
                    v.dm_note ? h("div", { class: "v22-study-note", text: `我的附言：${v.dm_note}` }) : null,
                    h(
                      "div",
                      { class: "v22-study-foot" },
                      h("span", { class: "v22-meta", text: v.author || "馆藏实践" }),
                      h("span", { class: "v22-study-go", text: "去照着做 →" })
                    )
                  )
                )
              )
            : h("p", { class: "v22-empty-inline", text: "该栏目暂未匹配到库内视频，可在同步或新建关键词后自动汇入。" })
        )
      );

      clearAndMount(container, wrap);
    }

    loadGuide(lifePanelState.activeDomain);
    return { refresh: () => loadGuide(lifePanelState.activeDomain) };
  }

  /* ============================== 5. 纯美学剪辑原片内嵌播放器 ============================== */
  function renderOriginalVideoPlayer(rec) {
    const ex = rec && isObj(rec.extra) ? rec.extra : {};
    const rawPath = String(ex.video_asset_path || "").trim();
    if (!rawPath) return null;
    const src = safeVaultVideoUrl(rawPath);
    if (!src) return null;

    const errBanner = h("div", {
      class: "v22-video-err",
      hidden: true,
      text: "原片文件暂不可播放（可能尚未同步到当前设备的 vault 目录）。",
    });

    const videoEl = h("video", {
      class: "v22-video-player",
      controls: true,
      preload: "metadata",
      playsinline: true,
      src,
      onError: () => {
        errBanner.hidden = false;
      },
    });

    return h(
      "div",
      { class: "wb-block v22-video-block" },
      h(
        "div",
        { class: "v22-video-head" },
        h(
          "div",
          { class: "v22-inline-tags" },
          makeIcon("play", "ic ic-xs"),
          h("h4", { class: "wb-sub", text: "原片回放" })
        ),
        h("span", { class: "v22-pill v22-pill-ok" }, makeIcon("shield", "ic ic-xs"), "原片已永久留存")
      ),
      h("div", { class: "v22-video-shell" }, videoEl),
      errBanner
    );
  }

  /* ============================== 导出挂载 ============================== */
  const api = {
    safeVaultVideoUrl,
    normalizeSearchHits,
    buildSemanticPaletteItems,
    renderImImportPanel,
    renderAlgoFlywheelPanel,
    renderLifeGuidesPanel,
    renderOriginalVideoPlayer,
  };

  if (typeof window !== "undefined") {
    window.ZhishuV22 = api;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof window !== "undefined" ? window : globalThis);
