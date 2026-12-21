"use strict";
/* ==========================================================================
   知枢工作台 · 方案 C「Bento 知识操作系统」前端主控（单文件、零依赖、离线可用）
   区块目录
   0  常量与词表            1  通用工具 / DOM 构建器 / 图标与空态插画
   2  API 客户端与人话错误   3  状态容器 store
   4  Toast / Dialog 组件    5  主题 · 密度 · 视图转场
   6  路由与应用外壳         7  分类树（侧栏 + 管理弹窗 + 单条归属）
   8  知识总览 / 知识流      9  关键帧灯箱
   10 落地工作台             11 搬运分拣台
   12 群秘书与日程           13 专题 · GTD · 闲鱼 · 渠道与队列
   14 六大设置中心           15 云中转 Relay
   16 指令面板与快捷键       17 启动
   安全约定：外部来源文本一律经 textContent / h() 构建，禁止拼接不可信 HTML；外链仅放行 http(s)。
   ========================================================================== */

/* ============================== 0. 常量与词表 ============================== */
const ENTERTAINMENT_CATEGORY = "娱乐与休闲预览";
const VOCAB_CATEGORY = "语言与词汇积累";
const UNCATEGORIZED = "未分类";
const DEFAULT_ENT_KEYWORDS = ["asmr", "纯卡点", "生日碎片", "搞笑"];

const PLATFORM_BRAND = {
  douyin: { name: "抖音" },
  bilibili: { name: "B站" },
  xiaohongshu: { name: "小红书" },
  zhihu: { name: "知乎" },
  wechat: { name: "公众号" },
  youtube: { name: "YouTube" },
  x: { name: "X" },
  facebook: { name: "Facebook" },
  web: { name: "网页" },
  local: { name: "本地" },
  notice: { name: "群通知" },
  xianyu: { name: "闲鱼" },
};

const SOURCE_LABELS = {
  douyin_collection: "抖音 · 收藏",
  douyin_like: "抖音 · 喜欢",
  douyin_dm: "抖音 · 分享给自己",
  bilibili_toview: "B站 · 稍后再看",
  bilibili_favorites: "B站 · 收藏夹",
  rss: "公众号订阅",
  folder_inbox: "本地投递箱",
  drag_drop: "桌面拖入",
  tray_clipboard: "剪贴板投递",
};

const TIER_LABEL = { high: "高密精选", medium: "15 秒速读", low: "低密折叠", unrated: "待 AI 精炼" };
const WB_STATE_LABEL = { none: "移出工作台", inbox: "待深挖", active: "核查与实操中", archived: "已落地沉淀" };
const ENERGY_LABEL = { low: "低精力", medium: "中精力", high: "高精力" };
const PRIORITY_LABEL = { urgent: "紧急", high: "高优", medium: "普通", low: "低优" };

const FEED_MODES = [
  { key: "curated", label: "综合精选" },
  { key: "high", label: "高密必看" },
  { key: "medium", label: "15 秒速读" },
  { key: "unrated", label: "待 AI 精炼" },
  { key: "low", label: "已折叠低密" },
  { key: "vocab", label: "专项词库" },
];
const SOURCE_OPTIONS = [
  ["all", "全部来源与子通道"], ["src:douyin_collection", "抖音 · 收藏"], ["src:douyin_like", "抖音 · 喜欢"],
  ["src:douyin_dm", "抖音 · 分享给自己（私信）"], ["douyin", "抖音 · 全部"], ["src:bilibili_toview", "B站 · 稍后再看"],
  ["src:bilibili_favorites", "B站 · 收藏夹"], ["bilibili", "B站 · 全部"], ["wechat", "微信公众号"], ["xiaohongshu", "小红书"],
  ["zhihu", "知乎"], ["youtube", "YouTube"], ["x", "X"], ["facebook", "Facebook"], ["web", "网页长文"],
  ["notice", "群通知 / DDL"], ["xianyu", "闲鱼监控"], ["local", "本地文件"],
];
const CTYPE_OPTIONS = [
  ["all", "全部体裁"], ["claim_opinion", "观点 · 科普"], ["tutorial_method", "教程 · 实操"],
  ["tool_project", "工具 · 项目"], ["insight_cross", "跨界 · 视野"],
];

const VIEWS = {
  overview: { title: "知识总览", section: "view-overview" },
  workbench: { title: "落地工作台", section: "view-workbench" },
  distill: { title: "实践蒸馏", section: "view-distill" },
  portrait: { title: "用户画像", section: "view-portrait" },
  secretary: { title: "群秘书与日程", section: "view-secretary" },
  channels: { title: "平台与同步", section: "view-channels" },
  gtd: { title: "待办清单", section: "view-gtd" },
  settings: { title: "设置中心", section: "view-settings" },
};

const ACTION_KINDS = [
  { kind: "decompose", label: "拆解 SOP 清单", group: "fast", desc: "转成带前置条件与避坑提示的可打勾步骤" },
  { kind: "evaluate", label: "工具横向评估", group: "fast", desc: "对比替代方案，给出最小试用路径" },
  { kind: "verify", label: "事实核查与反方", group: "deep", desc: "联网查证核心论断，补充反方与边界" },
  { kind: "deepen", label: "底层原理深挖", group: "deep", desc: "拆解第一性原理与延伸阅读" },
  { kind: "synthesize", label: "联动馆藏合成专题", group: "deep", desc: "检索相近记录，合成体系化综述" },
];

const LLM_PRESETS = {
  deepseek: { provider: "openai_compat", base: "https://api.deepseek.com/v1", model: "deepseek-chat", name: "DeepSeek 官方" },
  zhipu: { provider: "openai_compat", base: "https://open.bigmodel.cn/api/paas/v4", model: "glm-4-flash", name: "智谱 GLM（免费 Flash）" },
  siliconflow: { provider: "openai_compat", base: "https://api.siliconflow.cn/v1", model: "Qwen/Qwen2.5-7B-Instruct", name: "硅基流动" },
  qwen: { provider: "openai_compat", base: "https://dashscope.aliyuncs.com/compatible-mode/v1", model: "qwen-plus", name: "通义千问" },
  ollama: { provider: "openai_compat", base: "http://127.0.0.1:11434/v1", model: "qwen2.5:7b", name: "本地 Ollama" },
};

/* ============================== 1. 通用工具 ============================== */
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
const isObj = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const clone = (v) => (v === undefined ? undefined : JSON.parse(JSON.stringify(v)));
const reduceMotion = () => !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

function debounce(fn, ms = 240) {
  let t = null;
  const wrapped = (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
  wrapped.cancel = () => clearTimeout(t);
  return wrapped;
}

function lsGet(key, fallback = null) {
  try { const v = localStorage.getItem(key); return v === null ? fallback : v; } catch (_) { return fallback; }
}
function lsSet(key, value) { try { localStorage.setItem(key, value); } catch (_) { /* 隐私模式忽略 */ } }

function safeUrl(u) {
  const raw = String(u || "").trim();
  if (!raw) return "";
  try {
    const x = new URL(raw, window.location.href);
    return x.protocol === "http:" || x.protocol === "https:" ? x.href : "";
  } catch (_) { return ""; }
}

function pad2(n) { return String(n).padStart(2, "0"); }
function fmtSec(sec) {
  if (sec == null || isNaN(sec)) return "00:00";
  const t = Math.max(0, Math.floor(sec));
  const h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60), s = t % 60;
  return h ? `${pad2(h)}:${pad2(m)}:${pad2(s)}` : `${pad2(m)}:${pad2(s)}`;
}
function parseDate(v) {
  if (!v) return null;
  const d = new Date(String(v).replace(" ", "T"));
  return isNaN(d.getTime()) ? null : d;
}
function fmtTime(v) {
  const d = parseDate(v);
  if (!d) return "";
  const now = new Date();
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(now) - day(d)) / 86400000);
  const hm = `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
  if (diff === 0) return `今天 ${hm}`;
  if (diff === 1) return `昨天 ${hm}`;
  if (d.getFullYear() === now.getFullYear()) return `${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${hm}`;
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}
const WEEKDAYS = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
function fmtDateTimeCn(v) {
  const d = parseDate(v);
  if (!d) return String(v || "时间待确认");
  return `${d.getMonth() + 1} 月 ${d.getDate()} 日 ${WEEKDAYS[d.getDay()]} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}
function todayIso() {
  const d = new Date();
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}
function fmtNum(n) {
  if (n == null || isNaN(n)) return "—";
  return Number(n).toLocaleString("zh-CN");
}

function cleanDisplayTitle(rawTitleOrRec, fallback) {
  const isPlaceholder = (s) => !s || /已保留画面分镜|视觉理解暂不可用|内容待补充/.test(s);
  let shortTitle = "";
  let rawTitle = "";
  let oneLiner = "";
  if (isObj(rawTitleOrRec)) {
    const ex = isObj(rawTitleOrRec.extra) ? rawTitleOrRec.extra : {};
    shortTitle = String(rawTitleOrRec.short_title || ex.short_title || "").trim();
    rawTitle = String(rawTitleOrRec.title || rawTitleOrRec.raw_caption || ex.raw_caption || "").trim();
    oneLiner = String(rawTitleOrRec.tldr_one_liner || ex.tldr_one_liner || rawTitleOrRec.one_liner || "").trim();
    if (isPlaceholder(shortTitle)) shortTitle = "";
    if (isPlaceholder(rawTitle)) rawTitle = String(rawTitleOrRec.raw_caption || ex.raw_caption || "").trim();
    if (isPlaceholder(rawTitle)) rawTitle = "";
    if (isPlaceholder(oneLiner)) oneLiner = "";
  } else {
    rawTitle = String(rawTitleOrRec || "").trim();
    if (isPlaceholder(rawTitle)) rawTitle = "";
  }
  const source = shortTitle || rawTitle;
  const v21 = typeof window !== "undefined" ? window.ZhishuV21 : null;
  if (v21 && typeof v21.cleanEditorialTitle === "function" && source) {
    const cleaned = String(v21.cleanEditorialTitle(source, oneLiner) || "").trim();
    if (cleaned) return cleaned;
  }
  let t = source
    .replace(/[#＃][^\s#＃@＠,，。！？!?]+/g, " ")
    .replace(/[@＠][^\s#＃@＠,，。！？!?]+/g, " ")
    .replace(/【\s*】|\[\s*\]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!t && oneLiner) {
    t = oneLiner.replace(/[#＃@＠]\S+/g, " ").replace(/\s+/g, " ").trim();
  }
  if (t.length > 36) {
    const m = t.match(/^.{10,34}?[。！？!?\n]/);
    t = m ? m[0].replace(/[。！？!?]$/, "") : t.slice(0, 34) + "…";
  }
  return t || fallback || "未命名记录";
}

async function openExternalUrl(rawUrl) {
  const url = safeUrl(rawUrl);
  if (!url) return false;
  try {
    const res = await api("/api/open_external", { body: { url }, timeout: 8000 });
    if (res && res.ok !== false) return true;
  } catch (_) { /* 桌面端接口不可用时自动回退浏览器打开 */ }
  try {
    window.open(url, "_blank", "noopener,noreferrer");
  } catch (_) { /* 忽略 */ }
  return false;
}

let externalLinkInterceptorWired = false;
function initExternalLinkInterceptor() {
  if (externalLinkInterceptorWired) return;
  externalLinkInterceptorWired = true;
  document.addEventListener("click", (e) => {
    if (e.defaultPrevented) return;
    if (e.button !== 0 && e.button !== undefined) return;
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const target = e.target && e.target.closest
      ? e.target.closest('a[href^="http://"], a[href^="https://"]')
      : null;
    if (!target || target.hasAttribute("download")) return;
    const url = safeUrl(target.getAttribute("href") || "");
    if (!url) return;
    try {
      const parsed = new URL(url, window.location.href);
      const isSameOrigin = parsed.origin === window.location.origin;
      const explicitExternal = target.getAttribute("target") === "_blank"
        || target.classList.contains("src-link")
        || target.dataset.external === "1";
      if (isSameOrigin && !explicitExternal) return;
    } catch (_) { return; }
    e.preventDefault();
    openExternalUrl(url);
  });
}
function slugId(prefix = "c") {
  return `${prefix}_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`;
}
function isTypingTarget(el) {
  if (!el || el === document.body) return false;
  const tag = (el.tagName || "").toUpperCase();
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
  if (el.isContentEditable) return true;
  return !!(el.closest && el.closest("[contenteditable]:not([contenteditable='false'])"));
}
function download(filename, text, mime = "text/plain") {
  const blob = new Blob([text], { type: `${mime};charset=utf-8` });
  const url = URL.createObjectURL(blob);
  const a = h("a", { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext !== false) { await navigator.clipboard.writeText(text); return true; }
  } catch (_) { /* 回退 */ }
  const ta = h("textarea", { style: { position: "fixed", opacity: "0" } });
  ta.value = text;
  document.body.appendChild(ta);
  ta.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (_) { ok = false; }
  ta.remove();
  return ok;
}

/* ---- DOM 构建器：永远走 createElement / textContent，不拼接 HTML ---- */
const BOOL_PROPS = new Set(["hidden", "disabled", "checked", "selected", "required", "readOnly", "multiple", "open", "draggable", "autofocus"]);
function h(tag, props, ...children) {
  const el = document.createElement(tag);
  if (props && typeof props === "object" && !(props instanceof Node) && !Array.isArray(props)) {
    for (const [k, v] of Object.entries(props)) {
      if (v === undefined || v === null || v === false) {
        if (BOOL_PROPS.has(k) && v === false) el[k] = false;
        continue;
      }
      if (k === "class" || k === "className") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k === "style" && isObj(v)) Object.assign(el.style, v);
      else if (k === "dataset" && isObj(v)) Object.entries(v).forEach(([dk, dv]) => { if (dv !== undefined && dv !== null) el.dataset[dk] = String(dv); });
      else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2).toLowerCase(), v);
      else if (BOOL_PROPS.has(k) || k === "value") el[k] = v;
      else el.setAttribute(k, v === true ? "" : String(v));
    }
  } else if (props !== undefined && props !== null) {
    children.unshift(props);
  }
  appendKids(el, children);
  return el;
}
function appendKids(el, kids) {
  for (const c of kids) {
    if (c === null || c === undefined || c === false || c === true) continue;
    if (Array.isArray(c)) appendKids(el, c);
    else if (c instanceof Node) el.appendChild(c);
    else el.appendChild(document.createTextNode(String(c)));
  }
}
function clear(el) { el.replaceChildren(); return el; }
function mount(el, ...kids) { el.replaceChildren(); appendKids(el, kids); return el; }

/* 仅解析本文件内置的、可信的静态 SVG 字符串（绝不接收外部数据） */
function trustedSvg(markup) {
  const t = document.createElement("template");
  t.innerHTML = markup.trim();
  return t.content.firstElementChild;
}
function symbolIcon(id, cls) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#" + id);
  svg.setAttribute("class", cls);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  svg.append(use);
  return svg;
}
function icon(name, cls = "ic ic-sm") { return symbolIcon("i-" + name, cls); }

const ILLU = {
  feed: `<svg class="illu" viewBox="0 0 168 124" aria-hidden="true"><rect class="il-card il-back" x="34" y="20" width="100" height="72" rx="11" transform="rotate(-7 84 56)"/><rect class="il-card" x="30" y="26" width="108" height="76" rx="11"/><rect class="il-brand" x="41" y="37" width="38" height="26" rx="6"/><path class="il-stroke" d="M88 41h38M88 51h26M41 74h86M41 85h58"/><path class="il-spark" d="M140 18l2.6 6 6 2.6-6 2.6-2.6 6-2.6-6-6-2.6 6-2.6z"/></svg>`,
  triage: `<svg class="illu" viewBox="0 0 168 124" aria-hidden="true"><rect class="il-card" x="24" y="18" width="34" height="46" rx="7"/><rect class="il-card" x="67" y="12" width="34" height="46" rx="7"/><rect class="il-card" x="110" y="18" width="34" height="46" rx="7"/><path class="il-stroke" d="M31 30h20M31 38h14M74 24h20M74 32h14M117 30h20M117 38h14"/><path class="il-brand" d="M22 72h30l7 14h50l7-14h30l4 26a8 8 0 0 1-8 9H26a8 8 0 0 1-8-9z"/><path class="il-stroke-brand" d="M84 66v14m0 0-6-6m6 6 6-6"/></svg>`,
  workbench: `<svg class="illu" viewBox="0 0 168 124" aria-hidden="true"><rect class="il-card" x="18" y="18" width="132" height="88" rx="12"/><path class="il-line" d="M84 18v88"/><path class="il-stroke" d="M30 36h42M30 48h34M30 60h38M30 72h26"/><rect class="il-brand" x="30" y="82" width="36" height="14" rx="5"/><rect class="il-ai" x="96" y="32" width="42" height="26" rx="7"/><path class="il-stroke-ai" d="M96 70h42M96 82h30M96 94h38"/><path class="il-spark" d="M128 26l2 4.6 4.6 2-4.6 2-2 4.6-2-4.6-4.6-2 4.6-2z"/></svg>`,
  secretary: `<svg class="illu" viewBox="0 0 168 124" aria-hidden="true"><rect class="il-card" x="18" y="16" width="70" height="40" rx="11"/><path class="il-card" d="M32 56v12l14-12z"/><path class="il-stroke" d="M30 30h42M30 40h28"/><rect class="il-card" x="76" y="58" width="74" height="48" rx="11"/><path class="il-line" d="M76 74h74M96 52v12M130 52v12"/><rect class="il-brand" x="88" y="84" width="22" height="12" rx="4"/><path class="il-stroke" d="M118 90h20"/></svg>`,
  topics: `<svg class="illu" viewBox="0 0 168 124" aria-hidden="true"><circle class="il-brand" cx="84" cy="60" r="17"/><circle class="il-card" cx="36" cy="38" r="11"/><circle class="il-card" cx="132" cy="36" r="13"/><circle class="il-card" cx="46" cy="92" r="12"/><circle class="il-ai" cx="128" cy="90" r="10"/><path class="il-line" d="M47 43l22 11M121 42l-22 12M56 87l17-12M118 86l-18-14"/><path class="il-spark" d="M84 51l1.8 4.2 4.2 1.8-4.2 1.8L84 63l-1.8-4.2-4.2-1.8 4.2-1.8z"/></svg>`,
  tasks: `<svg class="illu" viewBox="0 0 168 124" aria-hidden="true"><rect class="il-card" x="30" y="16" width="108" height="92" rx="12"/><rect class="il-brand" x="44" y="32" width="16" height="16" rx="5"/><path class="il-stroke-brand" d="m48 40 3 3 5-6"/><path class="il-stroke" d="M70 36h54M70 46h36"/><rect class="il-card il-dash" x="44" y="62" width="16" height="16" rx="5"/><path class="il-stroke" d="M70 66h48M70 76h30"/><rect class="il-card il-dash" x="44" y="90" width="16" height="12" rx="5"/></svg>`,
  cloud: `<svg class="illu" viewBox="0 0 168 124" aria-hidden="true"><path class="il-card" d="M52 88a22 22 0 0 1-3-43.8A30 30 0 0 1 107 50a19 19 0 0 1 2 38z"/><path class="il-stroke-brand" d="M84 76V52m0 0-9 9m9-9 9 9"/><circle class="il-ai" cx="128" cy="34" r="6"/><circle class="il-brand" cx="34" cy="40" r="4"/></svg>`,
  error: `<svg class="illu" viewBox="0 0 168 124" aria-hidden="true"><rect class="il-card" x="34" y="20" width="100" height="78" rx="12"/><path class="il-stroke" d="M50 40h46M50 52h30"/><circle class="il-warn" cx="116" cy="76" r="18"/><path class="il-stroke-warn" d="M116 66v12M116 85h.01"/></svg>`,
};
function illustration(name) { return trustedSvg(ILLU[name] || ILLU.feed); }

function emptyState({ art = "feed", title, desc, action, secondary, compact = false } = {}) {
  return h("div", { class: "empty" + (compact ? " empty-compact" : "") },
    illustration(art),
    h("h3", { class: "empty-title" }, title || "这里还没有内容"),
    desc ? h("p", { class: "empty-desc" }, desc) : null,
    (action || secondary) ? h("div", { class: "btn-row btn-row-center" },
      action ? h("button", { class: "btn btn-primary", type: "button", onclick: action.onClick }, action.icon ? icon(action.icon) : null, action.label) : null,
      secondary ? h("button", { class: "btn btn-ghost", type: "button", onclick: secondary.onClick }, secondary.label) : null,
    ) : null,
  );
}
function errorState(err, retry, title = "这部分暂时没加载出来") {
  const msg = err && err.message ? err.message : "请检查本地服务是否仍在运行。";
  return h("div", { class: "empty empty-error", role: "alert" },
    illustration("error"),
    h("h3", { class: "empty-title" }, title),
    h("p", { class: "empty-desc" }, msg),
    retry ? h("div", { class: "btn-row btn-row-center" }, h("button", { class: "btn btn-primary", type: "button", onclick: retry }, icon("refresh"), "重新加载")) : null,
  );
}
function skeletonCards(n = 4) {
  return Array.from({ length: n }, () => h("div", { class: "skel-card", "aria-hidden": "true" },
    h("div", { class: "skel skel-line w40" }), h("div", { class: "skel skel-line w90 tall" }), h("div", { class: "skel skel-line w70" }), h("div", { class: "skel skel-block" })));
}
function feedSkeletonCards(n = 3) {
  return Array.from({ length: n }, () => h("article", { class: "skel-card skel-card-feed", "aria-hidden": "true" },
    h("div", { class: "skel-row" }, h("span", { class: "skel skel-chip" }), h("span", { class: "skel skel-line w40" }), h("span", { class: "skel skel-pill" })),
    h("div", { class: "skel skel-line w90 tall" }),
    h("div", { class: "skel skel-quote" }),
    h("div", { class: "skel skel-line w70" }),
    h("div", { class: "skel-row skel-foot" }, h("span", { class: "skel skel-btn" }), h("span", { class: "skel skel-line w30" }))));
}
function taxSkeletonRows(n = 5) {
  return Array.from({ length: n }, (_, i) => h("div", { class: "skel-tax-row", "aria-hidden": "true" },
    h("span", { class: "skel skel-dot" }),
    h("span", { class: `skel skel-line ${i % 2 === 0 ? "w70" : "w55"}` })));
}
/* 250ms 防闪烁骨架屏调度：接口 < 250ms 返回时直接清定时器，避免瞬态骨架闪烁 */
function scheduleSkeleton(target, count = 4, { delay = 250, onShow } = {}) {
  let done = false;
  const timer = setTimeout(() => {
    if (done) return;
    if (typeof onShow === "function") onShow();
    if (target) mount(target, skeletonCards(count));
  }, delay);
  return {
    cancel() {
      done = true;
      clearTimeout(timer);
    },
  };
}
function spinner(label) { return h("span", { class: "spin-wrap" }, h("span", { class: "spin", "aria-hidden": "true" }), label ? h("span", {}, label) : null); }

function brandChip(platform, size = "") {
  const icons = typeof window !== "undefined" ? window.ZhishuIcons : null;
  const name = (icons && typeof icons.platformLabel === "function") ? icons.platformLabel(platform) : platformName(platform);
  const px = size === "xs" ? 16 : size === "sm" ? 18 : 20;
  if (icons && typeof icons.platformLogoSvg === "function") {
    const svgEl = trustedSvg(icons.platformLogoSvg(platform, px));
    if (svgEl) {
      return h("span", { class: `brand-chip brand-chip-v21 ${size}`.trim(), role: "img", title: name, "aria-label": name }, svgEl);
    }
  }
  const key = Object.hasOwn(PLATFORM_BRAND, platform) && !["local", "notice", "xianyu"].includes(platform) ? platform : "web";
  const glyph = symbolIcon("b-" + key, "ic");
  return h("span", { class: `brand-chip ${size}`, role: "img", title: name, "aria-label": name }, glyph);
}
function categoryGlyph(categoryIdOrName, size = 15) {
  const icons = typeof window !== "undefined" ? window.ZhishuIcons : null;
  if (icons && typeof icons.categoryIconSvg === "function") {
    const svgEl = trustedSvg(icons.categoryIconSvg(categoryIdOrName, size));
    if (svgEl) return h("span", { class: "tax-cat-ic", "aria-hidden": "true" }, svgEl);
  }
  return null;
}
function platformName(p) { return (PLATFORM_BRAND[p] || {}).name || p || "未知来源"; }
function badge(text, cls = "", title) { return h("span", { class: `badge ${cls}`.trim(), title }, text); }
function kbd(text) { return h("kbd", { class: "kbd" }, text); }

/* ---- 受控的 Markdown → DOM（标题 / 列表 / 引用 / 代码 / 表格 / 粗体 / 行内码 / http(s) 链接） ---- */
function renderInline(text) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)\s]+\))/g;
  let last = 0, m;
  const src = String(text ?? "");
  while ((m = re.exec(src))) {
    if (m.index > last) out.push(src.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith("**")) out.push(h("strong", {}, tok.slice(2, -2)));
    else if (tok.startsWith("`")) out.push(h("code", {}, tok.slice(1, -1)));
    else {
      const mm = tok.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/);
      const url = mm ? safeUrl(mm[2]) : "";
      out.push(url ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, mm[1]) : (mm ? mm[1] : tok));
    }
    last = m.index + tok.length;
  }
  if (last < src.length) out.push(src.slice(last));
  return out;
}
function renderMarkdown(md) {
  const root = h("div", { class: "md" });
  const lines = String(md || "").split(/\r?\n/);
  let list = null, listType = "", para = [], code = null, quote = null, table = null;
  const flushPara = () => { if (para.length) { root.appendChild(h("p", {}, renderInline(para.join(" ")))); para = []; } };
  const flushList = () => { if (list) { root.appendChild(list); list = null; listType = ""; } };
  const flushQuote = () => { if (quote) { root.appendChild(h("blockquote", {}, renderInline(quote.join(" ")))); quote = null; } };
  const flushTable = () => {
    if (!table) return;
    const rows = table.filter((r) => !/^\s*\|?\s*:?-{2,}/.test(r));
    const cells = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
    if (rows.length) {
      const head = cells(rows[0]);
      root.appendChild(h("div", { class: "md-table-wrap" }, h("table", {},
        h("thead", {}, h("tr", {}, head.map((c) => h("th", {}, renderInline(c))))),
        h("tbody", {}, rows.slice(1).map((r) => h("tr", {}, cells(r).map((c) => h("td", {}, renderInline(c)))))))));
    }
    table = null;
  };
  const flushAll = () => { flushPara(); flushList(); flushQuote(); flushTable(); };
  for (const raw of lines) {
    if (code !== null) {
      if (/^\s*```/.test(raw)) { root.appendChild(h("pre", {}, h("code", {}, code.join("\n")))); code = null; } else code.push(raw);
      continue;
    }
    if (/^\s*```/.test(raw)) { flushAll(); code = []; continue; }
    if (/^\s*\|.*\|\s*$/.test(raw)) { flushPara(); flushList(); flushQuote(); (table = table || []).push(raw); continue; }
    flushTable();
    const hm = raw.match(/^(#{1,4})\s+(.*)$/);
    if (hm) { flushAll(); root.appendChild(h(`h${Math.min(4, hm[1].length + 1)}`, {}, renderInline(hm[2]))); continue; }
    if (/^\s*([-*_])\1{2,}\s*$/.test(raw)) { flushAll(); root.appendChild(h("hr")); continue; }
    const bq = raw.match(/^\s*>\s?(.*)$/);
    if (bq) { flushPara(); flushList(); (quote = quote || []).push(bq[1]); continue; }
    flushQuote();
    const li = raw.match(/^\s*([-*]|\d+[.)])\s+(.*)$/);
    if (li) {
      flushPara();
      const type = /\d/.test(li[1]) ? "ol" : "ul";
      if (!list || listType !== type) { flushList(); list = h(type); listType = type; }
      const task = li[2].match(/^\[( |x|X)\]\s+(.*)$/);
      list.appendChild(h("li", {}, task ? [h("span", { class: "md-task" + (task[1] !== " " ? " done" : ""), "aria-hidden": "true" }), renderInline(task[2])] : renderInline(li[2])));
      continue;
    }
    if (!raw.trim()) { flushPara(); flushList(); continue; }
    flushList();
    para.push(raw.trim());
  }
  if (code !== null) root.appendChild(h("pre", {}, h("code", {}, code.join("\n"))));
  flushAll();
  return root;
}

/* ============================== 2. API 客户端与人话错误 ============================== */
class ApiError extends Error {
  constructor(message, meta = {}) {
    super(message);
    this.name = "ApiError";
    this.status = meta.status || 0;
    this.raw = meta.raw || "";
    this.errors = meta.errors || null;
    this.network = !!meta.network;
  }
}

/* 把后端原始异常 / 状态码翻译成可读、可操作的中文提示，绝不把堆栈或错误码裸露给用户 */
function humanizeApiError(raw, status) {
  const msg = String(raw || "").trim();
  const low = msg.toLowerCase();
  if (/category name cannot be empty/.test(low)) return "分类名称不能为空，请填写后再保存。";
  if (/expected each category id once/.test(low)) return "分类排序数据不完整，请刷新页面后重试。";
  if (/duplicate or reserved category/.test(low)) return "分类 ID 重复，或使用了系统保留的名称（「娱乐」与「词汇」分类由系统隔离管理）。";
  if (/invalid settings bundle/.test(low)) return "这不是有效的知枢设置包，请选择由「导出」生成的 JSON 文件。";
  if (/density thresholds overlap/.test(low)) return "导入后的低密 / 高密阈值互相重叠，请先调整数值再导入。";
  if (/readonly guard blocked/.test(low)) {
    const act = (msg.match(/action:\s*(\S+)/i) || [])[1];
    return `只读防护已拦截${act ? `动作「${act}」` : "该动作"}：知枢只允许读取群聊，不会发送、撤回或修改任何消息。`;
  }
  if (/settings\./.test(low) && /(expected|invalid|unknown|missing|clipped|must be)/.test(low)) return "部分设置没有通过校验，请按字段下方的提示修改后再保存。";
  if (msg && /[\u4e00-\u9fff]/.test(msg) && !/traceback|\b\w+(error|exception)\b:/i.test(msg)) return msg;
  if (/http error 401|unauthorized|invalid token|incorrect api key|authentication/.test(low)) return "对方服务拒绝了凭证（401）：请检查令牌或 API Key 是否正确、是否过期。";
  if (/http error 403|forbidden/.test(low)) return "对方服务拒绝访问（403）：请确认令牌权限，或稍后再试。";
  if (/http error 404/.test(low)) return "对方服务返回“地址不存在”（404）：请检查服务地址是否填写完整。";
  if (/http error 429|rate limit/.test(low)) return "请求过于频繁，对方服务要求稍后再试。";
  if (/http error 5\d\d/.test(low)) return "对方服务暂时不可用，请稍后重试。";
  if (/urlerror|timed out|timeout|getaddrinfo|name or service not known|connection (refused|reset|aborted)|ssl|certificate|remote end closed|nodename/.test(low)) {
    return "网络连接失败：请检查网络、代理与服务地址后重试。";
  }
  if (/http error 402|payment required|arrearage|余额|insufficient|quota/.test(low)) return "AI 模型接口余额不足或额度已用尽，请到模型服务商处充值或更换 Key。";
  if (/database is locked|locked/.test(low)) return "数据库正忙，请等几秒再试。";
  if (/keyerror/.test(low)) return "提交的信息不完整，请补全必填项后重试。";
  if (/permissionerror/.test(low)) return "该操作没有权限执行。";
  if (/valueerror|invalid|jsondecode|unicode/.test(low)) return "提交的内容格式不正确，请检查后重试。";
  if (/filenotfound|no such file|not found/.test(low)) return "没有找到对应的文件或记录，可能已被移动或删除。";
  if (/api key|llm|模型/.test(low)) return "AI 模型暂时无法调用，请检查「设置中心 → 通用与模型」里的 Key 与接口地址。";
  switch (status) {
    case 400: return "请求内容有误，请检查填写后重试。";
    case 401: return "AI 模型凭证无效或已过期（401），请更换 API Key。";
    case 402: return "AI 模型接口余额不足（402），请更换 API Key 或充值。";
    case 403: return "没有权限执行该操作。";
    case 404: return "没有找到相关内容，可能已被删除。";
    case 413: return "内容太大，请换一个更小的文件或分批提交。";
    default: break;
  }
  if (status >= 500) return "服务暂时出错了，详细原因已记录在后台日志，请稍后重试。";
  return "操作没有成功，请稍后重试。";
}

async function api(path, opts = {}) {
  const { method, body, timeout = 30000 } = opts;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeout);
  const hasBody = body !== undefined;
  let res;
  try {
    res = await fetch(path, {
      method: method || (hasBody ? "POST" : "GET"),
      headers: hasBody ? { "Content-Type": "application/json" } : undefined,
      body: hasBody ? JSON.stringify(body) : undefined,
      signal: ctl.signal,
      cache: "no-store",
    });
  } catch (e) {
    clearTimeout(timer);
    if (e && e.name === "AbortError") throw new ApiError("等待时间过长，请稍后重试；长耗时任务会继续在后台进行。", { network: true });
    throw new ApiError("连不上本地知枢服务：请确认程序仍在运行，然后重试。", { network: true });
  }
  clearTimeout(timer);
  let data = {};
  try { const t = await res.text(); data = t ? JSON.parse(t) : {}; } catch (_) { data = {}; }
  if (!res.ok) {
    const raw = data && data.error ? data.error : "";
    throw new ApiError(humanizeApiError(raw, res.status), { status: res.status, raw, errors: data && data.errors });
  }
  return data;
}
const qs = (obj) => {
  const p = new URLSearchParams();
  Object.entries(obj).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") p.set(k, String(v)); });
  const s = p.toString();
  return s ? `?${s}` : "";
};
function errText(e) {
  if (e instanceof ApiError) return e.message;
  console.error(e);
  return "界面处理时遇到意外情况，请刷新页面后重试。";
}

/* ============================== 3. 状态容器 ============================== */
const store = {
  view: "overview",
  sub: "",
  summary: null,
  taxonomy: null,            // { categories, counts, isolated_vocab, entertainment_category }
  schema: null,              // /api/settings/schema 缓存 { schema, values }
  prefs: { pageSize: 30, defaultView: "rich", fields: { source_breadcrumb: true, keyframes: true, category: true, original_link: true, density_score: true } },
  cloud: { status: null, last: lsGet("khub_relay_last") ? safeJson(lsGet("khub_relay_last")) : null, busy: false },
  filters: { category: "", sub: "", mode: "curated", platform: "all", ctype: "all", q: "" },
  showEnt: lsGet("khub_show_ent") === "1",
  taxOpen: new Set(),
  hero: { briefing: null, triage: null, gtd: null, unread: null, error: null },
  feed: { items: [], raw: [], loading: false, showSkeleton: false, loadedOnce: false, error: null, active: -1, selected: new Set(), offset: 0, more: false },
  triage: null,
  wb: { id: "", data: null, mode: "canvas", kind: "verify", busy: false, loading: false, showSkeleton: false, error: null, delivIdx: 0, transcriptQ: "" },
  tools: { tab: "gtd", gtdTab: "inbox", gtdData: null, gtdCtx: "all", gtdEnergy: "all", gtdArea: "", clarify: null },
  studio: {
    platform: "douyin",
    sub: "collection",
    channelsData: null,
    jobs: [],
    settings: null,
    previewCache: {},
    previewLoading: false,
    previewError: null,
    showOps: false,
    savingPolicy: false,
  },
  clipboardCapture: {
    loaded: false,
    loading: false,
    saving: false,
    windows_clipboard: false,
    tiez_clipboard: false,
    sogou_cloud: false,
    ai_auto_ingest: false,
    status: null,
  },
  llmConnTest: { testing: false, result: null },
  onboardingChecked: false,
  gtdBadge: 0,
  focusLlmKeyInput: false,
  dmPicker: { open: false, loading: false, loaded: false, items: [], rules: {}, error: null },
  v21: {
    partitionRecords: [],
    activePlatform: "all",
    activeSubChannel: "all",
    activeContact: "all",
    sortOrder: "desc",
    blocked: [],
    blockedLoaded: false,
    authors: [],
    blueprints: [],
    profileRaw: null,
    riskStatus: null,
    checkpoints: [],
  },
  v22: {
    distillTab: "fuxi",
  },
};
function safeJson(s) { try { return JSON.parse(s); } catch (_) { return null; } }
const recordIndex = new Map(); // record_id -> 最近一次见到的记录，供指令面板与跨视图复用

function indexRecords(list) { (list || []).forEach((r) => r && r.record_id && recordIndex.set(r.record_id, r)); }
function categoryList() { return (store.taxonomy && store.taxonomy.categories) || []; }
function entName() { return (store.taxonomy && store.taxonomy.entertainment_category) || ENTERTAINMENT_CATEGORY; }
function vocabName() { return (store.taxonomy && store.taxonomy.isolated_vocab) || VOCAB_CATEGORY; }

/* ============================== 4. Toast / Dialog 组件 ============================== */
function toast(message, opts = {}) {
  const rawType = typeof opts === "string" ? opts : opts.type || "ok";
  const type = ["ok", "err", "warn", "info"].includes(rawType) ? rawType : "ok";
  const box = $("#toasts");
  if (!box) return null;
  while (box.children.length >= 4) box.firstElementChild.remove();
  const icName = (type === "err" || type === "warn") ? "alert" : type === "info" ? "info" : "check";
  const el = h("div", { class: `toast toast-${type} is-${type}`, role: type === "err" ? "alert" : "status" },
    icon(icName, "ic ic-sm toast-ic"),
    h("span", { class: "toast-msg" }, message));
  const close = () => { el.classList.add("leaving"); setTimeout(() => el.remove(), 200); };
  if (opts && opts.action && opts.action.label && typeof opts.action.onClick === "function") {
    el.appendChild(h("button", { class: "toast-action", type: "button", onclick: () => { close(); opts.action.onClick(); } }, opts.action.label));
  }
  el.appendChild(h("button", { class: "toast-x", type: "button", "aria-label": "关闭提示", onclick: close }, icon("x", "ic ic-xs")));
  box.appendChild(el);
  const ms = (opts && opts.duration) || (type === "err" ? 8000 : (opts && opts.action) ? 7000 : 3600);
  setTimeout(close, ms);
  return el;
}
const toastOk = (m, o) => toast(m, { type: "ok", ...(o || {}) });
const toastWarn = (m, o) => toast(m, { type: "warn", ...(o || {}) });
const toastInfo = (m, o) => toast(m, { type: "info", ...(o || {}) });
const undoState = { timer: null, action: null, node: null };
function clearUndo({ keepAction = false } = {}) {
  if (undoState.timer) { clearInterval(undoState.timer); undoState.timer = null; }
  if (undoState.node) { undoState.node.remove(); undoState.node = null; }
  if (!keepAction) undoState.action = null;
}
function consumeUndo() {
  const fn = undoState.action;
  undoState.action = null;
  clearUndo({ keepAction: true });
  if (fn) Promise.resolve(fn()).catch(toastError);
}
function offerUndo(message, action, seconds = 5, opts = {}) {
  clearUndo();
  document.querySelectorAll(".toast-undo").forEach((el) => el.remove());
  undoState.action = action;
  const box = $("#toasts");
  if (!box) return;
  const rawType = (opts && opts.type) || "warn";
  const type = ["ok", "err", "warn", "info"].includes(rawType) ? rawType : "warn";
  let left = seconds;
  const countEl = h("span", { class: "toast-count num" }, `${left}s`);
  const node = h("div", { class: `toast toast-undo toast-${type} is-${type}`, role: "status" },
    icon(type === "warn" ? "alert" : "info", "ic ic-sm toast-ic"),
    h("span", { class: "toast-msg" }, message),
    countEl,
    h("button", { class: "toast-action", type: "button", onclick: consumeUndo }, "撤销"),
    h("button", { class: "toast-x", type: "button", "aria-label": "关闭提示", onclick: () => clearUndo() }, icon("x", "ic ic-xs")));
  undoState.node = node;
  box.appendChild(node);
  undoState.timer = setInterval(() => {
    left -= 1;
    if (countEl) countEl.textContent = `${left}s`;
    if (left <= 0) clearUndo();
  }, 1000);
}

/* 乐观更新 + 真实服务端回滚的轻量非破坏动作封装 */
async function toggleRecordRead(rec, nextRead, { onUpdate } = {}) {
  if (!rec || !rec.record_id) return;
  const prevRead = !!(rec.extra && rec.extra._is_read);
  if (prevRead === !!nextRead) return;
  rec.extra = Object.assign({}, rec.extra || {}, { _is_read: !!nextRead });
  const domCard = $(`#feed .card[data-record-id="${CSS.escape(String(rec.record_id))}"]`);
  if (domCard) {
    domCard.classList.toggle("is-read", !!nextRead);
    domCard.classList.toggle("is-unread", !nextRead);
  }
  if (onUpdate) onUpdate();
  else renderFeed();
  try {
    await api("/api/record/read", { body: { record_id: rec.record_id, is_read: !!nextRead } });
    offerUndo(nextRead ? "已标记为已读" : "已标记为未读", async () => {
      rec.extra = Object.assign({}, rec.extra || {}, { _is_read: prevRead });
      if (onUpdate) onUpdate();
      else renderFeed();
      await api("/api/record/read", { body: { record_id: rec.record_id, is_read: prevRead } });
    }, 5, { type: "info" });
  } catch (e) {
    rec.extra = Object.assign({}, rec.extra || {}, { _is_read: prevRead });
    if (onUpdate) onUpdate();
    else renderFeed();
    toastError(e);
  }
}

async function toggleRecordStar(rec, { onUpdate } = {}) {
  if (!rec || !rec.record_id) return;
  const prevStar = !!rec.starred;
  rec.starred = !prevStar;
  if (onUpdate) onUpdate();
  else renderFeed();
  try {
    const r = await api("/api/record/star", { body: { record_id: rec.record_id } });
    rec.starred = r && r.starred !== undefined ? !!r.starred : !prevStar;
    if (onUpdate) onUpdate();
    else renderFeed();
    offerUndo(rec.starred ? "已加星标" : "已取消星标", async () => {
      const rr = await api("/api/record/star", { body: { record_id: rec.record_id } });
      rec.starred = rr && rr.starred !== undefined ? !!rr.starred : prevStar;
      if (onUpdate) onUpdate();
      else renderFeed();
    });
  } catch (e) {
    rec.starred = prevStar;
    if (onUpdate) onUpdate();
    else renderFeed();
    toastError(e);
  }
}

async function updateRecordWorkbenchState(rec, targetState, { onUpdate, onAfterSync } = {}) {
  if (!rec || !rec.record_id) return false;
  const prevState = rec.workbench_state || "none";
  if (prevState === targetState) return true;
  const syncRecState = (val) => {
    rec.workbench_state = val;
    const feedRec = store.feed.raw.find((r) => r.record_id === rec.record_id);
    if (feedRec) feedRec.workbench_state = val;
    if (store.wb.data && store.wb.data.record && store.wb.data.record.record_id === rec.record_id) {
      store.wb.data.record.workbench_state = val;
    }
  };
  syncRecState(targetState);
  if (onUpdate) onUpdate(targetState);
  try {
    await api("/api/record/state", { body: { record_id: rec.record_id, workbench_state: targetState } });
    pollSummary();
    if (onAfterSync) await onAfterSync(targetState);
    const label = targetState === "archived"
      ? "已归档沉淀"
      : targetState === "none"
        ? "已移出工作台"
        : `状态已切为「${WB_STATE_LABEL[targetState] || targetState}」`;
    offerUndo(label, async () => {
      syncRecState(prevState);
      if (onUpdate) onUpdate(prevState);
      await api("/api/record/state", { body: { record_id: rec.record_id, workbench_state: prevState } });
      pollSummary();
      if (onAfterSync) await onAfterSync(prevState);
    });
    return true;
  } catch (e) {
    syncRecState(prevState);
    if (onUpdate) onUpdate(prevState);
    toastError(e);
    return false;
  }
}

let activeContextMenuCleanup = null;
function closeContextMenu() {
  if (activeContextMenuCleanup) { activeContextMenuCleanup(); activeContextMenuCleanup = null; }
  document.querySelector(".context-menu")?.remove();
}
function openContextMenu(x, y, items) {
  closeContextMenu();
  const valid = (items || []).filter(Boolean);
  if (!valid.length) return;
  const menu = h("div", { class: "context-menu", role: "menu" }, valid.map((item) => {
    if (item.sep) return h("div", { class: "context-menu-sep", role: "separator" });
    return h("button", {
      type: "button",
      role: "menuitem",
      disabled: !!item.disabled,
      onclick: () => { closeContextMenu(); if (item.run) item.run(); },
    }, item.ic ? icon(item.ic, "ic ic-xs") : null, h("span", {}, item.label));
  }));
  menu.style.visibility = "hidden";
  menu.style.left = "0px";
  menu.style.top = "0px";
  document.body.appendChild(menu);
  const rect = menu.getBoundingClientRect();
  const pad = 8;
  const left = clamp(x, pad, Math.max(pad, window.innerWidth - rect.width - pad));
  const top = clamp(y, pad, Math.max(pad, window.innerHeight - rect.height - pad));
  menu.style.left = `${left}px`;
  menu.style.top = `${top}px`;
  menu.style.visibility = "";

  const onPointerDown = (e) => { if (!menu.contains(e.target)) closeContextMenu(); };
  const onKeyDown = (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeContextMenu(); }
  };
  const onDismiss = () => closeContextMenu();
  activeContextMenuCleanup = () => {
    document.removeEventListener("pointerdown", onPointerDown, true);
    window.removeEventListener("keydown", onKeyDown, true);
    window.removeEventListener("scroll", onDismiss, true);
    window.removeEventListener("resize", onDismiss);
  };
  window.addEventListener("keydown", onKeyDown, true);
  window.addEventListener("scroll", onDismiss, true);
  window.addEventListener("resize", onDismiss);
  setTimeout(() => {
    if (!menu.isConnected) return;
    document.addEventListener("pointerdown", onPointerDown, true);
  }, 0);
  menu.querySelector("button:not(:disabled)")?.focus();
}
function initContextMenus() {
  document.addEventListener("contextmenu", (e) => {
    const card = e.target.closest(".card, .tri-item");
    if (!card) return;
    e.preventDefault();
    const recId = card.dataset.recordId;
    const itemKey = card.dataset.itemKey;
    const items = [];
    if (recId) {
      const rec = store.feed.raw.find((r) => r.record_id === recId) || recordIndex.get(recId);
      if (rec) {
        const isRead = !!(rec.extra && rec.extra._is_read);
        const origUrl = safeUrl(rec.source_url);
        items.push(
          { label: "进入落地工作台", ic: "workbench", run: () => go("workbench", rec.record_id) },
          { label: rec.starred ? "取消星标" : "加星标", ic: "star", run: () => toggleRecordStar(rec) },
          { label: isRead ? "标为未读" : "标为已读", ic: isRead ? "eye-off" : "eye", run: () => toggleRecordRead(rec, !isRead) },
          { label: "调整分类归属", ic: "tag", run: () => assignRecordCategory(rec, () => { renderFeed(); renderHero(); }) },
          { label: rec.workbench_state === "archived" ? "移出归档（待深挖）" : "归档沉淀", ic: "archive", run: () => updateRecordWorkbenchState(rec, rec.workbench_state === "archived" ? "inbox" : "archived", { onUpdate: () => { renderFeed(); renderHero(); } }) },
          { label: "剔除且不再收录", ic: "ban", run: () => blockRecordPermanent(rec, { sourceEl: card }) },
        );
        if (origUrl) {
          items.push({ sep: true }, { label: "复制原文链接", ic: "copy", run: async () => { if (await copyText(origUrl)) toastOk("已复制原文链接"); } });
        }
      }
    } else if (itemKey) {
      const ts = initTriageState();
      const it = (ts.items || []).find((x) => x.item_key === itemKey);
      if (it) {
        const srcUrl = safeUrl(it.source_url);
        items.push({ label: "查看详情预览", ic: "eye", run: () => { ts.previewKey = it.item_key; renderTriage(); } });
        if (it.status === "ingested") {
          if (it.record_id) items.push({ label: "在工作台打开", ic: "workbench", run: () => go("workbench", it.record_id) });
        } else {
          items.push(
            { label: it.status === "selected" ? "取消勾选（移回待分拣）" : "勾选加入待搬箱", ic: "check", run: () => setTriageStatus([itemKey], it.status === "selected" ? "pending" : "selected") },
            { label: it.status === "ignored" ? "恢复为待分拣" : "忽略此条", ic: "eye-off", run: () => setTriageStatus([itemKey], it.status === "ignored" ? "pending" : "ignored") },
          );
        }
        if (srcUrl) {
          items.push({ sep: true }, { label: "复制原文链接", ic: "copy", run: async () => { if (await copyText(srcUrl)) toastOk("已复制原文链接"); } });
        }
      }
    }
    if (items.length) openContextMenu(e.clientX, e.clientY, items);
  });
}

function isLlmKeyOrQuotaError(e) {
  if (!e) return false;
  const status = Number(e.status || 0);
  if (status === 401 || status === 402) return true;
  const hay = `${e.raw || ""} ${e.message || ""} ${typeof e === "string" ? e : ""}`;
  return /arrearage|余额不足|余额|欠费|insufficient|quota|billing|payment required|invalid.*api.?key|incorrect.*api.?key|api\s*key|unauthorized|\b401\b|\b402\b|更换\s*key|未配置.*key/i.test(hay);
}

function focusLlmKeyInputSoon() {
  if (!store.focusLlmKeyInput) return;
  const inp = $("#settings-llm-api-key");
  if (!inp) return;
  store.focusLlmKeyInput = false;
  setTimeout(() => {
    try {
      inp.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "center" });
      inp.focus();
      if (typeof inp.select === "function") inp.select();
    } catch (_) { /* 忽略 */ }
  }, 60);
}

function jumpToLlmKeySettings() {
  store.focusLlmKeyInput = true;
  if (store.view === "settings" && setState.activePanel === "ai_routing" && setState.loaded) {
    focusLlmKeyInputSoon();
  } else {
    go("settings", "ai_routing");
  }
}

function toastError(e, retry) {
  const msg = errText(e);
  if (isLlmKeyOrQuotaError(e)) {
    toast(msg, {
      type: "err",
      duration: 9000,
      action: { label: "去换 Key", onClick: jumpToLlmKeySettings },
    });
    return;
  }
  toast(msg, { type: "err", action: retry ? { label: "重试", onClick: retry } : undefined });
}

/* 统一执行器：禁用按钮 + 忙碌态 + 错误统一人话提示 + 可选重试 */
async function run(btn, fn, { ok, retry = true, busyText } = {}) {
  if (btn?.classList.contains("is-busy")) return;
  const label = btn ? btn.textContent : "";
  if (btn) { btn.disabled = true; btn.setAttribute("aria-busy", "true"); btn.classList.add("is-busy"); if (busyText) btn.dataset.label = label; }
  try {
    const res = await fn();
    if (ok) toastOk(typeof ok === "function" ? ok(res) : ok);
    return res;
  } catch (e) {
    toastError(e, retry ? () => run(btn, fn, { ok, retry, busyText }) : undefined);
    return undefined;
  } finally {
    if (btn) { btn.disabled = false; btn.removeAttribute("aria-busy"); btn.classList.remove("is-busy"); }
  }
}

function wireDialog(dlg) {
  if (dlg.dataset.wired) return;
  dlg.dataset.wired = "1";
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  $$("[data-close]", dlg).forEach((b) => b.addEventListener("click", () => dlg.close()));
}
function openDialog(dlg) { wireDialog(dlg); if (!dlg.open) dlg.showModal(); }
function anyDialogOpen() { return !!document.querySelector("dialog[open]"); }

/* 原生 <dialog> 表单：替代 alert / prompt / confirm。返回 Promise<values|null> */
function formDialog({ title, desc, fields = [], submitLabel = "保存", cancelLabel = "取消", danger = false, wide = false, onSubmit, extra }) {
  return new Promise((resolve) => {
    const errBox = h("div", { class: "form-error", role: "alert", hidden: true });
    const inputs = {};
    const rows = fields.map((f) => {
      const id = `fd_${f.name}_${Math.random().toString(36).slice(2, 6)}`;
      let control;
      if (f.type === "textarea") control = h("textarea", { id, class: "textarea", rows: f.rows || 3, placeholder: f.placeholder || "" });
      else if (f.type === "select") {
        control = h("select", { id, class: "select" }, (f.options || []).map((o) => h("option", { value: o.value }, o.label)));
      } else if (f.type === "checkbox") control = h("input", { id, type: "checkbox" });
      else control = h("input", { id, class: "input", type: f.type || "text", placeholder: f.placeholder || "", min: f.min, max: f.max, step: f.step, autocomplete: "off" });
      if (f.type === "checkbox") control.checked = !!f.value;
      else if (f.value !== undefined && f.value !== null) control.value = f.value;
      if (f.required) control.setAttribute("aria-required", "true");
      inputs[f.name] = control;
      if (f.type === "checkbox") {
        return h("label", { class: "check", for: id }, control, h("span", {}, f.label), f.hint ? h("small", { class: "hint" }, f.hint) : null);
      }
      return h("div", { class: "field" },
        h("label", { class: "field-label", for: id }, f.label, f.required ? h("span", { class: "req", "aria-hidden": "true" }, " *") : null),
        control, f.hint ? h("small", { class: "hint" }, f.hint) : null);
    });
    const dlg = h("dialog", { class: "dlg" + (wide ? " dlg-wide" : ""), "aria-label": title });
    let settled = false;
    const finish = (val) => { if (settled) return; settled = true; resolve(val); if (dlg.open) dlg.close(); };
    const submitBtn = h("button", { class: "btn " + (danger ? "btn-danger" : "btn-primary"), type: "submit" }, submitLabel);
    const form = h("form", { class: "dlg-card", novalidate: true },
      h("header", { class: "dlg-head" }, h("h3", {}, title), h("button", { class: "icon-btn", type: "button", "aria-label": "关闭", onclick: () => finish(null) }, icon("x", "ic"))),
      h("div", { class: "dlg-body" }, desc ? h("p", { class: "muted" }, desc) : null, extra || null, rows, errBox),
      h("footer", { class: "dlg-foot" }, h("button", { class: "btn btn-ghost", type: "button", onclick: () => finish(null) }, cancelLabel), submitBtn));
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const values = {};
      for (const f of fields) {
        const c = inputs[f.name];
        let v = f.type === "checkbox" ? c.checked : c.value;
        if (typeof v === "string" && f.type !== "textarea") v = v.trim();
        if (f.required && (v === "" || v === null)) {
          errBox.hidden = false; errBox.textContent = `请填写「${f.label}」。`; c.focus(); return;
        }
        values[f.name] = v;
      }
      errBox.hidden = true;
      if (onSubmit) {
        submitBtn.disabled = true;
        try { await onSubmit(values); finish(values); }
        catch (err) { errBox.hidden = false; errBox.textContent = errText(err); submitBtn.disabled = false; }
      } else finish(values);
    });
    dlg.appendChild(form);
    dlg.addEventListener("close", () => { finish(null); dlg.remove(); });
    dlg.addEventListener("click", (e) => { if (e.target === dlg) finish(null); });
    document.body.appendChild(dlg);
    dlg.showModal();
    const first = fields.length ? inputs[fields[0].name] : null;
    if (first && first.focus) first.focus();
  });
}
function confirmDialog({ title, message, confirmLabel = "确认", cancelLabel = "取消", danger = false }) {
  return new Promise((resolve) => {
    const dlg = h("dialog", { class: "dlg dlg-sm", "aria-label": title });
    let done = false;
    const finish = (v) => { if (done) return; done = true; resolve(v); if (dlg.open) dlg.close(); };
    const okBtn = h("button", { class: "btn " + (danger ? "btn-danger" : "btn-primary"), type: "button", onclick: () => finish(true) }, confirmLabel);
    dlg.appendChild(h("div", { class: "dlg-card" },
      h("header", { class: "dlg-head" }, h("h3", {}, title)),
      h("div", { class: "dlg-body" }, h("p", { class: "dlg-msg" }, message)),
      h("footer", { class: "dlg-foot" }, h("button", { class: "btn btn-ghost", type: "button", onclick: () => finish(false) }, cancelLabel), okBtn)));
    dlg.addEventListener("close", () => { finish(false); dlg.remove(); });
    dlg.addEventListener("click", (e) => { if (e.target === dlg) finish(false); });
    document.body.appendChild(dlg);
    dlg.showModal();
    okBtn.focus();
  });
}
function infoDialog({ title, body, wide = false, closeLabel = "知道了" }) {
  const dlg = h("dialog", { class: "dlg" + (wide ? " dlg-wide" : ""), "aria-label": title });
  dlg.appendChild(h("div", { class: "dlg-card" },
    h("header", { class: "dlg-head" }, h("h3", {}, title), h("button", { class: "icon-btn", type: "button", "aria-label": "关闭", onclick: () => dlg.close() }, icon("x", "ic"))),
    h("div", { class: "dlg-body" }, body),
    h("footer", { class: "dlg-foot" }, h("button", { class: "btn btn-primary", type: "button", onclick: () => dlg.close() }, closeLabel))));
  dlg.addEventListener("close", () => dlg.remove());
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  document.body.appendChild(dlg);
  dlg.showModal();
  return dlg;
}

/* ============================== 5. 主题 · 密度 · 视图转场 ============================== */
const Theme = {
  mode: "auto",
  mq: window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null,
  effective() { return this.mode === "dark" || (this.mode === "auto" && this.mq && this.mq.matches) ? "dark" : "light"; },
  apply() {
    const root = document.documentElement;
    root.setAttribute("data-theme-mode", this.mode);
    root.setAttribute("data-theme", this.effective());
    $$("#theme-seg button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.themeSet === this.mode)));
  },
  set(mode) {
    if (!["auto", "light", "dark"].includes(mode)) mode = "auto";
    this.mode = mode;
    lsSet("khub_theme_mode", mode);
    this.apply();
  },
  cycle() { this.set(this.mode === "auto" ? "light" : this.mode === "light" ? "dark" : "auto"); },
  init() {
    const saved = lsGet("khub_theme_mode", "auto");
    this.mode = ["auto", "light", "dark"].includes(saved) ? saved : "auto";
    this.apply();
    if (this.mq) {
      const onChange = () => { if (this.mode === "auto") this.apply(); };
      if (this.mq.addEventListener) this.mq.addEventListener("change", onChange);
      else if (this.mq.addListener) this.mq.addListener(onChange);
    }
    $$("#theme-seg button").forEach((b) => b.addEventListener("click", () => this.set(b.dataset.themeSet)));
  },
};

const Density = {
  compact: false,
  set(compact, { persist = true } = {}) {
    this.compact = !!compact;
    const root = document.documentElement;
    if (this.compact) root.setAttribute("data-density", "compact"); else root.removeAttribute("data-density");
    if (persist) lsSet("khub_density", this.compact ? "compact" : "rich");
    const btn = $("#btn-density");
    if (btn) {
      btn.setAttribute("aria-pressed", String(this.compact));
      mount(btn, icon(this.compact ? "grid" : "list", "ic"));
      btn.title = this.compact ? "切换回 Bento 卡片网格" : "切换紧凑高密度列表";
    }
    $$("#view-seg button").forEach((b) => b.setAttribute("aria-pressed", String((b.dataset.densitySet === "compact") === this.compact)));
  },
  toggle() { transition(() => this.set(!this.compact)); },
  init() {
    const saved = lsGet("khub_density");
    this.set(saved ? saved === "compact" : false, { persist: false });
    const dBtn = $("#btn-density");
    if (dBtn) dBtn.addEventListener("click", () => this.toggle());
    $$("#view-seg button").forEach((b) => b.addEventListener("click", () => transition(() => this.set(b.dataset.densitySet === "compact"))));
  },
};

/* 视图转场：渐进增强，尊重 prefers-reduced-motion，失败时直接更新 DOM */
function transition(fn) {
  if (!reduceMotion() && typeof document.startViewTransition === "function") {
    try { return document.startViewTransition(fn); } catch (_) { /* 回退 */ }
  }
  fn();
  return null;
}

/* ============================== 6. 路由与应用外壳 ============================== */
function normalizeRoute(rawView, rawSub = "") {
  const v = String(rawView || "").trim().toLowerCase();
  const s = String(rawSub || "").trim();
  if (!v) return { view: "overview", sub: "", redirected: false };
  // 兼容旧版 #triage 路由：自动静默跳回知识总览，不报错
  if (v === "triage") return { view: "overview", sub: "", redirected: true };
  // 兼容旧版 #tools 路由：拆分为「平台与同步」与「待办清单」
  if (v === "tools") {
    if (s === "channels") return { view: "channels", sub: "", redirected: true };
    return { view: "gtd", sub: s || "gtd", redirected: true };
  }
  if (!VIEWS[v]) return { view: "overview", sub: "", redirected: true };
  return { view: v, sub: s, redirected: false };
}
function parseHash() {
  const parts = location.hash.replace(/^#\/?/, "").split("/");
  let sub = "";
  try { sub = decodeURIComponent(parts.slice(1).join("/") || ""); } catch (_) { sub = ""; }
  return { view: parts[0] || "overview", sub };
}
function go(view, sub = "") {
  const norm = normalizeRoute(view, sub);
  const hash = `#/${norm.view}${norm.sub ? "/" + encodeURIComponent(norm.sub) : ""}`;
  if (location.hash === hash) route(); else location.hash = hash;
}
function route() {
  const { view, sub } = parseHash();
  const norm = normalizeRoute(view, sub);
  if (norm.redirected) {
    const targetHash = `#/${norm.view}${norm.sub ? "/" + encodeURIComponent(norm.sub) : ""}`;
    try { history.replaceState(null, "", targetHash); } catch (_) { /* 忽略 */ }
  }
  showView(norm.view, norm.sub);
}
const ENTER = {};
function showView(view, sub) {
  const targetView = VIEWS[view] ? view : "overview";
  const prev = store.view;
  transition(() => {
    $$(".view").forEach((s) => { s.hidden = s.dataset.view !== targetView; });
    $$(".nav-item").forEach((b) => {
      const on = b.dataset.view === targetView;
      b.classList.toggle("active", on);
      if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    });
    const topbarTitle = $("#topbar-title");
    if (topbarTitle) topbarTitle.textContent = VIEWS[targetView].title;
    document.title = `${VIEWS[targetView].title} · 知枢工作台`;
  });
  store.view = targetView;
  store.sub = sub;
  if (prev !== targetView) { const st = $(".stage"); if (st) st.scrollTop = 0; }
  const fn = ENTER[targetView];
  if (fn) Promise.resolve(fn(sub, prev)).catch((e) => console.error(e));
}

function initSidebar() {
  const app = $("#app");
  const apply = (collapsed, persist) => {
    app.dataset.sidebar = collapsed ? "collapsed" : "expanded";
    if (persist) lsSet("khub_sidebar", collapsed ? "collapsed" : "expanded");
    $("#btn-sidebar").setAttribute("aria-expanded", String(!collapsed));
  };
  apply(lsGet("khub_sidebar") === "collapsed", false);
  document.documentElement.removeAttribute("data-sidebar-boot");
  $("#btn-sidebar").addEventListener("click", () => transition(() => apply(app.dataset.sidebar !== "collapsed", true)));
  $$(".nav-item").forEach((b) => b.addEventListener("click", () => go(b.dataset.view)));
}

function setBadge(id, n) {
  const el = $(`#${id}`);
  if (!el) return;
  const v = Number(n) || 0;
  el.hidden = v <= 0;
  el.textContent = String(v);
}

let summaryInFlight = null;
function applySummaryData(d) {
  if (!d) return;
  store.summary = d;
  const st = d.stats || {};
  const wb = st.workbench || {};
  setBadge("badge-overview", st.main_records ?? st.total_records ?? 0);
  setBadge("badge-workbench", (wb.inbox || 0) + (wb.active || 0));
  const w = d.worker || {};
  const dot = $("#worker-dot"), txt = $("#worker-text");
  if (dot && txt) {
    if (w.busy && w.current_task) { dot.className = "dot dot-busy"; txt.textContent = w.current_task; }
    else { dot.className = "dot dot-idle"; txt.textContent = w.last_sync ? `已同步 ${w.last_sync}` : "后台静默守候"; }
  }
  const pill = $("#worker-pill");
  if (pill) pill.title = w.last_error ? `最近一次后台异常：${humanizeApiError(w.last_error, 500)}` : "后台任务状态";
  store.onboardingChecked = true; // 绝不在启动时自动弹出阻断视线的扫码大弹窗，保留手动入口按需开启
  if (store.view === "overview") {
    renderDemoTourBar();
    renderAlerts((store.hero.briefing && store.hero.briefing.alerts) || d.alerts || []);
    renderHero();
  }
  if (store.view === "channels") updateChannelStats();
}

async function pollSummary() {
  if (summaryInFlight) return summaryInFlight;
  summaryInFlight = api("/api/summary")
    .then((d) => { applySummaryData(d); return d; })
    .catch(() => null)
    .finally(() => { summaryInFlight = null; });
  return summaryInFlight;
}

let badgeTick = 0;
let badgesInFlight = null;
async function pollBadges() {
  if (badgesInFlight) return badgesInFlight;
  badgesInFlight = (async () => {
    const [triRes, gtdRes] = await Promise.allSettled([
      api("/api/triage/summary"),
      api("/api/gtd/overview"),
      refreshCloudStatus(),
    ]);
    if (triRes.status === "fulfilled" && triRes.value) {
      store.hero.triage = triRes.value;
      setBadge("badge-triage", (triRes.value.by_status || {}).pending || 0);
    }
    if (gtdRes.status === "fulfilled" && gtdRes.value) {
      store.hero.gtd = gtdRes.value;
      store.gtdBadge = (gtdRes.value.counts || {}).inbox || 0;
      setBadge("badge-gtd", store.gtdBadge);
    }
    if (store.view === "overview" && (store.hero.briefing || store.summary)) renderHero();
  })().finally(() => { badgesInFlight = null; });
  return badgesInFlight;
}

let secondaryBooted = false;
let secondaryTimer = null;
function scheduleSecondaryRefresh({ delay = 80 } = {}) {
  if (secondaryTimer) clearTimeout(secondaryTimer);
  const runSecondary = () => {
    secondaryTimer = null;
    if (!secondaryBooted) {
      secondaryBooted = true;
      if (!store.taxonomy) loadTaxonomy();
      if (!store.schema) hydratePrefsQuietly();
    }
    pollBadges();
  };
  if (typeof window.requestIdleCallback === "function" && delay > 0) {
    secondaryTimer = setTimeout(() => window.requestIdleCallback(runSecondary, { timeout: 400 }), delay);
  } else {
    secondaryTimer = setTimeout(runSecondary, delay);
  }
}

function startPolling() {
  pollSummary();
  scheduleSecondaryRefresh({ delay: 120 });
  setInterval(() => { if (!document.hidden) { pollSummary(); if (++badgeTick % 5 === 0) pollBadges(); } }, 5000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { pollSummary(); scheduleSecondaryRefresh({ delay: 60 }); } });
}

/* ============================== 15. 云中转 Relay（前置，供外壳与总览复用） ============================== */
function relayMode(status) {
  const url = status && status.worker_url ? String(status.worker_url) : "";
  if (!url) return "none";
  try {
    const host = new URL(url).hostname.toLowerCase();
    if (/(^|\.)(workers|pages)\.dev$/.test(host) || host.includes("cloudflare")) return "cloudflare";
  } catch (_) { return "custom"; }
  return "custom";
}
function relayHealth() {
  const s = store.cloud.status, last = store.cloud.last;
  if (!s) return { key: "unknown", label: "检测中", cls: "idle", detail: "正在读取云中转配置…" };
  if (!s.configured) return { key: "off", label: "未配置", cls: "idle", detail: "尚未填写中转站地址与令牌，移动端投递暂不可用。" };
  if (last && last.ok === false) return { key: "bad", label: "连接异常", cls: "bad", detail: `${last.kind === "push" ? "推送快照" : "拉取"}未成功：${last.message || "请检查地址、令牌与网络"}` };
  if (last && last.ok) return { key: "ok", label: "连通正常", cls: "ok", detail: `上次${last.kind === "push" ? "推送快照" : "拉取"}成功 · ${fmtTime(new Date(last.at).toISOString())}` };
  return s.sync_enabled
    ? { key: "ready", label: "已配置 · 待连通", cls: "info", detail: "已配置地址与令牌，点击「立即拉取」即可验证连通性。" }
    : { key: "paused", label: "已配置 · 同步关闭", cls: "warn", detail: "已配置地址与令牌，但自动同步开关处于关闭状态。" };
}
function relayModeTags(status) {
  const mode = relayMode(status);
  return h("div", { class: "relay-tags", role: "list", "aria-label": "中继架构模式" },
    h("span", { class: "tag" + (mode === "cloudflare" ? " tag-on" : ""), role: "listitem", title: "使用你自己部署在 Cloudflare Workers / Pages 上的中转站（当前默认推荐）" }, icon("cloud", "ic ic-xs"), "自建 Cloudflare"),
    h("span", { class: "tag" + (mode === "custom" ? " tag-on" : ""), role: "listitem", title: "使用你信任的第三方或自托管中继地址（按地址自动识别）" }, icon("link", "ic ic-xs"), "自定义借用中继"),
    h("span", { class: "tag tag-reserved", role: "listitem", title: "端到端加密协议 v1 为架构预留：当前传输依赖 HTTPS 与 Bearer 令牌，尚未启用端到端加密。" }, icon("lock", "ic ic-xs"), "E2EE 协议 v1 预留"),
  );
}
function renderRelayBadge() {
  const hl = relayHealth();
  const dot = $("#relay-dot");
  dot.className = `dot dot-${hl.cls}`;
  $("#relay-text").textContent = `中转 · ${hl.label}`;
  $("#relay-badge").title = `${hl.detail}（点击查看云端与同步设置）`;
}
async function refreshCloudStatus() {
  try { store.cloud.status = await api("/api/cloud/status"); } catch (_) { store.cloud.status = store.cloud.status || null; }
  renderRelayBadge();
  if (store.view === "overview") renderHero();
  if (store.view === "settings") refreshRelayCard();
}
function recordCloudResult(kind, ok, message) {
  store.cloud.last = { kind, ok, at: Date.now(), message: message || "" };
  lsSet("khub_relay_last", JSON.stringify(store.cloud.last));
  renderRelayBadge();
}
async function cloudPull(btn, overrides) {
  const s = store.cloud.status;
  if (!overrides && s && !s.configured) {
    toastInfo("还没有配置云中转站，请先填写地址与令牌。", { action: { label: "去配置", onClick: () => go("settings", "cloud_mobile") } });
    return null;
  }
  return run(btn, async () => {
    try {
      const r = await api("/api/cloud/pull", { body: overrides || {}, timeout: 180000 });
      recordCloudResult("pull", true);
      const failed = (r.failed || []).length;
      toast(`已从云端拉取 ${r.pulled || 0} 条，成功入库 ${r.succeeded || 0} 条${failed ? `，${failed} 条处理失败（保留在云端，稍后可重试）` : ""}`, { type: failed ? "info" : "ok" });
      pollSummary();
      if (store.view === "overview") loadOverview({ quiet: true });
      return r;
    } catch (e) {
      recordCloudResult("pull", false, e.message);
      throw e;
    }
  });
}
async function cloudPush(btn, overrides) {
  const s = store.cloud.status;
  if (!overrides && s && !s.configured) {
    toastInfo("还没有配置云中转站，请先填写地址与令牌。", { action: { label: "去配置", onClick: () => go("settings", "cloud_mobile") } });
    return null;
  }
  return run(btn, async () => {
    try {
      const body = Object.assign({}, overrides || {});
      const r = await api("/api/cloud/push_snapshot", { body, timeout: 180000 });
      recordCloudResult("push", true);
      toastOk("已把最新精选卡片快照推送到云端，手机端刷新即可看到。");
      return r;
    } catch (e) {
      recordCloudResult("push", false, e.message);
      throw e;
    }
  });
}

/* ============================== 7. 分类树（侧栏 + 管理弹窗 + 单条归属） ============================== */
async function loadTaxonomy() {
  try { store.taxonomy = await api("/api/taxonomy"); }
  catch (e) { store.taxonomyError = e; }
  renderTaxTree();
  if (store.view === "overview") renderFeedContext();
}
function taxTotal() {
  const c = (store.taxonomy && store.taxonomy.counts) || {};
  return Object.values(c).reduce((a, b) => a + (Number(b) || 0), 0);
}
function setCategoryFilter(category = "", sub = "", { navigate = true } = {}) {
  store.filters.category = category;
  store.filters.sub = sub;
  if (store.filters.mode === "vocab" && category !== vocabName()) store.filters.mode = "curated";
  renderTaxTree();
  if (navigate && store.view !== "overview") go("overview");
  else if (store.view === "overview") { renderFeedContext(); renderFeedModes(); loadFeed(); }
}
function renderTaxTree() {
  const box = $("#tax-tree");
  if (!box) return;
  const tx = store.taxonomy;
  if (!tx) {
    mount(box, store.taxonomyError
      ? h("div", { class: "tax-note" }, "分类暂时无法加载。", h("button", { class: "link-btn", type: "button", onclick: loadTaxonomy }, "重试"))
      : taxSkeletonRows(5));
    return;
  }
  const f = store.filters;
  const counts = tx.counts || {};
  const row = ({ label, catKey, count, active, onClick, color, depth = 0, expandable, expanded, onToggle, badgeText, title }) => {
    const catIc = depth === 0 && catKey ? categoryGlyph(catKey, 15) : null;
    return h("div", { class: `tax-row depth-${depth}` + (active ? " active" : ""), role: "treeitem", "aria-selected": String(!!active), "aria-expanded": expandable ? String(!!expanded) : undefined },
      expandable ? h("button", { class: "tax-caret" + (expanded ? " open" : ""), type: "button", "aria-label": expanded ? "收起子分类" : "展开子分类", onclick: (e) => { e.stopPropagation(); onToggle(); } }, icon("chevron-right", "ic ic-xs")) : h("span", { class: "tax-caret-spacer" }),
      h("button", { class: "tax-btn", type: "button", title: title || label, onclick: onClick },
        catIc || (color ? h("span", { class: "tax-dot", style: { background: color } }) : null),
        h("span", { class: "tax-label" }, label),
        badgeText ? h("span", { class: "iso-badge", title: "该分类已与主知识流隔离，避免噪音干扰" }, badgeText) : null,
        count !== undefined ? h("span", { class: "tax-count num" }, fmtNum(count)) : null));
  };
  const kids = [];
  kids.push(row({ label: "全部知识", catKey: "horizon", count: taxTotal(), active: !f.category && f.mode !== "vocab", onClick: () => { store.filters.mode = store.filters.mode === "vocab" ? "curated" : store.filters.mode; setCategoryFilter("", ""); }, color: "var(--brand)" }));
  (tx.categories || []).forEach((c) => {
    const subs = c.subcategories || [];
    const open = store.taxOpen.has(c.id) || (f.category === c.name && f.sub);
    kids.push(row({
      label: c.name, catKey: c.id || c.name, count: counts[c.name] || 0, color: c.color || "var(--text-3)",
      active: f.category === c.name && !f.sub, expandable: subs.length > 0, expanded: open,
      onToggle: () => { if (store.taxOpen.has(c.id)) store.taxOpen.delete(c.id); else store.taxOpen.add(c.id); renderTaxTree(); },
      onClick: () => setCategoryFilter(c.name, ""),
    }));
    if (open) subs.forEach((s) => kids.push(row({ label: s.name, depth: 1, active: f.category === c.name && f.sub === s.name, onClick: () => setCategoryFilter(c.name, s.name), title: `${c.name} / ${s.name}` })));
  });
  if (counts[UNCATEGORIZED]) kids.push(row({ label: UNCATEGORIZED, catKey: "custom", count: counts[UNCATEGORIZED], color: "var(--text-3)", active: f.category === UNCATEGORIZED, onClick: () => setCategoryFilter(UNCATEGORIZED, "") }));
  kids.push(h("div", { class: "tax-sep", role: "separator" }));
  const ent = entName();
  kids.push(h("div", { class: "tax-row tax-ent" + (f.category === ent ? " active" : ""), role: "treeitem", "aria-selected": String(f.category === ent) },
    h("span", { class: "tax-caret-spacer" }),
    h("button", { class: "tax-btn", type: "button", title: "娱乐类内容已被降噪隔离，默认不进入主知识流", onclick: () => { store.showEnt = true; lsSet("khub_show_ent", "1"); setCategoryFilter(ent, ""); } },
      categoryGlyph("entertainment", 15) || h("span", { class: "tax-dot tax-dot-ent" }), h("span", { class: "tax-label" }, ent),
      h("span", { class: "iso-badge" }, "娱乐降噪已隔离"),
      h("span", { class: "tax-count num" }, fmtNum(counts[ent] || 0))),
  ));
  kids.push(h("label", { class: "tax-toggle", title: "勾选后，娱乐预览内容才会出现在主知识流中" },
    h("input", { type: "checkbox", checked: store.showEnt, onchange: (e) => { store.showEnt = e.target.checked; lsSet("khub_show_ent", store.showEnt ? "1" : "0"); if (store.view === "overview") applyFeedClientFilters(); } }),
    h("span", {}, "在知识流中显示娱乐预览")));
  const vocab = vocabName();
  kids.push(h("div", { class: "tax-row tax-vocab" + (f.mode === "vocab" ? " active" : ""), role: "treeitem", "aria-selected": String(f.mode === "vocab") },
    h("span", { class: "tax-caret-spacer" }),
    h("button", { class: "tax-btn", type: "button", title: "英语词汇等专项词库与主知识流隔离", onclick: () => { store.filters.category = ""; store.filters.sub = ""; store.filters.mode = "vocab"; renderTaxTree(); if (store.view !== "overview") go("overview"); else { renderFeedContext(); renderFeedModes(); loadFeed(); } } },
      categoryGlyph("vocab", 15) || h("span", { class: "tax-dot tax-dot-vocab" }), h("span", { class: "tax-label" }, vocab), h("span", { class: "iso-badge" }, "已隔离"),
      h("span", { class: "tax-count num" }, fmtNum(((store.summary || {}).stats || {}).vocab_records || 0)))));
  mount(box, kids);
}

function parseWords(s) { return String(s || "").split(/[\s,，、;；]+/).map((x) => x.trim()).filter(Boolean); }
function subsToText(subs) { return (subs || []).map((s) => `${s.name}：${(s.keywords || []).join(" ")}`).join("\n"); }
function textToSubs(t) {
  return String(t || "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean).map((line) => {
    const i = line.search(/[:：]/);
    const name = (i >= 0 ? line.slice(0, i) : line).trim();
    const kw = i >= 0 ? parseWords(line.slice(i + 1)) : [];
    return { name, keywords: kw };
  }).filter((s) => s.name);
}
function applyCategories(cats) {
  if (!store.taxonomy) store.taxonomy = { categories: [], counts: {} };
  store.taxonomy.categories = cats;
  store.schema = null; // schema.values.taxonomy 已过期
  renderTaxTree();
  renderTaxManager();
}
async function openTaxonomyManager() {
  if (!store.taxonomy) await loadTaxonomy();
  $("#tx-backfill-result").hidden = true;
  renderTaxManager();
  openDialog($("#dlg-taxonomy"));
}
function renderTaxManager() {
  const box = $("#tx-list");
  if (!box) return;
  const cats = categoryList();
  const counts = (store.taxonomy && store.taxonomy.counts) || {};
  if (!cats.length) {
    mount(box, emptyState({ art: "topics", compact: true, title: "还没有分类", desc: "新增第一个一级分类，知识流和分拣台就会按它归类。", action: { label: "新增一级分类", icon: "plus", onClick: () => editCategory() } }));
    return;
  }
  mount(box, cats.map((c, i) => h("div", { class: "tx-item" },
    h("span", { class: "tax-dot lg", style: { background: c.color || "var(--text-3)" } }),
    h("div", { class: "tx-main" },
      h("div", { class: "tx-name" }, h("strong", {}, c.name), c.pinned ? badge("置顶", "brand") : null, h("span", { class: "muted num" }, `${fmtNum(counts[c.name] || 0)} 条`)),
      h("div", { class: "tx-sub" }, (c.subcategories || []).length ? (c.subcategories || []).map((s) => h("span", { class: "chip", title: (s.keywords || []).join("、") || "未设关键词" }, s.name)) : h("span", { class: "muted" }, "暂无二级子类")),
      (c.keywords || []).length ? h("div", { class: "tx-kw muted" }, `关键词：${c.keywords.slice(0, 12).join("、")}${c.keywords.length > 12 ? "…" : ""}`) : null),
    h("div", { class: "tx-ops" },
      h("button", { class: "icon-btn icon-btn-sm", type: "button", disabled: i === 0, "aria-label": `上移 ${c.name}`, title: "上移", onclick: () => reorderCategory(i, -1) }, icon("arrow-up", "ic ic-sm")),
      h("button", { class: "icon-btn icon-btn-sm", type: "button", disabled: i === cats.length - 1, "aria-label": `下移 ${c.name}`, title: "下移", onclick: () => reorderCategory(i, 1) }, icon("arrow-down", "ic ic-sm")),
      h("button", { class: "icon-btn icon-btn-sm", type: "button", "aria-label": `编辑 ${c.name}`, title: "编辑", onclick: () => editCategory(c) }, icon("edit", "ic ic-sm")),
      h("button", { class: "icon-btn icon-btn-sm danger", type: "button", "aria-label": `删除 ${c.name}`, title: "删除", onclick: () => deleteCategory(c) }, icon("trash", "ic ic-sm"))))));
}
async function editCategory(cat) {
  const isNew = !cat;
  await formDialog({
    title: isNew ? "新增一级分类" : `编辑分类 · ${cat.name}`,
    desc: "关键词用于离线自动归类（空格或逗号分隔）；二级子类每行一个，格式为「名称：关键词 关键词」。",
    wide: true,
    submitLabel: isNew ? "创建分类" : "保存修改",
    fields: [
      { name: "name", label: "分类名称", required: true, value: cat ? cat.name : "", placeholder: "例如：AI 与工程" },
      { name: "color", label: "标识颜色", type: "color", value: (cat && /^#[0-9a-f]{6}$/i.test(cat.color || "")) ? cat.color : "#4267aa" },
      { name: "icon", label: "图标符号（可选）", value: cat ? cat.icon || "" : "", placeholder: "一个符号或留空" },
      { name: "keywords", label: "一级关键词", type: "textarea", rows: 2, value: cat ? (cat.keywords || []).join(" ") : "", placeholder: "AI 大模型 Agent Prompt" },
      { name: "subs", label: "二级子类", type: "textarea", rows: 4, value: cat ? subsToText(cat.subcategories) : "", placeholder: "模型与智能体：LLM Agent RAG\n软件工程：编程 架构 API" },
      { name: "pinned", label: "置顶：命中该分类的内容不会被误判为娱乐预览", type: "checkbox", value: cat ? !!cat.pinned : false },
    ],
    onSubmit: async (v) => {
      if ([ENTERTAINMENT_CATEGORY, VOCAB_CATEGORY].includes(v.name)) throw new Error("「娱乐」与「词汇」是系统保留的隔离分类名称，请换一个名称。");
      if (categoryList().some((c) => c.name === v.name && (!cat || c.id !== cat.id))) throw new Error(`已经有一个叫「${v.name}」的分类了，请换个名称。`);
      const payload = { id: cat ? cat.id : slugId("c"), name: v.name, icon: v.icon, color: v.color, keywords: parseWords(v.keywords), pinned: !!v.pinned, subcategories: textToSubs(v.subs) };
      const r = await api("/api/taxonomy/upsert", { body: payload });
      applyCategories(r.categories || []);
      toastOk(isNew ? `已创建分类「${v.name}」` : `已更新分类「${v.name}」`);
    },
  });
}
async function deleteCategory(cat) {
  const ok = await confirmDialog({ title: `删除分类「${cat.name}」？`, message: "分类会从目录树移除；已归入该分类的历史记录仍保留原分类名称，之后可在卡片上重新归类，或使用「回填」补齐空白分类。", confirmLabel: "确认删除", danger: true });
  if (!ok) return;
  try { const r = await api("/api/taxonomy/delete", { body: { id: cat.id } }); applyCategories(r.categories || []); toastOk(`已删除分类「${cat.name}」`); if (store.filters.category === cat.name) setCategoryFilter("", ""); }
  catch (e) { toastError(e); }
}
async function reorderCategory(i, delta) {
  const cats = categoryList().slice();
  const j = i + delta;
  if (j < 0 || j >= cats.length) return;
  [cats[i], cats[j]] = [cats[j], cats[i]];
  try { const r = await api("/api/taxonomy/reorder", { body: { ordered_ids: cats.map((c) => c.id) } }); applyCategories(r.categories || []); }
  catch (e) { toastError(e, () => reorderCategory(i, delta)); }
}
async function runBackfill(dry) {
  const btn = $(dry ? "#tx-preview" : "#tx-backfill");
  const res = await run(btn, () => api("/api/taxonomy/backfill", { body: { dry_run: dry }, timeout: 120000 }));
  if (!res) return;
  const box = $("#tx-backfill-result");
  box.hidden = false;
  const byCat = Object.entries(res.by_category || {}).sort((a, b) => b[1] - a[1]);
  mount(box,
    h("div", { class: "tx-result-head" }, icon(dry ? "eye" : "check"), h("strong", {}, dry ? "预览：以下是回填将会产生的影响（尚未写入）" : "回填完成")),
    h("div", { class: "tx-stats" },
      h("div", {}, h("span", { class: "kpi-num num" }, fmtNum(res.scanned || 0)), h("span", { class: "muted" }, "扫描无分类记录")),
      h("div", {}, h("span", { class: "kpi-num num" }, fmtNum(dry ? byCat.reduce((a, b) => a + b[1], 0) : res.updated || 0)), h("span", { class: "muted" }, dry ? "预计归类" : "已归类")),
      h("div", {}, h("span", { class: "kpi-num num" }, fmtNum(res.entertainment_marked || 0)), h("span", { class: "muted" }, "划入娱乐隔离"))),
    byCat.length ? h("div", { class: "tx-bycat" }, byCat.map(([n, c]) => h("span", { class: "chip" }, `${n} · ${c}`))) : h("p", { class: "muted" }, "没有需要回填的历史记录，分类都是完整的。"));
  if (!dry) { toastOk(`已为 ${res.updated || 0} 条历史记录补齐分类`); loadTaxonomy(); if (store.view === "overview") loadFeed(); }
}

/* 通用分类选择器（单条归属 / 分拣预设）。返回 Promise<{category, subcategory}|null> */
function pickCategory({ title = "调整分类归属", category = "", subcategory = "", allowAuto = false, note = "", locked = false } = {}) {
  return new Promise((resolve) => {
    const dlg = $("#dlg-catpick");
    wireDialog(dlg);
    let selCat = category || "", selSub = subcategory || "", resolved = false;
    const done = (v) => { if (resolved) return; resolved = true; resolve(v); if (dlg.open) dlg.close(); };
    $("#cp-title").textContent = title;
    const body = $("#cp-body");
    const catBtn = (name, color, extra) => h("button", { class: "chip chip-btn" + (selCat === name ? " on" : ""), type: "button", "aria-pressed": String(selCat === name), disabled: locked, onclick: () => { selCat = name; selSub = ""; render(); } },
      color ? h("span", { class: "tax-dot", style: { background: color } }) : null, name, extra || null);
    const render = () => {
      const cat = categoryList().find((c) => c.name === selCat);
      mount(body,
        note ? h("p", { class: "muted" }, note) : null,
        locked ? h("div", { class: "notice notice-warn" }, icon("shield"), "这条记录属于「词汇积累」隔离库，为避免误改，不允许调整分类。") : null,
        h("div", { class: "field-label" }, "一级分类"),
        h("div", { class: "chip-row" },
          allowAuto ? h("button", { class: "chip chip-btn" + (!selCat ? " on" : ""), type: "button", "aria-pressed": String(!selCat), onclick: () => { selCat = ""; selSub = ""; render(); } }, "自动识别") : null,
          categoryList().map((c) => catBtn(c.name, c.color)),
          catBtn(entName(), null, h("span", { class: "iso-badge" }, "隔离"))),
        h("div", { class: "field-label", style: { marginTop: "14px" } }, "二级子类"),
        cat && (cat.subcategories || []).length
          ? h("div", { class: "chip-row" },
            h("button", { class: "chip chip-btn" + (!selSub ? " on" : ""), type: "button", "aria-pressed": String(!selSub), onclick: () => { selSub = ""; render(); } }, "不指定"),
            cat.subcategories.map((s) => h("button", { class: "chip chip-btn" + (selSub === s.name ? " on" : ""), type: "button", "aria-pressed": String(selSub === s.name), onclick: () => { selSub = s.name; render(); } }, s.name)))
          : h("p", { class: "muted" }, selCat ? "该分类没有二级子类。" : "先选择一个一级分类。"),
        !locked ? h("div", { class: "field", style: { marginTop: "14px" } }, h("label", { class: "field-label", for: "cp-custom" }, "或使用自定义分类名"),
          h("input", { id: "cp-custom", class: "input", placeholder: "输入自定义一级分类名称（可选）", oninput: (e) => { selCat = e.target.value.trim(); } })) : null);
    };
    render();
    const saveBtn = $("#cp-save");
    saveBtn.disabled = locked;
    saveBtn.onclick = () => {
      if (!selCat && !allowAuto) { toastInfo("请先选择一个一级分类。"); return; }
      done({ category: selCat, subcategory: selSub });
    };
    const onClose = () => { done(null); dlg.removeEventListener("close", onClose); };
    dlg.addEventListener("close", onClose);
    openDialog(dlg);
  });
}
async function assignRecordCategory(rec, afterFn) {
  const locked = rec.source === "codex-vocab" || rec.category === vocabName();
  const extra = rec.extra || {};
  const picked = await pickCategory({ title: "调整分类归属", category: rec.category || "", subcategory: extra.subcategory || "", locked, note: `为「${cleanDisplayTitle(rec)}」选择新的归属。` });
  if (!picked) return;
  try {
    await api("/api/record/category", { body: { record_id: rec.record_id, category: picked.category, subcategory: picked.subcategory } });
    rec.category = picked.category;
    rec.extra = Object.assign({}, rec.extra || {}, { subcategory: picked.subcategory });
    toastOk(`已归入「${picked.category}${picked.subcategory ? " / " + picked.subcategory : ""}」`);
    loadTaxonomy();
    if (afterFn) afterFn(rec);
  } catch (e) { toastError(e, () => assignRecordCategory(rec, afterFn)); }
}


/* ============================== 8. 知识总览 / 知识流 ============================== */
function recordAssets(rec) {
  if (!rec) return [];
  const out = [];
  const seen = new Set();
  const pushAsset = (item, kind) => {
    if (!item || typeof item !== "object") return;
    const rawUrl = item.api_url || item.url || (item.filename && rec.record_id ? `/api/assets/${encodeURIComponent(rec.record_id)}/${encodeURIComponent(item.filename)}` : "");
    const url = rawUrl.startsWith("/api/assets/") ? rawUrl : safeUrl(rawUrl);
    if (!url || seen.has(url)) return;
    seen.add(url);
    out.push({
      url,
      kind,
      ts: item.ts != null ? Number(item.ts) : null,
      ts_label: item.ts_label || (item.ts != null ? fmtSec(item.ts) : ""),
      sharpness: item.sharpness != null ? Number(item.sharpness) : null,
      info_score: item.info_score != null ? Number(item.info_score) : null,
      caption: item.caption || "",
      filename: item.filename || "",
    });
  };
  (rec.keyframes || (rec.extra && rec.extra.keyframes) || []).forEach((k) => pushAsset(k, "keyframe"));
  (rec.vault_images || (rec.extra && rec.extra.vault_images) || []).forEach((v) => pushAsset(v, "image"));
  const coverUrl = (rec.extra && rec.extra.cover) || rec.cover || "";
  if (!out.length && coverUrl) {
    pushAsset({ url: coverUrl, caption: "封面" }, "cover");
  }
  return out;
}

function buildTimestampUrl(sourceUrl, sec) {
  const safe = safeUrl(sourceUrl);
  if (!safe) return "";
  if (sec == null || isNaN(sec) || sec <= 0) return safe;
  try {
    const u = new URL(safe);
    const s = Math.floor(sec);
    if (/bilibili\.com|b23\.tv/i.test(u.hostname)) u.searchParams.set("t", String(s));
    else if (/youtube\.com|youtu\.be/i.test(u.hostname)) u.searchParams.set("t", `${s}s`);
    return u.href;
  } catch (_) { return safe; }
}

function breadcrumbText(rec) {
  if (rec && rec.source_breadcrumb && rec.source_breadcrumb.breadcrumb) return rec.source_breadcrumb.breadcrumb;
  const parts = [platformName(rec.platform)];
  if (rec.source && SOURCE_LABELS[rec.source]) parts.push(SOURCE_LABELS[rec.source].split("·").pop().trim());
  if (rec.author) parts.push(rec.author);
  return parts.filter(Boolean).join(" › ");
}

function isEntRecord(rec) {
  return !!(rec && rec.category === entName());
}

function isDemoRecord(rec) {
  return !!(rec && rec.extra && rec.extra.is_demo);
}

function currentDemoCount() {
  if (store.summary && typeof store.summary.demo_count === "number") return store.summary.demo_count;
  if (store.hero.briefing && typeof store.hero.briefing.demo_count === "number") return store.hero.briefing.demo_count;
  if (store.feed.loadedOnce) return (store.feed.raw || []).filter(isDemoRecord).length;
  return 0;
}

function isLlmUnconfigured() {
  return !!(store.summary && store.summary.has_llm_key === false);
}

function promptConfigureLlmOnDemand(sceneText = "启用实时 AI 脱水与深度思辨") {
  toastInfo(`当前处于免配置体验模式：填入大模型 API Key 后即可${sceneText}（支持智谱免费 Flash、DeepSeek 或本地 Ollama）。`, {
    action: { label: "去换 Key", onClick: jumpToLlmKeySettings },
  });
}

function ensureDemoTourSlot() {
  let slot = $("#demo-tour-bar");
  if (slot) return slot;
  const view = $("#view-overview");
  const feedHead = view ? $(".feed-head", view) : null;
  if (!view || !feedHead) return null;
  slot = h("div", { id: "demo-tour-bar", class: "demo-tour-slot", hidden: true });
  view.insertBefore(slot, feedHead);
  return slot;
}

async function clearDemoRecords(btn) {
  const res = await run(btn, () => api("/api/demo/clear", { body: {} }));
  if (!res) return;
  const nextCount = Number(res.demo_count || 0);
  if (store.summary) store.summary.demo_count = nextCount;
  if (store.hero.briefing) store.hero.briefing.demo_count = nextCount;
  store.feed.raw = (store.feed.raw || []).filter((r) => !isDemoRecord(r));
  applyFeedClientFilters();
  renderDemoTourBar();
  renderAlerts((store.hero.briefing && store.hero.briefing.alerts) || (store.summary && store.summary.alerts) || []);
  pollSummary();
  loadTaxonomy();
  if (store.view === "overview") loadOverview({ quiet: true });
  toastOk(`已清空 ${res.cleared || 0} 张示范卡，现在可以投递你的第一条真实收藏`, {
    action: { label: "恢复示范卡", onClick: () => restoreDemoRecords() },
  });
}

async function restoreDemoRecords(btn) {
  const res = await run(btn, () => api("/api/demo/restore", { body: {} }));
  if (!res) return;
  const nextCount = Number(res.demo_count || 0);
  if (store.summary) store.summary.demo_count = nextCount;
  if (store.hero.briefing) store.hero.briefing.demo_count = nextCount;
  toastOk(`已恢复 ${res.restored || nextCount} 张新手示范卡`);
  pollSummary();
  loadTaxonomy();
  if (store.view === "overview") await loadOverview({ quiet: true });
  else go("overview");
}

function renderDemoTourBar() {
  const slot = ensureDemoTourSlot();
  if (!slot) return;
  const demoCount = currentDemoCount();
  if (demoCount <= 0) {
    slot.hidden = true;
    clear(slot);
    return;
  }
  const firstDemo = (store.feed.raw || []).find(isDemoRecord);
  const firstDemoId = (firstDemo && firstDemo.record_id) || "demo-methodology";
  slot.hidden = false;
  mount(slot, h("section", { class: "demo-tour", "aria-label": "新手 30 秒体验引导" },
    h("div", { class: "demo-tour-main" },
      h("span", { class: "demo-tour-badge" }, icon("spark", "ic ic-xs"), "新手 30 秒体验"),
      h("p", { class: "demo-tour-text" },
        `已预置 ${demoCount} 张高质量示范卡：点开任意卡片即可零配置体验「一句话脱水 → 5:5 正反思辨工作台 → 可勾选落地步骤」。`)),
    h("div", { class: "demo-tour-actions" },
      h("button", {
        class: "btn btn-sm btn-secondary",
        type: "button",
        onclick: () => go("workbench", firstDemoId),
      }, icon("workbench", "ic ic-xs"), "体验 5:5 思辨工作台"),
      h("button", {
        class: "btn btn-sm btn-ghost",
        type: "button",
        onclick: () => go("settings", "ai_routing"),
      }, icon("key", "ic ic-xs"), "可选：配置 AI Key"),
      h("button", {
        class: "btn btn-sm btn-ghost",
        type: "button",
        onclick: openOnboarding,
      }, icon("link", "ic ic-xs"), "扫码同步"),
      h("button", {
        class: "btn btn-sm btn-ghost demo-clear-btn",
        type: "button",
        onclick: (e) => clearDemoRecords(e.currentTarget),
      }, icon("trash", "ic ic-xs"), "一键清空示范数据"))));
}

function isMissingLlmKeyAlert(a) {
  return !!(a && a.kind === "llm" && /尚未配置/.test(String(a.message || "")));
}

function renderAlerts(alerts) {
  const box = $("#ov-alerts");
  if (!box) return;
  const rawList = alerts || [];
  const demoActive = currentDemoCount() > 0;
  // 当新手 30 秒体验条在场时，体验条已包含温和的「可选：配置 AI Key」入口，避免顶部叠放两条重复提示
  const list = demoActive ? rawList.filter((a) => !isMissingLlmKeyAlert(a)) : rawList;
  if (!list.length) { clear(box); return; }
  mount(box, list.map((a) => {
    const gentleLlm = isMissingLlmKeyAlert(a);
    const cls = gentleLlm ? "notice notice-subtle" : `notice notice-${a.level === "warn" ? "warn" : "info"}`;
    const msg = gentleLlm
      ? "免配置基础模式运行中：本地收录、检索、步骤管理与群日程提取均已就绪；需要实时 AI 深度脱水与思辨时可按需填入 API Key。"
      : (a.message || "");
    const btnLabel = gentleLlm ? "按需配置 AI Key" : a.action_label;
    return h("div", { class: cls },
      gentleLlm ? icon("spark", "ic ic-sm notice-subtle-ic") : h("span", { class: "notice-dot", "aria-hidden": "true" }),
      h("span", { class: "notice-msg" }, msg),
      btnLabel ? h("button", {
        class: "btn btn-sm btn-ghost",
        type: "button",
        onclick: () => {
          if (a.action_target === "channels") go("channels");
          else if (a.action_target === "settings") go("settings", a.kind === "llm" ? "ai_routing" : "");
          else go(a.action_target || "settings");
        },
      }, btnLabel) : null);
  }));
}

function renderHeroSkeleton() {
  const box = $("#ov-hero");
  if (!box) return;
  box.classList.add("hero-collapsed");
  mount(box, h("div", { class: "hero-status hero-status-skel", "aria-hidden": "true" },
    h("span", { class: "skel skel-dot" }),
    h("span", { class: "skel skel-line w20" }),
    h("span", { class: "skel skel-line w40" })));
}

function renderHero() {
  const box = $("#ov-hero");
  if (!box) return;
  const stats = (store.hero.briefing && store.hero.briefing.stats) || (store.summary && store.summary.stats) || {};
  const tiers = stats.tiers || {};
  const triSummary = store.hero.triage || {};
  const triBy = triSummary.by_status || {};
  const gtdOv = store.hero.gtd || {};
  const gtdCounts = gtdOv.counts || {};
  const picks = (store.hero.briefing && store.hero.briefing.picks) || [];
  const activeTasks = (store.hero.briefing && store.hero.briefing.active_tasks) || [];
  const hl = relayHealth();
  const counts = (store.taxonomy && store.taxonomy.counts) || {};
  const cats = categoryList();
  const totalMain = Number(stats.main_records ?? stats.total_records ?? 0);
  const unreadCount = picks.length;
  const triPending = Number(triBy.pending || 0) + Number(triBy.selected || 0);

  // 分类分布微可视化数据
  const catRows = cats.map((c) => ({ name: c.name, color: c.color || "#2563EB", count: Number(counts[c.name] || 0) }))
    .filter((x) => x.count > 0)
    .sort((a, b) => b.count - a.count);
  if (counts[UNCATEGORIZED]) catRows.push({ name: UNCATEGORIZED, color: "#94A3B8", count: Number(counts[UNCATEGORIZED]) });
  const tones = ["#687789", "#919DAB", "#B6C0CB", "#788798", "#A2AEBB"];
  catRows.forEach((row, i) => { row.color = tones[i % tones.length]; });
  const catSum = catRows.reduce((acc, r) => acc + r.count, 0) || 1;

  // Row 1: 4 x tile-s KPI 卡片（12 列 = 3 + 3 + 3 + 3）
  const kpiLibrary = h("article", { class: "tile tile-s tile-kpi", tabindex: "0", role: "button", onclick: () => { const f = $("#feed"); if (f) f.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "start" }); } },
    h("div", { class: "tile-head" },
      h("span", { class: "tile-eyebrow" }, "知识馆藏"),
      h("span", { class: "tile-ic tile-ic-brand" }, icon("overview", "ic ic-sm"))),
    h("div", { class: "kpi-val num" }, fmtNum(totalMain)),
    h("div", { class: "kpi-meta" },
      h("span", { class: "pill pill-high num" }, `高密 ${fmtNum(tiers.high || 0)}`),
      h("span", { class: "pill pill-med num" }, `速读 ${fmtNum(tiers.medium || 0)}`),
      (stats.unrated_main || 0) > 0 ? h("span", { class: "pill pill-unrated num" }, `待精炼 ${fmtNum(stats.unrated_main)}`) : null));

  const kpiUnread = h("article", { class: "tile tile-s tile-kpi", tabindex: "0", role: "button", onclick: () => { if (picks.length) go("workbench", picks[0].record_id); else go("gtd"); } },
    h("div", { class: "tile-head" },
      h("span", { class: "tile-eyebrow" }, "今日速读 & 聚焦"),
      h("span", { class: "tile-ic tile-ic-ai" }, icon("spark", "ic ic-sm"))),
    h("div", { class: "kpi-val num" }, fmtNum(unreadCount)),
    h("div", { class: "kpi-meta" },
      h("span", { class: "muted num" }, `今日聚焦 ${fmtNum(gtdCounts.focus || 0)}，收集箱 ${fmtNum(gtdCounts.inbox || 0)}`)));

  const kpiChannels = h("article", { class: "tile tile-s tile-kpi", tabindex: "0", role: "button", onclick: () => go("channels") },
    h("div", { class: "tile-head" },
      h("span", { class: "tile-eyebrow" }, "平台与同步"),
      h("span", { class: "tile-ic tile-ic-brand" }, icon("link", "ic ic-sm"))),
    h("div", { class: "kpi-val num" }, "6 平台"),
    h("div", { class: "kpi-meta" },
      h("span", { class: "muted" }, "点击进入三栏同步工作室")));

  const kpiCloud = h("article", { class: "tile tile-s tile-kpi tile-cloud" },
    h("div", { class: "tile-head" },
      h("span", { class: "tile-eyebrow" }, "云中转 Relay"),
      h("span", { class: `dot dot-${hl.cls}` })),
    h("div", { class: "kpi-status" }, hl.label),
    h("div", { class: "kpi-meta kpi-meta-actions" },
      h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: (e) => { e.stopPropagation(); cloudPull(e.currentTarget); } }, icon("download", "ic ic-xs"), "拉取"),
      h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: (e) => { e.stopPropagation(); go("settings", "cloud_mobile"); } }, "配置")));

  // Row 2: tile-l (8 cols) 分类分布微可视化 + 今日精选速览；tile-m (4 cols) 落地进度与日程快捷入口
  const distribution = catRows.length
    ? h("div", { class: "cat-bar", "aria-hidden": "true" }, catRows.map((row) =>
      h("span", { style: { flexGrow: row.count, background: row.color } })))
    : h("div", { class: "cat-bar-empty" });

  const tileDist = h("article", { class: "tile tile-l tile-dist" },
    h("div", { class: "tile-head" },
      h("div", {},
        h("span", { class: "tile-eyebrow" }, "知识版图分布"),
        h("h3", { class: "tile-title" }, catRows.length ? `覆盖 ${catRows.length} 个活跃领域` : "等待第一批知识入库")),
      h("div", { class: "btn-row" },
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: openTaxonomyManager }, icon("edit", "ic ic-xs"), "管理分类"))),
    h("div", { class: "cat-viz" }, distribution),
    catRows.length
      ? h("div", { class: "cat-legend" }, catRows.slice(0, 8).map((r) => h("button", {
        class: "cat-pill" + (store.filters.category === r.name ? " on" : ""),
        type: "button",
        onclick: () => setCategoryFilter(store.filters.category === r.name ? "" : r.name, "", { navigate: false }),
      },
        h("span", { class: "tax-dot", style: { background: r.color } }),
        h("span", { class: "cat-pill-name" }, r.name),
        h("span", { class: "cat-pill-val num" }, `${fmtNum(r.count)}`),
        h("span", { class: "cat-pill-pct num" }, `${Math.round((r.count / catSum) * 100)}%`))))
      : h("p", { class: "muted" }, "在上方粘贴链接、拖入本地文档或视频，知枢会自动脱水并归入对应分类。"),
    picks.length ? h("div", { class: "hero-picks" },
      h("div", { class: "hero-subhead" }, h("span", {}, "15 秒优先速读"), h("span", { class: "muted num" }, `${picks.length} 条未读高密`)),
      h("div", { class: "hero-pick-list" }, picks.slice(0, 3).map((rec) => h("button", {
        class: "hero-pick",
        type: "button",
        onclick: () => go("workbench", rec.record_id),
      },
        brandChip(rec.platform, "xs"),
        h("span", { class: "hero-pick-title" }, cleanDisplayTitle(rec)),
        rec.density_score ? h("span", { class: "pill pill-high num" }, `${rec.density_score}`) : null)))) : null);

  const tileWb = h("article", { class: "tile tile-m tile-active" },
    h("div", { class: "tile-head" },
      h("div", {},
        h("span", { class: "tile-eyebrow" }, "落地工作台推进中"),
        h("h3", { class: "tile-title num" }, `${fmtNum(stats.workbench_open || activeTasks.length)} 项课题 · ${fmtNum(stats.steps_done || 0)}/${fmtNum((stats.steps_open || 0) + (stats.steps_done || 0))} 步`)),
      h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: () => go("workbench") }, "进入")),
    activeTasks.length
      ? h("div", { class: "wb-mini-list" }, activeTasks.slice(0, 4).map((rec) => {
        const pr = rec.progress || { steps_total: 0, steps_done: 0, deliverables: 0 };
        const pct = pr.steps_total ? Math.round((pr.steps_done / pr.steps_total) * 100) : 0;
        return h("button", { class: "wb-mini-item", type: "button", onclick: () => go("workbench", rec.record_id) },
          h("div", { class: "wb-mini-top" },
            brandChip(rec.platform, "xs"),
            h("span", { class: "wb-mini-title" }, cleanDisplayTitle(rec)),
            h("span", { class: "muted num" }, pr.steps_total ? `${pr.steps_done}/${pr.steps_total}` : `${pr.deliverables || 0} 产出`)),
          h("div", { class: "prog-bar" }, h("span", { class: "prog-fill", style: { width: `${pct}%` } })));
      }))
      : h("div", { class: "wb-mini-empty" },
        h("p", { class: "muted" }, "还没有推进中的落地课题。点开任意一条高密卡片即可进入 5:5 工作台拆解行动。"),
        h("div", { class: "btn-row" },
          h("button", { class: "btn btn-sm btn-secondary", type: "button", onclick: () => go("secretary") }, icon("calendar", "ic ic-xs"), "群秘书日程"),
          h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: () => go("gtd") }, icon("target", "ic ic-xs"), "待办清单"))));

  const collapsed = lsGet("khub_hero_collapsed", "1") !== "0";
  const toggleBtn = h("button", {
    id: "btn-hero-toggle",
    class: "btn btn-xs btn-ghost hero-toggle-btn",
    type: "button",
    "aria-expanded": String(!collapsed),
    onclick: (e) => {
      const nextCollapsed = box.classList.toggle("hero-collapsed");
      lsSet("khub_hero_collapsed", nextCollapsed ? "1" : "0");
      e.currentTarget.setAttribute("aria-expanded", String(!nextCollapsed));
      e.currentTarget.textContent = nextCollapsed ? "展开状态" : "收起状态";
    },
  }, collapsed ? "展开状态" : "收起状态");
  const status = h("div", { class: "hero-status" },
    h("span", { class: "status-dot", "aria-hidden": "true" }),
    h("strong", { class: "num" }, `${fmtNum(totalMain)} 条馆藏`),
    h("span", { class: "muted num" }, `${fmtNum(unreadCount)} 条待速读 · ${fmtNum(gtdCounts.inbox || 0)} 条待办`),
    toggleBtn);
  box.classList.toggle("hero-collapsed", collapsed);
  mount(box, status, kpiLibrary, kpiUnread, kpiChannels, kpiCloud, tileDist, tileWb);
}

function renderFeedModes() {
  const box = $("#feed-modes");
  if (!box) return;
  mount(box, FEED_MODES.map((m) => h("button", {
    class: "tab" + (store.filters.mode === m.key ? " active" : ""),
    type: "button",
    role: "tab",
    "aria-selected": String(store.filters.mode === m.key),
    onclick: () => {
      store.filters.mode = m.key;
      if (m.key === "vocab") { store.filters.category = ""; store.filters.sub = ""; }
      renderFeedModes();
      renderFeedContext();
      renderTaxTree();
      loadFeed();
    },
  }, m.label)));
}

function renderFeedContext() {
  const box = $("#feed-ctx");
  if (!box) return;
  const f = store.filters;
  const chips = [];
  if (f.category) {
    chips.push(h("span", { class: "chip chip-active" },
      f.sub ? `${f.category} / ${f.sub}` : f.category,
      h("button", { class: "chip-x", type: "button", "aria-label": "清除分类筛选", onclick: () => setCategoryFilter("", "", { navigate: false }) }, icon("x", "ic ic-xs"))));
  }
  if (f.category === entName()) {
    chips.push(h("span", { class: "iso-badge" }, "娱乐降噪隔离区"));
  }
  if (f.mode === "vocab") {
    chips.push(h("span", { class: "iso-badge" }, "词汇专项隔离库"));
  }
  if (store.feed.selected.size > 0) {
    chips.push(h("span", { class: "chip chip-brand num" },
      `已选 ${store.feed.selected.size} 条`,
      h("button", { class: "chip-x", type: "button", "aria-label": "清空已选", onclick: () => { store.feed.selected.clear(); renderFeed(); renderFeedContext(); } }, icon("x", "ic ic-xs"))));
  }
  mount(box, chips);
}

function buildFeedCard(rec, idx) {
  const flds = store.prefs.fields || {};
  const assets = flds.keyframes === false ? [] : recordAssets(rec);
  const extra = rec.extra || {};
  const isRead = !!extra._is_read;
  const isActive = store.feed.active === idx;
  const isSelected = store.feed.selected.has(rec.record_id);
  const tier = rec.density_tier || "unrated";
  const sub = extra.subcategory || "";
  const ent = isEntRecord(rec);
  const isDemo = isDemoRecord(rec);
  const origUrl = safeUrl(rec.source_url);
  const title = cleanDisplayTitle(rec, rec.record_id);
  const _titleNorm = title.trim();
  const conclusion = [
    rec.tldr_one_liner,
    extra && extra.tldr_one_liner,
    rec.one_liner,
    rec.summary,
    (rec.key_points || [])[0],
  ].map((s) => String(s || "").trim()).find((s) => s && s !== _titleNorm) || "";
  const points = (rec.key_points || []).filter((p) => String(p || "").trim() !== conclusion).slice(0, 2);
  const intentText = extractIntentString(rec);
  const dyBadge = douyinSubBadgeText(rec);
  const exactDateLabel = rec.platform === "douyin"
    ? fmtExactDateShort(rec.published_at || extra.published_at || extra.collected_at || rec.created_at || rec.updated_at)
    : fmtTime(rec.updated_at || rec.created_at);

  const card = h("article", {
    class: [
      "card",
      `tier-${tier}`,
      isRead ? "is-read" : "is-unread",
      isActive ? "is-active" : "",
      isSelected ? "is-selected" : "",
      ent ? "is-ent" : "",
    ].filter(Boolean).join(" "),
    dataset: { recordId: rec.record_id, idx: String(idx) },
    onclick: (e) => {
      if (e.target.closest("button, a, input")) return;
      store.feed.active = idx;
      $$("#feed .card.is-active").forEach((el) => el.classList.remove("is-active"));
      card.classList.add("is-active");
    },
  },
    // 1. 溯源行（永远置顶）
    h("div", { class: "card-prov" },
      h("div", { class: "card-prov-left" },
        brandChip(rec.platform, "sm"),
        flds.source_breadcrumb !== false
          ? h("span", { class: "card-crumb", title: breadcrumbText(rec) }, breadcrumbText(rec))
          : h("span", { class: "card-crumb" }, platformName(rec.platform)),
        dyBadge ? h("span", { class: "card-dy-badge" }, dyBadge) : null),
      h("div", { class: "card-prov-right" },
        flds.density_score !== false && rec.density_score != null
          ? h("span", { class: `pill pill-${tier === "high" ? "high" : tier === "medium" ? "med" : tier === "low" ? "low" : "unrated"} num`, title: TIER_LABEL[tier] || tier }, `${rec.density_score}`)
          : null,
        isRead ? h("span", { class: "read-tag" }, "已读") : h("span", { class: "unread-dot", title: "未读" }),
        h("span", { class: "card-time num" }, exactDateLabel))),

    intentText ? h("div", { class: "card-intent-bar" },
      h("span", { class: "card-intent-tag" }, "分享目的"),
      h("span", { class: "card-intent-txt" }, intentText)) : null,

    // 2. 分类胶囊与隔离标识
    flds.category !== false ? h("div", { class: "card-cats" },
      isDemo ? badge("示范卡", "demo", "内置新手体验数据，可随时一键清空") : null,
      h("button", {
        class: "cat-badge" + (ent ? " cat-badge-ent" : ""),
        type: "button",
        title: "点击调整分类归属",
        onclick: () => assignRecordCategory(rec, () => { renderFeed(); renderHero(); }),
      }, icon("tag", "ic ic-xs"), (rec.category || UNCATEGORIZED) + (sub ? ` / ${sub}` : "")),
      ent ? h("span", { class: "iso-badge" }, "娱乐隔离") : null,
      rec.workbench_state && rec.workbench_state !== "none" ? badge(WB_STATE_LABEL[rec.workbench_state] || rec.workbench_state, "wb") : null,
      rec.duration_sec ? h("span", { class: "muted num card-dur" }, fmtSec(rec.duration_sec)) : null) : null,

    // 3. 标题（主角）
    h("h3", { class: "card-title" },
      h("button", { class: "card-title-btn", type: "button", onclick: () => go("workbench", rec.record_id) }, title)),

    // 4. 高亮结论条（第二主角；与标题完全重复时不啰嗦重复显示）
    (conclusion && conclusion.trim() !== title.trim()) ? h("div", { class: "card-quote" }, conclusion) : null,

    // 5. 真实视频关键帧 / 永久图库网格（点击弹出灯箱）
    assets.length ? h("div", { class: "kf-grid", role: "list", "aria-label": "关键帧与配图" },
      assets.slice(0, 6).map((a, ai) => h("button", {
        class: "kf-thumb",
        type: "button",
        role: "listitem",
        title: a.ts_label ? `关键帧 ${a.ts_label}（点击查看大图）` : "点击查看大图",
        onclick: () => openLightbox(rec, ai),
      },
        h("img", { src: a.url, alt: a.caption || `${title} 画面 ${ai + 1}`, loading: "lazy", decoding: "async", referrerpolicy: "no-referrer" }),
        (ai === 5 && assets.length > 6)
          ? h("span", { class: "kf-ts num" }, `+${assets.length - 6} 张`)
          : (a.ts_label ? h("span", { class: "kf-ts num" }, a.ts_label) : null)))) : null,

    // 6. 关键要点（最多 2 条）
    points.length ? h("ul", { class: "card-points" }, points.map((pt) => h("li", {}, pt))) : null,

    // 7. 底部行动栏
    h("div", { class: "card-foot" },
      h("div", { class: "card-foot-main" },
        h("button", { class: "btn btn-sm btn-secondary", type: "button", onclick: () => go("workbench", rec.record_id) }, icon("workbench", "ic ic-xs"), "进入工作台"),
        origUrl && flds.original_link !== false
          ? h("a", { class: "btn btn-sm btn-ghost src-link", href: origUrl, target: "_blank", rel: "noopener noreferrer", title: "在系统默认浏览器中打开原始出处" }, icon("ext", "ic ic-xs"), "原链")
          : null),
      h("div", { class: "card-foot-ops" },
        h("button", {
          class: "icon-btn icon-btn-sm" + (rec.starred ? " is-star" : ""),
          type: "button",
          title: rec.starred ? "取消星标" : "加星标",
          "aria-pressed": String(!!rec.starred),
          onclick: () => toggleRecordStar(rec),
        }, icon("star", "ic ic-sm")),
        h("button", {
          class: "icon-btn icon-btn-sm",
          type: "button",
          title: isRead ? "标为未读" : "标为已读",
          onclick: () => toggleRecordRead(rec, !isRead),
        }, icon(isRead ? "eye-off" : "eye", "ic ic-sm")),
        h("button", {
          class: "icon-btn icon-btn-sm",
          type: "button",
          title: "调整分类归属",
          onclick: () => assignRecordCategory(rec, () => { renderFeed(); renderHero(); }),
        }, icon("tag", "ic ic-sm")),
        h("button", {
          class: "icon-btn icon-btn-sm",
          type: "button",
          title: "重新 AI 脱水精炼",
          onclick: async (e) => {
            if (isLlmUnconfigured()) { promptConfigureLlmOnDemand("重新执行 AI 脱水精炼"); return; }
            const r = await run(e.currentTarget, () => api("/api/record/rehydrate", { body: { record_id: rec.record_id }, timeout: 120000 }), { ok: "已重新完成 AI 脱水" });
            if (r) loadFeed();
          },
        }, icon("spark", "ic ic-sm")),
        tier === "low" ? h("button", {
          class: "icon-btn icon-btn-sm",
          type: "button",
          title: "从低密区捞回精选",
          onclick: async (e) => {
            const r = await run(e.currentTarget, () => api("/api/record/rescue", { body: { record_id: rec.record_id } }), { ok: "已捞回精选区" });
            if (r) loadOverview({ quiet: true });
          },
        }, icon("arrow-up", "ic ic-sm")) : null,
        h("button", {
          class: "icon-btn icon-btn-sm icon-ban-btn",
          type: "button",
          title: "剔除且不再收录",
          "aria-label": "剔除且不再收录",
          onclick: () => blockRecordPermanent(rec, { sourceEl: card }),
        }, icon("ban", "ic ic-sm")),
        h("button", {
          class: "icon-btn icon-btn-sm danger",
          type: "button",
          title: "删除记录",
          onclick: async () => {
            const ok = await confirmDialog({ title: "删除这条知识记录？", message: `将从本地知识库永久移除「${title}」，关联步骤与交付物也会一并清理。`, confirmLabel: "确认删除", danger: true });
            if (!ok) return;
            try {
              await api("/api/record/delete", { body: { record_id: rec.record_id } });
              toastOk("已删除记录");
              store.feed.raw = store.feed.raw.filter((x) => x.record_id !== rec.record_id);
              store.feed.selected.delete(rec.record_id);
              if (isDemo && store.summary && typeof store.summary.demo_count === "number") {
                store.summary.demo_count = Math.max(0, store.summary.demo_count - 1);
              }
              applyFeedClientFilters();
              renderDemoTourBar();
              loadTaxonomy();
              pollSummary();
            } catch (e) { toastError(e); }
          },
        }, icon("trash", "ic ic-sm")))));
  return card;
}

function applyFeedClientFilters() {
  const f = store.filters;
  let items = store.feed.raw.slice();
  if (f.sub) {
    items = items.filter((r) => ((r.extra || {}).subcategory || "") === f.sub);
  }
  if (!store.showEnt && f.category !== entName()) {
    items = items.filter((r) => !isEntRecord(r));
  }
  const v21 = store.v21;
  if (v21.activePlatform === "douyin") {
    if (v21.activeSubChannel && v21.activeSubChannel !== "all") {
      items = items.filter((r) => detectDouyinSubChannel(r) === v21.activeSubChannel);
    }
    if (v21.activeSubChannel === "douyin_dm" && v21.activeContact && v21.activeContact !== "all") {
      items = items.filter((r) => (extractDmContact(r) || "未注明联系人") === v21.activeContact);
    }
    items.sort((a, b) => {
      const ta = parseRecordDateMs(a);
      const tb = parseRecordDateMs(b);
      return v21.sortOrder === "asc" ? ta - tb : tb - ta;
    });
  }
  store.feed.items = items;
  if (store.feed.active >= items.length) store.feed.active = items.length ? 0 : -1;
  renderFeed();
}

function renderFeed() {
  const box = $("#feed");
  if (!box) return;
  const cntEl = $("#feed-count");
  if (store.feed.loading && !store.feed.loadedOnce) {
    if (cntEl) cntEl.textContent = "加载中…";
    if (store.feed.showSkeleton) mount(box, feedSkeletonCards(3));
    return;
  }
  if (store.feed.error) {
    if (cntEl) cntEl.textContent = "";
    mount(box, errorState(store.feed.error, () => loadFeed(), "知识流加载失败"));
    return;
  }
  const items = store.feed.items || [];
  if (cntEl) cntEl.textContent = `${fmtNum(items.length)} 条${store.feed.more ? "+" : ""}`;
  if (!items.length) {
    const hasFilter = !!(store.filters.category || store.filters.q || store.filters.platform !== "all" || store.filters.ctype !== "all" || store.filters.mode !== "curated");
    mount(box, emptyState({
      art: "feed",
      title: hasFilter ? "当前筛选条件下没有匹配记录" : "知识库还是空的",
      desc: hasFilter ? "可以放宽筛选条件、切换顶部分档，或清空关键词后再看。" : "把视频链接、公众号文章或本地文档粘贴/拖到上方，几秒钟就能得到第一张脱水卡片；也可以随时恢复内置示范卡继续体验。",
      action: hasFilter
        ? { label: "重置筛选条件", icon: "refresh", onClick: resetFeedFilters }
        : { label: "投递第一条内容", icon: "plus", onClick: openCaptureDialog },
      secondary: hasFilter ? undefined : { label: "重新载入 3 张示范卡", onClick: () => restoreDemoRecords() },
    }));
    return;
  }
  const nodes = items.map((rec, i) => buildFeedCard(rec, i));
  if (store.feed.more) {
    const moreBtn = h("button", {
      class: "btn btn-secondary",
      type: "button",
      onclick: (e) => loadFeed({ append: true, btn: e.currentTarget }),
    }, "正在准备加载更多…");
    const sentinel = h("div", { class: "feed-more", dataset: { autoMore: "1" } }, moreBtn);
    nodes.push(sentinel);
    if (typeof IntersectionObserver !== "undefined") {
      if (store.feed._io) { try { store.feed._io.disconnect(); } catch (_) {} }
      const io = new IntersectionObserver((entries) => {
        if (entries.some((en) => en.isIntersecting) && store.feed.more && !store.feed.loading) {
          io.disconnect();
          loadFeed({ append: true });
        }
      }, { rootMargin: "260px 0px" });
      store.feed._io = io;
      requestAnimationFrame(() => { if (sentinel.isConnected) io.observe(sentinel); });
    }
  }
  mount(box, nodes);
}

function resetFeedFilters() {
  store.filters = { category: "", sub: "", mode: "curated", platform: "all", ctype: "all", q: "" };
  store.v21.activePlatform = "all";
  store.v21.activeSubChannel = "all";
  store.v21.activeContact = "all";
  const p = $("#feed-platform"), c = $("#feed-ctype"), q = $("#feed-q");
  if (p) p.value = "all";
  if (c) c.value = "all";
  if (q) q.value = "";
  renderTaxTree();
  renderFeedModes();
  renderFeedContext();
  renderOverviewV21();
  loadFeed();
}

function renderNoiseDrawer() {
  const box = $("#noise");
  if (!box) return;
  const low = (store.hero.briefing && store.hero.briefing.folded_low) || [];
  if (!low.length) { clear(box); return; }
  mount(box, h("details", { class: "noise-box" },
    h("summary", { class: "noise-sum" },
      icon("archive", "ic ic-sm"),
      h("span", {}, `已自动折叠 ${fmtNum(low.length)} 条低密度 / 水文内容`),
      h("span", { class: "muted" }, "点击展开抽查，误判可一键捞回")),
    h("div", { class: "noise-list" }, low.map((rec) => h("div", { class: "noise-row" },
      brandChip(rec.platform, "xs"),
      h("div", { class: "noise-main" },
        h("div", { class: "noise-title" }, cleanDisplayTitle(rec)),
        h("div", { class: "muted noise-reason" }, rec.noise_reason || `信息密度 ${rec.density_score || 0} 分`)),
      h("button", {
        class: "btn btn-xs btn-secondary",
        type: "button",
        onclick: async (e) => {
          const r = await run(e.currentTarget, () => api("/api/record/rescue", { body: { record_id: rec.record_id } }), { ok: "已捞回精选知识流" });
          if (r) loadOverview({ quiet: true });
        },
      }, "捞回精选"))))));
}

async function loadFeed({ append = false, btn = null } = {}) {
  const f = store.filters;
  const pageSize = store.prefs.pageSize || 30;
  const offset = append ? store.feed.offset : 0;
  const params = { limit: pageSize, offset };
  if (f.mode === "vocab") {
    params.vocab_mode = "only";
  } else {
    params.vocab_mode = "exclude";
    if (f.mode === "curated") params.exclude_low = "1";
    else if (["high", "medium", "low", "unrated"].includes(f.mode)) params.tier = f.mode;
  }
  if (f.category) params.category = f.category;
  if (f.platform && f.platform !== "all") {
    if (f.platform.startsWith("src:")) params.source = f.platform.slice(4);
    else params.platform = f.platform;
  }
  if (f.ctype && f.ctype !== "all") params.content_type = f.ctype;
  if (f.q) params.q = f.q;

  store.feed.loading = true;
  store.feed.error = null;
  if (!append && !store.feed.loadedOnce) {
    // 首屏零延迟立刻铺设轻量骨架卡片，彻底消灭白屏闪烁
    store.feed.showSkeleton = true;
    renderFeed();
  } else {
    store.feed.showSkeleton = false;
  }
  try {
    const fetcher = () => api("/api/records" + qs(params));
    const res = btn ? await run(btn, fetcher, { retry: false }) : await fetcher();
    if (!res) return;
    const rows = res.items || [];
    indexRecords(rows);
    store.feed.raw = append ? store.feed.raw.concat(rows) : rows;
    store.feed.offset = offset + rows.length;
    store.feed.more = rows.length >= pageSize;
    store.feed.loadedOnce = true;
  } catch (e) {
    store.feed.error = e;
  } finally {
    store.feed.showSkeleton = false;
    store.feed.loading = false;
    applyFeedClientFilters();
    renderDemoTourBar();
    if (store.view === "overview") renderOverviewV21();
  }
}

async function loadOverview({ quiet = false } = {}) {
  if (!quiet) {
    renderFeedModes();
    renderFeedContext();
    renderDemoTourBar();
    if (!store.hero.briefing && !store.summary) renderHeroSkeleton();
  }
  // 第一梯队：首屏核心数据（/api/records、/api/summary、/api/briefing）并行发起、谁先到达谁先上屏
  const feedTask = loadFeed();
  const summaryTask = pollSummary();
  const briefTask = api("/api/briefing")
    .then((b) => {
      store.hero.briefing = b;
      indexRecords(b.picks);
      indexRecords(b.active_tasks);
      renderDemoTourBar();
      renderAlerts(b.alerts);
      renderNoiseDrawer();
      renderHero();
      renderOverviewV21();
    })
    .catch(() => {});
  const partTask = loadPartitionPool();
  const blockedTask = refreshBlockedList({ silent: true });
  await Promise.allSettled([feedTask, summaryTask, briefTask, partTask, blockedTask]);
  // 第二梯队：次要角标与状态接口（triage / gtd / cloud / taxonomy）非阻塞静默刷新
  scheduleSecondaryRefresh({ delay: 60 });
}

function bindSafeSubmitKey(inputEl, shouldSubmitFn, onSubmitFn) {
  let composing = false;
  let lastCompEnd = 0;
  inputEl.addEventListener("compositionstart", () => { composing = true; });
  inputEl.addEventListener("compositionend", () => { composing = false; lastCompEnd = Date.now(); });
  inputEl.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    if (composing || e.isComposing || e.keyCode === 229 || Date.now() - lastCompEnd < 500) {
      lastCompEnd = 0;
      e.preventDefault();
      e.stopPropagation();
      return;
    }
    if (shouldSubmitFn(e)) {
      e.preventDefault();
      if (!e.repeat) onSubmitFn();
    }
  });
}

function initQuickIngest() {
  const form = $("#qi-form");
  const input = $("#qi-input");
  const fileIn = $("#qi-file");
  const submitBtn = $("#qi-submit");
  if (!form || !input) return;

  const autoGrow = () => {
    input.style.height = "auto";
    input.style.height = `${clamp(input.scrollHeight, 38, 160)}px`;
  };
  input.addEventListener("input", autoGrow);
  bindSafeSubmitKey(input, (e) => e.ctrlKey || e.metaKey, () => {
    if (!submitBtn.disabled) form.requestSubmit();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const raw = input.value.trim();
    if (!raw) { toastInfo("请先粘贴链接、分享口令或通知内容。"); input.focus(); return; }
    const res = await run(submitBtn, () => api("/api/ingest", { body: { input: raw, source: "ui" }, timeout: 60000 }));
    if (!res) return;
    input.value = "";
    autoGrow();
    handleIngestFeedback(res);
  });

  if (fileIn) {
    fileIn.addEventListener("change", async () => {
      const files = Array.from(fileIn.files || []);
      fileIn.value = "";
      if (files.length) await uploadFiles(files);
    });
  }

  // 初始化来源与体裁下拉
  const pSel = $("#feed-platform");
  if (pSel && !pSel.options.length) {
    SOURCE_OPTIONS.forEach(([val, lbl]) => pSel.appendChild(h("option", { value: val }, lbl)));
    pSel.addEventListener("change", () => { store.filters.platform = pSel.value; loadFeed(); });
  }
  const cSel = $("#feed-ctype");
  if (cSel && !cSel.options.length) {
    CTYPE_OPTIONS.forEach(([val, lbl]) => cSel.appendChild(h("option", { value: val }, lbl)));
    cSel.addEventListener("change", () => { store.filters.ctype = cSel.value; loadFeed(); });
  }
  const qIn = $("#feed-q");
  if (qIn) {
    const onSearch = debounce(() => { store.filters.q = qIn.value.trim(); loadFeed(); }, 280);
    qIn.addEventListener("input", onSearch);
  }
}

function handleIngestFeedback(res) {
  if (res.queued) {
    toastOk(`已收下并入队（#${res.job_id}），后台正在抓取与 AI 脱水。`, {
      action: { label: "看队列", onClick: () => go("channels") },
    });
  } else {
    const r = res.result || {};
    if (r.track === "notice") {
      toastOk("已识别为群通知，并自动生成带原文依据的截止待办。", { action: { label: "看待办", onClick: () => go("gtd") } });
    } else if (r.track === "xianyu") {
      toastOk("已创建闲鱼好价监控，价格命中会自动提醒。", { action: { label: "看监控", onClick: () => go("gtd", "xianyu") } });
    } else {
      toastOk("内容已收录完成。");
    }
    if (store.view === "overview") loadOverview({ quiet: true });
  }
  pollSummary();
  pollBadges();
}

function readFileBase64(file) {
  return new Promise((resolve, reject) => {
    const fr = new FileReader();
    fr.onload = () => {
      const s = String(fr.result || "");
      const idx = s.indexOf(",");
      resolve(idx >= 0 ? s.slice(idx + 1) : s);
    };
    fr.onerror = () => reject(new Error(`读取文件「${file.name}」失败`));
    fr.readAsDataURL(file);
  });
}

async function uploadFiles(files) {
  let okCount = 0;
  for (const f of files) {
    if (f.size > 40 * 1024 * 1024) {
      toast(`「${f.name}」超过 40 MB，建议直接放入本地投递箱文件夹（data/inbox）。`, { type: "err" });
      continue;
    }
    try {
      const b64 = await readFileBase64(f);
      await api("/api/upload", { body: { filename: f.name, data_base64: b64 }, timeout: 90000 });
      okCount++;
    } catch (e) { toastError(e); }
  }
  if (okCount > 0) {
    toastOk(`已接收 ${okCount} 个文件，后台正在自动转写与脱水。`, { action: { label: "看队列", onClick: () => go("channels") } });
    pollSummary();
  }
}

function initDropZone() {
  const overlay = $("#drop-overlay");
  if (!overlay) return;
  let depth = 0;
  window.addEventListener("dragenter", (e) => {
    if (!e.dataTransfer || !Array.from(e.dataTransfer.types || []).includes("Files")) return;
    e.preventDefault();
    depth++;
    overlay.hidden = false;
  });
  window.addEventListener("dragover", (e) => {
    if (!overlay.hidden) e.preventDefault();
  });
  window.addEventListener("dragleave", (e) => {
    if (!overlay.hidden) {
      depth = Math.max(0, depth - 1);
      if (depth === 0) overlay.hidden = true;
    }
  });
  window.addEventListener("drop", (e) => {
    if (!overlay.hidden) {
      e.preventDefault();
      depth = 0;
      overlay.hidden = true;
      const files = Array.from((e.dataTransfer && e.dataTransfer.files) || []);
      if (files.length) uploadFiles(files);
    }
  });
}

ENTER.overview = () => loadOverview();

/* ============================== 9. 关键帧灯箱 ============================== */
const lbState = { rec: null, frames: [], index: 0, scale: 1, tx: 0, ty: 0, rot: 0, dragging: false };

function applyLightboxTransform() {
  const img = $("#lb-img");
  if (!img) return;
  img.style.transform = `translate3d(${lbState.tx}px, ${lbState.ty}px, 0) scale(${lbState.scale}) rotate(${lbState.rot}deg)`;
  img.classList.toggle("is-pannable", lbState.scale > 1.02);
  img.classList.toggle("is-dragging", !!lbState.dragging);
  const readout = $("#lb-zoom-readout");
  if (readout) readout.textContent = `${Math.round(lbState.scale * 100)}%`;
}

function resetLightboxView() {
  lbState.scale = 1;
  lbState.tx = 0;
  lbState.ty = 0;
  lbState.rot = 0;
  lbState.dragging = false;
  applyLightboxTransform();
}

function zoomLightboxTo(nextScale, pivotX = null, pivotY = null) {
  const clamped = clamp(Number(nextScale) || 1, 0.25, 6);
  const prev = lbState.scale || 1;
  if (clamped <= 1.01) {
    lbState.scale = clamped;
    lbState.tx = 0;
    lbState.ty = 0;
  } else if (pivotX != null && pivotY != null) {
    const cx = window.innerWidth / 2;
    const cy = window.innerHeight / 2;
    const dx = pivotX - cx - lbState.tx;
    const dy = pivotY - cy - lbState.ty;
    const ratio = clamped / prev;
    lbState.tx -= dx * (ratio - 1);
    lbState.ty -= dy * (ratio - 1);
    lbState.scale = clamped;
  } else {
    lbState.scale = clamped;
  }
  applyLightboxTransform();
}

function toggleLightboxOneToOne() {
  const img = $("#lb-img");
  if (!img) return;
  if (Math.abs(lbState.scale - 1) > 0.08) {
    resetLightboxView();
    return;
  }
  const rect = img.getBoundingClientRect();
  const natRatio = (img.naturalWidth && rect.width > 10) ? (img.naturalWidth / rect.width) : 2;
  const target = clamp(Math.max(1.8, natRatio), 1.6, 3.2);
  zoomLightboxTo(target);
}

function renderLightbox() {
  const f = lbState.frames[lbState.index];
  if (!f) return;
  const rec = lbState.rec || {};
  const title = cleanDisplayTitle(rec);
  $("#lb-title").textContent = `${title} · ${lbState.index + 1} / ${lbState.frames.length}`;
  const img = $("#lb-img");
  img.src = f.url;
  img.alt = f.caption || `${title} 画面 ${lbState.index + 1}`;
  img.title = "滚轮缩放 · 拖动平移 · 双击切换 1:1 / 适应窗口";
  applyLightboxTransform();

  const tsUrl = buildTimestampUrl(rec.source_url, f.ts);
  const metas = [];
  metas.push(
    h("button", { class: "lb-tool-btn", type: "button", title: "缩小 (-)", onclick: () => zoomLightboxTo(lbState.scale * 0.8) }, "−"),
    h("span", { id: "lb-zoom-readout", class: "lb-zoom-readout" }, `${Math.round(lbState.scale * 100)}%`),
    h("button", { class: "lb-tool-btn", type: "button", title: "放大 (+)", onclick: () => zoomLightboxTo(lbState.scale * 1.25) }, "+"),
    h("span", { class: "lb-sep", "aria-hidden": "true" }),
    h("button", { class: "lb-tool-btn", type: "button", title: "适应窗口 (0)", onclick: () => resetLightboxView() }, "适应"),
    h("button", { class: "lb-tool-btn", type: "button", title: "1:1 / 清晰放大 (1 或双击)", onclick: () => toggleLightboxOneToOne() }, "1:1"),
    h("button", { class: "lb-tool-btn", type: "button", title: "顺时针旋转 90° (R)", onclick: () => { lbState.rot = (lbState.rot + 90) % 360; applyLightboxTransform(); } }, "旋转")
  );
  if (f.ts_label) {
    metas.push(h("span", { class: "lb-sep", "aria-hidden": "true" }));
    metas.push(h("span", { class: "chip num" }, f.ts_label));
  }
  mount($("#lb-meta"), metas);

  mount($("#lb-links"),
    tsUrl ? h("span", { class: "lb-sep", "aria-hidden": "true" }) : null,
    tsUrl ? h("a", { class: "lb-tool-btn is-primary src-link", href: tsUrl, target: "_blank", rel: "noopener noreferrer" }, icon("ext", "ic ic-xs"), f.ts_label ? `从 ${f.ts_label} 看原片` : "原出处") : null,
    tsUrl ? h("button", { class: "lb-tool-btn", type: "button", onclick: async () => { if (await copyText(tsUrl)) toastOk("已复制链接"); } }, icon("copy", "ic ic-xs"), "复制") : null);

  $("#lb-prev").disabled = lbState.frames.length <= 1;
  $("#lb-next").disabled = lbState.frames.length <= 1;

  // 多图时渲染底部悬浮胶片缩略图条（果核看图同款快跳体验）
  const dlg = $("#dlg-lightbox");
  if (dlg) {
    dlg.classList.toggle("is-single", lbState.frames.length <= 1);
    let strip = $("#lb-filmstrip", dlg);
    if (!strip) {
      strip = h("div", { id: "lb-filmstrip", class: "lb-filmstrip", role: "tablist", "aria-label": "缩略图快跳" });
      const lbBox = $(".lb", dlg) || dlg;
      lbBox.appendChild(strip);
    }
    if (lbState.frames.length > 1) {
      strip.hidden = false;
      mount(strip, lbState.frames.map((item, idx) => h("button", {
        class: "lb-thumb-btn" + (idx === lbState.index ? " is-active" : ""),
        type: "button",
        title: `第 ${idx + 1} 张`,
        onclick: () => {
          if (lbState.index === idx) return;
          lbState.index = idx;
          resetLightboxView();
          renderLightbox();
        },
      }, h("img", { src: item.url, alt: `缩略图 ${idx + 1}`, loading: "lazy", decoding: "async" }))));
      const activeThumb = $(".lb-thumb-btn.is-active", strip);
      if (activeThumb && activeThumb.scrollIntoView) {
        activeThumb.scrollIntoView({ behavior: "smooth", inline: "center", block: "nearest" });
      }
    } else {
      strip.hidden = true;
      clear(strip);
    }
  }
}

function openLightbox(rec, index = 0) {
  const frames = recordAssets(rec);
  if (!frames.length) return;
  const dlg = $("#dlg-lightbox");
  if (!dlg) return;
  dlg.classList.add("kf-lightbox");
  lbState.rec = rec;
  lbState.frames = frames;
  lbState.index = clamp(index, 0, frames.length - 1);
  resetLightboxView();
  renderLightbox();
  openDialog(dlg);
}

function initLightbox() {
  const dlg = $("#dlg-lightbox");
  if (!dlg) return;
  dlg.classList.add("kf-lightbox");
  const img = $("#lb-img");
  const stage = $(".lb-stage", dlg);
  $("#lb-close").addEventListener("click", () => dlg.close());

  // 果核看图体验：滚轮以指针为中心丝滑缩放
  dlg.addEventListener("wheel", (e) => {
    if (!dlg.open) return;
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.18 : 0.85;
    zoomLightboxTo(lbState.scale * factor, e.clientX, e.clientY);
  }, { passive: false });

  // 双击图片在「适应窗口」与「清晰 1:1 放大」间切换
  if (img) {
    img.addEventListener("dblclick", (e) => {
      e.preventDefault();
      e.stopPropagation();
      toggleLightboxOneToOne();
    });
    // 左键按住拖拽平移
    let startX = 0, startY = 0, baseTx = 0, baseTy = 0;
    img.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || lbState.scale <= 1.02) return;
      e.preventDefault();
      lbState.dragging = true;
      startX = e.clientX;
      startY = e.clientY;
      baseTx = lbState.tx;
      baseTy = lbState.ty;
      try { img.setPointerCapture(e.pointerId); } catch (_) {}
      applyLightboxTransform();
    });
    img.addEventListener("pointermove", (e) => {
      if (!lbState.dragging) return;
      lbState.tx = baseTx + (e.clientX - startX);
      lbState.ty = baseTy + (e.clientY - startY);
      applyLightboxTransform();
    });
    const endDrag = (e) => {
      if (!lbState.dragging) return;
      lbState.dragging = false;
      try { if (e && e.pointerId != null) img.releasePointerCapture(e.pointerId); } catch (_) {}
      applyLightboxTransform();
    };
    img.addEventListener("pointerup", endDrag);
    img.addEventListener("pointercancel", endDrag);
  }

  // 点击图片之外的空白幕布直接关闭
  if (stage) {
    stage.addEventListener("click", (e) => {
      if (e.target === stage || (e.target && e.target.classList && e.target.classList.contains("lb-fig"))) {
        dlg.close();
      }
    });
  }

  $("#lb-prev").addEventListener("click", () => {
    if (lbState.frames.length <= 1) return;
    lbState.index = (lbState.index - 1 + lbState.frames.length) % lbState.frames.length;
    resetLightboxView();
    renderLightbox();
  });
  $("#lb-next").addEventListener("click", () => {
    if (lbState.frames.length <= 1) return;
    lbState.index = (lbState.index + 1) % lbState.frames.length;
    resetLightboxView();
    renderLightbox();
  });
  dlg.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") { e.preventDefault(); $("#lb-prev").click(); }
    else if (e.key === "ArrowRight") { e.preventDefault(); $("#lb-next").click(); }
    else if (e.key === "+" || e.key === "=") { e.preventDefault(); zoomLightboxTo(lbState.scale * 1.25); }
    else if (e.key === "-" || e.key === "_") { e.preventDefault(); zoomLightboxTo(lbState.scale * 0.8); }
    else if (e.key === "0") { e.preventDefault(); resetLightboxView(); }
    else if (e.key === "1") { e.preventDefault(); toggleLightboxOneToOne(); }
    else if (e.key === "r" || e.key === "R") { e.preventDefault(); lbState.rot = (lbState.rot + 90) % 360; applyLightboxTransform(); }
    else if (e.key === "Escape") { e.preventDefault(); dlg.close(); }
  });
}

/* ============================== 10. 落地工作台（5:5 AI 画布） ============================== */
function syncWorkbenchBackAnchor(show) {
  const view = $("#view-workbench");
  const head = $("#view-workbench .view-head");
  if (!view || !head) return;
  let navRow = $("#wb-nav-row", view);
  if (!show) {
    if (navRow) navRow.hidden = true;
    return;
  }
  if (!navRow) {
    navRow = h("div", { id: "wb-nav-row", class: "wb-nav-row" },
      h("button", {
        id: "wb-back-btn",
        class: "btn btn-secondary wb-back-anchor",
        type: "button",
        title: "返回工作台记录列表",
        onclick: () => { store.wb.id = ""; store.wb.data = null; go("workbench"); },
      }, icon("arrow-left", "ic ic-sm"), "切换记录 / 返回列表"),
      h("button", {
        class: "btn btn-ghost wb-back-home",
        type: "button",
        title: "回到知识总览",
        onclick: () => go("overview"),
      }, "返回知识总览"));
    view.insertBefore(navRow, head);
  }
  navRow.hidden = false;
}

function getSecretarySuggestions(rec, data) {
  const ex = isObj(rec && rec.extra) ? rec.extra : {};
  const rawList = (rec && rec.secretary_suggestions)
    || ex.secretary_suggestions
    || (data && data.secretary_suggestions);
  if (Array.isArray(rawList) && rawList.length) {
    const normalized = rawList
      .map((item) => {
        if (typeof item === "string") {
          const text = item.trim();
          return text ? { label: text, prompt: text } : null;
        }
        if (isObj(item)) {
          const label = String(item.label || item.title || item.text || item.prompt || "").trim();
          const prompt = String(item.prompt || item.question || item.text || label).trim();
          return label ? { label, prompt } : null;
        }
        return null;
      })
      .filter(Boolean)
      .slice(0, 4);
    if (normalized.length) return normalized;
  }

  const hay = [
    rec && rec.content_type,
    rec && rec.category,
    rec && rec.title,
    rec && rec.short_title,
    rec && rec.summary,
    Array.isArray(rec && rec.tags) ? rec.tags.join(" ") : "",
  ].filter(Boolean).join(" ").toLowerCase();

  if (/(影视|电影|剧集|短剧|动漫|番剧|故事|剧情|剪辑|配乐|bgm|纪录片|解说|影评)/.test(hay)) {
    return [
      { label: "人性道理", prompt: "这段内容背后折射了什么人性道理或现实共鸣？" },
      { label: "画面与 BGM", prompt: "拆解它的画面构图、剪辑节奏与 BGM 情绪设计。" },
      { label: "值得收藏的细节", prompt: "有哪些容易错过、值得二刷或收藏的台词和细节？" },
      { label: "同类推荐", prompt: "按相同气质推荐 2–3 部高分同类作品，并说明看点。" },
    ];
  }
  if ((rec && rec.content_type === "tool_project") || /(github|开源|repo|项目|工具|框架|sdk|插件|cli|mcp|模型|软件|部署)/.test(hay)) {
    return [
      { label: "适不适合我", prompt: "这个工具/项目适不适合我日常使用？有哪些前提条件？" },
      { label: "怎么最快试跑", prompt: "给我一套 5 分钟最小试跑步骤，尽量少踩坑。" },
      { label: "风险与替代方案", prompt: "实际落地有哪些隐藏风险、依赖门槛，以及更稳妥的替代方案？" },
      { label: "社区与长期维护", prompt: "帮我核实一下这个项目的维护活跃度和社区真实口碑。" },
    ];
  }
  if ((rec && rec.content_type === "tutorial_method") || /(教程|实操|指南|步骤|怎么|方法|上手|攻略|清单|配置|sop)/.test(hay)) {
    return [
      { label: "10 分钟清单", prompt: "帮我浓缩成一份 10 分钟就能照着做完的极简清单。" },
      { label: "最容易卡在哪", prompt: "新手照着操作最容易卡在哪一步？怎么提前规避？" },
      { label: "精简提速版", prompt: "如果时间紧张，哪几步可以省掉而不影响核心效果？" },
      { label: "前置准备", prompt: "开始前需要准备哪些工具、账号或环境？" },
    ];
  }
  return [
    { label: "三句话讲透", prompt: "用三句大白话讲清这条内容最核心的价值是什么。" },
    { label: "对我有什么用", prompt: "结合实际工作和生活场景，这件事对我具体有什么用？" },
    { label: "前提与边界", prompt: "它的观点成立需要什么前提？哪些场景下可能不适用？" },
    { label: "立刻能做一步", prompt: "如果我现在就想行动，最值得先做的一小步是什么？" },
  ];
}

async function loadWorkbench(recordId) {
  const rid = recordId || store.wb.id || "";
  if (!rid) {
    store.wb.id = "";
    store.wb.data = null;
    syncWorkbenchBackAnchor(false);
    clear($("#wb-head-actions"));
    await renderWorkbenchPicker();
    return;
  }
  store.wb.id = rid;
  store.wb.loading = true;
  store.wb.showSkeleton = false;
  store.wb.error = null;
  syncWorkbenchBackAnchor(true);
  const skelTimer = setTimeout(() => {
    if (store.wb.loading && !store.wb.data) {
      store.wb.showSkeleton = true;
      renderWorkbench();
    }
  }, 250);
  try {
    const data = await api("/api/record" + qs({ id: rid }));
    store.wb.data = data;
    store.wb.delivIdx = 0;
    if (data.record) indexRecords([data.record]);
  } catch (e) {
    store.wb.error = e;
  } finally {
    clearTimeout(skelTimer);
    store.wb.showSkeleton = false;
    store.wb.loading = false;
    renderWorkbench();
  }
}

async function renderWorkbenchPicker() {
  const root = $("#wb-root");
  if (!root) return;
  const skel = scheduleSkeleton(root, 4);
  try {
    const [kb, recent] = await Promise.all([
      api("/api/kanban"),
      api("/api/records?exclude_low=1&limit=12"),
    ]);
    skel.cancel();
    const active = [].concat(kb.active || [], kb.inbox || []);
    const seen = new Set(active.map((r) => r.record_id));
    const more = (recent.items || []).filter((r) => !seen.has(r.record_id));
    indexRecords(active.concat(more));

    if (!active.length && !more.length) {
      mount(root, emptyState({
        art: "workbench",
        title: "还没有可进入工作台的记录",
        desc: "先投递一条教程、工具测评或深度观点，知枢脱水后即可在这里 5:5 对照原稿与 AI 协作拆解。",
        action: { label: "投递一条新内容", icon: "plus", onClick: openCaptureDialog },
        secondary: { label: "回到知识总览", onClick: () => go("overview") },
      }));
      return;
    }

    const pickCard = (rec) => {
      const pr = rec.progress || { steps_total: 0, steps_done: 0, deliverables: 0 };
      return h("button", { class: "wb-pick-card", type: "button", onclick: () => go("workbench", rec.record_id) },
        h("div", { class: "wb-pick-top" },
          brandChip(rec.platform, "xs"),
          h("span", { class: "muted" }, rec.category || UNCATEGORIZED),
          rec.workbench_state && rec.workbench_state !== "none" ? badge(WB_STATE_LABEL[rec.workbench_state], "wb") : null,
          h("span", { class: "pill pill-high num" }, `${rec.density_score || 0}`)),
        h("strong", { class: "wb-pick-title" }, cleanDisplayTitle(rec)),
        rec.one_liner ? h("p", { class: "wb-pick-sub" }, rec.one_liner) : null,
        h("div", { class: "wb-pick-foot muted num" },
          h("span", {}, `步骤 ${pr.steps_done || 0}/${pr.steps_total || 0}`),
          h("span", {}, `产出 ${pr.deliverables || 0} 份`),
          h("span", {}, fmtTime(rec.updated_at))));
    };

    mount(root, h("div", { class: "wb-picker" },
      active.length ? h("section", { class: "wb-pick-sec" },
        h("h3", { class: "section-sub" }, `推进中与待深挖（${active.length}）`),
        h("div", { class: "wb-pick-grid" }, active.slice(0, 8).map(pickCard))) : null,
      more.length ? h("section", { class: "wb-pick-sec" },
        h("h3", { class: "section-sub" }, "近期高密精选 · 随选随练"),
        h("div", { class: "wb-pick-grid" }, more.slice(0, 8).map(pickCard))) : null));
  } catch (e) {
    skel.cancel();
    mount(root, errorState(e, () => renderWorkbenchPicker(), "无法读取工作台候选记录"));
  }
}

function renderWorkbench() {
  const root = $("#wb-root");
  const headAct = $("#wb-head-actions");
  if (!root || !headAct) return;
  if (store.wb.loading && !store.wb.data) {
    if (store.wb.showSkeleton) mount(root, skeletonCards(2));
    return;
  }
  if (store.wb.error) {
    clear(headAct);
    mount(root, errorState(store.wb.error, () => loadWorkbench(store.wb.id), "记录加载失败"));
    return;
  }
  const data = store.wb.data;
  if (!data || !data.record) return;
  const rec = data.record;
  const steps = data.steps || [];
  const delivs = data.deliverables || [];
  const chats = data.discussions || [];
  const related = data.related_kb || [];
  const assets = recordAssets(rec);
  const origUrl = safeUrl(rec.source_url);
  const note = (rec.extra && rec.extra.note) || {};

  // 左侧主标题旁显眼锚点「← 切换记录」
  syncWorkbenchBackAnchor(true);

  // 顶部操作栏
  const stateSel = h("select", {
    class: "select",
    "aria-label": "工作台状态",
    onchange: (e) => {
      updateRecordWorkbenchState(rec, e.target.value, { onUpdate: () => renderWorkbench() });
    },
  }, Object.entries(WB_STATE_LABEL).map(([k, lbl]) => h("option", { value: k, selected: rec.workbench_state === k }, lbl)));

  mount(headAct,
    stateSel,
    h("button", {
      class: "btn btn-sm btn-ghost",
      type: "button",
      onclick: () => assignRecordCategory(rec, () => renderWorkbench()),
    }, icon("tag", "ic ic-xs"), rec.category || UNCATEGORIZED),
    h("button", {
      class: "btn btn-sm btn-secondary",
      type: "button",
      title: "把当前记录或拆解出的步骤转入 Mindwtr GTD",
      onclick: async (e) => {
        const asProj = steps.length > 0;
        const r = await run(e.currentTarget, () => api("/api/gtd/from_record", { body: { record_id: rec.record_id, as_project: asProj, mode: "sequential" } }), {
          ok: (res) => asProj ? `已转为 GTD 串行项目（${res.tasks_created || 0} 步）` : "已推入 GTD 收集箱",
        });
        if (r) pollBadges();
      },
    }, icon("target", "ic ic-xs"), steps.length ? "步骤转 GTD 项目" : "送入 GTD"),
    h("button", {
      class: "btn btn-sm btn-ghost",
      type: "button",
      onclick: async (e) => {
        if (isLlmUnconfigured()) { promptConfigureLlmOnDemand("重新执行 AI 脱水精炼"); return; }
        const r = await run(e.currentTarget, () => api("/api/record/rehydrate", { body: { record_id: rec.record_id }, timeout: 120000 }), { ok: "已重新完成 AI 脱水" });
        if (r) loadWorkbench(rec.record_id);
      },
    }, icon("refresh", "ic ic-xs"), "重脱水"));

  // 左栏：阅读、关键帧、步骤清单与交付物
  const doneSteps = steps.filter((s) => s.status === "done").length;
  const stepPct = steps.length ? Math.round((doneSteps / steps.length) * 100) : 0;

  const stepAddIn = h("input", { class: "input", placeholder: "新增一条可打勾的落地步骤…", "aria-label": "新增落地步骤" });
  const stepAddForm = h("form", {
    class: "inline-form",
    onsubmit: async (e) => {
      e.preventDefault();
      const t = stepAddIn.value.trim();
      if (!t) return;
      const r = await run(e.submitter, () => api("/api/steps/add", { body: { record_id: rec.record_id, title: t } }));
      if (r) { data.steps = r.steps || []; stepAddIn.value = ""; renderWorkbench(); }
    },
  }, stepAddIn, h("button", { class: "btn btn-sm btn-primary", type: "submit" }, "添加"));

  const segs = rec.segments || [];
  const tq = (store.wb.transcriptQ || "").toLowerCase();
  const filteredSegs = tq ? segs.filter((s) => (s.text || "").toLowerCase().includes(tq)) : segs;
  const displayTitle = cleanDisplayTitle(rec);
  const tldrOneLiner = rec.tldr_one_liner || (rec.extra && rec.extra.tldr_one_liner) || rec.one_liner || "";
  const rawCaption = rec.raw_caption || (rec.extra && rec.extra.raw_caption) || (rec.title && rec.title !== displayTitle ? rec.title : "");
  const isBgmLyrics = Boolean(rec.extra && rec.extra.transcript_is_bgm_lyrics);
  const visualScreenText = String((rec.extra && rec.extra.visual_screen_text) || "").trim();

  const buildTranscriptInner = () => (segs.length ? [
    h("input", {
      class: "input input-sm",
      type: "search",
      placeholder: "在字稿中检索关键词…",
      value: store.wb.transcriptQ,
      oninput: (e) => { store.wb.transcriptQ = e.target.value; renderWorkbench(); },
    }),
    h("div", { class: "seg-list" }, filteredSegs.slice(0, 200).map((s) => {
      const segUrl = buildTimestampUrl(rec.source_url, s.start);
      return h("div", { class: "seg-row" },
        segUrl
          ? h("a", { class: "seg-ts num src-link", href: segUrl, target: "_blank", rel: "noopener noreferrer", title: `从 ${fmtSec(s.start)} 打开原视频` }, fmtSec(s.start))
          : h("span", { class: "seg-ts num" }, fmtSec(s.start)),
        h("span", { class: "seg-txt" }, s.text));
    })),
  ] : (rec.transcript ? h("pre", { class: "wb-raw-text" }, rec.transcript) : null));

  const curDeliv = delivs[clamp(store.wb.delivIdx, 0, Math.max(0, delivs.length - 1))] || null;

  const removeFromWorkbench = async () => {
    if (!rec.workbench_state || rec.workbench_state === "none") {
      store.wb.id = "";
      store.wb.data = null;
      go("workbench");
      toastInfo("已返回工作台记录列表");
      return;
    }
    const ok = await updateRecordWorkbenchState(rec, "none", {
      onUpdate: (st) => {
        if (store.view === "workbench") {
          if (st === "none") { store.wb.id = ""; store.wb.data = null; go("workbench"); }
          else { go("workbench", rec.record_id); }
        }
      },
    });
    if (ok && store.view === "workbench" && store.wb.id === rec.record_id) {
      store.wb.id = "";
      store.wb.data = null;
      go("workbench");
    }
  };

  const leftPane = h("div", { class: "wb-pane wb-left" },
    // 卡片 1：原内容摘要与媒体
    h("section", { class: "panel" },
      h("div", { class: "card-prov" },
        h("div", { class: "card-prov-left" },
          brandChip(rec.platform, "sm"),
          isDemoRecord(rec) ? badge("示范卡", "demo", "内置新手体验数据，可随时一键清空") : null,
          h("span", { class: "card-crumb" }, breadcrumbText(rec))),
        h("div", { class: "card-prov-right" },
          h("span", { class: `pill pill-${rec.density_tier === "high" ? "high" : "med"} num` }, `密度 ${rec.density_score || 0}`),
          origUrl ? h("a", { class: "btn btn-xs btn-ghost src-link", href: origUrl, target: "_blank", rel: "noopener noreferrer", title: "在系统默认浏览器中打开原出处" }, icon("ext", "ic ic-xs"), "原出处") : null,
          h("button", {
            class: "icon-btn icon-btn-xs icon-ban-btn",
            type: "button",
            title: "剔除且不再收录",
            "aria-label": "剔除且不再收录",
            onclick: () => blockRecordPermanent(rec, { fromWorkbench: true }),
          }, icon("ban", "ic ic-xs")),
          h("button", {
            class: "icon-btn icon-btn-xs wb-remove-btn",
            type: "button",
            title: "移出工作台",
            "aria-label": "移出工作台",
            onclick: removeFromWorkbench,
          }, icon("archive", "ic ic-xs")))),
      h("h2", { class: "wb-title" }, displayTitle),
      tldrOneLiner ? h("div", { class: "card-quote" }, tldrOneLiner) : null,
      rec.summary ? h("p", { class: "wb-summary" }, rec.summary) : null,
      (rec.key_points || []).length ? h("div", { class: "wb-block" },
        h("h4", { class: "wb-sub" }, "核心要点"),
        h("ul", { class: "wb-ul" }, rec.key_points.map((pt) => h("li", {}, pt)))) : null,
      (note.tools || []).length ? h("div", { class: "wb-block" },
        h("h4", { class: "wb-sub" }, "提及工具与项目"),
        h("div", { class: "chip-row" }, note.tools.map((t) => h("span", { class: "chip", title: t.use || "" }, `${t.name || ""}${t.use ? " · " + t.use : ""}`)))) : null,
      (rec.extra && rec.extra.video_asset_path && window.ZhishuV22 && typeof window.ZhishuV22.renderOriginalVideoPlayer === "function")
        ? window.ZhishuV22.renderOriginalVideoPlayer(rec)
        : null,
      assets.length ? h("div", { class: "wb-block" },
        h("h4", { class: "wb-sub" }, `关键画面与配图（${assets.length}）`),
        h("div", { class: "kf-grid kf-grid-lg", role: "list", "aria-label": "关键画面网格" }, assets.map((a, ai) => h("button", {
          class: "kf-thumb",
          type: "button",
          role: "listitem",
          title: a.ts_label ? `关键帧 ${a.ts_label}（点击灯箱查看大图）` : "点击灯箱查看大图",
          onclick: () => openLightbox(rec, ai),
        }, h("img", { src: a.url, alt: a.caption || `画面 ${ai + 1}`, loading: "lazy", decoding: "async" }), a.ts_label ? h("span", { class: "kf-ts num" }, a.ts_label) : null)))) : null,
      (segs.length || rec.transcript || rawCaption || tldrOneLiner || isBgmLyrics || visualScreenText) ? h("details", { class: "wb-transcript" + (isBgmLyrics ? " is-bgm-lyrics" : ""), open: isBgmLyrics },
        h("summary", {}, icon("list", "ic ic-xs"), isBgmLyrics
          ? "画面读屏与原始字稿"
          : `原文 / 时间戳字稿（${fmtNum(rec.transcript_chars || (rec.transcript || "").length)} 字）`),
        h("div", { class: "wb-trans-body" },
          isBgmLyrics ? h("div", { class: "wb-bgm-banner", role: "status" },
            icon("spark", "ic ic-xs wb-bgm-ic"),
            h("span", { class: "wb-bgm-tag" }, "检测到纯背景音乐歌词，已自动切换画面读屏")) : null,
          (isBgmLyrics || visualScreenText) ? h("div", { class: "wb-visual-screen-box" + (visualScreenText ? "" : " is-empty") },
            h("div", { class: "wb-visual-screen-head" }, icon("eye", "ic ic-xs"), h("strong", {}, "画面读屏正文")),
            visualScreenText
              ? h("div", { class: "wb-visual-screen-text" }, visualScreenText)
              : h("p", { class: "muted" }, "暂无画面读屏正文，可结合上方关键画面查看。")) : null,
          tldrOneLiner ? h("div", { class: "wb-tldr-box" },
            h("span", { class: "badge brand" }, "一句话导读"),
            h("p", { class: "wb-tldr-text" }, tldrOneLiner)) : null,
          rawCaption ? h("details", { class: "wb-raw-caption" },
            h("summary", {}, "查看原平台完整文案"),
            h("div", { class: "wb-raw-caption-body muted" }, rawCaption)) : null,
          isBgmLyrics
            ? ((segs.length || rec.transcript) ? h("details", { class: "wb-bgm-raw-lyrics" },
                h("summary", {}, `查看原始 ♪ 背景音乐歌词（${fmtNum(rec.transcript_chars || (rec.transcript || "").length)} 字）`),
                h("div", { class: "wb-bgm-raw-lyrics-body" }, buildTranscriptInner())) : null)
            : buildTranscriptInner())) : null),

    // 卡片 2：可执行步骤清单
    h("section", { class: "panel" },
      h("div", { class: "panel-head" },
        h("h3", {}, icon("check", "ic ic-sm"), "落地步骤清单"),
        h("span", { class: "muted num" }, steps.length ? `${doneSteps} / ${steps.length} 已完成（${stepPct}%）` : "尚未拆解")),
      steps.length ? h("div", { class: "prog-bar prog-bar-md" }, h("span", { class: "prog-fill", style: { width: `${stepPct}%` } })) : null,
      steps.length ? h("div", { class: "step-list" }, steps.map((st) => h("div", { class: "step-row" + (st.status === "done" ? " is-done" : "") },
        h("label", { class: "step-check" },
          h("input", {
            type: "checkbox",
            checked: st.status === "done",
            onchange: async (e) => {
              const r = await api("/api/steps/toggle", { body: { step_id: st.id, done: e.target.checked } }).catch((err) => { toastError(err); return null; });
              if (r && r.step) { st.status = r.step.status; renderWorkbench(); }
            },
          }),
          h("span", { class: "step-title" }, st.title)),
        st.detail ? h("span", { class: "muted step-detail" }, st.detail) : null,
        h("button", {
          class: "icon-btn icon-btn-xs danger",
          type: "button",
          "aria-label": "删除步骤",
          onclick: async () => {
            try { await api("/api/steps/delete", { body: { step_id: st.id } }); data.steps = data.steps.filter((x) => x.id !== st.id); renderWorkbench(); }
            catch (err) { toastError(err); }
          },
        }, icon("trash", "ic ic-xs")))))
        : h("p", { class: "muted" }, "可在右侧点击「拆解 SOP 清单」让 AI 自动生成，或直接手动添加一步。"),
      stepAddForm),

    // 卡片 3：AI 产出交付物
    h("section", { class: "panel" },
      h("div", { class: "panel-head" },
        h("h3", {}, icon("layers", "ic ic-sm"), `产出交付物（${delivs.length}）`),
        curDeliv ? h("button", {
          class: "btn btn-xs btn-ghost",
          type: "button",
          onclick: async () => { if (await copyText(`# ${curDeliv.title}\n\n${curDeliv.markdown || ""}`)) toastOk("已复制 Markdown 报告"); },
        }, icon("copy", "ic ic-xs"), "复制 Markdown") : null),
      delivs.length ? [
        h("div", { class: "tabs tabs-pill" }, delivs.map((d, i) => h("button", {
          class: "tab" + (i === store.wb.delivIdx ? " active" : ""),
          type: "button",
          onclick: () => { store.wb.delivIdx = i; renderWorkbench(); },
        }, d.title || d.action_kind))),
        curDeliv ? h("div", { class: "deliv-body" },
          h("div", { class: "deliv-meta muted" }, `${curDeliv.action_kind || "报告"} · ${fmtTime(curDeliv.created_at)}`),
          renderMarkdown(curDeliv.markdown || ""),
          (curDeliv.sources || []).length ? h("div", { class: "deliv-sources" },
            h("strong", {}, "参考来源："),
            h("div", { class: "chip-row" }, curDeliv.sources.map((s) => {
              const u = safeUrl(s.url);
              if (s.record_id || (s.url && String(s.url).startsWith("khub://"))) {
                const targetId = s.record_id || String(s.url).slice(7);
                return h("button", { class: "chip chip-btn", type: "button", onclick: () => go("workbench", targetId) }, s.title || targetId);
              }
              return u ? h("a", { class: "chip chip-btn", href: u, target: "_blank", rel: "noopener noreferrer" }, s.title || u) : h("span", { class: "chip" }, s.title || "");
            }))) : null) : null,
      ] : h("p", { class: "muted" }, "还没有生成交付物。在右侧选择一个 AI 落地动作即可产出结构化报告并自动保存至本地 Vault。")));

  // 右栏：AI 落地执行 + 知枢秘书
  const promptIn = h("input", { class: "input", placeholder: "可选补充指令（例如：重点对比本地部署成本 / 帮我拆成周末 2 小时清单）…", "aria-label": "AI 动作补充指令" });
  const execAction = async (kind, btn) => {
    if (isLlmUnconfigured()) { promptConfigureLlmOnDemand("生成实时 AI 思辨报告与步骤"); return; }
    store.wb.kind = kind;
    const res = await run(btn, () => api("/api/workbench/execute", {
      body: { record_id: rec.record_id, action_kind: kind, prompt: promptIn.value.trim() },
      timeout: 180000,
    }), { ok: "AI 落地交付物已生成并保存" });
    if (res) {
      promptIn.value = "";
      if (res.deliverable) { data.deliverables = [res.deliverable].concat(data.deliverables || []); store.wb.delivIdx = 0; }
      if (res.steps) data.steps = res.steps;
      renderWorkbench();
      pollSummary();
    }
  };

  const suggestions = getSecretarySuggestions(rec, data);
  const chatInput = h("textarea", { class: "textarea wb-chat-in", rows: 2, placeholder: "直接问知枢秘书，或点上方快捷胶囊一键提问…（Ctrl+Enter 发送）" });
  const chatBox = h("div", { class: "chat-list" },
    chats.length
      ? chats.map((m) => {
        const usedWeb = !!(m.used_web || (m.meta && m.meta.used_web));
        return h("div", { class: `chat-msg chat-${m.role === "user" ? "user" : "ai"}` },
          h("div", { class: "chat-head" },
            h("strong", {}, m.role === "user" ? "你" : "知枢秘书"),
            (m.role !== "user" && usedWeb)
              ? h("span", { class: "badge badge-web-verified", title: "知枢秘书已自动联网交叉核实" }, "已自动联网核实")
              : null,
            h("span", { class: "muted num" }, fmtTime(m.created_at))),
          m.role === "user" ? h("div", { class: "chat-plain" }, m.content) : renderMarkdown(m.content));
      })
      : emptyState({ art: "workbench", compact: true, title: "随时问知枢秘书", desc: "已通读这条内容的摘要、关键画面与原文字稿。点下方快捷建议一键提问，或直接说出你想了解的角度。" }));

  const sendChat = async (btn, overrideMsg = "") => {
    const msg = String(overrideMsg || chatInput.value || "").trim();
    if (!msg) return;
    if (isLlmUnconfigured()) { promptConfigureLlmOnDemand("向知枢秘书发起追问"); return; }
    const res = await run(btn, () => api("/api/workbench/chat", {
      body: { record_id: rec.record_id, message: msg },
      timeout: 150000,
    }));
    if (res && res.history) {
      const nextHist = res.history.slice();
      if (res.used_web && nextHist.length) {
        const lastAi = [...nextHist].reverse().find((x) => x && x.role !== "user");
        if (lastAi && !lastAi.used_web) lastAi.used_web = true;
      }
      data.discussions = nextHist;
      if (!overrideMsg) chatInput.value = "";
      renderWorkbench();
      const cl = $("#wb-root .chat-list");
      if (cl) cl.scrollTop = cl.scrollHeight;
    }
  };
  bindSafeSubmitKey(chatInput, (e) => e.ctrlKey || e.metaKey, () => {
    if (!$("#wb-chat-send").disabled) sendChat($("#wb-chat-send"));
  });

  const suggestionRow = h("div", { class: "secretary-suggestions chip-row", "aria-label": "知枢秘书快捷提问建议" },
    suggestions.map((sg) => h("button", {
      class: "chip chip-btn secretary-pill",
      type: "button",
      title: sg.prompt,
      onclick: (e) => sendChat(e.currentTarget, sg.prompt),
    }, icon("spark", "ic ic-xs"), sg.label)));

  const rightPane = h("div", { class: "wb-pane wb-right" },
    h("section", { class: "panel panel-ai" },
      h("div", { class: "panel-head" },
        h("h3", {}, icon("spark", "ic ic-sm"), "AI 落地执行"),
        h("span", { class: "muted" }, "生成结构化报告 + 自动写入步骤")),
      isLlmUnconfigured() ? h("div", { class: "notice notice-subtle wb-key-hint" },
        icon("key", "ic ic-xs notice-subtle-ic"),
        h("span", { class: "notice-msg" }, "当前为免配置体验模式：左侧已预置可打勾步骤与 5:5 报告；按需填入 API Key 后即可对任意内容发起实时 AI 核查。"),
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: jumpToLlmKeySettings }, "配置 Key")) : null,
      h("div", { class: "action-grid" }, ACTION_KINDS.map((a) => h("button", {
        class: "act-card" + (a.group === "deep" ? " act-deep" : ""),
        type: "button",
        title: a.desc,
        onclick: (e) => execAction(a.kind, e.currentTarget),
      },
        h("div", { class: "act-head" }, h("strong", {}, a.label), badge(a.group === "deep" ? "深度" : "快速", a.group === "deep" ? "ai" : "brand")),
        h("span", { class: "muted act-desc" }, a.desc)))),
      promptIn,
      related.length ? h("div", { class: "wb-related" },
        h("span", { class: "muted" }, "关联馆藏："),
        related.map((r) => h("button", { class: "chip chip-btn", type: "button", onclick: () => go("workbench", r.record_id) }, cleanDisplayTitle(r)))) : null),

    h("section", { class: "panel panel-chat panel-secretary" },
      h("div", { class: "panel-head" },
        h("h3", {}, icon("spark", "ic ic-sm"), "知枢秘书"),
        h("span", { class: "muted num" }, `${chats.length} 条对话`)),
      chatBox,
      suggestionRow,
      h("div", { class: "chat-compose" },
        chatInput,
        h("div", { class: "chat-bar" },
          h("span", { class: "muted" }, "需要最新信息时将自动联网核实"),
          h("button", { id: "wb-chat-send", class: "btn btn-sm btn-primary", type: "button", onclick: (e) => sendChat(e.currentTarget) }, icon("send", "ic ic-xs"), "发送")))));

  const splitter = h("div", {
    class: "wb-divider wb-split-handle",
    role: "separator",
    tabindex: "0",
    title: "左右拖拽调整比例（48%–52% 自动磁吸 50%）；双击或按 Enter 居中 50%",
    "aria-label": "调整阅读与执行栏宽度",
    "aria-orientation": "vertical",
    "aria-valuemin": "0",
    "aria-valuemax": "100",
    "aria-valuenow": "50",
  });
  const splitEl = h("div", { class: "wb-split" }, leftPane, splitter, rightPane);
  const rawSaved = lsGet("khub_wb_ratio", "50");
  const parsedSaved = rawSaved === null || rawSaved === "" ? 50 : Number(rawSaved);
  let ratio = Number.isFinite(parsedSaved) ? clamp(parsedSaved, 0, 100) : 50;
  let dragging = false;

  const applyRatio = (value, { persist = false } = {}) => {
    const v = Number(value);
    let next = Number.isFinite(v) ? v : 50;
    let snapped = false;
    if (next <= 18) next = 0;
    else if (next >= 82) next = 100;
    else if (next >= 48 && next <= 52) {
      next = 50;
      snapped = true;
    } else {
      next = Math.round(clamp(next, 18, 82));
    }
    ratio = next;
    splitEl.classList.toggle("wb-collapse-left", ratio === 0);
    splitEl.classList.toggle("wb-collapse-right", ratio === 100);
    splitter.classList.toggle("is-snapped", Boolean(dragging && snapped));
    if (ratio > 0 && ratio < 100) {
      splitEl.style.setProperty("--wb-left-fr", `${ratio}fr`);
      splitEl.style.setProperty("--wb-right-fr", `${100 - ratio}fr`);
    }
    splitter.setAttribute("aria-valuenow", String(ratio));
    splitter.setAttribute("aria-valuetext", ratio === 0 ? "阅读栏已折叠" : ratio === 100 ? "执行栏已折叠" : `阅读栏 ${ratio}% / 执行栏 ${100 - ratio}%`);
    if (persist) lsSet("khub_wb_ratio", String(ratio));
  };
  applyRatio(ratio);

  let prevRatio = ratio;
  let activePointerId = null;
  const onWinPointerMove = (e) => {
    if (!dragging) return;
    const rect = splitEl.getBoundingClientRect();
    if (!rect.width) return;
    applyRatio(((e.clientX - rect.left) / rect.width) * 100);
  };
  const onWinPointerUp = () => stopDrag(false);
  const onWinPointerCancel = () => stopDrag(true);
  const onWinKeyDown = (e) => {
    if (!dragging || e.key !== "Escape") return;
    e.preventDefault();
    e.stopPropagation();
    stopDrag(true);
  };
  const stopDrag = (cancelled) => {
    if (!dragging) return;
    dragging = false;
    splitEl.classList.remove("is-dragging");
    window.removeEventListener("pointermove", onWinPointerMove, true);
    window.removeEventListener("pointerup", onWinPointerUp, true);
    window.removeEventListener("pointercancel", onWinPointerCancel, true);
    window.removeEventListener("keydown", onWinKeyDown, true);
    if (activePointerId !== null) {
      try { if (splitter.hasPointerCapture?.(activePointerId)) splitter.releasePointerCapture(activePointerId); } catch (_) { /* 忽略 */ }
      activePointerId = null;
    }
    if (cancelled) applyRatio(prevRatio);
    else lsSet("khub_wb_ratio", String(ratio));
    splitter.classList.remove("is-snapped");
  };

  splitter.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.preventDefault();
    dragging = true;
    prevRatio = ratio;
    activePointerId = e.pointerId;
    splitEl.classList.add("is-dragging");
    try { splitter.setPointerCapture?.(e.pointerId); } catch (_) { /* 忽略 */ }
    window.addEventListener("pointermove", onWinPointerMove, true);
    window.addEventListener("pointerup", onWinPointerUp, true);
    window.addEventListener("pointercancel", onWinPointerCancel, true);
    window.addEventListener("keydown", onWinKeyDown, true);
  });
  splitter.addEventListener("dblclick", () => applyRatio(50, { persist: true }));
  splitter.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      applyRatio(ratio === 100 ? 78 : ratio - 5, { persist: true });
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      applyRatio(ratio === 0 ? 22 : ratio + 5, { persist: true });
    } else if (e.key === "Home") {
      e.preventDefault();
      applyRatio(0, { persist: true });
    } else if (e.key === "End") {
      e.preventDefault();
      applyRatio(100, { persist: true });
    } else if (e.key === "Enter" || e.key === "0") {
      e.preventDefault();
      applyRatio(50, { persist: true });
    } else if (e.key === "Escape" && !dragging) {
      e.preventDefault();
      applyRatio(50, { persist: true });
    }
  });
  mount(root, splitEl);
}

ENTER.workbench = (sub) => loadWorkbench(sub || store.wb.id);

/* ============================== 11. 搬运分拣台（两段式三栏工作台） ============================== */
const TRIAGE_REFRESH_LANES = [
  { lane: "douyin_collection", label: "抖音 · 收藏夹", platform: "douyin" },
  { lane: "douyin_like", label: "抖音 · 喜欢", platform: "douyin" },
  { lane: "douyin_dm", label: "抖音 · 分享给自己（私信）", platform: "douyin" },
  { lane: "bilibili_favorites", label: "B站 · 收藏夹全集", platform: "bilibili" },
  { lane: "xhs_favorites", label: "小红书 · 收藏", platform: "xiaohongshu" },
  { lane: "zhihu_favorites", label: "知乎 · 收藏夹", platform: "zhihu" },
  { lane: "x_bookmarks", label: "X · 书签", platform: "x" },
  { lane: "fb_saved", label: "Facebook · 收藏", platform: "facebook" },
  { lane: "youtube_rss", label: "YouTube · 频道 RSS", platform: "youtube", needChannel: true },
  { lane: "youtube_playlist", label: "YouTube · 播放列表", platform: "youtube", needUrl: true },
];

const TRIAGE_STATUS_LABEL = { pending: "待分拣", selected: "已勾选待搬", ingested: "已入库", ignored: "已忽略" };

function initTriageState() {
  if (!store.triage) {
    store.triage = {
      containers: [],
      items: [],
      summary: { containers: 0, by_status: {}, total_items: 0 },
      activeContainerId: "",
      statusFilter: "all",
      q: "",
      hideEnt: false,
      activeIdx: -1,
      previewKey: "",
      targetCat: "",
      targetSub: "",
      loading: false,
      showSkeleton: false,
      error: null,
      lastReport: null,
    };
  }
  return store.triage;
}

function looksEntTriageItem(it) {
  const txt = `${it.title || ""} ${it.preview_text || ""}`.toLowerCase();
  const kws = (store.schema && store.schema.values && store.schema.values.taxonomy && store.schema.values.taxonomy.entertainment_keywords) || DEFAULT_ENT_KEYWORDS;
  return kws.some((w) => w && txt.includes(String(w).toLowerCase()));
}

async function loadTriage({ quiet = false } = {}) {
  const ts = initTriageState();
  let skelTimer = null;
  if (!quiet) {
    ts.loading = true;
    ts.showSkeleton = false;
    if (!ts.containers.length && !ts.items.length) {
      skelTimer = setTimeout(() => {
        if (ts.loading && !ts.containers.length && !ts.items.length) {
          ts.showSkeleton = true;
          renderTriage();
        }
      }, 250);
    }
  }
  ts.error = null;
  try {
    const [cRes, sRes, iRes] = await Promise.all([
      api("/api/triage/containers"),
      api("/api/triage/summary"),
      api("/api/triage/items" + qs({
        container_id: ts.activeContainerId || undefined,
        status: ts.statusFilter !== "all" ? ts.statusFilter : undefined,
        limit: 200,
      })),
    ]);
    ts.containers = cRes.items || [];
    ts.summary = sRes || { containers: 0, by_status: {}, total_items: 0 };
    ts.items = iRes.items || [];
    setBadge("badge-triage", (ts.summary.by_status || {}).pending || 0);
    if (ts.previewKey && !ts.items.some((x) => x.item_key === ts.previewKey)) {
      ts.previewKey = ts.items.length ? ts.items[0].item_key : "";
    } else if (!ts.previewKey && ts.items.length) {
      ts.previewKey = ts.items[0].item_key;
    }
  } catch (e) {
    ts.error = e;
  } finally {
    if (skelTimer) clearTimeout(skelTimer);
    ts.showSkeleton = false;
    ts.loading = false;
    renderTriage();
  }
}

async function setTriageStatus(keys, status, btn) {
  if (!keys || !keys.length) return;
  const ts = initTriageState();
  const previous = keys
    .map((key) => ts.items.find((it) => it.item_key === key))
    .filter(Boolean)
    .map((it) => ({ item_key: it.item_key, status: it.status }));
  previous.forEach(({ item_key }) => {
    const cur = ts.items.find((it) => it.item_key === item_key);
    if (cur) cur.status = status;
  });
  renderTriage();
  const r = await run(btn, () => api("/api/triage/items/status", { body: { item_keys: keys, status } }));
  if (!r) {
    previous.forEach(({ item_key, status: old }) => {
      const cur = ts.items.find((it) => it.item_key === item_key);
      if (cur) cur.status = old;
    });
    renderTriage();
    return;
  }
  await loadTriage({ quiet: true });
  if (previous.length) {
    const msg = status === "ignored"
      ? `已忽略 ${previous.length} 条分拣条目`
      : status === "selected"
        ? `已勾选 ${previous.length} 条进入待搬箱`
        : `已更新 ${previous.length} 条分拣状态`;
    offerUndo(msg, async () => {
      const byOld = new Map();
      previous.forEach(({ item_key, status: old }) => {
        const st = old || "pending";
        if (!byOld.has(st)) byOld.set(st, []);
        byOld.get(st).push(item_key);
        const cur = ts.items.find((it) => it.item_key === item_key);
        if (cur) cur.status = st;
      });
      renderTriage();
      for (const [oldStatus, grpKeys] of byOld.entries()) {
        await api("/api/triage/items/status", { body: { item_keys: grpKeys, status: oldStatus } });
      }
      await loadTriage({ quiet: true });
    });
  }
}

async function openTriageContainerForm() {
  await formDialog({
    title: "新建 / 更新来源容器",
    desc: "创建一个分拣容器（如小红书收藏夹、X 书签、抖音私信对话或自定义书单），用于先预览再入库。",
    submitLabel: "保存容器",
    fields: [
      { name: "platform", label: "来源平台", type: "select", value: "xiaohongshu", options: Object.entries(PLATFORM_BRAND).map(([k, v]) => ({ value: k, label: v.name })) },
      { name: "container_kind", label: "容器类型", type: "select", value: "favorites", options: [
        { value: "favorites", label: "收藏夹" }, { value: "dm", label: "私信 / 对话" }, { value: "bookmarks", label: "书签" },
        { value: "saved", label: "Saved" }, { value: "rss", label: "RSS 订阅" }, { value: "playlist", label: "播放列表" }, { value: "like", label: "喜欢 / 点赞" },
      ] },
      { name: "title", label: "容器名称", required: true, placeholder: "例如：小红书 · AI 灵感收藏" },
      { name: "subtitle", label: "备注说明（可选）", placeholder: "例如：每周五集中挑出高密度内容" },
    ],
    onSubmit: async (v) => {
      const cid = `${v.platform}_${v.container_kind}:${slugId("c")}`;
      await api("/api/triage/containers/upsert", { body: { container_id: cid, platform: v.platform, container_kind: v.container_kind, title: v.title, subtitle: v.subtitle, item_count: 0 } });
      toastOk(`已创建容器「${v.title}」`);
      initTriageState().activeContainerId = cid;
      await loadTriage({ quiet: true });
    },
  });
}

async function openTriageAddItemForm() {
  const ts = initTriageState();
  if (!ts.containers.length) {
    toastInfo("请先新建至少一个来源容器。");
    return openTriageContainerForm();
  }
  await formDialog({
    title: "添加待分拣条目",
    desc: "把链接或本地文件路径先放到分拣预览箱中，确认值得留存后再批量入库。",
    submitLabel: "加入分拣箱",
    fields: [
      { name: "container_id", label: "所属容器", type: "select", value: ts.activeContainerId || ts.containers[0].container_id, options: ts.containers.map((c) => ({ value: c.container_id, label: `[${platformName(c.platform)}] ${c.title}` })) },
      { name: "title", label: "条目标题", required: true, placeholder: "例如：RAG 工程落地 5 个避坑点" },
      { name: "source_url", label: "原文链接或本地路径", required: true, placeholder: "https://... 或本地 Markdown 路径" },
      { name: "author", label: "作者（可选）", placeholder: "博主 / UP主名" },
      { name: "preview_text", label: "预览摘录（可选）", type: "textarea", rows: 3, placeholder: "摘录一两句帮助判断是否入库" },
    ],
    onSubmit: async (v) => {
      await api("/api/triage/items/upsert", {
        body: { container_id: v.container_id, items: [{ title: v.title, source_url: v.source_url, author: v.author, preview_text: v.preview_text }] },
      });
      toastOk("已加入待分拣列表");
      await loadTriage({ quiet: true });
    },
  });
}

async function openTriageRefreshDialog() {
  await formDialog({
    title: "从平台刷新待分拣预览",
    desc: "后台会先拉取预览列表到分拣台，不会直接污染主知识库；部分平台需先扫码登录。",
    submitLabel: "开始刷新",
    fields: [
      { name: "lane", label: "刷新通道", type: "select", value: "xhs_favorites", options: TRIAGE_REFRESH_LANES.map((l) => ({ value: l.lane, label: l.label })) },
      { name: "limit", label: "拉取条数上限", type: "number", value: 30, min: 1, max: 200 },
      { name: "channel", label: "YouTube 频道 ID / 句柄（仅 YouTube RSS 需填）", placeholder: "例如：@3blue1brown 或 UC..." },
      { name: "url", label: "播放列表链接（仅 YouTube 播放列表需填）", placeholder: "https://www.youtube.com/playlist?list=..." },
      { name: "container", label: "抖音私信会话名（留空则自动读取最近会话）", placeholder: "例如：文件传输助手 / 师兄" },
    ],
    onSubmit: async (v) => {
      const payload = { lane: v.lane, limit: Number(v.limit) || 30 };
      if (v.channel) payload.channel = v.channel;
      if (v.url) payload.url = v.url;
      if (v.container) payload.container = v.container;
      const r = await api("/api/triage/refresh", { body: payload });
      toastOk(r.queued ? `已提交分拣刷新任务（#${r.job_id}），完成后刷新列表即可查看。` : "分拣列表已刷新。");
      pollSummary();
      setTimeout(() => loadTriage({ quiet: true }), 1500);
    },
  });
}

async function openTriageLoginDialog() {
  const plats = [
    { key: "douyin", name: "抖音", desc: "支持收藏夹、喜欢与私信对话预览" },
    { key: "bilibili", name: "B站", desc: "支持收藏夹全集与稍后再看" },
    { key: "xiaohongshu", name: "小红书", desc: "支持收藏夹预览与精选搬运" },
    { key: "zhihu", name: "知乎", desc: "支持知乎收藏夹批量分拣" },
    { key: "x", name: "X (Twitter)", desc: "支持 X 书签拉取预览" },
    { key: "facebook", name: "Facebook", desc: "支持 Saved 收藏列表预览" },
  ];
  infoDialog({
    title: "平台登录态引导",
    wide: true,
    closeLabel: "关闭",
    body: h("div", { class: "login-grid" }, plats.map((p) => h("div", { class: "login-card" },
      h("div", { class: "login-card-head" }, brandChip(p.key, "sm"), h("strong", {}, p.name)),
      h("p", { class: "muted" }, p.desc),
      h("button", {
        class: "btn btn-sm btn-secondary",
        type: "button",
        onclick: async (e) => {
          const r = await run(e.currentTarget, () => api("/api/channels/login", { body: { platform: p.key } }));
          if (r) toastInfo(r.message || `正在打开 ${p.name} 登录窗口，请在弹出浏览器中扫码或登录。`);
        },
      }, icon("key", "ic ic-xs"), `打开 ${p.name} 登录窗口`)))),
  });
}

async function ingestSelectedTriage(keys, btn) {
  const ts = initTriageState();
  const res = await run(btn, () => api("/api/triage/ingest", { body: keys && keys.length ? { item_keys: keys } : {}, timeout: 180000 }));
  if (!res) return;
  const okList = res.ok || [];
  const failList = res.failed || [];
  // 如果用户在右栏预设了目标分类，对成功入库的记录逐条补设分类
  if (ts.targetCat && okList.length) {
    for (const item of okList) {
      if (item.record_id) {
        await api("/api/record/category", { body: { record_id: item.record_id, category: ts.targetCat, subcategory: ts.targetSub } }).catch(() => {});
      }
    }
    loadTaxonomy();
  }
  ts.lastReport = { ok: okList, failed: failList, at: Date.now() };
  toast(`批量入库完成：成功 ${okList.length} 条${failList.length ? `，失败 ${failList.length} 条（已保留在分拣台，可稍后重试）` : ""}`, { type: failList.length ? "info" : "ok" });
  pollSummary();
  await loadTriage({ quiet: true });
}

function getFilteredTriageItems() {
  const ts = initTriageState();
  const q = (ts.q || "").toLowerCase();
  return (ts.items || []).filter((it) => {
    if (ts.hideEnt && looksEntTriageItem(it)) return false;
    if (q) {
      const hay = `${it.title || ""} ${it.author || ""} ${it.preview_text || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

function renderTriage() {
  const ts = initTriageState();
  const root = $("#tri-root");
  const headAct = $("#tri-head-actions");
  if (!root || !headAct) return;

  mount(headAct,
    h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: openTriageLoginDialog }, icon("key", "ic ic-xs"), "平台登录态"),
    h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: openTriageContainerForm }, icon("folder", "ic ic-xs"), "新建容器"),
    h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: openTriageAddItemForm }, icon("plus", "ic ic-xs"), "录入条目"),
    h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: (e) => syncClipboardNow(e.currentTarget) }, icon("bolt", "ic ic-xs"), "同步剪贴板（TieZ/搜狗）"),
    h("button", { class: "btn btn-sm btn-secondary", type: "button", onclick: openTriageRefreshDialog }, icon("refresh", "ic ic-xs"), "拉取平台预览"));

  if (ts.loading && !ts.containers.length && !ts.items.length) {
    if (ts.showSkeleton) mount(root, skeletonCards(3));
    return;
  }
  if (ts.error) {
    mount(root, errorState(ts.error, () => loadTriage(), "分拣台暂时无法加载"));
    return;
  }

  const bySt = ts.summary.by_status || {};
  const visibleItems = getFilteredTriageItems();
  const selectedItems = (ts.items || []).filter((x) => x.status === "selected");
  const previewItem = ts.items.find((x) => x.item_key === ts.previewKey) || visibleItems[0] || null;

  // 左栏：来源与容器列表
  const colLeft = h("aside", { class: "tri-col tri-left" },
    h("div", { class: "tri-col-head" },
      h("strong", {}, "来源容器"),
      h("span", { class: "muted num" }, `${fmtNum(ts.containers.length)} 个`)),
    h("div", { class: "tri-summary-pills" },
      h("span", { class: "pill pill-med num" }, `待分拣 ${fmtNum(bySt.pending || 0)}`),
      h("span", { class: "pill pill-brand num" }, `已勾选 ${fmtNum(bySt.selected || 0)}`),
      h("span", { class: "pill pill-high num" }, `已入库 ${fmtNum(bySt.ingested || 0)}`)),
    h("div", { class: "tri-cont-list" },
      h("button", {
        class: "tri-cont-item" + (!ts.activeContainerId ? " active" : ""),
        type: "button",
        onclick: () => { ts.activeContainerId = ""; loadTriage({ quiet: true }); },
      },
        icon("layers", "ic ic-sm"),
        h("span", { class: "tri-cont-title" }, "全部来源容器"),
        h("span", { class: "muted num" }, fmtNum(ts.summary.total_items || 0))),
      ts.containers.length
        ? ts.containers.map((c) => h("button", {
          class: "tri-cont-item" + (ts.activeContainerId === c.container_id ? " active" : ""),
          type: "button",
          onclick: () => { ts.activeContainerId = c.container_id; loadTriage({ quiet: true }); },
        },
          brandChip(c.platform, "xs"),
          h("div", { class: "tri-cont-meta" },
            h("span", { class: "tri-cont-title" }, c.title),
            c.subtitle ? h("span", { class: "muted tri-cont-sub" }, c.subtitle) : null),
          h("span", { class: "muted num" }, fmtNum(c.item_count || 0))))
        : h("div", { class: "tri-empty-mini" },
          h("p", { class: "muted" }, "还没有来源容器。点右上角「拉取平台预览」或「新建容器」开始。"),
          h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: openTriageLoginDialog }, "先连接平台账号"))));

  // 中栏：待分拣条目流
  const statusTabs = [
    ["all", "全部"], ["pending", "待分拣"], ["selected", "待搬箱"], ["ingested", "已入库"], ["ignored", "已忽略"],
  ];
  const colMid = h("section", { class: "tri-col tri-mid" },
    h("div", { class: "tri-mid-bar" },
      h("div", { class: "tabs tabs-pill" }, statusTabs.map(([k, lbl]) => h("button", {
        class: "tab" + (ts.statusFilter === k ? " active" : ""),
        type: "button",
        onclick: () => { ts.statusFilter = k; loadTriage({ quiet: true }); },
      }, lbl))),
      h("div", { class: "tri-mid-tools" },
        h("input", {
          class: "input input-sm",
          type: "search",
          placeholder: "筛选标题、作者…",
          value: ts.q,
          oninput: (e) => { ts.q = e.target.value; renderTriage(); },
        }),
        h("label", { class: "check check-sm" },
          h("input", { type: "checkbox", checked: ts.hideEnt, onchange: (e) => { ts.hideEnt = e.target.checked; renderTriage(); } }),
          h("span", {}, "隐藏疑似娱乐")))),
    h("div", { class: "tri-batch-bar" },
      h("span", { class: "muted num" }, `当前 ${fmtNum(visibleItems.length)} 条`),
      h("div", { class: "btn-row" },
        h("button", {
          class: "btn btn-xs btn-ghost",
          type: "button",
          disabled: !visibleItems.some((x) => x.status === "pending"),
          onclick: (e) => setTriageStatus(visibleItems.filter((x) => x.status === "pending").map((x) => x.item_key), "selected", e.currentTarget),
        }, "全选待分拣"),
        h("button", {
          class: "btn btn-xs btn-ghost",
          type: "button",
          disabled: !selectedItems.length,
          onclick: (e) => setTriageStatus(selectedItems.map((x) => x.item_key), "pending", e.currentTarget),
        }, "清空待搬箱"),
        h("button", {
          class: "btn btn-xs btn-ghost",
          type: "button",
          disabled: !selectedItems.length,
          onclick: (e) => setTriageStatus(selectedItems.map((x) => x.item_key), "ignored", e.currentTarget),
        }, "批量忽略"))),
    visibleItems.length
      ? h("div", { class: "tri-list" }, visibleItems.map((it, idx) => {
        const checked = it.status === "selected";
        const ent = looksEntTriageItem(it);
        const cov = safeUrl(it.cover_url);
        return h("div", {
          class: [
            "tri-item",
            previewItem && previewItem.item_key === it.item_key ? "is-preview" : "",
            ts.activeIdx === idx ? "is-active" : "",
            checked ? "is-selected" : "",
            `tri-st-${it.status || "pending"}`,
          ].filter(Boolean).join(" "),
          dataset: { itemKey: it.item_key },
          onclick: (e) => {
            if (e.target.closest("input, button, a")) return;
            ts.previewKey = it.item_key;
            ts.activeIdx = idx;
            renderTriage();
          },
        },
          h("input", {
            type: "checkbox",
            class: "tri-chk",
            checked,
            disabled: it.status === "ingested",
            "aria-label": `勾选 ${it.title || it.item_key}`,
            onchange: (e) => setTriageStatus([it.item_key], e.target.checked ? "selected" : "pending"),
          }),
          cov ? h("img", { class: "tri-thumb", src: cov, alt: "", loading: "lazy", decoding: "async" }) : null,
          h("div", { class: "tri-item-main" },
            h("div", { class: "tri-item-top" },
              brandChip(it.platform, "xs"),
              h("strong", { class: "tri-item-title" }, it.title || it.source_url || it.item_key),
              ent ? h("span", { class: "iso-badge" }, "疑似娱乐降噪") : null,
              badge(TRIAGE_STATUS_LABEL[it.status] || it.status, it.status === "ingested" ? "ok" : it.status === "selected" ? "brand" : "")),
            it.preview_text ? h("p", { class: "tri-item-desc" }, it.preview_text) : null,
            h("div", { class: "tri-item-meta muted num" },
              it.author ? h("span", {}, it.author) : null,
              it.duration_sec ? h("span", {}, fmtSec(it.duration_sec)) : null,
              it.published_at ? h("span", {}, fmtTime(it.published_at)) : null)));
      }))
      : emptyState({
        art: "triage",
        compact: true,
        title: "当前分拣列表为空",
        desc: "两段式分拣确保外部收藏先在这里预览筛选，确认有价值再勾选入库。",
        action: { label: "拉取平台预览", icon: "refresh", onClick: openTriageRefreshDialog },
        secondary: { label: "手动录入一条", onClick: openTriageAddItemForm },
      }));

  // 右栏：条目详情预览 + 待搬箱确认入库
  const prevMeta = previewItem ? safeJson(previewItem.raw_meta_json || "{}") || {} : {};
  const prevUrl = previewItem ? safeUrl(previewItem.source_url) : "";
  const colRight = h("aside", { class: "tri-col tri-right" },
    // 待搬箱提交区
    h("section", { class: "tri-basket" },
      h("div", { class: "tri-col-head" },
        h("strong", {}, "阶段 2 · 待搬箱入库"),
        h("span", { class: "pill pill-brand num" }, `已勾选 ${fmtNum(bySt.selected || selectedItems.length)} 条`)),
      h("div", { class: "tri-preset" },
        h("span", { class: "muted" }, "入库后目标分类："),
        h("button", {
          class: "chip chip-btn" + (ts.targetCat ? " on" : ""),
          type: "button",
          onclick: async () => {
            const p = await pickCategory({ title: "设置批量入库目标分类", category: ts.targetCat, subcategory: ts.targetSub, allowAuto: true, note: "若选择「自动识别」，将按离线分类树自动归类。" });
            if (p) { ts.targetCat = p.category; ts.targetSub = p.subcategory; renderTriage(); }
          },
        }, icon("tag", "ic ic-xs"), ts.targetCat ? `${ts.targetCat}${ts.targetSub ? " / " + ts.targetSub : ""}` : "自动识别分类")),
      h("button", {
        class: "btn btn-primary btn-block",
        type: "button",
        disabled: !(bySt.selected || selectedItems.length),
        onclick: (e) => ingestSelectedTriage(selectedItems.map((x) => x.item_key), e.currentTarget),
      }, icon("download", "ic ic-sm"), `确认批量入库（${fmtNum(bySt.selected || selectedItems.length)} 条）`),
      ts.lastReport ? h("div", { class: "tri-report" },
        h("div", { class: "tri-report-head" }, h("strong", {}, `最近入库：成功 ${ts.lastReport.ok.length} · 失败 ${ts.lastReport.failed.length}`)),
        ts.lastReport.ok.length ? h("div", { class: "chip-row" }, ts.lastReport.ok.slice(0, 5).map((o) =>
          o.record_id ? h("button", { class: "chip chip-btn", type: "button", onclick: () => go("workbench", o.record_id) }, cleanDisplayTitle(o.title || o.record_id)) : null)) : null,
        ts.lastReport.failed.length ? h("div", { class: "tri-fails" }, ts.lastReport.failed.map((f) =>
          h("div", { class: "tri-fail-row" }, `${f.title || f.item_key}：${humanizeApiError(f.error, 500)}`))) : null) : null),

    // 单条详情预览
    h("section", { class: "tri-preview" },
      h("div", { class: "tri-col-head" }, h("strong", {}, "条目详情预览")),
      previewItem ? [
        h("div", { class: "card-prov" },
          h("div", { class: "card-prov-left" }, brandChip(previewItem.platform, "sm"), h("span", { class: "muted" }, previewItem.author || platformName(previewItem.platform))),
          badge(TRIAGE_STATUS_LABEL[previewItem.status] || previewItem.status, previewItem.status === "ingested" ? "ok" : "brand")),
        h("h4", { class: "tri-prev-title" }, previewItem.title || previewItem.item_key),
        previewItem.preview_text ? h("p", { class: "tri-prev-text" }, previewItem.preview_text) : h("p", { class: "muted" }, "暂无预览正文。"),
        prevMeta.last_error ? h("div", { class: "notice notice-warn" }, icon("alert", "ic ic-sm"), `上次入库未成功：${humanizeApiError(prevMeta.last_error, 500)}`) : null,
        h("div", { class: "btn-row tri-prev-ops" },
          previewItem.status !== "ingested"
            ? h("button", {
              class: "btn btn-sm btn-primary",
              type: "button",
              onclick: async (e) => {
                if (previewItem.status !== "selected") await api("/api/triage/items/status", { body: { item_keys: [previewItem.item_key], status: "selected" } });
                await ingestSelectedTriage([previewItem.item_key], e.currentTarget);
              },
            }, "单条立即入库")
            : (previewItem.record_id ? h("button", { class: "btn btn-sm btn-primary", type: "button", onclick: () => go("workbench", previewItem.record_id) }, "在工作台打开") : null),
          previewItem.status !== "ignored" && previewItem.status !== "ingested"
            ? h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: (e) => setTriageStatus([previewItem.item_key], "ignored", e.currentTarget) }, "忽略")
            : null,
          previewItem.status === "ignored"
            ? h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: (e) => setTriageStatus([previewItem.item_key], "pending", e.currentTarget) }, "恢复待分拣")
            : null,
          prevUrl ? h("a", { class: "btn btn-sm btn-ghost src-link", href: prevUrl, target: "_blank", rel: "noopener noreferrer" }, icon("ext", "ic ic-xs"), "打开原链") : null),
      ] : h("p", { class: "muted" }, "在中间列表点击任意一条，即可在这里预览原文与操作。")));

  mount(root, h("div", { class: "triage-grid" }, colLeft, colMid, colRight));
}

ENTER.triage = () => loadTriage();

/* ============================== 12. 群秘书与日程 ============================== */
const SEC_SAMPLE_WECHAT = [
  "——— 课题组通知群 的聊天记录 ———",
  "李老师 09:15：下周三下午14:00在理学楼302开中期答辩，大家提前准备PPT。",
  "班长 09:22：请大家在下周二晚上20:00前把答辩PPT和实验记录表上传到共享盘。",
  "李老师 11:40：通知一下，中期答辩改期到下周四下午15:30，地点不变仍在理学楼302。",
].join("\n");

const SEC_SAMPLE_ONEBOT = JSON.stringify([
  { time: Math.floor(Date.now() / 1000) - 3600, sender: { card: "张教授" }, raw_message: "本周五上午10:00开例行组会，地点综合楼B204，请大家周四晚上18:00前提交周报。" },
  { time: Math.floor(Date.now() / 1000) - 1800, sender: { nickname: "助教小陈" }, raw_message: "例行组会推迟到本周五下午14:30，记得带实验数据。" },
], null, 2);

const secState = {
  mode: "wechat",
  text: "",
  refDate: todayIso(),
  useLlm: false,
  onebotAction: "get_group_msg_history",
  result: null,
  guardError: "",
};

function renderSecretary() {
  const root = $("#sec-root");
  if (!root) return;

  const modes = [
    { key: "wechat", label: "微信合并转发" },
    { key: "onebot", label: "OneBot 只读 JSON" },
    { key: "turns", label: "结构化对话 Turns" },
  ];

  const ta = h("textarea", {
    class: "textarea sec-ta",
    rows: 11,
    value: secState.text,
    placeholder: secState.mode === "wechat"
      ? "直接粘贴微信合并转发或群聊复制文本，例如：\n李老师 10:00：下周三下午14:00在302开组会，周二18:00前提交材料。"
      : secState.mode === "onebot"
        ? "粘贴 OneBot 只读消息数组 JSON（如 get_group_msg_history 返回的 messages 数组）…"
        : '粘贴对话数组 JSON：[{"speaker":"老师","timestamp":"10:00","text":"周五10:00开会"}]',
    oninput: (e) => { secState.text = e.target.value; },
  });

  const parseNow = async (btn) => {
    secState.guardError = "";
    const raw = (secState.text || "").trim();
    if (!raw) { toastInfo("请先粘贴群聊记录，或点击「填入示例」快速体验。"); ta.focus(); return; }
    const payload = { mode: secState.mode, ref_date: secState.refDate || todayIso(), use_llm: !!secState.useLlm };
    if (secState.mode === "wechat") {
      payload.text = raw;
    } else if (secState.mode === "onebot") {
      let parsed;
      try { parsed = JSON.parse(raw); } catch (_) { toast("OneBot 内容需要是有效的 JSON 数组。", { type: "err" }); return; }
      payload.items = Array.isArray(parsed) ? parsed : (parsed.messages || parsed.items || []);
      if (secState.onebotAction) payload.action = secState.onebotAction;
    } else {
      let parsed;
      try { parsed = JSON.parse(raw); } catch (_) { toast("Turns 内容需要是有效的 JSON 数组。", { type: "err" }); return; }
      payload.turns = Array.isArray(parsed) ? parsed : [];
    }

    const res = await run(btn, async () => {
      try {
        return await api("/api/secretary/parse_chat", { body: payload, timeout: 60000 });
      } catch (e) {
        if (e.status === 403) { secState.guardError = e.message; renderSecretary(); }
        throw e;
      }
    }, { retry: false });
    if (res) {
      secState.result = res;
      const evN = ((res.schedule || {}).events || []).length;
      const tkN = ((res.schedule || {}).prep_tasks || []).length;
      toastOk(`解析完成：识别 ${evN} 条正式日程，${tkN} 条准备清单`);
      renderSecretary();
    }
  };

  const exportIcs = async (events, btn) => {
    if (!events || !events.length) { toastInfo("当前没有可导出的正式日程。"); return; }
    const r = await run(btn, () => api("/api/secretary/export_ics", { body: { events } }));
    if (r && r.ics) {
      download(`zhishu-schedule-${todayIso()}.ics`, r.ics, "text/calendar");
      toastOk("已导出 .ics 日历文件，可直接双击导入 Apple / Outlook / 飞书日历");
    }
  };

  const leftPane = h("section", { class: "panel sec-input-pane" },
    h("div", { class: "panel-head" },
      h("h3", {}, icon("secretary", "ic ic-sm"), "群聊输入与只读防护"),
      h("span", { class: "badge ok" }, icon("shield", "ic ic-xs"), "纯只读 · 绝不代发消息")),
    h("div", { class: "tabs tabs-pill" }, modes.map((m) => h("button", {
      class: "tab" + (secState.mode === m.key ? " active" : ""),
      type: "button",
      onclick: () => { secState.mode = m.key; secState.guardError = ""; renderSecretary(); },
    }, m.label))),
    h("div", { class: "sec-controls" },
      h("label", { class: "field-inline" },
        h("span", { class: "muted" }, "参考日期"),
        h("input", { class: "input input-sm", type: "date", value: secState.refDate, onchange: (e) => { secState.refDate = e.target.value; } })),
      secState.mode === "onebot" ? h("label", { class: "field-inline" },
        h("span", { class: "muted" }, "OneBot 动作"),
        h("select", { class: "select", value: secState.onebotAction, onchange: (e) => { secState.onebotAction = e.target.value; } },
          h("option", { value: "get_group_msg_history", selected: secState.onebotAction === "get_group_msg_history" }, "get_group_msg_history（只读允许）"),
          h("option", { value: "get_group_list", selected: secState.onebotAction === "get_group_list" }, "get_group_list（只读允许）"),
          h("option", { value: "send_group_msg", selected: secState.onebotAction === "send_group_msg" }, "send_group_msg（验证 403 只读拦截）"))) : null,
      h("label", { class: "check check-sm" },
        h("input", { type: "checkbox", checked: secState.useLlm, onchange: (e) => { secState.useLlm = e.target.checked; } }),
        h("span", {}, "本地规则未命中时启用 AI 兜底"))),
    secState.guardError ? h("div", { class: "notice notice-warn", role: "alert" }, icon("shield", "ic ic-sm"), secState.guardError) : null,
    ta,
    h("div", { class: "sec-actions" },
      h("div", { class: "btn-row" },
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: () => { secState.mode = "wechat"; secState.text = SEC_SAMPLE_WECHAT; secState.guardError = ""; renderSecretary(); } }, "填入改期+准备示例"),
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: () => { secState.mode = "onebot"; secState.text = SEC_SAMPLE_ONEBOT; secState.onebotAction = "get_group_msg_history"; secState.guardError = ""; renderSecretary(); } }, "填入 OneBot 示例"),
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: () => { secState.text = ""; secState.result = null; secState.guardError = ""; renderSecretary(); } }, "清空")),
      h("button", { class: "btn btn-primary", type: "button", onclick: (e) => parseNow(e.currentTarget) }, icon("spark", "ic ic-sm"), "解析日程与准备项")));

  const sched = (secState.result && secState.result.schedule) || null;
  const events = (sched && sched.events) || [];
  const tasks = (sched && sched.prep_tasks) || [];
  const superseded = (sched && sched.superseded_times) || [];
  const turns = (secState.result && secState.result.turns) || [];

  const rightPane = h("section", { class: "panel sec-output-pane" },
    h("div", { class: "panel-head" },
      h("h3", {}, icon("calendar", "ic ic-sm"), "结构化日程与准备清单"),
      h("div", { class: "btn-row" },
        tasks.length ? h("button", {
          class: "btn btn-xs btn-secondary",
          type: "button",
          onclick: async (e) => {
            const lines = tasks.map((t) => `${t.title}${t.due_at ? " due:" + String(t.due_at).slice(0, 10) : ""}`).join("\n");
            const r = await run(e.currentTarget, () => api("/api/gtd/quick_add", { body: { input: lines, status: "inbox" } }), { ok: `已将 ${tasks.length} 条准备项送入 GTD 收集箱` });
            if (r) pollBadges();
          },
        }, icon("target", "ic ic-xs"), "准备项入 GTD") : null,
        h("button", {
          class: "btn btn-xs btn-primary",
          type: "button",
          disabled: !events.length,
          onclick: (e) => exportIcs(events, e.currentTarget),
        }, icon("download", "ic ic-xs"), "导出 .ics 日历"))),
    !sched
      ? emptyState({
        art: "secretary",
        compact: true,
        title: "等待解析群聊上下文",
        desc: "自动识别正式会议/答辩时间、前置提交截止时间（不混为一谈）以及群内后续改期覆盖。",
        action: { label: "加载一段示例体验", icon: "spark", onClick: () => { secState.mode = "wechat"; secState.text = SEC_SAMPLE_WECHAT; renderSecretary(); } },
      })
      : h("div", { class: "sec-results" },
        h("div", { class: "sec-group" },
          h("h4", { class: "wb-sub" }, `正式日程（${events.length}）`),
          events.length ? events.map((ev) => h("article", { class: "sec-card sec-card-event" },
            h("div", { class: "sec-card-top" },
              h("span", { class: "pill pill-brand num" }, fmtDateTimeCn(ev.start_at)),
              ev.location ? h("span", { class: "chip" }, ev.location) : null,
              ev.source_label ? h("span", { class: "muted" }, ev.source_label) : null),
            h("strong", { class: "sec-card-title" }, ev.title || "正式日程"),
            ev.evidence_quote ? h("blockquote", { class: "sec-quote" }, ev.evidence_quote) : null,
            h("div", { class: "btn-row" },
              h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: (e) => exportIcs([ev], e.currentTarget) }, icon("download", "ic ic-xs"), "导出此条 .ics"))))
            : h("p", { class: "muted" }, "未检测到明确的正式活动时间。")),

        h("div", { class: "sec-group" },
          h("h4", { class: "wb-sub" }, `前置准备清单（${tasks.length}）`),
          tasks.length ? tasks.map((t) => h("article", { class: "sec-card sec-card-task" },
            h("div", { class: "sec-card-top" },
              t.due_at ? h("span", { class: "pill pill-warn num" }, `截止 ${fmtDateTimeCn(t.due_at)}`) : h("span", { class: "pill" }, "准备动作"),
              t.source_label ? h("span", { class: "muted" }, t.source_label) : null),
            h("strong", { class: "sec-card-title" }, t.title),
            t.evidence_quote ? h("blockquote", { class: "sec-quote" }, t.evidence_quote) : null,
            h("div", { class: "btn-row" },
              h("button", {
                class: "btn btn-xs btn-secondary",
                type: "button",
                onclick: async (e) => {
                  const line = `${t.title}${t.due_at ? " due:" + String(t.due_at).slice(0, 10) : ""}`;
                  const r = await run(e.currentTarget, () => api("/api/gtd/quick_add", { body: { input: line, notes: t.evidence_quote || "" } }), { ok: "已加入 GTD 收集箱" });
                  if (r) pollBadges();
                },
              }, icon("plus", "ic ic-xs"), "加入 GTD"))))
            : h("p", { class: "muted" }, "未检测到需要提前上传、打印或提交的准备事项。")),

        superseded.length ? h("div", { class: "sec-group" },
          h("h4", { class: "wb-sub" }, `已被改期覆盖的旧时间（${superseded.length}）`),
          superseded.map((s) => h("div", { class: "sec-superseded" },
            h("span", { class: "num" }, fmtDateTimeCn(s.start_at)),
            h("span", {}, s.title || ""),
            h("span", { class: "muted" }, "已被新通知替换")))) : null,

        turns.length ? h("details", { class: "sec-turns" },
          h("summary", {}, `查看已解析的 ${turns.length} 条原始发言`),
          h("div", { class: "sec-turn-list" }, turns.map((tr) => h("div", { class: "sec-turn-row" },
            h("strong", {}, tr.speaker || "群成员"),
            tr.timestamp ? h("span", { class: "muted num" }, tr.timestamp) : null,
            h("span", {}, tr.text))))) : null));

  const imSlot = h("div", { class: "v22-im-slot" });
  mount(root, h("div", { class: "sec-grid" }, leftPane, rightPane), imSlot);
  if (window.ZhishuV22 && typeof window.ZhishuV22.renderImImportPanel === "function") {
    window.ZhishuV22.renderImImportPanel(imSlot, {
      api,
      toast: (msg, type) => toast(msg, { type: type || "ok" }),
      onGtdChanged: () => pollBadges(),
    });
  }
}

ENTER.secretary = () => renderSecretary();

/* ============================== 13. 待办清单 · 专题与看板 · 平台与同步工作室 ============================== */
const GTD_HUB_TABS = [
  { key: "gtd", label: "待办清单" },
  { key: "kanban", label: "落地看板" },
  { key: "topics", label: "专题与简报" },
  { key: "xianyu", label: "闲鱼监控" },
];

function renderToolsTabs() {
  const box = $("#gtd-hub-tabs");
  if (!box) return;
  mount(box, GTD_HUB_TABS.map((t) => h("button", {
    class: "tab" + (store.tools.tab === t.key ? " active" : ""),
    type: "button",
    role: "tab",
    "aria-selected": String(store.tools.tab === t.key),
    onclick: () => {
      store.tools.tab = t.key;
      go("gtd", t.key);
    },
  }, t.label, t.key === "gtd" && store.gtdBadge > 0 ? h("span", { class: "tab-badge num" }, String(store.gtdBadge)) : null)));
}

async function loadToolsTab() {
  renderToolsTabs();
  const root = $("#gtd-hub-root");
  if (!root) return;
  const skel = scheduleSkeleton(root, 3);
  const tab = store.tools.tab;
  try {
    if (tab === "kanban") await renderKanban(root);
    else if (tab === "topics") await renderTopics(root);
    else if (tab === "xianyu") await renderXianyu(root);
    else await renderGtd(root);
  } catch (e) {
    mount(root, errorState(e, () => loadToolsTab(), "该区域暂时无法加载"));
  } finally {
    skel.cancel();
  }
}

/* ---- 13.1 落地看板 ---- */
async function renderKanban(root) {
  const cols = await api("/api/kanban");
  const defs = [
    { key: "inbox", title: "待深挖", desc: "高密收藏已自动入列，等待拆解" },
    { key: "active", title: "核查与实操中", desc: "正在推进步骤或与 AI 研讨" },
    { key: "archived", title: "已落地沉淀", desc: "已消化完成并形成交付物" },
  ];
  const moveLocal = (rec, dest) => {
    ["inbox", "active", "archived"].forEach((k) => {
      if (Array.isArray(cols[k])) cols[k] = cols[k].filter((x) => x.record_id !== rec.record_id);
    });
    if (Array.isArray(cols[dest])) cols[dest].unshift(rec);
    drawKanban();
  };
  const moveCard = async (rec, targetState) => {
    await updateRecordWorkbenchState(rec, targetState, {
      onUpdate: (st) => {
        if (store.view === "gtd" && store.tools.tab === "kanban") moveLocal(rec, st);
      },
      onAfterSync: async () => {
        if (store.view === "gtd" && store.tools.tab === "kanban") await renderKanban(root);
      },
    });
  };

  function drawKanban() {
    mount(root, h("div", { class: "kb-grid" }, defs.map((col) => {
      const list = cols[col.key] || [];
      indexRecords(list);
      return h("section", { class: "kb-col" },
        h("header", { class: "kb-col-head" },
          h("div", {}, h("h3", {}, col.title), h("span", { class: "muted" }, col.desc)),
          h("span", { class: "pill num" }, fmtNum(list.length))),
        list.length
          ? h("div", { class: "kb-cards" }, list.map((rec) => {
            const pr = rec.progress || { steps_total: 0, steps_done: 0, deliverables: 0 };
            const pct = pr.steps_total ? Math.round((pr.steps_done / pr.steps_total) * 100) : 0;
            return h("article", { class: "kb-card" },
              h("div", { class: "kb-card-top" },
                brandChip(rec.platform, "xs"),
                h("span", { class: "muted" }, rec.category || UNCATEGORIZED),
                h("span", { class: "pill pill-high num" }, `${rec.density_score || 0}`)),
              h("button", { class: "kb-card-title", type: "button", onclick: () => go("workbench", rec.record_id) }, cleanDisplayTitle(rec)),
              rec.one_liner ? h("p", { class: "kb-card-sub" }, rec.one_liner) : null,
              pr.steps_total > 0 ? h("div", { class: "kb-prog" },
                h("div", { class: "prog-bar" }, h("span", { class: "prog-fill", style: { width: `${pct}%` } })),
                h("span", { class: "muted num" }, `${pr.steps_done}/${pr.steps_total}`)) : null,
              h("div", { class: "kb-card-ops" },
                h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: () => go("workbench", rec.record_id) }, "打开"),
                col.key !== "active" ? h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: () => moveCard(rec, "active") }, "开始推进") : null,
                col.key !== "archived" ? h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: () => moveCard(rec, "archived") }, "归档") : null,
                h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: () => moveCard(rec, "none") }, "移出")));
          }))
          : h("div", { class: "kb-empty muted" }, "暂无课题"));
    })));
  }
  drawKanban();
}

/* ---- 13.2 专题与简报 ---- */
async function renderTopics(root) {
  const data = await api("/api/topics");
  const clusters = data.clusters || [];
  const gems = data.breadth_gems || [];
  const reports = data.synthesized_reports || [];
  indexRecords(gems);

  const synthCluster = async (cl, btn) => {
    const ids = cl.record_ids || [];
    if (!ids.length) return;
    if (isLlmUnconfigured()) { promptConfigureLlmOnDemand("合成跨篇深度专题综述"); return; }
    const r = await run(btn, () => api("/api/workbench/execute", {
      body: { record_id: ids[0], extra_record_ids: ids.slice(1, 8), action_kind: "synthesize", prompt: `专题方向：${cl.name}` },
      timeout: 180000,
    }), { ok: `专题《${cl.name}》综述已生成` });
    if (r) await renderTopics(root);
  };

  mount(root, h("div", { class: "tools-stack" },
    h("div", { class: "panel panel-bar" },
      h("div", {},
        h("h3", {}, "认知深度与视野宽度织网"),
        h("p", { class: "muted" }, "把散落各平台的碎片聚成专题，并用 AI 一键串起近期纵向方法与跨界启发。")),
      h("button", {
        class: "btn btn-primary",
        type: "button",
        onclick: async (e) => {
          if (isLlmUnconfigured()) { promptConfigureLlmOnDemand("生成周期认知简报"); return; }
          const r = await run(e.currentTarget, () => api("/api/topics/digest", { body: {}, timeout: 150000 }), { ok: "认知深度与宽度简报已生成" });
          if (r) await renderTopics(root);
        },
      }, icon("spark", "ic ic-sm"), "生成周期认知简报")),

    h("section", { class: "panel" },
      h("div", { class: "panel-head" }, h("h3", {}, `自动聚合专题（${clusters.length}）`), h("span", { class: "muted" }, "至少 2 条相关高/中密记录即成专题")),
      clusters.length
        ? h("div", { class: "topic-grid" }, clusters.map((cl) => h("article", { class: "topic-card" },
          h("div", { class: "topic-top" },
            h("strong", {}, cl.name),
            h("span", { class: "pill pill-high num" }, `均分 ${cl.avg_density}`),
            h("span", { class: "muted num" }, `${cl.count} 条`)),
          h("div", { class: "chip-row" }, (cl.platforms || []).map((p) => brandChip(p, "xs"))),
          h("ul", { class: "topic-samples" }, (cl.sample_titles || []).slice(0, 3).map((t) => h("li", {}, cleanDisplayTitle(t)))),
          h("div", { class: "btn-row" },
            cl.kind === "category" ? h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: () => setCategoryFilter(cl.name, "") } , "查看记录") : null,
            h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: (e) => synthCluster(cl, e.currentTarget) }, icon("spark", "ic ic-xs"), "合成专题综述")))))
        : emptyState({ art: "topics", compact: true, title: "专题正在沉淀中", desc: "当同一领域或标签积累 2 条以上高/中密收藏后，会自动在这里聚合成专题。" })),

    gems.length ? h("section", { class: "panel" },
      h("div", { class: "panel-head" }, h("h3", {}, `跨界视野精选（${gems.length}）`), h("span", { class: "muted" }, "打破信息茧房的高密跨领域卡片")),
      h("div", { class: "gem-grid" }, gems.slice(0, 8).map((rec) => h("button", { class: "wb-pick-card", type: "button", onclick: () => go("workbench", rec.record_id) },
        h("div", { class: "wb-pick-top" }, brandChip(rec.platform, "xs"), h("span", { class: "muted" }, rec.category || UNCATEGORIZED), h("span", { class: "pill pill-ai num" }, `${rec.density_score}`)),
        h("strong", { class: "wb-pick-title" }, cleanDisplayTitle(rec)),
        rec.one_liner ? h("p", { class: "wb-pick-sub" }, rec.one_liner) : null)))) : null,

    reports.length ? h("section", { class: "panel" },
      h("div", { class: "panel-head" }, h("h3", {}, `已合成专题报告与简报（${reports.length}）`)),
      h("div", { class: "report-list" }, reports.map((rep) => h("details", { class: "report-item" },
        h("summary", {}, h("strong", {}, rep.title), h("span", { class: "muted num" }, fmtTime(rep.created_at))),
        h("div", { class: "deliv-body" }, renderMarkdown(rep.markdown || "")))))) : null));
}

/* ---- 13.3 Mindwtr GTD ---- */
async function renderGtd(root) {
  const t = store.tools;
  const ov = await api("/api/gtd/overview" + qs({
    context: t.gtdCtx !== "all" ? t.gtdCtx : undefined,
    energy: t.gtdEnergy !== "all" ? t.gtdEnergy : undefined,
    area_id: t.gtdArea || undefined,
  }));
  t.gtdData = ov;
  store.gtdBadge = (ov.counts || {}).inbox || 0;
  setBadge("badge-gtd", store.gtdBadge);

  const quickIn = h("input", { class: "input", placeholder: "快速记录待办：例如「验证重排模型 @电脑 #AI !高 due:明天」" });
  const quickForm = h("form", {
    class: "gtd-quick",
    onsubmit: async (e) => {
      e.preventDefault();
      const val = quickIn.value.trim();
      if (!val) return;
      const r = await run(e.submitter, () => api("/api/gtd/quick_add", { body: { input: val, status: t.gtdTab === "focus" ? "next" : "inbox" } }), { ok: "已加入待办清单" });
      if (r) { quickIn.value = ""; await renderGtd(root); }
    },
  },
    quickIn,
    h("button", { class: "btn btn-primary", type: "submit" }, icon("plus", "ic ic-xs"), "快录"),
    h("button", { class: "btn btn-secondary", type: "button", onclick: openMindSweep }, icon("bolt", "ic ic-xs"), "清空大脑"));

  const gtdTabs = [
    { key: "inbox", label: "收集箱", count: (ov.counts || {}).inbox || 0 },
    { key: "focus", label: "今日聚焦", count: (ov.counts || {}).focus || 0 },
    { key: "projects", label: "项目", count: (ov.counts || {}).projects_active || 0 },
    { key: "waiting", label: "等待中", count: (ov.counts || {}).waiting || 0 },
    { key: "someday", label: "将来 / 也许", count: (ov.counts || {}).someday || 0 },
    { key: "done", label: "已完成", count: (ov.counts || {}).done || 0 },
    { key: "review", label: "周回顾", count: (ov.counts || {}).stalled_projects || 0 },
  ];

  const openClarify = (task) => formDialog({
    title: `厘清事项 · ${task.title}`,
    desc: "决定这条事项的下一步归宿，可设置情境、精力要求、截止日或升级为串行项目。",
    wide: true,
    submitLabel: "完成厘清",
    fields: [
      { name: "title", label: "事项标题", required: true, value: task.title },
      { name: "destination", label: "移至清单", type: "select", value: "next", options: [
        { value: "next", label: "下一步行动（进入今日聚焦）" },
        { value: "project", label: "升级为多步骤项目" },
        { value: "waiting", label: "等待他人反馈（Waiting）" },
        { value: "someday", label: "将来 / 也许（Someday）" },
        { value: "done", label: "2 分钟内已顺手完成（Done）" },
      ] },
      { name: "priority", label: "优先级", type: "select", value: task.priority || "medium", options: Object.entries(PRIORITY_LABEL).map(([k, v]) => ({ value: k, label: v })) },
      { name: "energy_level", label: "精力需求", type: "select", value: task.energy_level || "medium", options: Object.entries(ENERGY_LABEL).map(([k, v]) => ({ value: k, label: v })) },
      { name: "due_date", label: "截止日期", type: "date", value: (task.due_date || "").slice(0, 10) },
      { name: "contexts", label: "情境标签（空格分隔）", value: (task.contexts || []).join(" "), placeholder: "@电脑 @周末" },
      { name: "waiting_for", label: "等待对象（仅等待中填）", value: task.waiting_for || "" },
      { name: "project_title", label: "新项目名（仅升级项目时填）", value: "" },
      { name: "first_action", label: "项目第一步行动（仅升级项目时填）", value: "" },
      { name: "notes", label: "补充说明", type: "textarea", rows: 3, value: task.notes || "" },
    ],
    onSubmit: async (v) => {
      const body = {
        task_id: task.id,
        destination: v.destination,
        title: v.title,
        priority: v.priority,
        energy_level: v.energy_level,
        due_date: v.due_date,
        contexts: parseWords(v.contexts),
        waiting_for: v.waiting_for,
        notes: v.notes,
      };
      if (v.destination === "project") {
        body.project_title = v.project_title || v.title;
        body.first_action = v.first_action || `第一步：${v.title}`;
      }
      await api("/api/gtd/clarify", { body });
      toastOk("已厘清并归入对应清单");
      await renderGtd(root);
    },
  });

  const taskRow = (task) => h("article", { class: "gtd-task" + (task.status === "done" ? " is-done" : "") },
    h("input", {
      type: "checkbox",
      checked: task.status === "done",
      "aria-label": `完成 ${task.title}`,
      onchange: async (e) => {
        try { await api("/api/gtd/task/update", { body: { task_id: task.id, status: e.target.checked ? "done" : "next" } }); await renderGtd(root); }
        catch (err) { toastError(err); }
      },
    }),
    h("div", { class: "gtd-task-main" },
      h("div", { class: "gtd-task-top" },
        h("strong", { class: "gtd-task-title" }, task.title),
        task.priority && task.priority !== "medium" ? badge(PRIORITY_LABEL[task.priority] || task.priority, task.priority === "urgent" || task.priority === "high" ? "warn" : "") : null,
        task.energy_level ? h("span", { class: "chip" }, ENERGY_LABEL[task.energy_level] || task.energy_level) : null,
        task.due_date ? h("span", { class: "pill pill-brand num" }, `截止 ${task.due_date}`) : null,
        task.est_minutes ? h("span", { class: "muted num" }, `${task.est_minutes}m`) : null),
      task.notes ? h("p", { class: "gtd-task-notes" }, task.notes) : null,
      h("div", { class: "chip-row" },
        (task.contexts || []).map((c) => h("span", { class: "chip" }, c)),
        (task.tags || []).map((tg) => h("span", { class: "chip" }, `#${tg}`)),
        task.record_id ? h("button", { class: "chip chip-btn", type: "button", onclick: () => go("workbench", task.record_id) }, icon("workbench", "ic ic-xs"), cleanDisplayTitle(task.record_title || task.record_id)) : null)),
    h("div", { class: "gtd-task-ops" },
      task.status !== "done" ? h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: () => openClarify(task) }, "厘清") : null,
      h("button", {
        class: "icon-btn icon-btn-xs" + (task.is_focused ? " is-star" : ""),
        type: "button",
        title: "标为今日重点",
        onclick: async () => {
          try { await api("/api/gtd/task/update", { body: { task_id: task.id, is_focused: !task.is_focused } }); await renderGtd(root); }
          catch (err) { toastError(err); }
        },
      }, icon("star", "ic ic-xs")),
      h("button", {
        class: "icon-btn icon-btn-xs danger",
        type: "button",
        title: "删除任务",
        onclick: async () => {
          try { await api("/api/gtd/task/delete", { body: { task_id: task.id } }); await renderGtd(root); }
          catch (err) { toastError(err); }
        },
      }, icon("trash", "ic ic-xs"))));

  let bodyNode;
  if (t.gtdTab === "projects") {
    const projs = ov.projects || [];
    bodyNode = h("div", { class: "tools-stack" },
      h("div", { class: "btn-row" },
        h("button", {
          class: "btn btn-sm btn-primary",
          type: "button",
          onclick: () => formDialog({
            title: "新建 GTD 项目",
            submitLabel: "创建项目",
            fields: [
              { name: "title", label: "项目名称", required: true, placeholder: "例如：周末搭好家庭 RAG 检索" },
              { name: "outcome", label: "完成标准（Outcome）", placeholder: "达到什么状态算完成？" },
              { name: "mode", label: "推进模式", type: "select", value: "sequential", options: [{ value: "sequential", label: "串行（只露出当前第一步）" }, { value: "parallel", label: "并行（全部步骤同时可见）" }] },
              { name: "area_id", label: "所属专注领域", type: "select", value: "", options: [{ value: "", label: "不指定" }].concat((ov.areas || []).map((a) => ({ value: String(a.id), label: a.name }))) },
            ],
            onSubmit: async (v) => {
              await api("/api/gtd/project/create", { body: { title: v.title, outcome: v.outcome, mode: v.mode, area_id: v.area_id ? Number(v.area_id) : null } });
              toastOk("已创建项目");
              await renderGtd(root);
            },
          }),
        }, icon("plus", "ic ic-xs"), "新建项目"),
        h("button", {
          class: "btn btn-sm btn-ghost",
          type: "button",
          onclick: () => formDialog({
            title: "新增专注领域（Area）",
            submitLabel: "添加领域",
            fields: [
              { name: "name", label: "领域名称", required: true, placeholder: "例如：健康与体能" },
              { name: "color", label: "颜色", type: "color", value: "#2563EB" },
            ],
            onSubmit: async (v) => { await api("/api/gtd/area/create", { body: v }); toastOk("已添加专注领域"); await renderGtd(root); },
          }),
        }, "新增专注领域")),
      projs.length ? h("div", { class: "proj-grid" }, projs.map((p) => {
        const pct = p.tasks_total ? Math.round((p.tasks_done / p.tasks_total) * 100) : 0;
        const stalled = p.status === "active" && p.tasks_next === 0;
        return h("article", { class: "panel proj-card" },
          h("div", { class: "panel-head" },
            h("strong", {}, p.title),
            h("div", { class: "btn-row" },
              badge(p.mode === "sequential" ? "串行" : "并行", "brand"),
              stalled ? badge("缺少下一步", "warn") : null)),
          p.outcome ? h("p", { class: "muted" }, p.outcome) : null,
          h("div", { class: "kb-prog" },
            h("div", { class: "prog-bar" }, h("span", { class: "prog-fill", style: { width: `${pct}%` } })),
            h("span", { class: "muted num" }, `${p.tasks_done}/${p.tasks_total}`)),
          h("div", { class: "btn-row" },
            h("button", {
              class: "btn btn-xs btn-ghost",
              type: "button",
              onclick: async () => {
                await api("/api/gtd/project/update", { body: { project_id: p.id, status: p.status === "active" ? "completed" : "active" } });
                await renderGtd(root);
              },
            }, p.status === "active" ? "标为完成" : "重新激活"),
            p.record_id ? h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: () => go("workbench", p.record_id) }, "关联工作台") : null));
      })) : emptyState({ art: "tasks", compact: true, title: "还没有多步骤项目", desc: "可在落地工作台把 AI 拆解出的 SOP 一键转成串行项目。" }));
  } else if (t.gtdTab === "review") {
    const revTa = h("textarea", { class: "textarea", rows: 4, placeholder: "记录本周的收获、卡点与下周最重要的 1-3 个推进目标…" });
    const stalled = ov.stalled_projects || [];
    bodyNode = h("div", { class: "panel tools-stack" },
      h("h3", {}, "每周回顾（Weekly Review）"),
      ov.last_review ? h("div", { class: "notice notice-info" }, icon("clock", "ic ic-sm"), `上次完成周回顾：${fmtTime(ov.last_review.created_at)} — ${ov.last_review.notes || "无备注"}`) : null,
      stalled.length ? h("div", { class: "notice notice-warn" }, icon("alert", "ic ic-sm"), `有 ${stalled.length} 个活跃项目缺少「下一步行动」：${stalled.map((p) => p.title).join("、")}`) : h("div", { class: "notice notice-ok" }, icon("check", "ic ic-sm"), "所有活跃项目都有明确的下一步行动，状态健康！"),
      revTa,
      h("div", { class: "btn-row" }, h("button", {
        class: "btn btn-primary",
        type: "button",
        onclick: async (e) => {
          const r = await run(e.currentTarget, () => api("/api/gtd/review", { body: { notes: revTa.value.trim() } }), { ok: "本周回顾已归档" });
          if (r) await renderGtd(root);
        },
      }, icon("check", "ic ic-xs"), "保存本次周回顾")));
  } else {
    const listMap = { inbox: ov.inbox, focus: ov.focus, waiting: ov.waiting, someday: ov.someday, done: ov.done_recent };
    const list = listMap[t.gtdTab] || [];
    bodyNode = list.length
      ? h("div", { class: "gtd-list" }, list.map(taskRow))
      : emptyState({ art: "tasks", compact: true, title: "当前清单清爽无积压", desc: "可以在上方用自然语言快录一条，或点「Mind Sweep」一次性清空大脑念头。" });
  }

  mount(root, h("div", { class: "tools-stack" },
    quickForm,
    h("div", { class: "gtd-bar" },
      h("div", { class: "tabs tabs-pill" }, gtdTabs.map((gt) => h("button", {
        class: "tab" + (t.gtdTab === gt.key ? " active" : ""),
        type: "button",
        onclick: () => { t.gtdTab = gt.key; renderGtd(root); },
      }, gt.label, gt.count > 0 ? h("span", { class: "tab-badge num" }, String(gt.count)) : null))),
      h("div", { class: "feed-filters" },
        h("select", {
          class: "select",
          "aria-label": "情境过滤",
          onchange: (e) => { t.gtdCtx = e.target.value; renderGtd(root); },
        }, [h("option", { value: "all", selected: t.gtdCtx === "all" }, "全部情境")].concat((ov.contexts || []).map((c) => h("option", { value: c, selected: t.gtdCtx === c }, c)))),
        h("select", {
          class: "select",
          "aria-label": "精力过滤",
          onchange: (e) => { t.gtdEnergy = e.target.value; renderGtd(root); },
        }, [h("option", { value: "all", selected: t.gtdEnergy === "all" }, "全部精力")].concat(Object.entries(ENERGY_LABEL).map(([k, v]) => h("option", { value: k, selected: t.gtdEnergy === k }, v)))),
        h("select", {
          class: "select",
          "aria-label": "领域过滤",
          onchange: (e) => { t.gtdArea = e.target.value; renderGtd(root); },
        }, [h("option", { value: "", selected: !t.gtdArea }, "全部领域")].concat((ov.areas || []).map((a) => h("option", { value: String(a.id), selected: String(t.gtdArea) === String(a.id) }, a.name)))))),
    bodyNode));
}

/* ---- 13.4 闲鱼监控 ---- */
async function renderXianyu(root) {
  const res = await api("/api/xianyu/watches");
  const items = res.items || [];

  const addWatch = () => formDialog({
    title: "新建闲鱼好价监控",
    desc: "也可以直接在总览 Quick Ingest 输入如「索尼 ZV-E10 预算 2000，95新以上」。",
    submitLabel: "开始监控",
    fields: [
      { name: "title", label: "监控商品名称", required: true, placeholder: "例如：索尼 ZV-E10 机身" },
      { name: "target_price", label: "心理目标价（元）", type: "number", placeholder: "2000" },
      { name: "condition_req", label: "成色要求", placeholder: "例如：95新以上 / 箱说全" },
      { name: "spec_notes", label: "规格与避坑备注", placeholder: "例如：快门数低于5000、无拆修" },
      { name: "source_url", label: "挂牌链接（可选）", placeholder: "https://..." },
    ],
    onSubmit: async (v) => {
      await api("/api/xianyu/watch", { body: v });
      toastOk("已添加闲鱼监控项");
      await renderXianyu(root);
    },
  });

  const addSnap = (w) => formDialog({
    title: `记录挂牌快照 · ${w.title}`,
    desc: "录入一次实际看到的挂牌价与成色，若跌破目标价且满足成色将自动标为「好价命中」并推入 GTD 提醒。",
    submitLabel: "保存快照并判定",
    fields: [
      { name: "price", label: "当前标价（元）", type: "number", required: true, value: w.current_price || "" },
      { name: "condition_text", label: "成色描述", placeholder: "例如：95新箱说全" },
      { name: "spec_text", label: "补充说明", placeholder: "卖家描述或配件信息" },
      { name: "source_url", label: "商品链接（可选）", value: w.source_url || "" },
      { name: "refetch", label: "尝试根据链接重新抓取页面信息", type: "checkbox", value: false },
    ],
    onSubmit: async (v) => {
      const r = await api("/api/xianyu/snapshot", { body: Object.assign({ watch_id: w.id }, v) });
      toastOk(r.watch && r.watch.status === "matched" ? "好价条件已命中！已同步推入 GTD 聚焦提醒。" : "快照已保存");
      await renderXianyu(root);
    },
  });

  mount(root, h("div", { class: "tools-stack" },
    h("div", { class: "panel panel-bar" },
      h("div", {}, h("h3", {}, `闲鱼预算与挂牌监控（${items.length}）`), h("p", { class: "muted" }, "跟踪目标价与成色要求，命中好价自动联动 GTD 高优聚焦。")),
      h("button", { class: "btn btn-primary", type: "button", onclick: addWatch }, icon("plus", "ic ic-xs"), "新建监控")),
    items.length ? h("div", { class: "xy-grid" }, items.map((w) => {
      const matched = w.status === "matched";
      const snaps = w.snapshots || [];
      return h("article", { class: "panel xy-card" + (matched ? " xy-matched" : "") },
        h("div", { class: "panel-head" },
          h("div", { class: "xy-head-l" }, brandChip("xianyu", "sm"), h("strong", {}, w.title)),
          badge(matched ? "好价已命中" : w.status === "paused" ? "已暂停" : "监控中", matched ? "ok" : "brand")),
        h("div", { class: "xy-prices num" },
          h("span", {}, `目标价：¥${w.target_price != null ? fmtNum(w.target_price) : "未设"}`),
          h("span", {}, `最新价：¥${w.current_price != null ? fmtNum(w.current_price) : "待录"}`)),
        (w.condition_req || w.spec_notes) ? h("p", { class: "muted" }, [w.condition_req, w.spec_notes].filter(Boolean).join(" · ")) : null,
        w.match_reason ? h("div", { class: "notice notice-ok" }, icon("check", "ic ic-xs"), w.match_reason) : null,
        snaps.length ? h("div", { class: "xy-snaps" }, snaps.slice(0, 4).map((s) => h("div", { class: "xy-snap-row num" },
          h("span", {}, s.price != null ? `¥${fmtNum(s.price)}` : "—"),
          h("span", { class: "muted" }, s.condition_text || s.spec_text || ""),
          h("span", { class: "muted" }, fmtTime(s.observed_at))))) : null,
        h("div", { class: "btn-row" },
          h("button", { class: "btn btn-xs btn-primary", type: "button", onclick: () => addSnap(w) }, "录入快照"),
          h("button", {
            class: "btn btn-xs btn-ghost",
            type: "button",
            onclick: async () => {
              await api("/api/xianyu/watch", { body: { watch_id: w.id, status: w.status === "paused" ? "watching" : "paused" } });
              await renderXianyu(root);
            },
          }, w.status === "paused" ? "恢复监控" : "暂停"),
          h("button", {
            class: "btn btn-xs btn-ghost danger",
            type: "button",
            onclick: async () => {
              const ok = await confirmDialog({ title: `删除监控「${w.title}」？`, message: "历史挂牌快照也会一并移除。", confirmLabel: "删除", danger: true });
              if (!ok) return;
              await api("/api/xianyu/watch/delete", { body: { watch_id: w.id } });
              toastOk("已删除闲鱼监控");
              await renderXianyu(root);
            },
          }, "删除")));
    })) : emptyState({ art: "tasks", compact: true, title: "暂无闲鱼好价监控", desc: "创建你想蹲守的二手数码/设备预算条件，命中后会自动提醒。", action: { label: "新建第一个监控", icon: "plus", onClick: addWatch } })));
}

/* ---- 13.5 渠道授权、抖音私信勾选器与后台队列 ---- */
const PLAT_CONNECT_DEFS = [
  { key: "douyin", name: "抖音", desc: "同步收藏夹、分享给自己的视频与图文" },
  { key: "bilibili", name: "B站", desc: "同步收藏夹与稍后再看，优先秒提 CC 字幕" },
  { key: "xiaohongshu", name: "小红书", desc: "同步收藏笔记与图文干货，支持分拣台预览" },
  { key: "zhihu", name: "知乎", desc: "同步知乎收藏夹与长文回答" },
  { key: "x", name: "X", desc: "同步 X (Twitter) 书签与推文串" },
  { key: "facebook", name: "Facebook", desc: "同步 Facebook 收藏贴文与视频" },
];

const DM_RULE_OPTIONS = [
  { key: "auto", label: "长期自动拉取" },
  { key: "manual", label: "仅手动" },
  { key: "ignore", label: "永久忽略" },
];

function normalizeDmRule(raw) {
  const v = String(raw || "").trim().toLowerCase();
  if (v === "auto" || v === "always" || v === "whitelist") return "auto";
  if (v === "ignore" || v === "ignored" || v === "block" || v === "blocked" || v === "blacklist") return "ignore";
  return "manual";
}

function resolvePlatformState(platKey, st) {
  const s = isObj(st) ? st : {};
  const worker = (store.summary && store.summary.worker) || {};
  const taskStr = String(worker.current_task || "").toLowerCase();
  const isSyncing = Boolean(s.syncing || String(s.state || "").toLowerCase() === "syncing"
    || (worker.busy && taskStr.includes(String(platKey || "").toLowerCase())));
  if (isSyncing) {
    return { state: "syncing", cls: "is-syncing", label: s.label || "同步中…", badgeCls: "brand" };
  }
  const rawState = String(s.state || s.status || "").toLowerCase();
  if (s.logged_in || rawState === "connected" || rawState === "ok") {
    return { state: "connected", cls: "is-connected", label: s.label || "已连接", badgeCls: "ok" };
  }
  if (s.expired || rawState === "expired" || (s.needs_login && /过期|失效|expired|重登|重新/.test(String(s.label || "")))) {
    return { state: "expired", cls: "is-expired", label: s.label || "登录已过期", badgeCls: "warn" };
  }
  return { state: "disconnected", cls: "is-disconnected", label: s.label || "待连接", badgeCls: "" };
}

function buildPlatformConnectButton(plat, stInfo, onLogin, { size = "sm", includeName = true } = {}) {
  const sz = size === "xs" ? "btn-xs" : "btn-sm";
  if (stInfo.state === "syncing") {
    return h("button", { class: `btn ${sz} btn-secondary`, type: "button", disabled: true }, spinner("同步中…"));
  }
  if (stInfo.state === "connected") {
    const idleText = "✓ 已连接";
    const hoverText = "重新扫码";
    const btn = h("button", {
      class: `btn ${sz} btn-connected`,
      type: "button",
      title: `已连接 ${plat.name}（点击重新扫码授权）`,
      dataset: { idleLabel: idleText, hoverLabel: hoverText },
      onmouseenter: (e) => { e.currentTarget.textContent = hoverText; },
      onmouseleave: (e) => { e.currentTarget.textContent = idleText; },
      onfocus: (e) => { e.currentTarget.textContent = hoverText; },
      onblur: (e) => { e.currentTarget.textContent = idleText; },
      onclick: (e) => onLogin(plat.key, plat.name, e.currentTarget),
    }, idleText);
    return btn;
  }
  if (stInfo.state === "expired") {
    return h("button", {
      class: `btn ${sz} btn-warn`,
      type: "button",
      title: `${plat.name} 登录态已过期，点击扫码续期`,
      onclick: (e) => onLogin(plat.key, plat.name, e.currentTarget),
    }, includeName ? `续期 ${plat.name}` : "立即续期");
  }
  return h("button", {
    class: `btn ${sz} btn-primary`,
    type: "button",
    onclick: (e) => onLogin(plat.key, plat.name, e.currentTarget),
  }, includeName ? `扫码连接${plat.name}` : "扫码连接");
}

async function loadDmConversations({ force = false, silent = false, bg = false } = {}) {
  const dp = store.dmPicker;
  if (dp.loading) return;
  if (dp.loaded && !force && !silent && !bg) return;
  if (!silent && !(dp.items && dp.items.length)) dp.loading = true;
  dp.error = null;
  try {
    const endpoint = force
      ? "/api/channels/dm_conversations?refresh=1&bg=1"
      : (bg ? "/api/channels/dm_conversations?bg=1" : "/api/channels/dm_conversations");
    const res = await api(endpoint);
    const rawItems = (res && (res.conversations || res.items)) || [];
    const ruleMap = isObj(res && res.rules) ? Object.assign({}, res.rules) : {};
    const items = rawItems.map((it) => {
      if (typeof it === "string") {
        return { contact: it, rule: normalizeDmRule(ruleMap[it]), count: 0, preview: "", avatar: "" };
      }
      const contact = String(it.contact || it.name || it.peer_name || it.title || it.id || "").trim();
      const rule = normalizeDmRule(it.rule || it.mode || it.policy || ruleMap[contact]);
      if (contact) ruleMap[contact] = rule;
      return {
        contact,
        rule,
        count: Number(it.count ?? it.message_count ?? it.item_count ?? 0) || 0,
        ingestedCount: Number(it.ingested_count ?? 0) || 0,
        preview: String(it.preview || it.last_msg || it.last_message || it.snippet || it.subtitle || "").trim(),
        avatar: String(it.avatar || it.avatar_url || it.head_img || it.icon || "").trim(),
        updated_at: it.updated_at || it.last_time || "",
      };
    }).filter((x) => x.contact);
    Object.entries(ruleMap).forEach(([name, rule]) => {
      if (name && !items.some((x) => x.contact === name)) {
        items.push({ contact: name, rule: normalizeDmRule(rule), count: 0, preview: "", avatar: "" });
      }
    });
    if (items.length || !dp.items || !dp.items.length) {
      dp.items = items;
    }
    dp.rules = ruleMap;
    dp.loaded = true;
    dp.refreshing = !!(res && res.refreshing);
    dp.lastRefreshedAt = Date.now();
  } catch (e) {
    if (!dp.items || !dp.items.length) dp.error = e;
  } finally {
    dp.loading = false;
  }
}

function prefetchChannelsStudio() {
  const st = store.studio;
  Promise.all([
    api("/api/channels").then((r) => { if (r) st.channelsData = r; }).catch(() => {}),
    api("/api/jobs").then((r) => { if (r && r.items) st.jobs = r.items; }).catch(() => {}),
    api("/api/settings").then((r) => { if (isObj(r)) st.settings = r; }).catch(() => {}),
    loadDmConversations({ bg: true, silent: true }).catch(() => {}),
    loadStudioPreview("douyin", "collection").catch(() => {}),
  ]).catch(() => {});
}

async function saveDmContactRule(contact, nextRule, onRedraw) {
  const name = String(contact || "").trim();
  if (!name) return;
  const dp = store.dmPicker;
  const rule = normalizeDmRule(nextRule);
  const prevRule = dp.rules[name];
  dp.rules[name] = rule;
  const hit = dp.items.find((x) => x.contact === name);
  if (hit) hit.rule = rule;
  else dp.items.unshift({ contact: name, rule, count: 0, preview: "" });
  if (onRedraw) onRedraw();
  try {
    await api("/api/channels/dm_rules", {
      body: { contact: name, rule, mode: rule, rules: dp.rules },
    });
    const lbl = (DM_RULE_OPTIONS.find((o) => o.key === rule) || {}).label || rule;
    toastOk(`已将「${name}」设为「${lbl}」`);
  } catch (e) {
    if (prevRule === undefined) delete dp.rules[name];
    else dp.rules[name] = prevRule;
    if (hit) hit.rule = prevRule || "manual";
    if (onRedraw) onRedraw();
    toastError(e);
  }
}

function buildDouyinDmPicker(onRedraw) {
  const dp = store.dmPicker;
  const manualIn = h("input", {
    class: "input input-sm",
    placeholder: "手动输入私信联系人昵称（如：文件传输助手 / 师兄）…",
    "aria-label": "手动添加私信联系人",
  });
  const addForm = h("form", {
    class: "inline-form dm-picker-add",
    onsubmit: async (e) => {
      e.preventDefault();
      const name = manualIn.value.trim();
      if (!name) return;
      manualIn.value = "";
      await saveDmContactRule(name, "auto", onRedraw);
    },
  }, manualIn, h("button", { class: "btn btn-xs btn-secondary", type: "submit" }, "加入长期自动拉取"));

  let body = null;
  if (dp.open) {
    if (dp.loading) {
      body = h("div", { class: "dm-picker-body muted" }, spinner("正在拉取抖音私信会话列表…"));
    } else if (dp.error) {
      body = h("div", { class: "dm-picker-body" },
        h("p", { class: "muted" }, errText(dp.error)),
        h("button", {
          class: "btn btn-xs btn-ghost",
          type: "button",
          onclick: async () => { await loadDmConversations({ force: true }); onRedraw(); },
        }, "重试拉取"),
        addForm);
    } else {
      body = h("div", { class: "dm-picker-body" },
        h("div", { class: "dm-picker-toolbar" },
          h("span", { class: "muted num" }, dp.items.length ? `共 ${dp.items.length} 个私信联系人，点击右侧一键切换拉取策略` : "暂未发现近期私信会话，请先扫码连接抖音或下方手动添加联系人"),
          h("button", {
            class: "btn btn-xs btn-ghost",
            type: "button",
            onclick: async () => { await loadDmConversations({ force: true }); onRedraw(); },
          }, icon("refresh", "ic ic-xs"), "刷新联系人")),
        dp.items.length ? h("div", { class: "dm-contact-list" }, dp.items.map((item) => h("div", { class: `dm-contact-row dm-rule-${item.rule}` },
          h("div", { class: "dm-contact-info" },
            h("strong", { class: "dm-contact-name" }, item.contact),
            item.count > 0 ? h("span", { class: "muted num" }, `${item.count} 条分享`) : null,
            item.preview ? h("span", { class: "muted dm-contact-prev" }, item.preview) : null),
          h("div", { class: "dm-rule-seg seg", role: "group", "aria-label": `${item.contact} 拉取规则` },
            DM_RULE_OPTIONS.map((opt) => h("button", {
              class: "btn btn-xs " + (item.rule === opt.key ? (opt.key === "auto" ? "btn-primary" : opt.key === "ignore" ? "btn-warn" : "btn-secondary") : "btn-ghost"),
              type: "button",
              "aria-pressed": String(item.rule === opt.key),
              onclick: () => saveDmContactRule(item.contact, opt.key, onRedraw),
            }, opt.label)))))) : null,
        addForm);
    }
  }

  return h("div", { class: "dm-picker" + (dp.open ? " is-open" : "") },
    h("button", {
      class: "btn btn-xs btn-secondary dm-picker-toggle",
      type: "button",
      "aria-expanded": String(dp.open),
      onclick: async () => {
        dp.open = !dp.open;
        onRedraw();
        if (dp.open && !dp.loaded) {
          await loadDmConversations({ force: true });
          onRedraw();
        }
      },
    }, icon(dp.open ? "chevron-down" : "chevron-right", "ic ic-xs"), "选择私信联系人", dp.loaded && dp.items.length ? h("span", { class: "muted num" }, `（${dp.items.length}）`) : null),
    body);
}

/* ---- 13.6 三栏 Apple Liquid Glass「平台与同步」工作室 ---- */
const STUDIO_PLATFORMS = [
  {
    key: "douyin",
    name: "抖音",
    subs: [
      { key: "collection", label: "收藏夹", lane: "douyin_collection", settingKey: "douyin_collection" },
      { key: "like", label: "喜欢", lane: "douyin_like", settingKey: "douyin_like" },
      { key: "watch_later", label: "稍后再看", lane: "douyin_watch_later", settingKey: "douyin_watch_later" },
      { key: "dm", label: "私信", lane: "douyin_dm", settingKey: "douyin_dm" },
    ],
  },
  {
    key: "bilibili",
    name: "B站",
    subs: [
      { key: "favorites", label: "收藏夹", lane: "bilibili_favorites", settingKey: "bilibili_favorites" },
      { key: "toview", label: "稍后再看", lane: "bilibili_toview", settingKey: "bilibili_toview" },
    ],
  },
  {
    key: "xiaohongshu",
    name: "小红书",
    subs: [{ key: "favorites", label: "收藏与笔记", lane: "xiaohongshu", settingKey: "xiaohongshu" }],
  },
  {
    key: "zhihu",
    name: "知乎",
    subs: [{ key: "favorites", label: "收藏与笔记", lane: "zhihu", settingKey: "zhihu" }],
  },
  {
    key: "x",
    name: "X",
    subs: [{ key: "bookmarks", label: "收藏与笔记", lane: "x", settingKey: "x" }],
  },
  {
    key: "facebook",
    name: "Facebook",
    subs: [{ key: "saved", label: "收藏与笔记", lane: "facebook", settingKey: "facebook" }],
  },
];

const STUDIO_DM_POLICY_SHORT = [
  { key: "auto", label: "自动", fullLabel: "长期自动拉取" },
  { key: "manual", label: "手动", fullLabel: "仅手动" },
  { key: "ignore", label: "忽略", fullLabel: "永久忽略" },
];

const STUDIO_RANGE_OPTIONS = [
  { key: "full_history", label: "全部历史", mode: "full_history", days: 365 },
  { key: "recent_7d", label: "近7天", mode: "recent_days", days: 7 },
  { key: "recent_30d", label: "近30天", mode: "recent_days", days: 30 },
];

function buildLiveSyncTelemetryNode(platDef, subDef, activeState, loginPlat, chMatch) {
  const w = (store.summary && store.summary.worker) || {};
  const prog = (w && w.sync_progress) || ((store.studio.channelsData || {}).sync_progress) || {};
  const cont = (w && w.continuous_sync) || {};
  const queued = Number(w.queued_jobs || 0);
  const platKey = String((platDef && platDef.key) || "").toLowerCase();
  const laneKey = String((subDef && subDef.lane) || "").toLowerCase();
  const taskStr = String(w.current_task || "").toLowerCase();
  const progPlat = String(prog.platform || "").toLowerCase();
  const progLane = String(prog.lane || "").toLowerCase();
  const contCooling = Boolean(cont.active && laneKey === "douyin_dm" && !w.busy && !prog.active);

  const isBusyHere = Boolean(
    (prog.active && (!progPlat || progPlat === platKey || progLane === laneKey))
    || (w.busy && (!taskStr || taskStr.includes(platKey) || taskStr.includes(laneKey) || taskStr.includes("内容") || taskStr.includes("全")))
    || (activeState && activeState.state === "syncing")
    || contCooling
  );

  if (!isBusyHere) {
    const lastMsg = chMatch && chMatch.health && chMatch.health.message ? String(chMatch.health.message).trim() : "";
    return h("div", { class: "ch-sync-idle-wrap" },
      buildPlatformConnectButton(
        { key: platDef.key, name: platDef.name },
        activeState,
        loginPlat,
        { size: "sm", includeName: true },
      ),
      lastMsg && lastMsg !== "就绪，等待同步"
        ? h("div", { class: "ch-sync-last-msg muted" }, lastMsg)
        : null);
  }

  const pulledTotal = Number(prog.pulled_total || cont.pulled_total || 0);
  const candTotal = Number(prog.candidates_total || cont.candidates_total || 0);
  if (contCooling) {
    const waitSec = Math.max(1, Math.ceil(Number(cont.next_at || 0) - Date.now() / 1000));
    const overallPct = candTotal > 0 ? Math.min(100, Math.round((pulledTotal / candTotal) * 100)) : 0;
    return h("div", { class: "ch-sync-live-card", role: "status", "aria-live": "polite" },
      h("div", { class: "ch-sync-live-head" },
        h("span", { class: "ch-sync-pulse-dot", "aria-hidden": "true" }),
        h("strong", { class: "ch-sync-phase" }, `冷却 ${waitSec}s 后自动续跑第 ${cont.batch_round || 2} 批`),
        candTotal > 0 ? h("span", { class: "ch-sync-pct num" }, `${overallPct}%`) : null),
      h("div", { class: "ch-sync-bar-track" },
        h("div", { class: "ch-sync-bar-fill", style: { width: `${Math.max(4, overallPct)}%` } })),
      h("div", { class: "ch-sync-counters num" },
        candTotal > 0 ? h("span", { class: "cnt-ok" }, `已拉取 ${pulledTotal} / 共 ${candTotal} 条`) : null,
        h("button", {
          class: "btn btn-xs btn-ghost",
          style: { marginLeft: "auto" },
          type: "button",
          onclick: async () => {
            await api("/api/channels/dm_sync_stop", { body: {} });
            toastInfo("已暂停连续分批同步");
            pollSummary();
          },
        }, "暂停")));
  }

  const total = Number(prog.total || 0);
  const cur = Number(prog.current || 0);
  const pct = total > 0 ? Math.min(100, Math.max(4, Math.round((cur / total) * 100))) : 0;
  const phaseTxt = String(prog.phase || w.current_task || "正在同步中…").trim();
  const logs = Array.isArray(w.recent_logs) ? w.recent_logs : [];
  const lastLog = logs.length ? String(logs[logs.length - 1]).replace(/^\[\d{2}:\d{2}:\d{2}\]\s*/, "").trim() : "";
  const detailTxt = String(prog.item_title || lastLog || "后台正在顺序处理，请稍候…").trim();

  return h("div", { class: "ch-sync-live-card", role: "status", "aria-live": "polite" },
    h("div", { class: "ch-sync-live-head" },
      h("span", { class: "ch-sync-pulse-dot", "aria-hidden": "true" }),
      h("strong", { class: "ch-sync-phase" }, phaseTxt),
      total > 0
        ? h("span", { class: "ch-sync-pct num" }, `${pct}%`)
        : (queued > 0 ? h("span", { class: "ch-sync-pct num" }, `排队 ${queued}`) : null)),
    h("div", { class: "ch-sync-bar-track" },
      h("div", {
        class: "ch-sync-bar-fill" + (total > 0 ? "" : " is-indeterminate"),
        style: total > 0 ? { width: `${pct}%` } : {},
      })),
    h("div", { class: "ch-sync-counters num" },
      candTotal > 0 ? h("span", { class: "cnt-ok" }, `已拉 ${pulledTotal}/${candTotal}`) : null,
      h("span", { class: "cnt-ok" }, `本批 +${Number(prog.new_ok || 0)}`),
      Number(prog.failed || 0) > 0 ? h("span", { class: "cnt-err" }, `失败 ${Number(prog.failed || 0)}`) : null,
      queued > 0 ? h("span", {}, `待跑 ${queued}`) : null),
    detailTxt ? h("div", { class: "ch-sync-detail muted", title: detailTxt }, detailTxt) : null);
}

function studioPlatformIconNode(platKey, size = 22) {
  if (window.ZhishuIcons && typeof window.ZhishuIcons.platformLogoNode === "function") {
    const svg = window.ZhishuIcons.platformLogoNode(platKey, size);
    if (svg) return h("span", { class: "ch-plat-svg", "aria-hidden": "true" }, svg);
  }
  return brandChip(platKey, "sm");
}

function studioInitialTint(name) {
  const palette = ["#2563EB", "#0EA5E9", "#10B981", "#8B5CF6", "#F59E0B", "#EC4899"];
  const s = String(name || "?");
  let hash = 0;
  for (let i = 0; i < s.length; i++) hash = (hash * 31 + s.charCodeAt(i)) >>> 0;
  return palette[hash % palette.length];
}

function buildDmAvatarNode(item) {
  const initial = (String(item.contact || "?").trim().slice(0, 1) || "?").toUpperCase();
  const fallback = () => h("span", {
    class: "ch-dm-avatar ch-dm-avatar-fallback",
    style: { background: studioInitialTint(item.contact) },
    "aria-hidden": "true",
  }, initial);
  const url = safeUrl(item.avatar);
  if (!url) return fallback();
  const wrap = h("span", { class: "ch-dm-avatar-wrap" });
  const img = h("img", {
    class: "ch-dm-avatar",
    src: url,
    alt: item.contact || "联系人头像",
    loading: "lazy",
    decoding: "async",
    referrerPolicy: "no-referrer",
    referrerpolicy: "no-referrer",
    onerror: () => { wrap.replaceWith(fallback()); },
  });
  wrap.appendChild(img);
  return wrap;
}

function resolvePreviewCoverUrl(item) {
  if (!item || typeof item !== "object") return "";
  const ex = isObj(item.extra) ? item.extra : {};
  const assets = Array.isArray(item.assets) ? item.assets : [];
  const candidates = [
    item.cover_url,
    item.cover,
    item.thumbnail,
    item.thumb_url,
    item.keyframe_url,
    ex.cover_url,
    ex.thumbnail_url,
    assets[0] && assets[0].url,
  ];
  for (const c of candidates) {
    if (!c) continue;
    const s = String(c).trim();
    if (s.startsWith("/")) return s;
    const u = safeUrl(s);
    if (u) return u;
  }
  return "";
}

function studioGetActivePlatformDef() {
  return STUDIO_PLATFORMS.find((p) => p.key === store.studio.platform) || STUDIO_PLATFORMS[0];
}

function studioGetActiveSubDef(platDef) {
  const p = platDef || studioGetActivePlatformDef();
  return p.subs.find((s) => s.key === store.studio.sub) || p.subs[0];
}

async function loadStudioPreview(platform, sub, { force = false } = {}) {
  const key = `${platform}:${sub}`;
  const st = store.studio;
  if (!force && st.previewCache[key]) return st.previewCache[key];
  st.previewLoading = true;
  st.previewError = null;
  try {
    const res = await api(`/api/channels/preview?platform=${encodeURIComponent(platform)}&sub=${encodeURIComponent(sub)}`);
    const items = Array.isArray(res && res.items) ? res.items : (Array.isArray(res) ? res : []);
    indexRecords(items.filter((x) => x && x.record_id));
    st.previewCache[key] = items;
    return items;
  } catch (e) {
    // 兼容后端暂未开启 /api/channels/preview 时，平滑降级读取本地馆藏记录
    try {
      const fb = await api("/api/records" + qs({ platform, limit: 24 }));
      const raw = (fb && fb.items) || [];
      const subLaneMap = {
        "douyin:collection": "douyin_collection",
        "douyin:like": "douyin_like",
        "douyin:dm": "douyin_dm",
        "bilibili:favorites": "bilibili_favorites",
        "bilibili:toview": "bilibili_toview",
      };
      const wantLane = subLaneMap[key];
      const matched = wantLane
        ? raw.filter((r) => String(r.source_channel || r.source || "").includes(wantLane) || (wantLane === "douyin_collection" && !String(r.source_channel || "").includes("like") && !String(r.source_channel || "").includes("dm")))
        : raw;
      const items = matched.length ? matched : raw;
      indexRecords(items);
      st.previewCache[key] = items;
      return items;
    } catch (e2) {
      st.previewError = e2 || e;
      return [];
    }
  } finally {
    st.previewLoading = false;
  }
}

async function renderChannelsStudio(root) {
  if (!root) return;
  const st = store.studio;
  const headAct = $("#ch-head-actions");

  const hasWarmStudio = !!(st.channelsData && Array.isArray(st.channelsData.channels));
  const revalidateStudioBase = async () => {
    const [chRes, jobRes, setRes] = await Promise.all([
      api("/api/channels"),
      api("/api/jobs"),
      api("/api/settings").catch(() => ({})),
    ]);
    st.channelsData = chRes || {};
    st.jobs = (jobRes && jobRes.items) || [];
    st.settings = isObj(setRes) ? setRes : {};
  };

  if (!hasWarmStudio) {
    try {
      await revalidateStudioBase();
    } catch (e) {
      mount(root, errorState(e, () => renderChannelsStudio(root), "平台与同步加载失败"));
      return;
    }
  }

  const loginPlat = async (platKey, platName, btn) => {
    const r = await run(btn, () => api("/api/channels/login", { body: { platform: platKey } }));
    if (r) toastInfo(r.message || `正在打开 ${platName} 扫码窗口`);
  };

  const syncLane = async (lane, title, btn) => {
    const body = lane ? { lane } : {};
    await run(btn, () => api("/api/channels/sync", { body }), { ok: title ? `已触发同步「${title}」` : "已提交全平台同步任务" });
    pollSummary();
  };

  const openPreviewItem = async (item, cardEl) => {
    if (item && item.record_id) {
      go("workbench", item.record_id);
      return;
    }
    const url = safeUrl(item && (item.source_url || item.url || item.link));
    if (!url) {
      toastInfo("该条目暂无可打开的详情链接");
      return;
    }
    const r = await run(cardEl, () => api("/api/ingest", { body: { input: url, source: `${st.platform}_${st.sub}` }, timeout: 60000 }));
    if (r && r.result && r.result.record_id) {
      go("workbench", r.result.record_id);
    } else if (r) {
      handleIngestFeedback(r);
    }
  };

  const saveStudioPolicy = async (patch, successMsg) => {
    if (st.savingPolicy) return;
    st.savingPolicy = true;
    try {
      const res = await api("/api/settings", { body: patch });
      if (res && isObj(res.settings)) st.settings = res.settings;
      else st.settings = Object.assign({}, st.settings || {}, patch);
      if (successMsg) toastOk(successMsg);
    } catch (e) {
      toastError(e);
    } finally {
      st.savingPolicy = false;
      drawStudio();
    }
  };

  const ensureMiddleData = async ({ force = false } = {}) => {
    const platDef = studioGetActivePlatformDef();
    const subDef = studioGetActiveSubDef(platDef);
    if (subDef.key === "dm") {
      const dp = store.dmPicker;
      const stale = !dp.lastRefreshedAt || (Date.now() - dp.lastRefreshedAt > 10 * 60 * 1000);
      if (force || !dp.loaded || stale) {
        drawStudio();
        await loadDmConversations({ force: !!force, bg: !force, silent: !!(dp.items && dp.items.length) });
        drawStudio();
      }
      if (dp.refreshing) {
        if (st.dmContactsPollTimer) clearTimeout(st.dmContactsPollTimer);
        st.dmContactsPollTimer = setTimeout(async () => {
          await loadDmConversations({ silent: true });
          if (store.view === "channels") drawStudio();
          if (dp.refreshing && store.view === "channels") ensureMiddleData({ force: false });
        }, 2500);
      }
    } else {
      const cacheKey = `${platDef.key}:${subDef.key}`;
      if (force || !st.previewCache[cacheKey]) {
        st.previewLoading = true;
        drawStudio();
        await loadStudioPreview(platDef.key, subDef.key, { force });
        drawStudio();
      }
    }
  };

  const drawStudio = () => {
    const chData = st.channelsData || {};
    const ps = chData.platform_status || {};
    const chList = chData.channels || [];
    const jobs = st.jobs || [];
    const settings = st.settings || {};
    const platDef = studioGetActivePlatformDef();
    const subDef = studioGetActiveSubDef(platDef);
    const activeState = resolvePlatformState(platDef.key, ps[platDef.key]);
    const stats = (store.summary && store.summary.stats) || {};
    const lanUrl = (store.summary && store.summary.lan_url) || "";

    if (headAct) {
      mount(headAct,
        h("button", {
          class: "btn btn-sm btn-ghost",
          type: "button",
          onclick: () => { st.showOps = !st.showOps; drawStudio(); },
        }, icon("list", "ic ic-xs"), st.showOps ? "收起队列与维护" : `队列与维护（${jobs.length}）`),
        h("button", {
          class: "btn btn-sm btn-primary",
          type: "button",
          onclick: (e) => syncLane("", "", e.currentTarget),
        }, icon("refresh", "ic ic-xs"), "立即同步全部"));
    }

    // ---- 左栏（~210px）：竖排全部 6 平台 + 官方彩色 SVG + 语义状态灯 ----
    const leftCol = h("aside", { class: "ch-studio-left ch-glass", "aria-label": "内容平台列表" },
      h("div", { class: "ch-col-head" },
        h("span", { class: "ch-col-title" }, "内容平台"),
        h("span", { class: "muted num" }, `${STUDIO_PLATFORMS.length}`)),
      h("div", { class: "ch-plat-list", role: "listbox", "aria-label": "选择平台" }, STUDIO_PLATFORMS.map((p) => {
        const stInfo = resolvePlatformState(p.key, ps[p.key]);
        const isActive = p.key === platDef.key;
        const shortStatus = stInfo.state === "connected" ? "已连接" : stInfo.state === "expired" ? "已过期" : stInfo.state === "syncing" ? "同步中" : "待连接";
        return h("button", {
          class: `ch-plat-item ${stInfo.cls}${isActive ? " is-active" : ""}`,
          type: "button",
          role: "option",
          "aria-selected": String(isActive),
          dataset: { platform: p.key },
          onclick: () => {
            if (st.platform === p.key) return;
            st.platform = p.key;
            st.sub = p.subs[0].key;
            drawStudio();
            ensureMiddleData();
          },
        },
          studioPlatformIconNode(p.key, 22),
          h("span", { class: "ch-plat-meta" },
            h("span", { class: "ch-plat-name" }, p.name),
            h("span", { class: "ch-plat-sub" }, shortStatus)),
          h("span", { class: `ch-status-dot ${stInfo.cls}`, title: stInfo.label, "aria-label": stInfo.label }));
      })));

    // ---- 中栏（flex: 1）：顶部子通道胶囊 + 私信联系人 / 封面网格 ----
    const subCapsules = h("div", { class: "ch-sub-pills", role: "tablist", "aria-label": `${platDef.name} 子通道` },
      platDef.subs.map((s) => h("button", {
        class: "ch-sub-pill" + (s.key === subDef.key ? " is-active" : ""),
        type: "button",
        role: "tab",
        "aria-selected": String(s.key === subDef.key),
        dataset: { sub: s.key },
        onclick: () => {
          if (st.sub === s.key) return;
          st.sub = s.key;
          drawStudio();
          ensureMiddleData();
        },
      }, s.label)));

    let midBody = null;
    if (subDef.key === "dm") {
      const dp = store.dmPicker;
      const manualIn = h("input", {
        class: "input input-sm",
        placeholder: "手动添加私信联系人昵称…",
        "aria-label": "手动添加私信联系人",
      });
      const addForm = h("form", {
        class: "inline-form ch-dm-add",
        onsubmit: async (e) => {
          e.preventDefault();
          const name = manualIn.value.trim();
          if (!name) return;
          manualIn.value = "";
          await saveDmContactRule(name, "auto", drawStudio);
        },
      }, manualIn, h("button", { class: "btn btn-xs btn-secondary", type: "submit" }, "设为自动"));

      const loadDmMessages = async (contactName, { force = false, scrolls = 0, full = false, silent = false } = {}) => {
        if (!contactName) return;
        st.selectedDmContact = contactName;
        st.dmMsgCache = st.dmMsgCache || {};
        if (!silent) st.dmMsgLoading = true;
        st.dmMsgError = "";
        drawStudio();
        try {
          const res = await api(`/api/channels/dm_messages?contact=${encodeURIComponent(contactName)}&refresh=${force ? "1" : "0"}&scrolls=${scrolls}&full=${full ? "1" : "0"}&limit=5000`);
          st.dmMsgCache[contactName] = {
            items: Array.isArray(res && res.items) ? res.items : [],
            totalIndexed: Number((res && res.total_indexed) || (res && res.items && res.items.length) || 0),
            liveCount: Number((res && res.live_count) || 0),
            ingestedCount: Number((res && res.ingested_count) || 0),
            scanning: !!(res && res.scanning),
          };
          st.dmMsgError = String((res && res.error) || "");
          if (st.dmMsgCache[contactName].scanning) {
            if (st.dmScanTimer) clearTimeout(st.dmScanTimer);
            st.dmScanTimer = setTimeout(() => {
              if (st.selectedDmContact === contactName) loadDmMessages(contactName, { silent: true });
            }, 3000);
          } else if (!force && !full && !silent && scrolls === 0 && st.dmMsgCache[contactName].liveCount === 0 && !st.dmMsgError) {
            st.dmMsgLoading = true;
            drawStudio();
            const liveRes = await api(`/api/channels/dm_messages?contact=${encodeURIComponent(contactName)}&refresh=1&scrolls=0&limit=5000`);
            st.dmMsgCache[contactName] = {
              items: Array.isArray(liveRes && liveRes.items) ? liveRes.items : st.dmMsgCache[contactName].items,
              totalIndexed: Number((liveRes && liveRes.total_indexed) || (liveRes && liveRes.items && liveRes.items.length) || 0),
              liveCount: Number((liveRes && liveRes.live_count) || 0),
              ingestedCount: Number((liveRes && liveRes.ingested_count) || 0),
              scanning: !!(liveRes && liveRes.scanning),
            };
            st.dmMsgError = String((liveRes && liveRes.error) || "");
          }
        } catch (err) {
          st.dmMsgError = errText(err);
        } finally {
          st.dmMsgLoading = false;
          drawStudio();
        }
      };

      const selectedContact = st.selectedDmContact || "";
      const selectedItem = selectedContact ? (dp.items.find((x) => x.contact === selectedContact) || { contact: selectedContact, avatar: "", rule: "manual" }) : null;
      const msgBucket = selectedContact && st.dmMsgCache ? (st.dmMsgCache[selectedContact] || { items: [], liveCount: 0, ingestedCount: 0 }) : null;
      const dmQuery = String(st.dmFilterQuery || "").trim().toLowerCase();
      const allDmItems = (msgBucket && msgBucket.items) || [];
      const filteredDmItems = dmQuery
        ? allDmItems.filter((m) => [m.title, m.dm_note, m.summary, m.aweme_id].some((v) => String(v || "").toLowerCase().includes(dmQuery)))
        : allDmItems;
      const renderCap = Math.max(120, Number(st.dmRenderLimit || 120));
      const visibleDmItems = filteredDmItems.slice(0, renderCap);

      const contPlan = (store.summary && store.summary.worker && store.summary.worker.continuous_sync) || {};
      const isContRunningHere = Boolean(contPlan.active && (!contPlan.contact || contPlan.contact === selectedContact));
      const totalIndexedCnt = Number((msgBucket && (msgBucket.totalIndexed || allDmItems.length)) || 0);
      const ingestedHereCnt = Number((msgBucket && msgBucket.ingestedCount) || allDmItems.filter((x) => x && x.ingested).length || 0);

      midBody = selectedItem
        ? h("div", { class: "ch-dm-stage ch-dm-thread" },
            h("div", { class: "ch-dm-sticky-header" },
              h("div", { class: "ch-dm-top-row" },
                h("div", { class: "ch-dm-thread-head" },
                  h("button", {
                    class: "btn btn-secondary ch-dm-back-btn",
                    type: "button",
                    onclick: () => { st.selectedDmContact = ""; st.dmRenderLimit = 120; st.dmFilterQuery = ""; drawStudio(); },
                  }, icon("arrow-left", "ic ic-sm"), "返回联系人"),
                  buildDmAvatarNode(selectedItem),
                  h("strong", { class: "ch-dm-name" }, selectedItem.contact))),
              h("div", { class: "ch-dm-progress-row" },
                h("span", { class: "pill pill-high num" }, `已拉取 ${ingestedHereCnt} / 共 ${totalIndexedCnt} 条`),
                isContRunningHere
                  ? h("button", {
                      class: "btn btn-xs btn-warn",
                      type: "button",
                      onclick: async (e) => {
                        await run(e.currentTarget, () => api("/api/channels/dm_sync_stop", { body: {} }), {
                          ok: () => "已暂停连续分批同步",
                        });
                        pollSummary();
                        drawStudio();
                      },
                    }, "暂停连续同步")
                  : h("button", {
                      class: "btn btn-xs btn-primary",
                      type: "button",
                      onclick: async (e) => {
                        await run(e.currentTarget, () => api("/api/channels/dm_ingest", { body: { contact: selectedItem.contact, continuous: true } }), {
                          ok: () => `已开启「${selectedItem.contact}」按批连续全量同步`,
                        });
                        pollSummary();
                        scheduleSyncRefresh();
                      },
                    }, "按批全量同步")),
              h("div", { class: "ch-dm-action-rail" },
                h("button", {
                  class: "btn btn-xs btn-ghost",
                  type: "button",
                  disabled: !!st.dmMsgLoading,
                  onclick: () => loadDmMessages(selectedItem.contact, { force: true, scrolls: 0 }),
                }, icon("refresh", "ic ic-xs"), "读取最新"),
                h("button", {
                  class: "btn btn-xs btn-secondary",
                  type: "button",
                  disabled: !!st.dmMsgLoading || !!(msgBucket && msgBucket.scanning),
                  onclick: () => loadDmMessages(selectedItem.contact, { full: true }),
                }, (msgBucket && msgBucket.scanning) ? "后台慢速拉取全部中…" : "拉取全部历史"),
                h("button", {
                  class: "btn btn-xs btn-ghost",
                  type: "button",
                  onclick: async (e) => {
                    const r = await run(e.currentTarget, () => api("/api/records/redehydrate", { body: { only_incomplete: true, limit: 10 } }), {
                      ok: (res) => `已用 AI 重新审片脱水 ${(res && res.updated) || 0} 条`,
                    });
                    if (r) loadDmMessages(selectedItem.contact, { force: false, scrolls: 0 });
                  },
                }, "重跑 AI 脱水"),
                h("input", {
                  class: "input input-xs",
                  style: { marginLeft: "auto", minWidth: "150px", padding: "4px 10px", fontSize: "12px", borderRadius: "8px" },
                  type: "search",
                  placeholder: "筛选附言 / 标题 / 编号…",
                  value: st.dmFilterQuery || "",
                  oninput: (e) => { st.dmFilterQuery = e.target.value; st.dmRenderLimit = 120; drawStudio(); },
                }))),
            st.dmMsgError ? h("div", { class: "ch-dm-err muted" }, st.dmMsgError) : null,
            st.dmMsgLoading
              ? h("div", { class: "ch-mid-loading muted" }, spinner(`正在读取「${selectedItem.contact}」的私信视频与附言…`))
              : visibleDmItems.length
                ? h("div", { class: "ch-dm-msg-list" },
                    ...visibleDmItems.map((m) => h("div", {
                      class: "ch-dm-msg-card" + (m.ingested ? " is-ingested" : ""),
                    },
                      h("div", { class: "ch-dm-msg-main" },
                        h("div", { class: "ch-dm-msg-head" },
                          h("strong", { class: "ch-dm-msg-title" }, m.title || `抖音视频 ${m.aweme_id}`),
                          m.ingested
                            ? h("span", { class: "pill pill-high" }, "已收录")
                            : h("span", { class: "pill pill-unrated" }, "未收录")),
                        m.dm_note ? h("div", { class: "card-intent-bar" },
                          h("span", { class: "card-intent-tag" }, "附言"),
                          h("span", { class: "card-intent-txt" }, m.dm_note)) : null,
                        m.summary ? h("div", { class: "ch-dm-msg-summary muted" }, m.summary) : null),
                      h("div", { class: "ch-dm-msg-actions" },
                        m.ingested
                          ? h("button", {
                              class: "btn btn-xs btn-secondary",
                              type: "button",
                              onclick: () => go("workbench", m.record_id),
                            }, "进入工作台")
                          : h("button", {
                              class: "btn btn-xs " + (m._queued ? "btn-secondary" : "btn-primary"),
                              type: "button",
                              disabled: !!m._queued,
                              onclick: async (e) => {
                                m._queued = true;
                                drawStudio();
                                await run(e.currentTarget, () => api("/api/channels/dm_ingest", {
                                  body: { aweme_id: m.aweme_id, contact: selectedItem.contact, dm_note: m.dm_note || "" },
                                }), { ok: () => "已优先加入拉取队列" });
                                pollSummary();
                                scheduleSyncRefresh();
                              },
                            }, m._queued ? "排队中…" : "拉取入库"),
                        m.source_url ? h("a", {
                          class: "btn btn-xs btn-ghost",
                          href: safeUrl(m.source_url),
                          target: "_blank",
                          rel: "noopener",
                        }, "原链") : null))),
                    filteredDmItems.length > visibleDmItems.length
                      ? (() => {
                          const dmSentinel = h("div", {
                            class: "ch-dm-auto-more",
                            style: { display: "flex", gap: "8px", justifyContent: "center", padding: "12px 0" },
                          },
                            h("button", {
                              class: "btn btn-xs btn-secondary",
                              type: "button",
                              onclick: () => { st.dmRenderLimit = renderCap + 300; drawStudio(); },
                            }, `滚动自动展开（已展示 ${visibleDmItems.length} / 共 ${filteredDmItems.length} 条）`),
                            h("button", {
                              class: "btn btn-xs btn-ghost",
                              type: "button",
                              onclick: () => { st.dmRenderLimit = filteredDmItems.length; drawStudio(); },
                            }, "展开全部"));
                          if (typeof IntersectionObserver !== "undefined") {
                            requestAnimationFrame(() => {
                              if (!dmSentinel.isConnected) return;
                              const scrollRoot = dmSentinel.closest(".ch-dm-msg-list") || null;
                              const io = new IntersectionObserver((entries) => {
                                if (entries.some((en) => en.isIntersecting)) {
                                  io.disconnect();
                                  st.dmRenderLimit = renderCap + 300;
                                  drawStudio();
                                }
                              }, { root: scrollRoot, rootMargin: "220px 0px" });
                              io.observe(dmSentinel);
                            });
                          }
                          return dmSentinel;
                        })()
                      : null)
                : h("div", { class: "ch-mid-empty" },
                    h("p", { class: "muted" }, "该会话暂未读取到分享视频，点右上角「读取最新消息」重新拉取。")))
        : h("div", { class: "ch-dm-stage" },
            h("div", { class: "ch-mid-toolbar" },
              h("span", { class: "muted num" },
                (dp.loading && !dp.items.length)
                  ? "正在读取私信联系人…"
                  : `共 ${dp.items.length} 位联系人${dp.refreshing ? " · 后台自动刷新中…" : "（点击查看消息与视频）"}`),
              h("button", {
                class: "btn btn-xs btn-ghost",
                type: "button",
                disabled: dp.loading || dp.refreshing,
                onclick: () => ensureMiddleData({ force: true }),
              }, icon("refresh", "ic ic-xs"), dp.refreshing ? "刷新中…" : "刷新联系人")),
            (dp.loading && !dp.items.length)
              ? h("div", { class: "ch-mid-loading muted" }, spinner("正在拉取私信联系人…"))
              : dp.error
                ? h("div", { class: "ch-mid-empty" },
                    h("p", { class: "muted" }, errText(dp.error)),
                    h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: () => ensureMiddleData({ force: true }) }, "重试"))
                : dp.items.length
                  ? h("div", { class: "ch-dm-list" }, dp.items.map((item) => h("div", {
                      class: `ch-dm-card dm-rule-${item.rule} is-clickable`,
                      onclick: (e) => {
                        if (e.target.closest("button, a, input")) return;
                        loadDmMessages(item.contact, { force: false });
                      },
                    },
                      buildDmAvatarNode(item),
                      h("div", { class: "ch-dm-info" },
                        h("div", { class: "ch-dm-head" },
                          h("strong", { class: "ch-dm-name" }, item.contact),
                          item.count > 0 ? h("span", { class: "pill pill-unrated num" }, `已拉 ${item.ingestedCount || 0} / 共 ${item.count} 条`) : null),
                        h("div", { class: "ch-dm-preview muted" }, item.preview || "暂无最近消息摘要")),
                      h("div", { class: "ch-dm-policy-seg seg", role: "group", "aria-label": `${item.contact} 同步策略` },
                        STUDIO_DM_POLICY_SHORT.map((opt) => h("button", {
                          class: "btn btn-xs " + (item.rule === opt.key ? (opt.key === "auto" ? "btn-primary" : opt.key === "ignore" ? "btn-warn" : "btn-secondary") : "btn-ghost"),
                          type: "button",
                          title: opt.fullLabel,
                          "aria-pressed": String(item.rule === opt.key),
                          onclick: () => saveDmContactRule(item.contact, opt.key, drawStudio),
                        }, opt.label))))))
                  : h("div", { class: "ch-mid-empty" },
                      h("p", { class: "muted" }, "暂无私信联系人，请先扫码连接或点击刷新联系人。")),
            addForm);
    } else {
      const cacheKey = `${platDef.key}:${subDef.key}`;
      const previewItems = st.previewCache[cacheKey] || [];
      midBody = h("div", { class: "ch-preview-stage" },
        h("div", { class: "ch-mid-toolbar" },
          h("span", { class: "muted num" }, st.previewLoading ? "正在加载内容预览…" : `${platDef.name} · ${subDef.label}（${previewItems.length}）`),
          h("button", {
            class: "btn btn-xs btn-ghost",
            type: "button",
            disabled: st.previewLoading,
            onclick: () => ensureMiddleData({ force: true }),
          }, icon("refresh", "ic ic-xs"), "刷新预览")),
        st.previewLoading
          ? skeletonCards(3)
          : previewItems.length
            ? h("div", { class: "ch-preview-grid" }, previewItems.map((item) => {
                const coverUrl = resolvePreviewCoverUrl(item);
                const title = cleanDisplayTitle(item);
                const summary = String(item.one_liner || item.tldr_one_liner || item.summary || item.desc || "").trim();
                const author = String(item.author || item.author_name || item.uploader || "").trim();
                return h("article", {
                  class: "ch-preview-card",
                  tabindex: "0",
                  role: "button",
                  title: "点击进入落地工作台",
                  onclick: (e) => openPreviewItem(item, e.currentTarget),
                  onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openPreviewItem(item, e.currentTarget); } },
                },
                  h("div", { class: "ch-preview-cover" },
                    coverUrl
                      ? h("img", {
                          src: coverUrl,
                          alt: title,
                          loading: "lazy",
                          decoding: "async",
                          referrerPolicy: "no-referrer",
    referrerpolicy: "no-referrer",
                        })
                      : h("div", { class: "ch-preview-cover-empty" }, studioPlatformIconNode(platDef.key, 28))),
                  h("div", { class: "ch-preview-body" },
                    h("h4", { class: "ch-preview-title" }, title),
                    summary ? h("p", { class: "ch-preview-summary muted" }, summary) : null,
                    h("div", { class: "ch-preview-foot" },
                      h("span", { class: "ch-preview-author muted" }, author || platDef.name),
                      item.density_score ? h("span", { class: "pill pill-high num" }, `${item.density_score}`) : null)));
              }))
            : h("div", { class: "ch-mid-empty" },
                h("p", { class: "muted" }, activeState.state === "connected"
                  ? `「${platDef.name} · ${subDef.label}」暂无可预览条目，可点击右侧「立即同步」拉取最新内容。`
                  : `尚未连接 ${platDef.name}，点击右侧连接按钮后即可自动同步并预览内容。`)));
    }

    const midCol = h("section", { class: "ch-studio-mid ch-glass", "aria-label": "子通道与内容预览" },
      h("div", { class: "ch-mid-head" }, subCapsules),
      midBody);

    // ---- 右栏（~280px）：当前平台/子通道专属策略面板 ----
    const colPol = isObj(settings.collection_policy) ? settings.collection_policy : {};
    const curRange = colPol.mode === "full_history"
      ? "full_history"
      : (Number(colPol.recent_days) <= 7 ? "recent_7d" : "recent_30d");
    const platRulesAll = isObj(settings.platform_rules) ? settings.platform_rules : {};
    const platRule = isObj(platRulesAll[platDef.key]) ? platRulesAll[platDef.key] : {};
    const batchLimit = Number(platRule.limit) || (platDef.key === "bilibili" ? 40 : 20);
    const commentsEnabled = isObj(settings.comments_policy) ? settings.comments_policy.enabled !== false : true;
    const visionEnabled = isObj(settings.multimodal) ? Boolean(settings.multimodal.vision_upload_enabled) : false;
    const chMatch = chList.find((c) => c.key === subDef.lane || c.setting_key === subDef.settingKey);
    const subEnabled = chMatch ? !!chMatch.enabled : (isObj(platRule.channels) ? platRule.channels[subDef.key] !== false : true);
    const batchIn = h("input", {
      class: "input input-sm num ch-limit-input",
      type: "number",
      min: 1,
      max: 1000,
      value: batchLimit,
      "aria-label": "单批拉取数量",
      onchange: (e) => {
        const n = clamp(parseInt(e.target.value, 10) || batchLimit, 1, 1000);
        saveStudioPolicy({ platform_rules: { [platDef.key]: { limit: n } } }, `${platDef.name} 单批上限已设为 ${n} 条`);
      },
    });

    // 右栏标题下只表达「连接状态」：同步心跳不改变它（呼吸灯只留一个安静的圆点）
    const policyRaw = isObj(ps[platDef.key]) ? ps[platDef.key] : {};
    const policyRawState = String(policyRaw.state || policyRaw.status || "").toLowerCase();
    const policyState = (policyRaw.logged_in || policyRawState === "connected" || policyRawState === "ok")
      ? { state: "connected", cls: "is-connected", label: policyRaw.label || "已连接" }
      : activeState;

    const rightCol = h("aside", { class: "ch-studio-right ch-glass", "aria-label": "通道策略与同步操作" },
      h("div", { class: "ch-policy-head" },
        studioPlatformIconNode(platDef.key, 24),
        h("div", { class: "ch-policy-title-wrap" },
          h("strong", {}, `${platDef.name} · ${subDef.label}`),
          h("span", { class: `ch-policy-status ${policyState.cls}`, title: policyState.label, "aria-label": policyState.label }, policyState.label))),

      // 若当前平台未连接或登录已过期，紧贴标题下方直接给出醒目扫码通道，避免“提示请扫码却找不到按钮”
      (policyState.state === "expired" || policyState.state === "disconnected")
        ? h("div", { class: "ch-policy-auth-cta" },
            h("button", {
              class: "btn btn-sm " + (policyState.state === "expired" ? "btn-warn" : "btn-primary") + " ch-btn-full",
              type: "button",
              onclick: (e) => loginPlat(platDef.key, platDef.name, e.currentTarget),
            }, icon("qr", "ic ic-sm"), policyState.state === "expired" ? `扫码重连 ${platDef.name}` : `扫码登录 ${platDef.name}`))
        : null,

      // 启用开关
      h("div", { class: "ch-policy-group" },
        h("label", { class: "ch-switch-row" },
          h("span", {}, "启用该子通道自动同步"),
          h("input", {
            type: "checkbox",
            class: "ch-switch-input",
            checked: subEnabled,
            onchange: async (e) => {
              const checked = e.target.checked;
              if (chMatch) {
                chMatch.enabled = checked;
                await saveStudioPolicy({ channels: { [chMatch.setting_key]: checked } }, `已${checked ? "开启" : "关闭"}「${platDef.name} · ${subDef.label}」`);
              } else {
                await saveStudioPolicy({ platform_rules: { [platDef.key]: { channels: { [subDef.key]: checked } } } }, `已${checked ? "开启" : "关闭"}「${platDef.name} · ${subDef.label}」`);
              }
            },
          }))),

      // 拉取范围：全部历史 / 近7天 / 近30天
      h("div", { class: "ch-policy-group" },
        h("div", { class: "ch-policy-label" }, "拉取范围"),
        h("div", { class: "ch-range-pills", role: "radiogroup", "aria-label": "拉取范围" },
          STUDIO_RANGE_OPTIONS.map((opt) => h("button", {
            class: "ch-range-pill" + (curRange === opt.key ? " is-active" : ""),
            type: "button",
            role: "radio",
            "aria-checked": String(curRange === opt.key),
            onclick: () => saveStudioPolicy({
              collection_policy: { mode: opt.mode, recent_days: opt.days },
            }, `拉取范围已切为「${opt.label}」`),
          }, opt.label)))),

      // 单批拉取数量
      h("div", { class: "ch-policy-group" },
        h("div", { class: "ch-policy-label-row" },
          h("span", { class: "ch-policy-label" }, "单批拉取数量"),
          h("span", { class: "muted num" }, "条/批")),
        h("div", { class: "ch-limit-row" },
          batchIn,
          [10, 20, 40, 80].map((num) => h("button", {
            class: "btn btn-xs " + (batchLimit === num ? "btn-secondary" : "btn-ghost"),
            type: "button",
            onclick: () => saveStudioPolicy({ platform_rules: { [platDef.key]: { limit: num } } }, `${platDef.name} 单批上限已设为 ${num} 条`),
          }, String(num))))),

      // 高赞热评与子评论 & AI 视觉摘要开关
      h("div", { class: "ch-policy-group ch-switch-stack" },
        h("label", { class: "ch-switch-row" },
          h("span", {}, "拉取高赞热评与子评论"),
          h("input", {
            type: "checkbox",
            class: "ch-switch-input",
            checked: commentsEnabled,
            onchange: (e) => saveStudioPolicy({ comments_policy: { enabled: e.target.checked } }, e.target.checked ? "已开启热评与子评论拉取" : "已关闭热评拉取"),
          })),
        h("label", { class: "ch-switch-row" },
          h("span", {}, "AI 视觉摘要"),
          h("input", {
            type: "checkbox",
            class: "ch-switch-input",
            checked: visionEnabled,
            onchange: (e) => saveStudioPolicy({ multimodal: { vision_upload_enabled: e.target.checked } }, e.target.checked ? "已开启 AI 视觉摘要" : "已关闭 AI 视觉摘要"),
          }))),

      // 主操作按钮：立即同步 & 实时同步战报卡 / 状态按钮
      h("div", { class: "ch-policy-actions" },
        h("button", {
          class: "btn btn-primary ch-btn-full",
          type: "button",
          onclick: async (e) => {
            await syncLane(subDef.lane, `${platDef.name} · ${subDef.label}`, e.currentTarget);
            setTimeout(() => pollSummary(), 350);
          },
        }, icon("refresh", "ic ic-sm"), "立即同步"),
        h("div", { id: "ch-sync-live-slot" },
          buildLiveSyncTelemetryNode(platDef, subDef, activeState, loginPlat, chMatch))),

      chMatch && chMatch.health && chMatch.health.last_run_at
        ? h("div", { class: "ch-policy-foot muted num" }, `最近同步：${fmtTime(chMatch.health.last_run_at)}`)
        : h("div", { class: "ch-policy-foot muted", id: "ch-live-status" },
            (store.summary && store.summary.worker && store.summary.worker.busy) ? store.summary.worker.current_task : "后台静默守候"));

    // 可选展开：后台任务队列与本地维护
    const opsPanel = st.showOps ? h("section", { class: "panel ch-ops-drawer" },
      h("div", { class: "panel-head" },
        h("h3", {}, `后台任务队列与本地维护（最近 ${jobs.length} 条）`),
        h("div", { class: "btn-row" },
          h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: () => renderChannelsStudio(root) }, icon("refresh", "ic ic-xs"), "刷新"),
          h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: async (e) => {
            const r = await run(e.currentTarget, () => api("/api/jobs/retry", { body: {} }), { ok: (res) => `已重新排队 ${res.retried || 0} 个失败任务` });
            if (r) await renderChannelsStudio(root);
          } }, "重试失败"))),
      h("div", { class: "ch-ops-meta muted num" },
        `Vault ${stats.vault_mb || 0} MB · 缓存 ${stats.media_mb || 0} MB${lanUrl ? ` · 局域网 ${lanUrl}` : ""}`),
      h("div", { class: "btn-row", style: { marginBottom: "10px" } },
        h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: (e) => run(e.currentTarget, () => api("/api/maintenance/backfill", { body: { limit: 15 } }), { ok: "已提交批量 AI 脱水补齐任务" }) }, icon("spark", "ic ic-xs"), "补齐存量脱水"),
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: (e) => run(e.currentTarget, () => api("/api/maintenance/backup", { body: {} }), { ok: (r) => `备份已保存：${r.backup_path || ""}` }) }, icon("download", "ic ic-xs"), "备份数据库"),
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: async (e) => {
          const ok = await confirmDialog({ title: "清理媒体临时缓存？", message: "会清理已完成转写的音视频缓存文件，不会删除永久关键帧与 Markdown 笔记。", confirmLabel: "立即清理" });
          if (!ok) return;
          await run(e.currentTarget, () => api("/api/maintenance/purge_media", { body: { keep_days: 0 } }), { ok: "媒体临时缓存已清理" });
          pollSummary();
        } }, icon("trash", "ic ic-xs"), "清媒体缓存"),
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: (e) => run(e.currentTarget, () => api("/api/open_local", { body: {} }), { ok: "已打开本地知识库文件夹" }) }, icon("folder", "ic ic-xs"), "打开本地目录"),
        h("button", { class: "btn btn-xs btn-ghost danger", type: "button", onclick: async () => {
          const ok = await confirmDialog({ title: "安全关闭知枢后台服务？", message: "后台进程会保存当前状态并退出，关闭后需重新启动桌面程序才能继续使用。", confirmLabel: "确认关闭", danger: true });
          if (!ok) return;
          try { await api("/api/shutdown", { body: {} }); $("#overlay-down").hidden = false; } catch (_) { $("#overlay-down").hidden = false; }
        } }, icon("power", "ic ic-xs"), "安全关闭服务")),
      jobs.length ? h("div", { class: "job-list" }, jobs.map((j) => h("div", { class: "job-row" },
        h("span", { class: "muted num" }, `#${j.id}`),
        badge(j.status === "done" ? "完成" : j.status === "running" ? "执行中" : j.status === "failed" ? "失败" : "排队中", j.status === "done" ? "ok" : j.status === "failed" ? "warn" : "brand"),
        h("span", { class: "job-kind" }, j.kind),
        h("span", { class: "job-msg muted" }, j.error ? humanizeApiError(j.error, 500) : (j.finished_at ? `完成于 ${fmtTime(j.finished_at)}` : fmtTime(j.created_at))),
        j.status === "failed" ? h("button", {
          class: "btn btn-xs btn-ghost",
          type: "button",
          onclick: async (e) => { await run(e.currentTarget, () => api("/api/jobs/retry", { body: { job_id: j.id } }), { ok: `已重试任务 #${j.id}` }); await renderChannelsStudio(root); },
        }, "重试") : null)))
        : h("p", { class: "muted" }, "后台任务队列暂无记录。")) : null;

    mount(root, h("div", { class: "ch-studio-wrap" },
      h("div", { class: "ch-studio" }, leftCol, midCol, rightCol),
      opsPanel));
  };

  drawStudio();
  if (hasWarmStudio) {
    revalidateStudioBase().then(() => {
      if (store.view === "channels") drawStudio();
    }).catch(() => {});
  }
  await ensureMiddleData();
}

let _fastSyncPollTimer = null;
let _prevSyncNewOk = 0;
let _prevSyncBusy = false;
function updateChannelStats() {
  if (!store.summary) return;
  const w = store.summary.worker || {};
  const prog = (w && w.sync_progress) || {};
  const el = $("#ch-live-status");
  if (el) {
    el.textContent = w.busy && w.current_task ? w.current_task : (w.last_sync ? `上次同步 ${w.last_sync}` : "后台静默守候");
  }
  const curNewOk = Number(prog.new_ok || 0);
  const nowBusy = Boolean(w.busy || prog.active);
  // 每当后台新入库视频数量增加，或同步刚结束时，自动刷新中栏“未收录 -> 已收录”与右栏通道健康摘要
  if (store.view === "channels" && ((nowBusy && curNewOk > _prevSyncNewOk) || (_prevSyncBusy && !nowBusy))) {
    const st = store.studio;
    api("/api/channels").then((r) => {
      if (r) st.channelsData = r;
      if (st.selectedDmContact) {
        api(`/api/channels/dm_messages?contact=${encodeURIComponent(st.selectedDmContact)}&refresh=0&limit=5000`).then((res) => {
          if (res && Array.isArray(res.items)) {
            st.dmMsgCache = st.dmMsgCache || {};
            st.dmMsgCache[st.selectedDmContact] = {
              items: res.items,
              totalIndexed: Number(res.total_indexed || res.items.length || 0),
              liveCount: Number(res.live_count || 0),
              ingestedCount: Number(res.ingested_count || 0),
              scanning: !!res.scanning,
            };
          }
          if (store.view === "channels") renderChannelsStudio($("#channels-studio-root"));
        }).catch(() => {});
      } else if (store.view === "channels") {
        renderChannelsStudio($("#channels-studio-root"));
      }
    }).catch(() => {});
  }
  _prevSyncNewOk = nowBusy ? curNewOk : 0;
  _prevSyncBusy = nowBusy;

  const slot = $("#ch-sync-live-slot");
  if (slot && store.view === "channels") {
    const st = store.studio;
    const chData = st.channelsData || {};
    const ps = chData.platform_status || {};
    const chList = chData.channels || [];
    const platDef = studioGetActivePlatformDef();
    const subDef = studioGetActiveSubDef(platDef);
    const activeState = resolvePlatformState(platDef.key, ps[platDef.key]);
    const chMatch = chList.find((c) => c.key === subDef.lane || c.setting_key === subDef.settingKey);
    const loginPlat = async (platKey, platName, btn) => {
      const r = await run(btn, () => api("/api/channels/login", { body: { platform: platKey } }));
      if (r) toastInfo(r.message || `正在打开 ${platName} 扫码窗口`);
    };
    mount(slot, buildLiveSyncTelemetryNode(platDef, subDef, activeState, loginPlat, chMatch));
  }
  const contActive = Boolean(w && w.continuous_sync && w.continuous_sync.active);
  if ((nowBusy || contActive) && store.view === "channels") {
    if (_fastSyncPollTimer) clearTimeout(_fastSyncPollTimer);
    _fastSyncPollTimer = setTimeout(() => pollSummary(), 1500);
  }
}

ENTER.channels = (sub) => {
  if (sub && STUDIO_PLATFORMS.some((p) => p.key === sub)) {
    store.studio.platform = sub;
    store.studio.sub = studioGetActivePlatformDef().subs[0].key;
  }
  return renderChannelsStudio($("#channels-studio-root"));
};

ENTER.gtd = (sub) => {
  if (sub && GTD_HUB_TABS.some((t) => t.key === sub)) store.tools.tab = sub;
  else if (!GTD_HUB_TABS.some((t) => t.key === store.tools.tab)) store.tools.tab = "gtd";
  return loadToolsTab();
};

/* ============================== 14. 六大设置中心（Schema 驱动） ============================== */
const FIELD_LABELS = {
  // taxonomy
  auto_classify: "入库时自动按分类树离线归类",
  preview_unmatched_likes: "未命中核心分类的抖音喜欢优先划入娱乐预览隔离",
  entertainment_keywords: "娱乐降噪关键词（命中即自动隔离）",
  keyword_rules: "自定义关键词定向路由规则",
  categories: "受控一级 / 二级分类目录",
  // platform_rules
  enabled: "启用该平台规则",
  limit: "单次拉取条数上限",
  proxy: "网络代理策略",
  channels: "启用的子通道",
  collection_destination: "收藏夹默认去向",
  like_destination: "喜欢默认去向",
  dm_whitelist: "私信会话白名单（留空自动识别）",
  favorites_whitelist: "收藏夹名称白名单（留空同步全部）",
  collection: "收藏夹", like: "喜欢", dm: "私信 / 分享给自己",
  favorites: "收藏夹", toview: "稍后再看", following: "关注动态",
  mp: "公众号", rss: "RSS 订阅", watchlater: "Watch Later",
  bookmarks: "书签", saved: "Saved 收藏", feed: "动态流",
  // media_frames
  max_frames: "单视频最多抽取关键帧数（3–8）",
  prefer_slides_over_faces: "优先保留 PPT / 字幕 / 图表画面（避开纯人脸）",
  dedupe_hamming: "去重相似度阈值（汉明距离 0–64）",
  min_interval_sec: "相邻关键帧最小间隔（秒）",
  image_quality: "WebP / JPEG 压缩质量（1–100）",
  keep_original_media_days: "原视频缓存保留天数（0 = 转写后立即清理）",
  // ai_routing
  fast_model: "轻量快速模型（初筛 / 简单摘要）",
  strong_model: "高强推理模型（核查 / 深度专题）",
  low_max: "低密度折叠上限分（0–99，须小于高密下限）",
  high_min: "高密度精选下限分（1–100，须大于低密上限）",
  prompts: "各环节自定义提示词",
  dehydrate: "脱水精炼提示词",
  verify: "事实核查提示词",
  decompose: "SOP 拆解提示词",
  schedule: "日程安排提示词",
  // ui_preferences
  theme: "默认主题模式",
  theme_preset: "界面视觉方案预设",
  default_home: "默认首页视图",
  default_view: "知识流默认形态",
  page_size: "每页加载条数（1–200）",
  card_fields: "知识流卡片显示字段",
  source_breadcrumb: "来源路径面包屑",
  keyframes: "视频关键帧 / 图库条",
  category: "分类归属胶囊",
  original_link: "原始出处链接按钮",
  density_score: "信息密度评分徽章",
  // cloud_mobile
  worker_url: "云中转站地址（Cloudflare Worker 或自定义中继 URL）",
  bearer_token: "访问令牌 Bearer Token（只写不读，留空保持不变）",
  sync_enabled: "开启自动双向同步",
  push_schedule: "同步推送群秘书日程到手机端",
  bark: "Bark 推送通知",
  feishu: "飞书机器人 Webhook 通知",
  url: "推送地址",
  webhook: "Webhook 地址（只写不读）",
  secret: "签名密钥（只写不读）",
  clipboard_sync: "跨设备免费白嫖剪贴板桥接（TieZ · 搜狗 · 系统剪贴板）",
  read_tiez: "只读读取 TieZ 历史数据库（含跨端同步记录）",
  read_windows_clipboard: "读取 Windows 系统原生剪贴板兜底",
  sogou_only: "仅提取搜狗跨设备同步（SogouCloud.exe）",
  record_ephemeral_as_ignored: "将日常临时复制记为「已忽略」方便复查",
  auto_ingest_links: "命中知识链接后直接全自动脱水入库（默认先入分拣台确认）",
  tiez_db_path: "自定义 TieZ clipboard.db 路径（留空自动探测）",
  ignored_domains: "始终忽略不收集的域名黑名单",
};

const ENUM_LABELS = {
  inherit: "跟随系统代理", direct: "直连", proxy: "强制代理",
  main: "直接入主知识库", preview: "先入分拣预览区",
  system: "跟随系统", light: "亮色", dark: "暗色",
  default: "默认方案", scheme_a: "方案 A · 书房", scheme_b: "方案 B · 精密工程", scheme_c: "方案 C · 现代 Bento",
  scheme_d: "方案 D", scheme_e: "方案 E", scheme_f: "方案 F",
  rich: "Bento 卡片网格", compact: "紧凑高密度列表",
};

const SECRET_KEYS = new Set(["bearer_token", "secret", "webhook", "llm_api_key", "bilibili_cookie", "xiaohongshu_cookie", "zhihu_cookie"]);

const setState = {
  activePanel: "ai_routing",
  schemaList: [],
  draft: {},
  legacy: {},
  fieldErrors: {},
  loaded: false,
  loading: false,
  showSkeleton: false,
  error: null,
};

const SETTINGS_ADVANCED_KEYS = {
  ai_routing: new Set(["fast_model", "strong_model", "low_max", "high_min", "prompts"]),
  platform_rules: new Set(["zhihu", "youtube", "x", "facebook"]),
  taxonomy: new Set(["keyword_rules", "entertainment_keywords"]),
  media_frames: new Set(["dedupe_hamming", "min_interval_sec", "image_quality", "keep_original_media_days"]),
  ui_preferences: new Set(["theme_preset", "default_home", "card_fields"]),
  cloud_mobile: new Set(["bark", "feishu", "clipboard_sync"]),
};

function syncPrefsFromValues(values) {
  const ui = (values && values.ui_preferences) || {};
  if (ui.page_size) store.prefs.pageSize = Number(ui.page_size) || 30;
  if (ui.default_view) store.prefs.defaultView = ui.default_view;
  if (ui.card_fields && isObj(ui.card_fields)) {
    store.prefs.fields = Object.assign({}, store.prefs.fields, ui.card_fields);
  }
}

async function hydratePrefsQuietly() {
  try {
    const r = await api("/api/settings/schema");
    store.schema = r;
    syncPrefsFromValues(r.values);
  } catch (_) { /* 静默 */ }
}

async function loadSettingsView(panelId) {
  if (panelId) setState.activePanel = panelId;
  setState.loading = true;
  setState.showSkeleton = false;
  setState.error = null;
  let skelTimer = null;
  if (!setState.loaded) {
    skelTimer = setTimeout(() => {
      if (setState.loading && !setState.loaded) {
        setState.showSkeleton = true;
        renderSettings();
      }
    }, 250);
  }
  try {
    const [scRes, curRes, riskRes] = await Promise.all([
      api("/api/settings/schema"),
      api("/api/settings"),
      api("/api/risk/status").catch(() => null),
    ]);
    store.schema = scRes;
    setState.schemaList = scRes.schema || [];
    setState.draft = clone(scRes.values || {});
    setState.legacy = clone(curRes || {});
    if (riskRes) {
      store.v21.riskStatus = riskRes.risk || riskRes;
      store.v21.checkpoints = riskRes.checkpoints || [];
    }
    setState.fieldErrors = {};
    setState.loaded = true;
    syncPrefsFromValues(scRes.values);
    if (setState.activePanel !== "clipboard_capture" && !setState.schemaList.some((p) => p.id === setState.activePanel) && setState.schemaList.length) {
      setState.activePanel = setState.schemaList[0].id;
    }
  } catch (e) {
    setState.error = e;
  } finally {
    if (skelTimer) clearTimeout(skelTimer);
    setState.showSkeleton = false;
    setState.loading = false;
    renderSettings();
  }
}

function getAtPath(obj, path) {
  return path.split(".").reduce((acc, k) => (acc && acc[k] !== undefined ? acc[k] : undefined), obj);
}
function setAtPath(obj, path, val) {
  const parts = path.split(".");
  let cur = obj;
  for (let i = 0; i < parts.length - 1; i++) {
    if (!isObj(cur[parts[i]])) cur[parts[i]] = {};
    cur = cur[parts[i]];
  }
  cur[parts[parts.length - 1]] = val;
}

function humanizeFieldError(errStr) {
  const low = String(errStr || "").toLowerCase();
  if (low.includes("low_max must be less than high_min")) return "低密上限分必须严格小于高密下限分，请调整两项数值。";
  if (low.includes("expected integer")) return "这里需要填写整数。";
  if (low.includes("expected boolean")) return "这里需要是开关值。";
  if (low.includes("invalid value")) return "填写的值不在允许范围内，请检查后重试。";
  if (low.includes("duplicate or reserved category")) return "存在重复 ID 或占用了系统保留的隔离分类名。";
  return humanizeApiError(errStr, 400);
}

function mapValidationErrors(errors) {
  const map = {};
  (errors || []).forEach((e) => {
    const idx = String(e).indexOf(":");
    const rawPath = idx >= 0 ? e.slice(0, idx).trim() : "general";
    const key = rawPath.replace(/^settings\./, "");
    const msg = humanizeFieldError(e);
    map[key] = msg;
    if (key === "ai_routing" && String(e).includes("low_max")) {
      map["ai_routing.low_max"] = msg;
      map["ai_routing.high_min"] = msg;
    }
  });
  return map;
}

function buildRelaySettingsCard() {
  const hl = relayHealth();
  const s = store.cloud.status;
  return h("section", { class: "panel relay-panel", id: "relay-settings-card" },
    h("div", { class: "panel-head" },
      h("div", { class: "relay-head-l" },
        h("span", { class: `dot dot-${hl.cls}` }),
        h("h3", {}, `云中转（Relay）状态 · ${hl.label}`)),
      h("div", { class: "btn-row" },
        h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: (e) => cloudPull(e.currentTarget) }, icon("download", "ic ic-xs"), "立即拉取"),
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: (e) => cloudPush(e.currentTarget) }, icon("upload", "ic ic-xs"), "推送精选快照"))),
    h("p", { class: "muted" }, hl.detail),
    relayModeTags(s),
    h("p", { class: "hint" }, "说明：支持自建 Cloudflare Workers 或任意兼容协议的自定义中继；E2EE 端到端加密协议 v1 为后续商业分发预留位，当前通过 HTTPS + Bearer Token 保护传输。"));
}

function refreshRelayCard() {
  const old = $("#relay-settings-card");
  if (old && old.parentNode) old.replaceWith(buildRelaySettingsCard());
}

async function syncClipboardNow(btn, { dryRun = false, lookbackHours = 72 } = {}) {
  const res = await run(btn, () => api("/api/clipboard/sync", {
    body: { dry_run: dryRun, lookback_hours: lookbackHours, limit: 100 },
  }));
  if (!res) return null;
  const msg = `${dryRun ? "[试跑] " : ""}扫描 ${fmtNum(res.scanned || 0)} 条 · 搜狗同步 ${fmtNum(res.sogou_synced || 0)} 条 · 新增知识候选 ${fmtNum(res.inserted_pending || 0)} · 自动忽略日常复制 ${fmtNum(res.ephemeral_ignored || 0)} · 拦截敏感 ${fmtNum(res.blocked_sensitive || 0)}`;
  toastOk(msg);
  if (!dryRun) {
    pollBadges();
    if (store.view === "triage") await loadTriage({ quiet: true });
    if (setState.activePanel === "cloud_mobile") loadClipboardStatus();
  }
  return res;
}

async function loadClipboardStatus() {
  try {
    const info = await api("/api/clipboard/status");
    store.clipboard = info;
    const old = $("#clipboard-bridge-card");
    if (old && old.parentNode) old.replaceWith(buildClipboardBridgeCard());
  } catch (_) { /* 静默 */ }
}

async function loadClipboardCaptureSettings({ force = false } = {}) {
  const cc = store.clipboardCapture;
  if (cc.loading || (cc.loaded && !force)) return;
  cc.loading = true;
  try {
    let data = null;
    try {
      data = await api("/api/clipboard/settings");
    } catch (_) {
      const stRes = await api("/api/clipboard/status").catch(() => null);
      if (stRes) {
        cc.status = stRes;
        data = stRes.config || {};
      }
    }
    if (isObj(data)) {
      const cfg = isObj(data.settings) ? data.settings : (isObj(data.config) ? data.config : data);
      // 采集与剪贴板默认关闭：仅当明确开启且对应开关为 true 时勾选
      const masterOn = cfg.enabled === true;
      cc.windows_clipboard = Boolean(
        cfg.windows_clipboard !== undefined ? cfg.windows_clipboard : (masterOn && cfg.read_windows_clipboard)
      );
      cc.tiez_clipboard = Boolean(
        cfg.tiez_clipboard !== undefined ? cfg.tiez_clipboard : (masterOn && cfg.read_tiez)
      );
      cc.sogou_cloud = Boolean(
        cfg.sogou_cloud !== undefined ? cfg.sogou_cloud : (cfg.read_sogou !== undefined ? cfg.read_sogou : (masterOn && cfg.sogou_only))
      );
      cc.ai_auto_ingest = Boolean(
        cfg.ai_auto_ingest !== undefined ? cfg.ai_auto_ingest : cfg.auto_ingest_links
      );
    }
    cc.loaded = true;
  } catch (_) {
    cc.loaded = true;
  } finally {
    cc.loading = false;
    const old = $("#clipboard-capture-card");
    if (old && old.parentNode) old.replaceWith(buildClipboardCaptureCard());
  }
}

async function saveClipboardCaptureSettings(patch) {
  const cc = store.clipboardCapture;
  Object.assign(cc, patch || {});
  const anySourceOn = Boolean(cc.windows_clipboard || cc.tiez_clipboard || cc.sogou_cloud);
  const body = {
    enabled: anySourceOn,
    windows_clipboard: !!cc.windows_clipboard,
    tiez_clipboard: !!cc.tiez_clipboard,
    sogou_cloud: !!cc.sogou_cloud,
    read_windows_clipboard: !!cc.windows_clipboard,
    read_tiez: !!cc.tiez_clipboard,
    read_sogou: !!cc.sogou_cloud,
    sogou_only: !!cc.sogou_cloud && !cc.tiez_clipboard && !cc.windows_clipboard,
    ai_auto_ingest: !!cc.ai_auto_ingest,
    auto_ingest_links: !!cc.ai_auto_ingest,
  };
  cc.saving = true;
  try {
    try {
      await api("/api/clipboard/settings", { body });
    } catch (_) {
      await api("/api/settings", {
        body: {
          cloud_mobile: {
            clipboard_sync: {
              enabled: body.enabled,
              read_windows_clipboard: body.read_windows_clipboard,
              read_tiez: body.read_tiez,
              sogou_only: body.sogou_only,
              auto_ingest_links: body.auto_ingest_links,
            },
          },
        },
      });
    }
    toastOk("剪贴板采集设置已保存");
  } catch (e) {
    toastError(e);
  } finally {
    cc.saving = false;
    const old = $("#clipboard-capture-card");
    if (old && old.parentNode) old.replaceWith(buildClipboardCaptureCard());
  }
}

async function toggleClipboardAutoIngest(enabled, btn) {
  const cc = store.clipboardCapture;
  cc.ai_auto_ingest = !!enabled;
  const doCall = async () => {
    try {
      return await api("/api/clipboard/auto_ingest", {
        body: {
          enabled: !!cc.ai_auto_ingest,
          windows_clipboard: !!cc.windows_clipboard,
          tiez_clipboard: !!cc.tiez_clipboard,
          sogou_cloud: !!cc.sogou_cloud,
        },
      });
    } catch (_) {
      await saveClipboardCaptureSettings({ ai_auto_ingest: !!cc.ai_auto_ingest });
      return { ok: true };
    }
  };
  const res = btn ? await run(btn, doCall) : await doCall().catch((e) => { toastError(e); return null; });
  if (res) {
    toastOk(cc.ai_auto_ingest ? "已开启 AI 自动过滤并直入知识库" : "已关闭 AI 自动过滤直入");
  }
  const old = $("#clipboard-capture-card");
  if (old && old.parentNode) old.replaceWith(buildClipboardCaptureCard());
}

function buildClipboardCaptureCard() {
  const cc = store.clipboardCapture;
  if (!cc.loaded && !cc.loading) setTimeout(() => loadClipboardCaptureSettings(), 0);
  const anyActive = Boolean(cc.windows_clipboard || cc.tiez_clipboard || cc.sogou_cloud);

  const mkRow = (id, title, desc, checked, onchange) => h("label", { class: "clip-switch-item", for: id },
    h("div", { class: "clip-switch-text" },
      h("strong", {}, title),
      h("span", { class: "muted" }, desc)),
    h("input", {
      id,
      type: "checkbox",
      class: "ch-switch-input",
      checked: !!checked,
      disabled: cc.saving,
      onchange,
    }));

  return h("section", { class: "panel clip-capture-card", id: "clipboard-capture-card" },
    h("div", { class: "panel-head" },
      h("div", {},
        h("h3", {}, "采集与剪贴板（默认关闭）"),
        h("p", { class: "muted" }, "按需开启本机或跨设备剪贴板监听，敏感凭据与日常短文本将自动拦截，不写入数据库。")),
      h("span", { class: `pill ${anyActive ? "pill-high" : ""}` }, anyActive ? "已开启" : "已关闭")),
    h("div", { class: "clip-switch-list" },
      mkRow(
        "clip-sw-win",
        "Windows 系统剪贴板",
        "读取本机 Windows 系统复制的链接与长文摘录",
        cc.windows_clipboard,
        (e) => saveClipboardCaptureSettings({ windows_clipboard: e.target.checked }),
      ),
      mkRow(
        "clip-sw-tiez",
        "TieZ 本机剪贴板",
        "只读接入 TieZ 历史剪贴板记录库",
        cc.tiez_clipboard,
        (e) => saveClipboardCaptureSettings({ tiez_clipboard: e.target.checked }),
      ),
      mkRow(
        "clip-sw-sogou",
        "搜狗跨设备云剪贴板",
        "识别并同步手机与电脑间经搜狗同步的知识链接",
        cc.sogou_cloud,
        (e) => saveClipboardCaptureSettings({ sogou_cloud: e.target.checked }),
      ),
      mkRow(
        "clip-sw-ai",
        "由 AI 自动过滤并直入知识库",
        "自动滤除日常碎词与隐私文本，仅将高价值知识链接直接脱水入库",
        cc.ai_auto_ingest,
        (e) => toggleClipboardAutoIngest(e.target.checked),
      )),
    h("div", { class: "clip-capture-foot" },
      h("span", { class: "hint" }, "默认全部关闭；开启后可随时点击右侧按钮立即触发一次 AI 过滤入库。"),
      h("button", {
        class: "btn btn-xs btn-secondary",
        type: "button",
        onclick: async (e) => {
          const res = await run(e.currentTarget, () => api("/api/clipboard/auto_ingest", {
            body: {
              run_now: true,
              enabled: true,
              windows_clipboard: !!cc.windows_clipboard,
              tiez_clipboard: !!cc.tiez_clipboard,
              sogou_cloud: !!cc.sogou_cloud,
            },
          }));
          if (res) toastOk(`AI 过滤完成：已直入 ${fmtNum(res.ingested || res.inserted || 0)} 条知识`);
        },
      }, icon("bolt", "ic ic-xs"), "立即 AI 过滤入库")));
}

async function testLlmConnection(btn) {
  const leg = setState.legacy || {};
  const baseUrl = String(leg.llm_base_url || "").trim();
  const model = String(leg.llm_model || "").trim();
  const apiKey = String(leg._new_api_key || "").trim();
  if (!baseUrl) {
    toastWarn("请先填写 Base URL");
    return;
  }
  store.llmConnTest = { testing: true, result: null };
  renderSettings();
  try {
    const res = await run(btn, () => api("/api/ai/test_connection", {
      body: {
        provider: leg.llm_provider || "openai_compat",
        base_url: baseUrl,
        api_key: apiKey,
        model,
      },
      timeout: 25000,
    }));
    if (res) {
      const ok = res.ok !== false;
      const latency = res.latency_ms != null ? `（${res.latency_ms} ms）` : "";
      const usedModel = res.model || model || "默认模型";
      store.llmConnTest = {
        testing: false,
        result: {
          ok,
          message: ok
            ? `连接成功：${usedModel}${latency}`
            : (res.error || res.message || "连通性测试未通过"),
        },
      };
      if (ok) toastOk(`测试连通成功：${usedModel}${latency}`);
      else toastWarn(res.error || res.message || "测试连通失败");
    } else {
      store.llmConnTest = { testing: false, result: { ok: false, message: "连接失败，请检查 Base URL、API Key 与模型名" } };
    }
  } catch (e) {
    store.llmConnTest = { testing: false, result: { ok: false, message: errText(e) } };
  }
  renderSettings();
}

function buildClipboardBridgeCard() {
  const info = store.clipboard;
  const tz = (info && info.tiez) || {};
  const sg = (info && info.sogou) || {};
  const statusText = !info
    ? "正在探测本机 TieZ / 搜狗云剪贴板 / Windows 系统剪贴板…"
    : `TieZ：${tz.exists ? `已接入（${fmtNum(tz.total_count || 0)} 条 / 其中搜狗跨设备 ${fmtNum(tz.sogou_count || 0)} 条）` : "未检测到"} · 搜狗：${sg.present ? (sg.mode === "encrypted_via_tiez_or_system" ? "已检测到私有加密库（经 SogouCloud.exe 读取）" : "已就绪") : "未检测到"} · 原生剪贴板：${info.windows_clipboard_supported ? "可用" : "不可用"}`;
  if (!info) setTimeout(loadClipboardStatus, 0);
  return h("section", { class: "panel", id: "clipboard-bridge-card" },
    h("div", { class: "panel-head" },
      h("h3", {}, "剪贴板环境诊断 · TieZ 与搜狗输入法"),
      h("div", { class: "btn-row" },
        h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: (e) => syncClipboardNow(e.currentTarget, { dryRun: true }) }, "试跑分类（不入库）"),
        h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: (e) => syncClipboardNow(e.currentTarget) }, icon("bolt", "ic ic-xs"), "立即扫描剪贴板"))),
    h("p", { class: "muted" }, statusText),
    h("p", { class: "hint" }, "隐私盾默认开启：验证码、API Key、JWT、密码键值对、身份证与银行卡号仅本地静默拦截，绝不写入数据库或日志。"));
}

function renderSchemaField(key, spec, fullPath) {
  const val = getAtPath(setState.draft, fullPath);
  const label = FIELD_LABELS[key] || key;
  const errMsg = setState.fieldErrors[fullPath] || "";

  if (fullPath === "taxonomy.categories") {
    return h("div", { class: "set-special" },
      h("div", {}, h("strong", {}, "一级 / 二级受控分类目录"), h("p", { class: "muted" }, `当前共 ${categoryList().length} 个主分类，与左侧知识树、分拣台完全共用。`)),
      h("button", { class: "btn btn-sm btn-secondary", type: "button", onclick: openTaxonomyManager }, icon("edit", "ic ic-xs"), "打开分类树管理器"));
  }
  if (fullPath === "taxonomy.keyword_rules") {
    const rules = Array.isArray(val) ? val : [];
    const textVal = rules.map((r) => `${r.category_id || ""}${r.subcategory ? "/" + r.subcategory : ""}：${(r.keywords || []).join(" ")}`).join("\n");
    return h("div", { class: "field" + (errMsg ? " has-error" : "") },
      h("label", { class: "field-label" }, label),
      h("textarea", {
        class: "textarea",
        rows: 3,
        value: textVal,
        placeholder: "每行一条规则，格式：分类ID/二级子类(可选)：关键词1 关键词2\n例如：ai/模型与智能体：Agent MCP RAG",
        oninput: (e) => {
          const parsed = String(e.target.value || "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean).map((line) => {
            const idx = line.search(/[:：]/);
            const left = (idx >= 0 ? line.slice(0, idx) : line).trim();
            const kws = idx >= 0 ? parseWords(line.slice(idx + 1)) : [];
            const [cid, sub] = left.split("/");
            return { category_id: (cid || "").trim(), subcategory: (sub || "").trim(), keywords: kws };
          }).filter((x) => x.category_id && x.keywords.length);
          setAtPath(setState.draft, fullPath, parsed);
        },
      }),
      errMsg ? h("div", { class: "field-err" }, errMsg) : null);
  }

  if (spec.type === "boolean") {
    return h("div", { class: "field field-check" + (errMsg ? " has-error" : "") },
      h("label", { class: "check" },
        h("input", {
          type: "checkbox",
          checked: !!val,
          onchange: (e) => setAtPath(setState.draft, fullPath, e.target.checked),
        }),
        h("span", {}, label)),
      errMsg ? h("div", { class: "field-err" }, errMsg) : null);
  }

  if (spec.type === "integer") {
    return h("div", { class: "field" + (errMsg ? " has-error" : "") },
      h("label", { class: "field-label" }, label, h("span", { class: "muted num" }, `（范围 ${spec.minimum}–${spec.maximum}）`)),
      h("input", {
        class: "input",
        type: "number",
        min: spec.minimum,
        max: spec.maximum,
        value: val !== undefined && val !== null ? val : spec.default,
        oninput: (e) => {
          const n = parseInt(e.target.value, 10);
          setAtPath(setState.draft, fullPath, isNaN(n) ? e.target.value : n);
        },
      }),
      errMsg ? h("div", { class: "field-err" }, errMsg) : null);
  }

  if (spec.type === "string" && Array.isArray(spec.enum)) {
    return h("div", { class: "field" + (errMsg ? " has-error" : "") },
      h("label", { class: "field-label" }, label),
      h("select", {
        class: "select",
        onchange: (e) => setAtPath(setState.draft, fullPath, e.target.value),
      }, spec.enum.map((opt) => h("option", { value: opt, selected: (val ?? spec.default) === opt }, ENUM_LABELS[opt] || opt))),
      errMsg ? h("div", { class: "field-err" }, errMsg) : null);
  }

  if (spec.type === "string") {
    const isSecret = SECRET_KEYS.has(key);
    const isPrompt = fullPath.includes(".prompts.");
    const ctrl = isPrompt
      ? h("textarea", { class: "textarea", rows: 2, value: val ?? "", oninput: (e) => setAtPath(setState.draft, fullPath, e.target.value) })
      : h("input", {
        class: "input",
        type: isSecret ? "password" : "text",
        autocomplete: "off",
        value: val ?? "",
        placeholder: isSecret ? "只写不读：如需修改请重新粘贴，留空保持不变" : "",
        oninput: (e) => setAtPath(setState.draft, fullPath, e.target.value),
      });
    return h("div", { class: "field" + (errMsg ? " has-error" : "") },
      h("label", { class: "field-label" }, label),
      ctrl,
      errMsg ? h("div", { class: "field-err" }, errMsg) : null);
  }

  if (spec.type === "array" && spec.items && spec.items.type === "string") {
    const arr = Array.isArray(val) ? val : [];
    return h("div", { class: "field" + (errMsg ? " has-error" : "") },
      h("label", { class: "field-label" }, label),
      h("input", {
        class: "input",
        value: arr.join(" "),
        placeholder: "多个关键词用空格或逗号分隔",
        oninput: (e) => setAtPath(setState.draft, fullPath, parseWords(e.target.value)),
      }),
      errMsg ? h("div", { class: "field-err" }, errMsg) : null);
  }

  if (spec.type === "object" && spec.properties) {
    const isPlatform = fullPath.startsWith("platform_rules.") && fullPath.split(".").length === 2;
    return h("fieldset", { class: "set-group" + (isPlatform ? " set-group-plat" : "") },
      h("legend", {}, isPlatform ? [brandChip(key, "xs"), " ", platformName(key)] : label),
      h("div", { class: "set-group-body" },
        Object.entries(spec.properties).map(([ck, cspec]) => renderSchemaField(ck, cspec, `${fullPath}.${ck}`))));
  }

  return null;
}

function buildLegacyLlmCard() {
  const leg = setState.legacy || {};
  const testState = store.llmConnTest || { testing: false, result: null };
  return h("section", { class: "panel", id: "llm-compat-card" },
    h("div", { class: "panel-head" },
      h("h3", {}, "自定义 OpenAI 兼容 API（Base URL / API Key / 模型名）"),
      h("span", { class: "muted" }, leg.llm_api_key_masked ? `已配置：${leg.llm_api_key_masked}` : "尚未配置 API Key")),
    h("div", { class: "chip-row" },
      h("span", { class: "muted" }, "常用服务商："),
      Object.entries(LLM_PRESETS).map(([pk, pr]) => h("button", {
        class: "chip chip-btn",
        type: "button",
        onclick: () => {
          leg.llm_provider = pr.provider;
          leg.llm_base_url = pr.base;
          leg.llm_model = pr.model;
          store.llmConnTest = { testing: false, result: null };
          renderSettings();
          toastInfo(`已填入「${pr.name}」参数，填写 API Key 后可测试连通或点击保存`);
        },
      }, pr.name))),
    h("div", { class: "form-grid-2" },
      h("div", { class: "field" },
        h("label", { class: "field-label" }, "接口协议"),
        h("select", { class: "select", onchange: (e) => { leg.llm_provider = e.target.value; } },
          h("option", { value: "openai_compat", selected: leg.llm_provider !== "anthropic" }, "OpenAI 兼容格式"),
          h("option", { value: "anthropic", selected: leg.llm_provider === "anthropic" }, "Anthropic Claude"))),
      h("div", { class: "field" },
        h("label", { class: "field-label", for: "settings-llm-model" }, "模型名"),
        h("input", { id: "settings-llm-model", class: "input", value: leg.llm_model || "", placeholder: "例如：deepseek-chat / qwen-plus / gpt-4o-mini", oninput: (e) => { leg.llm_model = e.target.value; } })),
      h("div", { class: "field" },
        h("label", { class: "field-label", for: "settings-llm-base-url" }, "Base URL"),
        h("input", { id: "settings-llm-base-url", class: "input", value: leg.llm_base_url || "", placeholder: "https://api.deepseek.com/v1 或自定义兼容网关地址", oninput: (e) => { leg.llm_base_url = e.target.value; } })),
      h("div", { class: "field" },
        h("label", { class: "field-label", for: "settings-llm-api-key" }, "API Key（只写不读，留空保持原密钥）"),
        h("input", { id: "settings-llm-api-key", class: "input", type: "password", autocomplete: "off", value: leg._new_api_key || "", placeholder: leg.llm_api_key_masked || "sk-...", oninput: (e) => { leg._new_api_key = e.target.value; } }))),
    h("div", { class: "llm-test-bar" },
      testState.result
        ? h("span", { class: `llm-test-result ${testState.result.ok ? "is-ok" : "is-err"}` }, testState.result.message)
        : h("span", { class: "muted" }, "支持任意 OpenAI 兼容服务或本地网关，可随时测试连通性"),
      h("button", {
        class: "btn btn-sm btn-secondary",
        type: "button",
        id: "btn-llm-test",
        disabled: !!testState.testing,
        onclick: (e) => testLlmConnection(e.currentTarget),
      }, icon("bolt", "ic ic-xs"), testState.testing ? "测试中…" : "测试连通")),
    h("div", { class: "field" },
      h("label", { class: "field-label" }, "个人核心关注方向（影响脱水相关性评估）"),
      h("input", { class: "input", value: leg.focus_topics || "", oninput: (e) => { leg.focus_topics = e.target.value; } })));
}

function buildLegacySyncCard() {
  const leg = setState.legacy || {};
  return h("section", { class: "panel" },
    h("div", { class: "panel-head" }, h("h3", {}, "全局采集与转写默认项")),
    h("div", { class: "form-grid-2" },
      h("div", { class: "field" },
        h("label", { class: "field-label" }, "后台定时同步间隔（分钟，0 = 仅手动）"),
        h("input", { class: "input", type: "number", min: 0, max: 1440, value: leg.poll_minutes ?? 30, oninput: (e) => { leg.poll_minutes = parseInt(e.target.value, 10) || 0; } })),
      h("div", { class: "field" },
        h("label", { class: "field-label" }, "本地 Whisper 转写模型"),
        h("select", { class: "select", onchange: (e) => { leg.whisper_model = e.target.value; } },
          ["tiny", "base", "small", "medium", "large-v3"].map((m) => h("option", { value: m, selected: (leg.whisper_model || "medium") === m }, m))))),
    h("div", { class: "chip-row" },
      h("label", { class: "check" }, h("input", { type: "checkbox", checked: leg.auto_dehydrate !== false, onchange: (e) => { leg.auto_dehydrate = e.target.checked; } }), h("span", {}, "入库即执行 AI 脱水")),
      h("label", { class: "check" }, h("input", { type: "checkbox", checked: leg.auto_workbench !== false, onchange: (e) => { leg.auto_workbench = e.target.checked; } }), h("span", {}, "高密内容自动入工作台")),
      h("label", { class: "check" }, h("input", { type: "checkbox", checked: leg.breadth_mode !== false, onchange: (e) => { leg.breadth_mode = e.target.checked; } }), h("span", {}, "保留高密跨界视野")),
      h("label", { class: "check" }, h("input", { type: "checkbox", checked: !!leg.lan_access, onchange: (e) => { leg.lan_access = e.target.checked; } }), h("span", {}, "允许局域网手机访问（开启后防火墙可能提示放行，重启生效）"))));
}

async function saveCurrentSettings(btn) {
  setState.fieldErrors = {};
  const panelId = setState.activePanel;
  if (panelId === "clipboard_capture") {
    await saveClipboardCaptureSettings({});
    return;
  }
  const payload = {};
  if (panelId && setState.draft[panelId] !== undefined) {
    const part = clone(setState.draft[panelId]);
    // 清除空密钥字段，防止覆盖后端已保存密钥
    if (panelId === "cloud_mobile") {
      if (!String(part.bearer_token || "").trim()) delete part.bearer_token;
      if (part.feishu) {
        if (!String(part.feishu.webhook || "").trim()) delete part.feishu.webhook;
        if (!String(part.feishu.secret || "").trim()) delete part.feishu.secret;
      }
      if (part.bark && !String(part.bark.url || "").trim() && !part.bark.enabled) delete part.bark;
    }
    payload[panelId] = part;
  }
  const leg = setState.legacy || {};
  if (panelId === "ai_routing") {
    payload.llm_provider = leg.llm_provider || "openai_compat";
    payload.llm_base_url = (leg.llm_base_url || "").trim();
    payload.llm_model = (leg.llm_model || "").trim();
    payload.focus_topics = (leg.focus_topics || "").trim();
    if (leg._new_api_key && leg._new_api_key.trim()) payload.llm_api_key = leg._new_api_key.trim();
  } else if (panelId === "platform_rules") {
    payload.poll_minutes = Number(leg.poll_minutes) || 0;
    payload.whisper_model = leg.whisper_model || "medium";
    payload.auto_dehydrate = !!leg.auto_dehydrate;
    payload.auto_workbench = !!leg.auto_workbench;
    payload.breadth_mode = !!leg.breadth_mode;
    payload.lan_access = !!leg.lan_access;
  }

  const res = await run(btn, async () => {
    try {
      return await api("/api/settings", { body: payload });
    } catch (e) {
      if (e.errors && e.errors.length) {
        setState.fieldErrors = mapValidationErrors(e.errors);
        renderSettings();
      }
      throw e;
    }
  }, { ok: "设置已校验并保存", retry: false });

  if (res) {
    if (panelId === "ui_preferences") {
      const ui = setState.draft.ui_preferences || {};
      if (ui.theme) Theme.set(ui.theme === "system" ? "auto" : ui.theme);
      if (ui.default_view) Density.set(ui.default_view === "compact");
      syncPrefsFromValues(setState.draft);
    }
    if (panelId === "ai_routing") pollSummary();
    if (panelId === "cloud_mobile") refreshCloudStatus();
    if (panelId === "taxonomy") loadTaxonomy();
    await loadSettingsView(panelId);
  }
}

async function exportSettingsFile(btn) {
  const res = await run(btn, () => api("/api/settings/export", { body: { include_secrets: false } }));
  if (res) {
    download(`zhishu-settings-${todayIso()}.json`, JSON.stringify(res, null, 2), "application/json");
    toastOk("已导出脱敏设置文件（不含 API Key 与 Cookie）");
  }
}

function triggerImportSettings() {
  const inp = h("input", { type: "file", accept: ".json,application/json" });
  inp.onchange = async () => {
    const file = inp.files && inp.files[0];
    if (!file) return;
    try {
      const txt = await file.text();
      const bundle = JSON.parse(txt);
      await api("/api/settings/import", { body: bundle });
      toastOk("设置包已校验并导入（保留本机原有密钥）");
      await loadSettingsView(setState.activePanel);
      loadTaxonomy();
      refreshCloudStatus();
    } catch (e) {
      toastError(e instanceof ApiError ? e : new ApiError("无法解析该 JSON 文件，请确认选择的是知枢导出的设置包。"));
    }
  };
  inp.click();
}

function buildPairingCard() {
  const qrBox = h("div", { id: "pairing-qr-box", class: "muted", style: "margin-top:8px" }, "点击右侧按钮生成三端一键配对二维码与配对码（iPhone PWA 与安卓端可一键导入，免手输 48 位 Token）。");
  async function genPairing(btn) {
    const res = await run(btn, () => api("/api/cloud/pairing_qr"));
    if (!res || !res.ok) return;
    qrBox.textContent = "";
    const wrap = h("div", { style: "display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin-top:8px" });
    try {
      const doc = new DOMParser().parseFromString(res.svg, "image/svg+xml");
      const svgEl = doc.documentElement;
      if (svgEl && svgEl.tagName.toLowerCase() === "svg") {
        svgEl.style.borderRadius = "10px";
        svgEl.style.border = "1px solid var(--border)";
        wrap.appendChild(document.importNode(svgEl, true));
      }
    } catch (_) {}
    wrap.appendChild(h("div", { style: "flex:1;min-width:220px;display:flex;flex-direction:column;gap:8px" },
      h("div", { class: "hint" }, "复制下方配对码粘贴到 iPhone PWA 或安卓平板「设置 → 一键配对码」，即可自动填入地址与 Token："),
      h("input", { class: "input", readonly: true, value: res.uri, onclick: (e) => e.currentTarget.select() }),
      h("div", { class: "btn-row" },
        h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: () => { copyText(res.uri); toastOk("已复制三端一键配对码"); } }, "复制配对码"))));
    qrBox.appendChild(wrap);
  }
  return h("section", { class: "panel", id: "pairing-qr-card" },
    h("div", { class: "panel-head" },
      h("h3", {}, "三端一键配对 · 扫码 / 配对码导入"),
      h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: (e) => genPairing(e.currentTarget) }, icon("cloud", "ic ic-xs"), "生成配对二维码")),
    qrBox);
}

function buildLicenseCard() {
  const info = store.license;
  if (!info) {
    setTimeout(async () => {
      try {
        store.license = await api("/api/license/status");
        const old = $("#license-status-card");
        if (old && old.parentNode) old.replaceWith(buildLicenseCard());
      } catch (_) {}
    }, 0);
  }
  const keyInput = h("input", { class: "input", type: "text", placeholder: "输入商业授权码（ZHISHU-PRO-...）", autocomplete: "off" });
  const tierLabel = info ? `${info.tier_label} · ${info.expires || "永久"}` : "正在读取授权状态…";
  const holderLine = info && info.holder ? `持有人：${info.holder} · 最多 ${info.max_devices} 台设备 · 设备指纹 ${info.machine_id}` : (info ? `本地免费版全部本地能力不受限制 · 设备指纹 ${info.machine_id}` : "");
  return h("section", { class: "panel", id: "license-status-card" },
    h("div", { class: "panel-head" },
      h("h3", {}, "版本授权与商业许可"),
      h("span", { class: "pill" }, info ? info.badge : "读取中")),
    h("p", { class: "muted" }, tierLabel),
    holderLine ? h("p", { class: "hint" }, holderLine) : null,
    h("div", { class: "btn-row", style: "margin-top:8px" },
      keyInput,
      h("button", {
        class: "btn btn-xs btn-primary",
        type: "button",
        onclick: async (e) => {
          const val = (keyInput.value || "").trim();
          if (!val) { toastInfo("请先输入授权码"); return; }
          const res = await run(e.currentTarget, () => api("/api/license/activate", { body: { license_key: val } }));
          if (res && res.ok) {
            store.license = res;
            toastOk(`授权激活成功：${res.tier_label}`);
            const old = $("#license-status-card");
            if (old && old.parentNode) old.replaceWith(buildLicenseCard());
          }
        },
      }, "激活授权"),
      info && info.activated ? h("button", {
        class: "btn btn-xs btn-ghost",
        type: "button",
        onclick: async (e) => {
          const res = await run(e.currentTarget, () => api("/api/license/deactivate", { body: {} }));
          if (res && res.ok) {
            store.license = res;
            toastInfo("已退回个人本地免费版（BYOK）");
            const old = $("#license-status-card");
            if (old && old.parentNode) old.replaceWith(buildLicenseCard());
          }
        },
      }, "退出授权") : null));
}

function renderSettings() {
  const root = $("#set-root");
  const headAct = $("#set-head-actions");
  if (!root || !headAct) return;

  mount(headAct,
    h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: (e) => exportSettingsFile(e.currentTarget) }, icon("download", "ic ic-xs"), "导出脱敏配置"),
    h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: triggerImportSettings }, icon("upload", "ic ic-xs"), "导入配置"),
    h("button", { class: "btn btn-sm btn-primary", type: "button", onclick: (e) => saveCurrentSettings(e.currentTarget) }, icon("check", "ic ic-xs"), "保存当前分区"));

  if (setState.loading && !setState.loaded) {
    if (setState.showSkeleton) mount(root, skeletonCards(3));
    return;
  }
  if (setState.error) {
    mount(root, errorState(setState.error, () => loadSettingsView(setState.activePanel), "设置中心加载失败"));
    return;
  }

  const panels = (setState.schemaList || []).concat([{ id: "clipboard_capture", label: "采集与剪贴板", virtual: true }]);
  const active = panels.find((p) => p.id === setState.activePanel) || panels[0];
  if (!active) return;

  const nav = h("nav", { class: "set-nav", "aria-label": "设置中心" }, panels.map((p, idx) => h("button", {
    class: "set-nav-item" + (p.id === active.id ? " active" : ""),
    type: "button",
    onclick: () => { setState.activePanel = p.id; setState.fieldErrors = {}; renderSettings(); },
  },
    h("span", { class: "set-num num" }, `0${idx + 1}`),
    h("span", {}, p.label))));

  if (active.id === "clipboard_capture") {
    mount(root, h("div", { class: "set-layout" }, nav, h("div", { class: "set-content" },
      buildClipboardCaptureCard(),
      buildClipboardBridgeCard())));
    return;
  }

  const props = active.properties || {};
  const advSet = SETTINGS_ADVANCED_KEYS[active.id] || new Set();
  const primaryEntries = [];
  const advancedEntries = [];
  Object.entries(props).forEach(([k, sp]) => {
    if (advSet.has(k)) advancedEntries.push([k, sp]);
    else primaryEntries.push([k, sp]);
  });
  const primaryFields = primaryEntries.map(([k, sp]) => renderSchemaField(k, sp, `${active.id}.${k}`));
  const advancedFields = advancedEntries.map(([k, sp]) => renderSchemaField(k, sp, `${active.id}.${k}`));
  const hasAdvErr = advancedEntries.some(([k]) => Object.keys(setState.fieldErrors || {}).some((ek) => ek === `${active.id}.${k}` || ek.startsWith(`${active.id}.${k}.`)));

  const bodyCards = [];
  if (active.id === "cloud_mobile") {
    bodyCards.push(buildClipboardCaptureCard());
    bodyCards.push(buildRelaySettingsCard());
    bodyCards.push(buildPairingCard());
  }
  if (active.id === "ai_routing") {
    bodyCards.push(buildLegacyLlmCard());
  }
  if (active.id === "platform_rules") {
    bodyCards.push(buildV21AutonomyCard());
  }

  const advExtraCards = [];
  if (active.id === "platform_rules") advExtraCards.push(buildLegacySyncCard());
  if (active.id === "cloud_mobile") {
    advExtraCards.push(buildClipboardBridgeCard());
    advExtraCards.push(buildLicenseCard());
  }

  const hasAdvanced = advancedFields.length > 0 || advExtraCards.length > 0;
  bodyCards.push(h("section", { class: "panel set-form-panel" },
    h("div", { class: "panel-head" },
      h("h3", {}, primaryFields.length ? active.label : `${active.label} · 高级精细配置`),
      h("span", { class: "muted" }, "高频核心项置顶 · 低频高级项可按需展开")),
    primaryFields.length ? h("div", { class: "set-fields" }, primaryFields) : null,
    hasAdvanced ? h("details", { class: "set-advanced", open: hasAdvErr },
      h("summary", { class: "set-advanced-sum" },
        icon("settings", "ic ic-xs"),
        h("span", {}, `展开高级精细设置（${advancedFields.length + advExtraCards.length} 项低频参数）`)),
      h("div", { class: "set-advanced-body" },
        advancedFields.length ? h("div", { class: "set-fields" }, advancedFields) : null,
        advExtraCards)) : null,
    h("div", { class: "set-save-bar" },
      h("span", { class: "muted" }, "修改仅在点击保存并通过后端校验后生效"),
      h("button", { class: "btn btn-primary", type: "button", onclick: (e) => saveCurrentSettings(e.currentTarget) }, icon("check", "ic ic-sm"), `保存「${active.label}」`))));

  mount(root, h("div", { class: "set-layout" }, nav, h("div", { class: "set-content" }, bodyCards)));
  if (active.id === "ai_routing") focusLlmKeyInputSoon();
}

ENTER.settings = (sub) => loadSettingsView(sub || setState.activePanel);

/* ============================== 16. 指令面板 · 快捷键 · 全局弹窗 · 新人引导 ============================== */
const palState = {
  items: [],
  semanticHits: [],
  semanticLoading: false,
  semanticQuery: "",
  searchTimer: null,
  searchSeq: 0,
  idx: 0,
};

function allPaletteItems() {
  return palState.items.concat(palState.semanticHits);
}

function buildPaletteCommands(q) {
  const query = (q || "").trim().toLowerCase();
  const cmds = [];
  Object.entries(VIEWS).forEach(([k, v]) => cmds.push({
    group: "视图导航",
    title: `前往「${v.title}」`,
    hint: `#/${k}`,
    ic: k === "channels" ? "link" : k === "gtd" ? "target" : k,
    run: () => go(k),
  }));
  cmds.push(
    { group: "视图导航", title: "前往「生活实践指南 · 买前把关」", hint: "#/distill/life", ic: "shield", run: () => go("distill", "life") },
    { group: "快捷操作", title: "快速投递链接 / 口令 / 通知", hint: "收件箱", ic: "plus", run: openCaptureDialog },
    { group: "快捷操作", title: "快速清空大脑", hint: "待办", ic: "bolt", run: openMindSweep },
    { group: "快捷操作", title: "重建混合语义检索索引", hint: "语义直搜", ic: "spark", run: () => api("/api/search/reindex", { body: {} }).then((r) => toastOk(`语义索引已更新（扫描 ${(r && r.scanned) || 0} 条，新增 ${(r && r.indexed) || 0} 条）`)).catch(toastError) },
    { group: "快捷操作", title: "切换明暗主题（自动 / 亮色 / 暗色）", hint: Theme.mode, ic: "sun", run: () => { Theme.cycle(); toastInfo(`主题已切换为：${Theme.mode}`); } },
    { group: "快捷操作", title: Density.compact ? "切换为 Bento 卡片网格" : "切换为紧凑高密度列表", hint: "密度", ic: Density.compact ? "grid" : "list", run: () => Density.toggle() },
    { group: "快捷操作", title: "立即同步全部平台收藏夹", hint: "平台同步", ic: "refresh", run: () => api("/api/channels/sync", { body: {} }).then(() => toastOk("已提交全平台同步任务")).catch(toastError) },
    { group: "快捷操作", title: "云中转 · 立即从云端拉取", hint: "Relay", ic: "cloud", run: () => cloudPull() },
    { group: "快捷操作", title: "云中转 · 推送精选快照到云端", hint: "Relay", ic: "upload", run: () => cloudPush() },
    { group: "快捷操作", title: "前往「设置 · 采集与剪贴板」", hint: "剪贴板", ic: "bolt", run: () => go("settings", "clipboard_capture") },
    { group: "快捷操作", title: "打开聚光新人引导（分步高亮交互导览）", hint: "指引", ic: "spark", run: startGuidedTour },
    { group: "快捷操作", title: "打开新人引导（扫码连接抖音 / B 站）", hint: "扫码", ic: "link", run: openOnboarding },
    { group: "快捷操作", title: "查看永久剔除回收站（恢复已屏蔽条目）", hint: "回收站", ic: "archive", run: openRecycleBin },
    { group: "快捷操作", title: "查看今日零费巡航简报", hint: "巡航", ic: "calendar", run: openCruiseBriefingDialog },
    { group: "快捷操作", title: "恢复 3 张新手示范卡", hint: "示范", ic: "spark", run: () => restoreDemoRecords() },
    { group: "快捷操作", title: "打开分类树管理器", hint: "分类", ic: "edit", run: openTaxonomyManager },
    { group: "快捷操作", title: "打开快捷键速查表", hint: "?", ic: "command", run: openShortcutHelp },
  );
  categoryList().forEach((c) => cmds.push({
    group: "按分类筛选知识流",
    title: c.name,
    hint: `${fmtNum(((store.taxonomy && store.taxonomy.counts) || {})[c.name] || 0)} 条`,
    ic: "tag",
    run: () => setCategoryFilter(c.name, ""),
  }));
  for (const rec of recordIndex.values()) {
    if (!query) break;
    const t = cleanDisplayTitle(rec);
    if (t.toLowerCase().includes(query) || (rec.one_liner || "").toLowerCase().includes(query)) {
      cmds.push({ group: "直达知识记录", title: t, hint: platformName(rec.platform), ic: "workbench", run: () => go("workbench", rec.record_id) });
      if (cmds.length > 40) break;
    }
  }
  if (!query) return cmds.slice(0, 18);
  return cmds.filter((c) => c.title.toLowerCase().includes(query) || c.group.toLowerCase().includes(query) || (c.hint || "").toLowerCase().includes(query)).slice(0, 24);
}

function renderPaletteList() {
  const box = $("#pal-list");
  if (!box) return;
  const all = allPaletteItems();
  if (!all.length && !palState.semanticLoading) {
    mount(box, h("div", { class: "pal-empty muted" }, "没有匹配的指令或知识记录"));
    return;
  }
  palState.idx = all.length ? clamp(palState.idx, 0, all.length - 1) : 0;

  const makeRow = (item, i) => h("button", {
    class: "pal-item" + (i === palState.idx ? " active" : ""),
    type: "button",
    role: "option",
    "aria-selected": String(i === palState.idx),
    onclick: () => executePaletteItem(i),
    onmouseenter: () => {
      palState.idx = i;
      $$("#pal-list .pal-item").forEach((el, j) => el.classList.toggle("active", j === i));
    },
  },
    icon(item.ic || "command", "ic ic-sm"),
    item.isSemanticHit
      ? h("div", { class: "pal-item-main" },
          h("div", { class: "pal-item-title-row" },
            h("span", { class: `pal-hit-badge is-${item.matchMode === "semantic" ? "semantic" : "fuzzy"}` }, item.matchLabel || "模糊命中"),
            h("span", { class: "pal-item-title" }, item.title)),
          item.snippet ? h("span", { class: "pal-item-snippet" }, item.snippet) : h("span", { class: "muted pal-item-grp" }, item.group))
      : h("div", { class: "pal-item-main" }, h("span", { class: "pal-item-title" }, item.title), h("span", { class: "muted pal-item-grp" }, item.group)),
    item.hint ? h("span", { class: "muted pal-item-hint num" }, item.hint) : null);

  const nodes = [];
  palState.items.forEach((item, i) => nodes.push(makeRow(item, i)));

  if (palState.semanticLoading || palState.semanticHits.length) {
    nodes.push(h("div", { class: "pal-section-head", role: "presentation" },
      h("span", {}, "语义 / 模糊命中馆藏"),
      h("span", { class: "num" }, palState.semanticLoading ? "检索中…" : `${palState.semanticHits.length} 条`)));
    const baseIdx = palState.items.length;
    palState.semanticHits.forEach((hit, j) => nodes.push(makeRow(hit, baseIdx + j)));
  }

  mount(box, nodes);
}

function executePaletteItem(i) {
  const all = allPaletteItems();
  const item = all[i];
  const dlg = $("#dlg-palette");
  if (dlg && dlg.open) dlg.close();
  if (item && item.run) item.run();
}

function schedulePaletteSemanticSearch(rawVal) {
  if (palState.searchTimer) {
    clearTimeout(palState.searchTimer);
    palState.searchTimer = null;
  }
  const q = String(rawVal || "").trim();
  const hasCmdPrefix = /^[>\/#:]/.test(q);
  if (q.length < 2 || hasCmdPrefix) {
    palState.searchSeq += 1;
    palState.semanticHits = [];
    palState.semanticLoading = false;
    palState.semanticQuery = "";
    renderPaletteList();
    return;
  }
  palState.semanticLoading = true;
  palState.semanticQuery = q;
  renderPaletteList();
  const seq = ++palState.searchSeq;
  palState.searchTimer = setTimeout(async () => {
    palState.searchTimer = null;
    try {
      const res = await api(`/api/search?q=${encodeURIComponent(q)}&limit=12`, { timeout: 10000 });
      if (seq !== palState.searchSeq) return;
      const v22 = window.ZhishuV22;
      if (v22 && typeof v22.buildSemanticPaletteItems === "function") {
        palState.semanticHits = v22.buildSemanticPaletteItems(res, {
          onOpenRecord: (rid) => go("workbench", rid),
        });
      } else {
        const list = Array.isArray(res) ? res : (res && (res.items || res.results)) || [];
        palState.semanticHits = list.map((hit) => ({
          group: "语义 / 模糊命中馆藏",
          isSemanticHit: true,
          matchMode: hit.match_mode === "hybrid" ? "semantic" : "fuzzy",
          matchLabel: hit.match_mode === "hybrid" ? "语义命中" : "模糊命中",
          title: cleanDisplayTitle(hit),
          snippet: String(hit.snippet || hit.one_liner || "").slice(0, 78),
          hint: platformName(hit.platform),
          ic: hit.match_mode === "hybrid" ? "spark" : "search",
          run: () => go("workbench", hit.record_id),
        }));
      }
    } catch (_) {
      if (seq !== palState.searchSeq) return;
      palState.semanticHits = [];
    } finally {
      if (seq === palState.searchSeq) {
        palState.semanticLoading = false;
        renderPaletteList();
      }
    }
  }, 220);
}

function openPalette() {
  const dlg = $("#dlg-palette");
  const inp = $("#pal-q");
  if (!dlg || !inp) return;
  if (palState.searchTimer) { clearTimeout(palState.searchTimer); palState.searchTimer = null; }
  palState.searchSeq += 1;
  palState.semanticHits = [];
  palState.semanticLoading = false;
  palState.semanticQuery = "";
  inp.value = "";
  palState.items = buildPaletteCommands("");
  palState.idx = 0;
  renderPaletteList();
  openDialog(dlg);
  inp.focus();
}

function initPalette() {
  const inp = $("#pal-q");
  if (!inp) return;
  inp.addEventListener("input", () => {
    palState.items = buildPaletteCommands(inp.value);
    palState.idx = 0;
    renderPaletteList();
    schedulePaletteSemanticSearch(inp.value);
  });
  bindSafeSubmitKey(inp, () => true, () => executePaletteItem(palState.idx));
  inp.addEventListener("keydown", (e) => {
    if (e.isComposing || e.keyCode === 229) return;
    const total = Math.max(1, allPaletteItems().length);
    if (e.key === "ArrowDown") { e.preventDefault(); palState.idx = (palState.idx + 1) % total; renderPaletteList(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); palState.idx = (palState.idx - 1 + total) % total; renderPaletteList(); }
  });
}

function openShortcutHelp() {
  const dlg = $("#dlg-shortcuts");
  if (!dlg) return;
  if (dlg.open) { dlg.close(); return; }
  openDialog(dlg);
  dlg.querySelector("button")?.focus();
}

function initKeyboard() {
  window.addEventListener("keydown", (e) => {
    if (e.defaultPrevented || e.isComposing || e.keyCode === 229) return;
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "z") {
      if (!isTypingTarget(document.activeElement) && !anyDialogOpen() && undoState.action) {
        e.preventDefault();
        consumeUndo();
        return;
      }
    }
    if (e.key === "?" && !e.ctrlKey && !e.metaKey && !e.altKey && !isTypingTarget(document.activeElement)) {
      const dlg = $("#dlg-shortcuts");
      if (!anyDialogOpen() || (dlg && dlg.open)) {
        e.preventDefault();
        openShortcutHelp();
        return;
      }
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      const dlg = $("#dlg-palette");
      if (dlg && dlg.open) dlg.close(); else openPalette();
      return;
    }
    if (isTypingTarget(document.activeElement) || anyDialogOpen()) return;
    const key = e.key.toLowerCase();

    if (store.view === "overview" && store.feed.items.length) {
      if (key === "j" || key === "k") {
        e.preventDefault();
        const delta = key === "j" ? 1 : -1;
        store.feed.active = clamp(store.feed.active < 0 ? 0 : store.feed.active + delta, 0, store.feed.items.length - 1);
        renderFeed();
        const el = $(`#feed .card[data-idx="${store.feed.active}"]`);
        if (el) el.scrollIntoView({ block: "nearest", behavior: reduceMotion() ? "auto" : "smooth" });
      } else if (key === "x" && store.feed.active >= 0) {
        e.preventDefault();
        const rec = store.feed.items[store.feed.active];
        if (rec) {
          if (store.feed.selected.has(rec.record_id)) store.feed.selected.delete(rec.record_id);
          else store.feed.selected.add(rec.record_id);
          renderFeed();
          renderFeedContext();
        }
      } else if (key === "m" && store.feed.active >= 0) {
        e.preventDefault();
        const rec = store.feed.items[store.feed.active];
        if (rec) assignRecordCategory(rec, () => { renderFeed(); renderHero(); });
      } else if (key === "enter" && store.feed.active >= 0) {
        const rec = store.feed.items[store.feed.active];
        if (rec) { e.preventDefault(); go("workbench", rec.record_id); }
      } else if (key === "escape") {
        store.feed.active = -1;
        store.feed.selected.clear();
        renderFeed();
        renderFeedContext();
      }
    }
  });
}

function openCaptureDialog() {
  const dlg = $("#dlg-capture");
  if (!dlg) return;
  $("#cap-text").value = "";
  $("#cap-force").checked = false;
  openDialog(dlg);
  $("#cap-text").focus();
}

function openMindSweep() {
  const dlg = $("#dlg-mindsweep");
  if (!dlg) return;
  $("#ms-text").value = "";
  openDialog(dlg);
  $("#ms-text").focus();
}

async function openOnboarding() {
  const dlg = $("#dlg-onboarding");
  const grid = $("#ob-grid");
  if (!dlg || !grid) return;
  const skel = scheduleSkeleton(grid, 2);
  openDialog(dlg);
  try {
    const ch = await api("/api/channels");
    skel.cancel();
    const ps = ch.platform_status || {};
    const onLogin = async (platKey, platName, btn) => {
      const r = await run(btn, () => api("/api/channels/login", { body: { platform: platKey } }));
      if (r) toastInfo(r.message || `正在打开 ${platName} 扫码登录窗口`);
    };
    mount(grid, PLAT_CONNECT_DEFS.map((c) => {
      const stInfo = resolvePlatformState(c.key, ps[c.key]);
      return h("div", { class: `ob-card ${stInfo.cls}` },
        h("div", { class: "ob-card-head" }, brandChip(c.key, "sm"), h("strong", {}, c.name), badge(stInfo.label, stInfo.badgeCls)),
        h("p", { class: "muted" }, c.desc),
        buildPlatformConnectButton(c, stInfo, onLogin, { size: "sm", includeName: true }));
    }));
  } catch (e) {
    skel.cancel();
    mount(grid, errorState(e, openOnboarding, "无法读取平台连接状态"));
  }
}

function initGlobalDialogs() {
  // Capture dialog
  const capForm = $("#cap-form");
  if (capForm) {
    capForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const raw = $("#cap-text").value.trim();
      if (!raw) { toastInfo("请先粘贴需要投递的内容。"); return; }
      const force = $("#cap-force").checked;
      const res = await run($("#cap-submit"), () => api("/api/ingest", { body: { input: raw, force, source: "ui" }, timeout: 60000 }));
      if (res) {
        $("#dlg-capture").close();
        handleIngestFeedback(res);
      }
    });
  }

  // Mind Sweep dialog
  const msForm = $("#ms-form");
  if (msForm) {
    msForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const raw = $("#ms-text").value.trim();
      if (!raw) { toastInfo("请先输入至少一条念头。"); return; }
      const res = await run(e.submitter, () => api("/api/gtd/quick_add", { body: { input: raw, status: "inbox" } }));
      if (res) {
        $("#dlg-mindsweep").close();
        toastOk(`已将 ${res.count || 0} 条念头倒入待办收集箱`);
        pollBadges();
        if (store.view === "gtd" && store.tools.tab === "gtd") loadToolsTab();
      }
    });
  }

  // Taxonomy dialog buttons
  const txAdd = $("#tx-add");
  if (txAdd) txAdd.addEventListener("click", () => editCategory());
  const txPrev = $("#tx-preview");
  if (txPrev) txPrev.addEventListener("click", () => runBackfill(true));
  const txBf = $("#tx-backfill");
  if (txBf) txBf.addEventListener("click", () => runBackfill(false));

  // Onboarding buttons
  const finishOb = async () => {
    await api("/api/onboarding/complete", { body: {} }).catch(() => {});
    const dlg = $("#dlg-onboarding");
    if (dlg && dlg.open) dlg.close();
  };
  const obSkip = $("#ob-skip");
  if (obSkip) obSkip.addEventListener("click", finishOb);
  const obDone = $("#ob-done");
  if (obDone) obDone.addEventListener("click", finishOb);
}

/* ============================== 17. 启动引导 ============================== */
function bootstrap() {
  Theme.init();
  Density.init();
  initSidebar();
  initGlobalDialogs();
  initQuickIngest();
  initDropZone();
  initPalette();
  initKeyboard();
  initLightbox();
  initContextMenus();
  initExternalLinkInterceptor();

  const isMac = /mac|iphone|ipad/i.test(navigator.platform || navigator.userAgent || "");
  const kbdEl = $("#kbd-cmdk");
  if (kbdEl) kbdEl.textContent = isMac ? "⌘ K" : "Ctrl K";

  $("#btn-cmdk")?.addEventListener("click", openPalette);
  $("#btn-tax-manage")?.addEventListener("click", openTaxonomyManager);
  $("#relay-badge")?.addEventListener("click", () => go("settings", "cloud_mobile"));
  $("#btn-capture")?.addEventListener("click", openCaptureDialog);
  $("#btn-brief-sync")?.addEventListener("click", (e) => run(e.currentTarget, () => api("/api/channels/sync", { body: {} }), { ok: "已触发全渠道静默同步" }));
  setTimeout(prefetchChannelsStudio, 600);

  // 在总览右上角接入聚光分步「打开新人引导」+ 保留手动「扫码连接」入口
  const ovHeadAct = $("#view-overview .view-head-actions");
  if (ovHeadAct && !$("#btn-open-onboarding")) {
    ovHeadAct.insertBefore(
      h("button", { class: "btn btn-ghost", id: "btn-open-scan", type: "button", onclick: openOnboarding }, icon("link", "ic ic-sm"), h("span", {}, "扫码连接")),
      ovHeadAct.firstChild
    );
    ovHeadAct.insertBefore(
      h("button", { class: "btn btn-ghost", id: "btn-open-onboarding", type: "button", onclick: startGuidedTour }, icon("spark", "ic ic-sm"), h("span", {}, "打开新人引导")),
      ovHeadAct.firstChild
    );
  }

  window.addEventListener("hashchange", route);
  // 优先触发首屏路由（立刻铺设骨架屏并并行拉取 /api/records、/api/summary、/api/briefing），次要角标延后静默刷新
  route();
  startPolling();
}

/* ============================== 18. V2.1 总装挂接（头号新闻 / 分平台 / 回收站 / 蒸馏 / 用户画像 / 自主权与聚光指引） ============================== */
function extractIntentString(rec) {
  if (!rec) return "";
  if (typeof rec.user_intent === "string" && rec.user_intent.trim()) return rec.user_intent.trim();
  const ex = isObj(rec.extra) ? rec.extra : {};
  const raw = ex.user_intent;
  if (typeof raw === "string") return raw.trim();
  if (isObj(raw)) return String(raw.latest || raw.text || raw.note || "").trim();
  if (Array.isArray(raw)) return raw.map((x) => String(x || "").trim()).filter(Boolean).join(" ");
  return String(rec.share_intent || ex.share_intent || ex.share_note || "").trim();
}

function detectDouyinSubChannel(rec) {
  const ex = isObj(rec && rec.extra) ? rec.extra : {};
  const raw = String((rec && (rec.sub_channel || ex.sub_channel || ex.source_channel || rec.source)) || "").toLowerCase();
  if (raw.includes("dm") || raw.includes("私信")) return "douyin_dm";
  if (raw.includes("collection") || raw.includes("fav") || raw.includes("收藏")) return "douyin_collection";
  if (raw.includes("like") || raw.includes("喜欢") || raw.includes("红心")) return "douyin_like";
  return "";
}

function extractDmContact(rec) {
  const ex = isObj(rec && rec.extra) ? rec.extra : {};
  return String((rec && rec.dm_contact) || ex.dm_contact || ex.sender_name || ex.contact_name || ex.sender || "").trim();
}

function douyinSubBadgeText(rec) {
  if (!rec || rec.platform !== "douyin") return "";
  const sub = detectDouyinSubChannel(rec);
  if (sub === "douyin_dm") {
    const who = extractDmContact(rec);
    return who ? `私信 · ${who}` : "抖音私信";
  }
  if (sub === "douyin_collection") return "收藏夹";
  if (sub === "douyin_like") return "喜欢";
  return "";
}

function fmtExactDateShort(v) {
  const d = parseDate(v);
  if (!d) return fmtTime(v);
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())} ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}

function parseRecordDateMs(rec) {
  const ex = isObj(rec && rec.extra) ? rec.extra : {};
  const raw = (rec && (rec.published_at || ex.published_at || ex.collected_at || ex.dm_time || rec.created_at || rec.updated_at)) || "";
  const d = parseDate(raw);
  return d ? d.getTime() : 0;
}

function normalizeRecordForV21(rec) {
  if (!rec || typeof rec !== "object") return rec;
  const ex = isObj(rec.extra) ? Object.assign({}, rec.extra) : {};
  const intent = extractIntentString(rec);
  ex.user_intent = intent;
  const assets = recordAssets(rec).map((a) => ({
    url: a.url,
    ts: a.ts_label || "",
    caption: a.caption || "",
  }));
  return Object.assign({}, rec, {
    extra: ex,
    short_title: rec.short_title || ex.short_title || "",
    raw_caption: rec.raw_caption || ex.raw_caption || "",
    tldr_one_liner: rec.tldr_one_liner || ex.tldr_one_liner || rec.one_liner || "",
    secretary_suggestions: rec.secretary_suggestions || ex.secretary_suggestions || null,
    user_intent: intent,
    sub_channel: rec.sub_channel || detectDouyinSubChannel(rec) || rec.source || "",
    dm_contact: extractDmContact(rec),
    published_at: rec.published_at || ex.published_at || ex.collected_at || ex.dm_time || rec.created_at || rec.updated_at || "",
    keyframes: assets,
    hot_comments: rec.hot_comments || ex.comments_threads || ex.hot_comments || ex.comments || [],
  });
}

async function loadPartitionPool() {
  try {
    const res = await api("/api/records?vocab_mode=exclude&limit=160");
    const rows = (res && res.items) || [];
    indexRecords(rows);
    store.v21.partitionRecords = rows;
    if (store.view === "overview") renderOverviewV21();
  } catch (_) { /* 静默回退到当前 feed */ }
}

async function refreshBlockedList({ silent = true } = {}) {
  try {
    const res = await api("/api/records/blocked?limit=200");
    store.v21.blocked = (res && res.items) || [];
    store.v21.blockedLoaded = true;
    if (store.view === "overview") renderOverviewV21();
    return store.v21.blocked;
  } catch (e) {
    if (!silent) toastError(e);
    return store.v21.blocked || [];
  }
}

async function blockRecordPermanent(rec, { sourceEl = null, fromWorkbench = false } = {}) {
  if (!rec || !rec.record_id) return;
  const rid = rec.record_id;
  const snapshot = clone(rec);
  const feedIdx = (store.feed.raw || []).findIndex((x) => x.record_id === rid);
  const partIdx = (store.v21.partitionRecords || []).findIndex((x) => x.record_id === rid);
  const pickIdx = (store.hero.briefing && Array.isArray(store.hero.briefing.picks))
    ? store.hero.briefing.picks.findIndex((x) => x.record_id === rid)
    : -1;
  const targetCard = sourceEl || $(`#feed .card[data-record-id="${CSS.escape(String(rid))}"]`);
  if (targetCard && !reduceMotion()) {
    targetCard.style.transition = "opacity 0.22s ease, transform 0.22s ease";
    targetCard.style.opacity = "0";
    targetCard.style.transform = "scale(0.97)";
  }
  try {
    await api("/api/records/block", { body: { record_id: rid, reason: "user_dismissed" } });
    if (targetCard && !reduceMotion()) await sleep(180);
    store.feed.raw = (store.feed.raw || []).filter((x) => x.record_id !== rid);
    store.v21.partitionRecords = (store.v21.partitionRecords || []).filter((x) => x.record_id !== rid);
    if (store.hero.briefing && Array.isArray(store.hero.briefing.picks)) {
      store.hero.briefing.picks = store.hero.briefing.picks.filter((x) => x.record_id !== rid);
    }
    store.feed.selected.delete(rid);
    await refreshBlockedList({ silent: true });
    applyFeedClientFilters();
    renderOverviewV21();
    renderHero();
    loadTaxonomy();
    pollSummary();
    if (fromWorkbench || (store.view === "workbench" && store.wb.id === rid)) {
      store.wb.id = "";
      store.wb.data = null;
      go("workbench");
    }
    offerUndo("已剔除且不再收录", async () => {
      await api("/api/records/unblock", { body: { record_id: rid } });
      if (snapshot) {
        if (feedIdx >= 0 && !store.feed.raw.some((x) => x.record_id === rid)) {
          store.feed.raw.splice(Math.min(feedIdx, store.feed.raw.length), 0, snapshot);
        }
        if (partIdx >= 0 && !store.v21.partitionRecords.some((x) => x.record_id === rid)) {
          store.v21.partitionRecords.splice(Math.min(partIdx, store.v21.partitionRecords.length), 0, snapshot);
        }
        if (pickIdx >= 0 && store.hero.briefing && Array.isArray(store.hero.briefing.picks) && !store.hero.briefing.picks.some((x) => x.record_id === rid)) {
          store.hero.briefing.picks.splice(Math.min(pickIdx, store.hero.briefing.picks.length), 0, snapshot);
        }
      }
      await refreshBlockedList({ silent: true });
      applyFeedClientFilters();
      renderOverviewV21();
      renderHero();
      loadTaxonomy();
      pollSummary();
      if (fromWorkbench) go("workbench", rid);
      toastOk("已撤销剔除，记录已恢复");
    }, 5, { type: "warn" });
  } catch (e) {
    if (targetCard) {
      targetCard.style.opacity = "";
      targetCard.style.transform = "";
    }
    toastError(e);
  }
}

async function openRecycleBin() {
  const dlg = $("#dlg-recycle");
  const root = $("#recycle-root");
  if (!dlg || !root) return;
  wireDialog(dlg);
  await refreshBlockedList({ silent: true });
  const renderBin = () => {
    if (window.ZhishuV21 && typeof window.ZhishuV21.renderRecycleBin === "function") {
      window.ZhishuV21.renderRecycleBin(root, store.v21.blocked || [], {
        onRestore: async (rec) => {
          try {
            await api("/api/records/unblock", { body: { record_id: rec.record_id } });
            toastOk(`已将「${cleanDisplayTitle(rec, rec.record_id)}」移出黑名单，下次同步允许恢复收录`);
            await refreshBlockedList({ silent: true });
            renderBin();
          } catch (e) { toastError(e); }
        },
        onClose: () => { if (dlg.open) dlg.close(); },
      });
    } else {
      mount(root, h("p", { class: "muted" }, `已屏蔽 ${store.v21.blocked.length} 条记录`));
    }
  };
  renderBin();
  openDialog(dlg);
}

function getOverviewV21Pool() {
  const byId = new Map();
  const push = (list) => {
    (list || []).forEach((r) => {
      if (r && r.record_id && !byId.has(r.record_id)) byId.set(r.record_id, normalizeRecordForV21(r));
    });
  };
  push(store.v21.partitionRecords);
  push(store.feed.raw);
  push(store.hero.briefing && store.hero.briefing.picks);
  return Array.from(byId.values());
}

function renderOverviewV21() {
  if (!window.ZhishuV21) return;
  const pool = getOverviewV21Pool();
  const headlineSlot = $("#ov-headline");
  if (headlineSlot && typeof window.ZhishuV21.renderHeadlineFrontPage === "function") {
    window.ZhishuV21.renderHeadlineFrontPage(headlineSlot, pool, {
      onOpenWorkbench: (rec) => go("workbench", rec.record_id),
      onOpenDetail: (rec) => go("workbench", rec.record_id),
      onOpenFrame: (rec, _frame, idx) => openLightbox(rec, idx || 0),
      onBlock: (rec) => blockRecordPermanent(rec),
    });
  }
  const partSlot = $("#ov-partition");
  if (partSlot && typeof window.ZhishuV21.renderPlatformPartitionBar === "function") {
    window.ZhishuV21.renderPlatformPartitionBar(
      partSlot,
      pool,
      store.v21.activePlatform,
      store.v21.activeSubChannel,
      (plat, sub, meta) => {
        store.v21.activePlatform = plat || "all";
        store.v21.activeSubChannel = sub || "all";
        store.v21.activeContact = (meta && meta.contact) || "all";
        store.v21.sortOrder = (meta && meta.sortOrder) || "desc";
        store.filters.platform = store.v21.activePlatform === "all" ? "all" : store.v21.activePlatform;
        const pSel = $("#feed-platform");
        if (pSel) {
          const hasOpt = Array.from(pSel.options).some((o) => o.value === store.filters.platform);
          pSel.value = hasOpt ? store.filters.platform : "all";
        }
        loadFeed();
      },
      {
        showCards: false,
        autoRerender: true,
        activeContact: store.v21.activeContact,
        sortOrder: store.v21.sortOrder,
        blockedCount: (store.v21.blocked || []).length,
        blockedRecords: store.v21.blocked || [],
        onOpenRecycleBin: openRecycleBin,
        onOpenWorkbench: (rec) => go("workbench", rec.record_id),
        onOpenDetail: (rec) => go("workbench", rec.record_id),
        onOpenFrame: (rec, _frame, idx) => openLightbox(rec, idx || 0),
        onBlock: (rec) => blockRecordPermanent(rec),
      }
    );
  }
}

/* ---- 视图：板块 × 博主实践蒸馏 ---- */
function adaptBlueprintForV21(row) {
  if (!row || typeof row !== "object") return null;
  const p = isObj(row.payload) ? row.payload : row;
  const scope = isObj(row.scope) ? row.scope : {};
  const actionPlan = Array.isArray(p.action_plan) ? p.action_plan : [];
  const decisionRules = [];
  const actionSteps = [];
  actionPlan.forEach((ph) => {
    if (!isObj(ph)) return;
    if (ph.phase && ph.acceptance) {
      decisionRules.push({ rule: ph.phase, rationale: ph.acceptance });
    }
    (ph.steps || []).forEach((st) => {
      actionSteps.push({ title: String(st), detail: ph.phase || "" });
    });
  });
  const sw = (p.software_stack || []).map((t) =>
    isObj(t)
      ? { name: t.name || "工具", role: t.role || "推荐组件", note: t.use || t.note || "" }
      : { name: String(t), role: "推荐组件", note: "" }
  );
  const hwSetup = isObj(p.hardware_setup) ? p.hardware_setup : {};
  const hw = [];
  (hwSetup.recommendations || []).forEach((rec, i) => {
    hw.push({ item: `配置建议 ${i + 1}`, spec: String(rec) });
  });
  if (hwSetup.zero_hardware_alternative) {
    hw.push({ item: "零新增硬件替代", spec: String(hwSetup.zero_hardware_alternative), budget: "¥0" });
  }
  const bvbRaw = isObj(p.build_vs_buy) ? p.build_vs_buy : {};
  const bvb = {
    recommendation: Array.isArray(bvbRaw.minimum_viable_architecture)
      ? bvbRaw.minimum_viable_architecture.join(" → ")
      : String(bvbRaw.recommendation || ""),
    buy: Array.isArray(bvbRaw.buy_or_reuse) ? bvbRaw.buy_or_reuse.join("；") : String(bvbRaw.buy || ""),
    build: Array.isArray(bvbRaw.build_when_necessary) ? bvbRaw.build_when_necessary.join("；") : String(bvbRaw.build || ""),
  };
  const evidence = [];
  (p.citations || []).forEach((c) => {
    if (!isObj(c)) return;
    const evs = Array.isArray(c.evidence) && c.evidence.length ? c.evidence : [c.title || c.record_id];
    evs.forEach((ev) => {
      evidence.push({
        claim: String(ev),
        source_title: c.title || c.record_id || "馆藏记录",
        author: c.author || "",
      });
    });
  });
  const boundaries = Array.isArray(p.obsolescence_boundaries) && p.obsolescence_boundaries.length
    ? p.obsolescence_boundaries
    : [
        { condition: "当所依赖开源工具或平台接口发生破坏性更新时", action: "回查引用原记录并重新触发伏羲蒸馏" },
        { condition: "当实测耗时或成本超出预期目标时", action: "优先切回零硬件替代与现成 SaaS 方案" },
      ];
  return {
    id: row.id || "",
    title: row.title || (p.scope_label ? `${p.scope_label}｜综合实际实践方案` : "综合实际实践方案"),
    goal: p.user_goal || scope.user_goal || "",
    summary: p.executive_summary || "",
    decision_rules: decisionRules.length ? decisionRules : (p.executive_summary ? [p.executive_summary] : []),
    action_steps: actionSteps,
    software_stack: sw,
    hardware_config: hw,
    build_vs_buy: bvb,
    evidence_ledger: evidence,
    obsolescence_boundaries: boundaries,
    skill_markdown: p.skill_markdown || row.skill_markdown || "",
    markdown: row.markdown || p.markdown || "",
    created_at: row.created_at ? new Date(Number(row.created_at) * 1000).toISOString() : new Date().toISOString(),
  };
}

async function loadDistillView() {
  const root = $("#distill-root");
  const headAct = $("#distill-head-actions");
  if (!root) return;
  const activeTab = (store.v22 && store.v22.distillTab === "life") ? "life" : "fuxi";
  if (headAct) {
    mount(headAct,
      h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: openCruiseBriefingDialog }, icon("calendar", "ic ic-xs"), "今日巡航简报"),
      h("button", { class: "btn btn-sm btn-ghost", type: "button", onclick: () => loadDistillView() }, icon("refresh", "ic ic-xs"), "刷新列表"));
  }

  const tabBar = h("div", { class: "v22-distill-tabs", role: "tablist", "aria-label": "实践蒸馏模式" },
    [
      { key: "fuxi", label: "跨视频伏羲蒸馏", ic: "layers" },
      { key: "life", label: "生活实践指南（穿搭 · 健身 · 减脂餐 · 选购）", ic: "shield" },
    ].map((t) => h("button", {
      type: "button",
      role: "tab",
      "aria-selected": String(activeTab === t.key),
      class: "v22-distill-tab" + (activeTab === t.key ? " is-active" : ""),
      onclick: () => {
        if (store.v22.distillTab === t.key) return;
        store.v22.distillTab = t.key;
        loadDistillView();
      },
    }, icon(t.ic, "ic ic-xs"), t.label)));

  const bodyEl = h("div", { class: "v22-distill-body" });
  mount(root, tabBar, bodyEl);

  if (activeTab === "life") {
    if (window.ZhishuV22 && typeof window.ZhishuV22.renderLifeGuidesPanel === "function") {
      window.ZhishuV22.renderLifeGuidesPanel(bodyEl, {
        api,
        toast: (msg, type) => toast(msg, { type: type || "ok" }),
      });
    }
    return;
  }

  const skel = scheduleSkeleton(bodyEl, 3);
  try {
    const [authRes, bpRes] = await Promise.all([
      api("/api/authors?with_records=1&limit=120"),
      api("/api/blueprints?limit=30"),
    ]);
    skel.cancel();
    const authors = ((authRes && authRes.items) || []).map((a) => ({
      author: a.author || "未署名创作者",
      name: a.author || "未署名创作者",
      platform: a.platform || "web",
      sector: a.category || UNCATEGORIZED,
      category: a.category || UNCATEGORIZED,
      count: Number(a.count || 0),
      records: (a.records || []).map(normalizeRecordForV21),
    }));
    const blueprints = ((bpRes && bpRes.items) || []).map(adaptBlueprintForV21).filter(Boolean);
    store.v21.authors = authors;
    store.v21.blueprints = blueprints;

    if (window.ZhishuV21 && typeof window.ZhishuV21.renderSectorAuthorDistiller === "function") {
      window.ZhishuV21.renderSectorAuthorDistiller(bodyEl, {
        authors,
        blueprints,
        activeScope: {},
        onDistill: async (payload) => {
          const res = await api("/api/distill/blueprint", {
            body: {
              record_ids: payload.record_ids,
              category: payload.sector || "",
              author: payload.author || "",
              user_goal: payload.goal || "",
            },
            timeout: 120000,
          });
          toastOk("伏羲蒸馏完成，已生成实践方案并保存");
          const adapted = adaptBlueprintForV21(res.blueprint || res.result);
          if (adapted && res.skill_markdown) adapted.skill_markdown = res.skill_markdown;
          return adapted;
        },
        onExportSkill: (bp, fallbackMd) => {
          const md = (bp && bp.skill_markdown) || fallbackMd || "";
          download("SKILL.md", md, "text/markdown");
          toastOk("已导出可复用 SKILL.md");
        },
      });
    }
  } catch (e) {
    skel.cancel();
    mount(bodyEl, errorState(e, loadDistillView, "实践蒸馏数据加载失败"));
  }
}
ENTER.distill = (sub) => {
  if (sub === "life" || sub === "fuxi") store.v22.distillTab = sub;
  loadDistillView();
};

/* ---- 视图：多维用户画像 ---- */
function adaptProfileForV21(raw) {
  if (!raw || typeof raw !== "object") return {};
  const facetsRaw = Array.isArray(raw.identity_facets) ? raw.identity_facets : [];
  const ts = isObj(raw.topic_spectrum) ? raw.topic_spectrum : {};
  const cats = Array.isArray(ts.categories) ? ts.categories : [];
  const ia = isObj(raw.intent_and_action) ? raw.intent_and_action : {};
  const na = isObj(raw.noise_aversion) ? raw.noise_aversion : {};
  const as = isObj(raw.algo_steering_profile) ? raw.algo_steering_profile : {};
  const sup = isObj(as.suppress_signals) ? as.suppress_signals : {};
  const wb = isObj(ia.workbench_counts) ? ia.workbench_counts : {};

  const actedCount = Number(ia.steps_done || 0) || (Number(wb.active || 0) + Number(wb.archived || 0));
  const hoardedCount = Number(ia.steps_open || 0) || Number(wb.none || 0);
  const actionRate = ia.steps_total
    ? Math.round((Number(ia.completion_rate || 0)) * 100)
    : Math.round((actedCount / Math.max(1, actedCount + hoardedCount)) * 100);

  const positive = [];
  (as.boost_topics || []).forEach((t) => {
    positive.push({ signal: `${t.topic}${t.reason ? " · " + t.reason : ""}` });
  });
  (as.boost_authors || []).forEach((a) => {
    positive.push({ platform: a.platform, signal: `信任博主 @${a.author}（均密 ${a.avg_density}）` });
  });

  const negative = [];
  (sup.patterns || []).forEach((pat) => negative.push({ signal: `排斥模式：${pat}` }));
  (sup.keywords || []).slice(0, 6).forEach((kw) => negative.push({ signal: `降权关键词：${kw}` }));
  (sup.authors || []).slice(0, 4).forEach((a) => negative.push({ platform: a.platform, signal: `降权来源：@${a.author}` }));
  (sup.platforms || []).forEach((p) => negative.push({ platform: p, signal: `高噪通道提醒：${platformName(p)}` }));

  return {
    updated_at: raw.generated_at || "",
    archetype: facetsRaw[0] ? facetsRaw[0].label : "你的认知光谱与信息偏好镜像",
    identity: {
      headline: facetsRaw[0] ? facetsRaw[0].label : "你的认知光谱与信息偏好镜像",
      summary: facetsRaw[0] ? facetsRaw[0].summary : "",
      facets: facetsRaw.map((f) => ({
        title: f.label || "认知侧面",
        label: f.label || "认知侧面",
        desc: [f.summary, f.evidence_note].filter(Boolean).join(" "),
        category: f.tone === "blindspot" ? "research" : f.tone === "strength" ? "ai" : "horizon",
      })),
    },
    spectrum_shift: {
      current: cats.slice(0, 6).map((c) => ({
        name: c.category,
        pct: Math.round(((c.recent_30d_share || c.all_time_share || 0)) * 100),
      })),
      previous: cats.slice(0, 6).map((c) => ({
        name: c.category,
        pct: Math.round((c.all_time_share || 0) * 100),
      })),
      deltas: cats
        .filter((c) => Math.abs(Number(c.share_delta || 0)) >= 0.01)
        .slice(0, 6)
        .map((c) => ({ name: c.category, delta: Math.round(Number(c.share_delta || 0) * 100) })),
    },
    trusted_authors: (raw.trusted_authors || []).map((a) => ({
      author: a.author,
      platform: a.platform,
      sector: a.category,
      count: a.count,
      avg_density: a.avg_density,
    })),
    action_vs_hoarding: {
      acted_count: actedCount,
      hoarded_count: hoardedCount,
      action_rate: actionRate,
      blind_spots: (ia.hoarding_domains || []).map((x) => ({ sector: x.category, hoarded: x.records_count })),
      advice: (ia.hoarding_domains || []).length
        ? `「${ia.hoarding_domains[0].category}」目前偏囤积，建议挑 1 条最小步骤落地或直接清理。`
        : "保持当前「精选收录 → 工作台拆解 → 产出交付」的良性节奏。",
    },
    rejection_radar: {
      blocked_total: Number(na.ignored_count || 0),
      topics: [
        ...(na.noise_patterns || []).map((x) => ({ label: x.pattern, count: x.count })),
        ...(na.rejected_keywords || []).slice(0, 6).map((x) => ({ label: x.keyword, count: x.count })),
      ],
      sources: [
        ...(na.rejected_authors || []).map((x) => ({ name: x.author })),
        ...(na.noisy_channels || []).map((x) => ({ name: x.source })),
      ],
    },
    algo_flywheel: {
      desc: "基于你的高密收藏、落地步骤与永久剔除记录自动提炼的结构化转向信号包（V2.2 飞轮底座）。",
      positive,
      negative,
    },
  };
}

async function loadPortraitView({ refresh = false, useLlm = false } = {}) {
  const root = $("#portrait-root");
  const headAct = $("#portrait-head-actions");
  if (!root) return;
  if (headAct) {
    mount(headAct,
      h("button", {
        class: "btn btn-sm btn-ghost",
        type: "button",
        onclick: () => {
          if (isLlmUnconfigured()) { promptConfigureLlmOnDemand("使用 AI 润色多维认知镜像"); return; }
          loadPortraitView({ refresh: true, useLlm: true });
        },
      }, icon("spark", "ic ic-xs"), "AI 润色画像"),
      h("button", {
        class: "btn btn-sm btn-ghost",
        type: "button",
        onclick: () => {
          const md = store.v21.profileRaw && store.v21.profileRaw.markdown_portrait;
          if (!md) { toastInfo("请先等待画像加载完成"); return; }
          download(`zhishu-user-profile-${todayIso()}.md`, md, "text/markdown");
          toastOk("已导出用户画像 Markdown");
        },
      }, icon("download", "ic ic-xs"), "导出 Markdown"));
  }
  const skel = scheduleSkeleton(root, 3);
  try {
    const raw = await api(`/api/profile?refresh=${refresh ? "1" : "0"}&use_llm=${useLlm ? "1" : "0"}`);
    skel.cancel();
    store.v21.profileRaw = raw;
    const adapted = adaptProfileForV21(raw);
    const portraitMain = h("div", { class: "v22-portrait-main" });
    const algoSlot = h("div", { class: "v22-algo-slot" });
    mount(root, portraitMain, algoSlot);
    if (window.ZhishuV21 && typeof window.ZhishuV21.renderUserPortraitPanel === "function") {
      window.ZhishuV21.renderUserPortraitPanel(portraitMain, adapted, {
        onRefresh: () => loadPortraitView({ refresh: true, useLlm: false }),
        onOpenBlocklist: openRecycleBin,
      });
    }
    if (window.ZhishuV22 && typeof window.ZhishuV22.renderAlgoFlywheelPanel === "function") {
      window.ZhishuV22.renderAlgoFlywheelPanel(algoSlot, {
        api,
        toast: (msg, type) => toast(msg, { type: type || "ok" }),
      });
    }
    if (refresh) toastOk(useLlm && raw.llm_polished ? "已完成 AI 润色并刷新画像" : "用户画像已基于最新馆藏刷新");
  } catch (e) {
    skel.cancel();
    mount(root, errorState(e, () => loadPortraitView({ refresh }), "用户画像加载失败"));
  }
}
ENTER.portrait = () => loadPortraitView({ refresh: false });

/* ---- 设置中心：自主收录范围 & 防风控护栏卡片 ---- */
function adaptAutonomySettings(leg) {
  const s = isObj(leg) ? leg : {};
  const col = isObj(s.collection_policy) ? s.collection_policy : {};
  const mm = isObj(s.multimodal) ? s.multimodal : {};
  const cm = isObj(s.comments_policy) ? s.comments_policy : {};
  const cr = isObj(s.cruise_policy) ? s.cruise_policy : {};
  const mode = col.mode || "latest_n";
  return {
    autonomy: {
      ingest_scope: mode === "full_history" ? "full_backfill" : mode === "recent_days" ? "recent_days" : "incremental",
      recent_days: Number(col.recent_days || 30) || 30,
      visual_frames_upload: Boolean(mm.vision_upload_enabled),
      comments_with_replies: cm.enabled !== false,
      autonomous_cruise: Boolean(cr.enabled),
      daily_max_minutes: Number(cr.daily_minutes || 15) || 15,
      daily_max_items: Number(cr.daily_max_items || 10) || 10,
    },
  };
}

function adaptRiskStatus(risk) {
  const r = isObj(risk) ? risk : {};
  const used = isObj(r.used) ? r.used : {};
  const lim = isObj(r.limits) ? r.limits : {};
  return {
    paused: Boolean(r.paused),
    reason: r.reason || r.pause_reason || "",
    paused_at: r.triggered_at ? new Date(Number(r.triggered_at) * 1000).toISOString() : "",
    message: r.date
      ? `今日用量（${r.date}）：索引 ${used.index_count || 0}/${lim.index_count ?? "∞"} · 精读 ${used.deep_count || 0}/${lim.deep_count ?? "∞"} · 巡航 ${used.cruise_items || 0}/${lim.cruise_items ?? "∞"}`
      : "随机节流退避、断点续传与 429/验证码即时熔断保护已开启。",
  };
}

function adaptCheckpoints(list) {
  return (Array.isArray(list) ? list : []).map((cp) => ({
    platform: String(cp.scope_key || "web").split(":")[0],
    scanned: Number(cp.scanned_count || 0),
    added: Number(cp.added_count || 0),
    skipped: Number(cp.skipped_count || 0),
    cursor: cp.cursor || "",
    completed: cp.status === "completed",
    updated_at: cp.updated_at ? new Date(Number(cp.updated_at) * 1000).toISOString() : "",
  }));
}

function buildV21AutonomyCard() {
  const host = h("div", { id: "v21-autonomy-card" });
  const renderCard = () => {
    if (!window.ZhishuV21 || typeof window.ZhishuV21.renderAutonomyPolicyCard !== "function") return;
    window.ZhishuV21.renderAutonomyPolicyCard(
      host,
      adaptAutonomySettings(setState.legacy),
      adaptRiskStatus(store.v21.riskStatus),
      adaptCheckpoints(store.v21.checkpoints),
      {
        onSave: async (draft) => {
          const patch = {
            collection_policy: {
              mode: draft.ingest_scope === "full_backfill" ? "full_history" : draft.ingest_scope === "recent_days" ? "recent_days" : "latest_n",
              recent_days: Number(draft.recent_days) || 30,
            },
            multimodal: {
              vision_upload_enabled: Boolean(draft.visual_frames_upload),
            },
            comments_policy: {
              enabled: Boolean(draft.comments_with_replies),
            },
            cruise_policy: {
              enabled: Boolean(draft.autonomous_cruise),
              daily_minutes: Number(draft.daily_max_minutes) || 15,
              daily_max_items: Number(draft.daily_max_items) || 10,
              read_only: true,
            },
          };
          const res = await api("/api/settings", { body: patch });
          if (res && res.settings) setState.legacy = clone(res.settings);
          const riskRes = await api("/api/risk/status").catch(() => null);
          if (riskRes) {
            store.v21.riskStatus = riskRes.risk || riskRes;
            store.v21.checkpoints = riskRes.checkpoints || [];
          }
          toastOk("自主权与防风控策略已保存并生效");
          renderCard();
        },
        onResumeRisk: async () => {
          try {
            const res = await api("/api/risk/resume", { body: {} });
            store.v21.riskStatus = res.risk || res;
            toastOk("风控熔断已人工解除，采集队列可恢复运行");
            renderCard();
          } catch (e) { toastError(e); }
        },
        onStartBackfill: async () => {
          try {
            await api("/api/channels/sync", { body: {} });
            toastOk("已触发安全限速全量回溯任务（支持断点续传）");
          } catch (e) { toastError(e); }
        },
      }
    );
  };
  renderCard();
  return host;
}

async function openCruiseBriefingDialog() {
  try {
    const res = await api("/api/cruise/briefing");
    const md = (res && res.markdown) || "今日暂无巡航简报。";
    infoDialog({
      title: `今日零费巡航简报 · ${(res && res.date) || todayIso()}`,
      wide: true,
      body: h("div", { class: "cruise-brief-body" },
        h("div", { class: "btn-row", style: { marginBottom: "10px" } },
          h("button", { class: "btn btn-xs btn-ghost", type: "button", onclick: async () => { if (await copyText(md)) toastOk("已复制简报 Markdown"); } }, icon("copy", "ic ic-xs"), "复制 Markdown"),
          h("button", { class: "btn btn-xs btn-secondary", type: "button", onclick: () => { download(`zhishu-briefing-${(res && res.date) || todayIso()}.md`, md, "text/markdown"); toastOk("已导出日报 Markdown"); } }, icon("download", "ic ic-xs"), "导出日报")),
        renderMarkdown(md)),
    });
  } catch (e) {
    toastError(e);
  }
}

/* ---- 聚光高亮 + 箭头分步新人指引 ---- */
function startGuidedTour() {
  const launch = () => {
    if (window.ZhishuTour && typeof window.ZhishuTour.startDefault === "function") {
      if (typeof window.ZhishuTour.reset === "function") window.ZhishuTour.reset();
      const started = window.ZhishuTour.startDefault({
        onComplete: () => toastOk("新手引导已完成！随时可点击「扫码连接」绑定平台。"),
      });
      if (started) return;
    }
    openOnboarding();
  };
  if (store.view !== "overview") {
    go("overview");
    setTimeout(launch, 220);
  } else {
    launch();
  }
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", bootstrap);
} else {
  bootstrap();
}
