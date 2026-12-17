"use strict";
/* ==========================================================================
   知枢工作台 V2.1 · 核心高审美视图组件库（Block F）
   挂载对象：window.ZhishuV21
   安全约束：全量原生 DOM 构建（createElement / textContent），严禁 innerHTML 拼接用户输入
   ========================================================================== */
(function (global) {
  /* ============================== 0. 基础工具与安全构建 ============================== */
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

  function h(tag, props, ...children) {
    const el = document.createElement(tag);
    if (props && isObj(props)) {
      Object.keys(props).forEach((k) => {
        const v = props[k];
        if (v === undefined || v === null || v === false) {
          if (k === "disabled" || k === "checked" || k === "hidden" || k === "open") el[k] = false;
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
        } else if (k === "value" || k === "checked" || k === "disabled" || k === "hidden" || k === "open" || k === "readOnly") {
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

  function appendChildren(parent, list) {
    for (let i = 0; i < list.length; i += 1) {
      const c = list[i];
      if (c === null || c === undefined || c === false || c === true) continue;
      if (Array.isArray(c)) appendChildren(parent, c);
      else if (c instanceof Node) parent.appendChild(c);
      else parent.appendChild(document.createTextNode(String(c)));
    }
  }

  function clearAndMount(container, ...nodes) {
    if (!container) return null;
    container.replaceChildren();
    appendChildren(container, nodes);
    return container;
  }

  function getIcons() {
    return (typeof window !== "undefined" && window.ZhishuIcons) || null;
  }

  function makePlatformIcon(platform, size) {
    const icons = getIcons();
    if (icons && typeof icons.platformLogoNode === "function") {
      const node = icons.platformLogoNode(platform, size || 18);
      if (node) return node;
    }
    return h("span", { class: "zs-icon-fallback", text: String(platform || "W").slice(0, 1).toUpperCase() });
  }

  function makeCategoryIcon(cat, size) {
    const icons = getIcons();
    if (icons && typeof icons.categoryIconNode === "function") {
      const node = icons.categoryIconNode(cat, size || 15);
      if (node) return node;
    }
    return h("span", { class: "zs-icon-dot", "aria-hidden": "true" });
  }

  function makeSvgIcon(symbolId, cls) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", cls || "ic ic-sm");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const use = document.createElementNS(ns, "use");
    use.setAttribute("href", "#" + symbolId);
    svg.appendChild(use);
    return svg;
  }

  /* ============================== 精炼标题清洗铁律 ============================== */
  const MARKETING_PHRASE_SRC =
    "(?:强烈)?建议(?:大家)?(?:直接|先)?收藏|赶紧收藏|记得收藏|先收藏(?:起来)?|收藏(?:起来|备用)|" +
    "点赞收藏(?:关注)?|一键三连|关注不迷路|先赞后看|转发给需要的人|码住慢慢看|赶紧码住|" +
    "千万别错过|绝对不能错过|一定不要错过|千万不要错过|一定别错过|别划走|千万别划走|" +
    "看到最后(?:有惊喜|才懂|有彩蛋)?|评论区(?:见|扣|留言|领取)[^\\s，,。！？!?]*|" +
    "点击下方[^\\s，,。！？!?]*|保姆级教程建议收藏|建议反复观看|干货满满|手慢无|冲就完了";
  const MARKETING_CHECK_RE = new RegExp(MARKETING_PHRASE_SRC);
  const MARKETING_STRIP_RE = new RegExp("[，,、；;！!。.~～\\s]*(?:" + MARKETING_PHRASE_SRC + ")[！!。.~～…]*", "g");

  function stripTitleNoise(str) {
    return String(str || "")
      .replace(/https?:\/\/\S+/gi, " ")
      .replace(/#[^\s#]+#?/g, " ")
      .replace(/@[^\s@]+/g, " ")
      .replace(MARKETING_STRIP_RE, " ")
      .replace(/\s+/g, " ")
      .replace(/^[\s，,。\.、：:；;！!？?—\-|~～·•]+/, "")
      .replace(/[\s，,、：:；;—\-|~～·•]+$/, "")
      .trim();
  }

  function extractCoreSentence(cleaned, maxLen) {
    const limit = maxLen || 28;
    const text = String(cleaned || "").trim();
    if (!text) return "";

    const rawParts = text
      .split(/[。！？!?；;\n|｜]+/)
      .map((s) => s.replace(/^[\s，,、：:—\-]+|[\s，,、：:—\-]+$/g, "").trim())
      .filter(Boolean);

    let core = rawParts[0] || text;
    if (core.length < 8 && rawParts.length > 1) {
      core = core + "：" + rawParts[1];
    }
    core = core.replace(/[。；;，,、：:]+$/, "").trim();

    if (core.length <= limit) return core;

    // 优先在自然停顿处截断，避免生硬切词
    const sliceWindow = core.slice(0, limit);
    const lastBreak = Math.max(
      sliceWindow.lastIndexOf("，"),
      sliceWindow.lastIndexOf(","),
      sliceWindow.lastIndexOf("："),
      sliceWindow.lastIndexOf(":"),
      sliceWindow.lastIndexOf("—"),
      sliceWindow.lastIndexOf(" ")
    );
    if (lastBreak >= 14) {
      return sliceWindow.slice(0, lastBreak).trimEnd();
    }
    return core.slice(0, limit - 1).trimEnd() + "…";
  }

  function cleanEditorialTitle(rawTitle, oneLiner) {
    const raw = String(rawTitle || "").replace(/\s+/g, " ").trim();
    const liner = String(oneLiner || "").replace(/\s+/g, " ").trim();

    // 1. 优先保留已满足精炼短标题标准的输入（≤ 24 字，不含 #/@ 与营销尾巴）
    if (raw.length >= 2 && raw.length <= 24 && !/[#@]/.test(raw) && !MARKETING_CHECK_RE.test(raw)) {
      return raw;
    }
    if (liner.length >= 2 && liner.length <= 24 && !/[#@]/.test(liner) && !MARKETING_CHECK_RE.test(liner)) {
      return liner;
    }

    // 2. 彻底剥离 #话题、@提及 与营销口水尾巴，提取第一句核心主句（≤ 28 字）
    const cleanedRaw = stripTitleNoise(raw);
    if (cleanedRaw.length >= 2) {
      return extractCoreSentence(cleanedRaw, 28);
    }

    const cleanedLiner = stripTitleNoise(liner);
    if (cleanedLiner.length >= 2) {
      return extractCoreSentence(cleanedLiner, 28);
    }

    const fallback = (raw || liner).trim();
    if (!fallback) return "";
    return fallback.length <= 28 ? fallback : fallback.slice(0, 27).trimEnd() + "…";
  }

  function getEditorialTitle(rec, fallback) {
    if (!rec) return fallback || "未命名记录";
    const ex = getRecordExtra(rec);
    const aiShort = String(rec.short_title || ex.short_title || rec.ai_title || ex.ai_title || "").trim();
    if (aiShort.length >= 2 && aiShort.length <= 24 && !/[#@]/.test(aiShort) && !MARKETING_CHECK_RE.test(aiShort)) {
      return aiShort;
    }
    const cleaned = cleanEditorialTitle(rec.title || aiShort, rec.one_liner || rec.summary || "");
    return cleaned || fallback || "未命名记录";
  }

  function normPlatform(platform) {
    const icons = getIcons();
    if (icons && typeof icons.normalizePlatform === "function") return icons.normalizePlatform(platform);
    return String(platform || "web").trim().toLowerCase() || "web";
  }

  function platformName(platform) {
    const icons = getIcons();
    if (icons && typeof icons.platformLabel === "function") return icons.platformLabel(platform);
    const map = {
      douyin: "抖音", bilibili: "B站", xiaohongshu: "小红书", zhihu: "知乎",
      x: "X", facebook: "Facebook", youtube: "YouTube", wechat: "公众号",
      xianyu: "闲鱼", web: "网页",
    };
    return map[normPlatform(platform)] || "网页";
  }

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function parseTimeMs(val) {
    if (!val) return 0;
    const d = new Date(String(val).replace(" ", "T"));
    const t = d.getTime();
    return Number.isNaN(t) ? 0 : t;
  }

  function fmtExactDate(val) {
    if (!val) return "日期未知";
    const d = new Date(String(val).replace(" ", "T"));
    if (Number.isNaN(d.getTime())) return String(val).slice(0, 16);
    return (
      d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate()) +
      " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes())
    );
  }

  function fmtShortDate(val) {
    if (!val) return "—";
    const d = new Date(String(val).replace(" ", "T"));
    if (Number.isNaN(d.getTime())) return String(val).slice(0, 10);
    return d.getFullYear() + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
  }

  function getRecordExtra(rec) {
    return isObj(rec && rec.extra) ? rec.extra : {};
  }

  function getRecordIntent(rec) {
    const ex = getRecordExtra(rec);
    return String(rec.user_intent || ex.user_intent || rec.share_intent || ex.share_intent || "").trim();
  }

  function getRecordSubChannel(rec) {
    const ex = getRecordExtra(rec);
    const raw = String(rec.sub_channel || ex.sub_channel || rec.source || ex.source || "").toLowerCase();
    if (raw.includes("dm") || raw.includes("私信")) return "douyin_dm";
    if (raw.includes("collection") || raw.includes("fav") || raw.includes("收藏")) return "douyin_collection";
    if (raw.includes("like") || raw.includes("喜欢") || raw.includes("红心")) return "douyin_like";
    return raw || "";
  }

  function getDmContact(rec) {
    const ex = getRecordExtra(rec);
    const contact =
      rec.dm_contact ||
      ex.dm_contact ||
      rec.sender_name ||
      ex.sender_name ||
      rec.contact_name ||
      ex.contact_name ||
      ex.sender ||
      "";
    return String(contact || "").trim();
  }

  function getChannelBadgeText(rec) {
    const p = normPlatform(rec.platform);
    const sub = getRecordSubChannel(rec);
    if (p === "douyin") {
      if (sub === "douyin_dm") {
        const who = getDmContact(rec);
        return who ? "私信 · " + who : "私信分享";
      }
      if (sub === "douyin_collection") return "收藏夹";
      if (sub === "douyin_like") return "红心喜欢";
      return "抖音";
    }
    const sourceMap = {
      bilibili_favorites: "收藏夹",
      bilibili_toview: "稍后再看",
      rss: "公众号订阅",
      mp: "公众号文章",
      bookmarks: "书签",
      saved: "已保存",
    };
    return sourceMap[rec.source] || (rec.author ? "@" + rec.author : platformName(p));
  }

  function getRecordFrames(rec) {
    const ex = getRecordExtra(rec);
    const raw = rec.keyframes || ex.keyframes || rec.images || ex.images || [];
    if (!Array.isArray(raw)) return [];
    return raw
      .map((item) => {
        if (typeof item === "string") return { url: safeUrl(item), ts: "", caption: "" };
        if (isObj(item)) {
          return {
            url: safeUrl(item.url || item.src || item.path || item.thumb || ""),
            ts: item.ts || item.timestamp || "",
            caption: item.caption || item.label || "",
          };
        }
        return null;
      })
      .filter((x) => x && x.url);
  }

  function getRecordComments(rec) {
    const ex = getRecordExtra(rec);
    const raw = rec.hot_comments || ex.hot_comments || rec.comments || ex.comments || [];
    if (!Array.isArray(raw)) return [];
    return raw
      .filter((c) => c && (typeof c === "string" || isObj(c)))
      .map((c) => {
        if (typeof c === "string") return { author: "热评", text: c, likes: 0, replies: [] };
        const replies = Array.isArray(c.replies || c.children || c.sub_comments)
          ? (c.replies || c.children || c.sub_comments).map((r) =>
              typeof r === "string"
                ? { author: "回复", text: r, likes: 0 }
                : {
                    author: String(r.author || r.user || "回复"),
                    text: String(r.text || r.content || ""),
                    likes: Number(r.likes || r.digg_count || 0) || 0,
                  }
            )
          : [];
        return {
          author: String(c.author || c.user || c.nickname || "精选评论"),
          text: String(c.text || c.content || ""),
          likes: Number(c.likes || c.digg_count || 0) || 0,
          replies: replies.filter((r) => r.text),
        };
      })
      .filter((c) => c.text);
  }

  function getRecordDateStr(rec) {
    const ex = getRecordExtra(rec);
    return rec.published_at || rec.collected_at || ex.dm_time || rec.created_at || rec.updated_at || "";
  }

  function getDensityScore(rec) {
    const n = Number(rec && rec.density_score);
    return Number.isFinite(n) ? Math.max(0, Math.min(100, Math.round(n))) : 50;
  }

  async function copyToClipboard(text) {
    const str = String(text || "");
    try {
      if (navigator.clipboard && window.isSecureContext !== false) {
        await navigator.clipboard.writeText(str);
        return true;
      }
    } catch (_) { /* fallback below */ }
    try {
      const ta = document.createElement("textarea");
      ta.value = str;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch (_) {
      return false;
    }
  }

  function downloadMarkdown(filename, content) {
    try {
      const blob = new Blob([String(content || "")], { type: "text/markdown;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    } catch (_) { /* ignore */ }
  }

  function flashButtonLabel(btn, tempText, ms) {
    if (!btn) return;
    const orig = btn.textContent;
    btn.textContent = tempText;
    btn.disabled = true;
    setTimeout(() => {
      btn.textContent = orig;
      btn.disabled = false;
    }, ms || 1400);
  }

  /* ==========================================================================
     1. 知识总览「头号新闻」大字头条区
     renderHeadlineFrontPage(container, records, callbacks)
     ========================================================================== */
  function scoreHeadline(rec) {
    let score = getDensityScore(rec) * 1.4;
    if (rec.density_tier === "high") score += 25;
    if (rec.starred) score += 18;
    if (getRecordIntent(rec)) score += 14;
    if (rec.one_liner) score += 8;
    const ageDays = Math.max(0, (Date.now() - parseTimeMs(getRecordDateStr(rec))) / 86400000);
    if (ageDays <= 3) score += 12;
    else if (ageDays <= 14) score += 6;
    return score;
  }

  function renderHeadlineFrontPage(container, records, callbacks) {
    if (!container) return null;
    const cbs = isObj(callbacks) ? callbacks : {};
    const list = (Array.isArray(records) ? records : [])
      .filter((r) => r && !r.blocked && !r.deleted && r.density_tier !== "low")
      .slice()
      .sort((a, b) => scoreHeadline(b) - scoreHeadline(a));

    if (!list.length) {
      return clearAndMount(
        container,
        h("section", { class: "zs-v21 zs-headline-frontpage zs-empty-card" },
          h("div", { class: "zs-front-masthead" },
            h("span", { class: "zs-eyebrow", text: "知枢头版 · FRONT PAGE" }),
            h("span", { class: "zs-meta-muted", text: fmtShortDate(new Date().toISOString()) }),
          ),
          h("h2", { class: "zs-empty-title", text: "今日头号情报待收录" }),
          h("p", { class: "zs-empty-desc", text: "投递链接或同步各平台收藏夹后，跨平台信息密度最高的 1 条主头条与 2–3 条次头条将自动登上头版。" }),
        )
      );
    }

    const lead = list[0];
    const secondaries = list.slice(1, 4);
    const leadIntent = getRecordIntent(lead);
    const leadFrames = getRecordFrames(lead);
    const leadDensity = getDensityScore(lead);
    const leadLink = safeUrl(lead.source_url);
    const leadConclusion = lead.one_liner || lead.summary || (Array.isArray(lead.key_points) && lead.key_points[0]) || "高信息密度精选内容，点击直达工作台展开深度核查与 SOP 拆解。";

    const leadTitle = getEditorialTitle(lead, "未命名头条");
    const leadCard = h("article", { class: "zs-lead-card" },
      h("div", { class: "zs-lead-top" },
        h("span", { class: "zs-lead-kicker", text: "01 · 头号新闻" }),
        h("span", { class: "zs-platform-pill" },
          makePlatformIcon(lead.platform, 16),
          h("span", { text: platformName(lead.platform) }),
          h("span", { class: "zs-sep", text: "·" }),
          h("span", { text: getChannelBadgeText(lead) }),
        ),
        lead.category
          ? h("span", { class: "zs-cat-pill" }, makeCategoryIcon(lead.category, 13), h("span", { text: lead.category }))
          : null,
        h("span", { class: "zs-density-pill is-high num", text: "密度 " + leadDensity }),
        h("time", { class: "zs-date-text num", text: fmtExactDate(getRecordDateStr(lead)) }),
      ),
      h("h2", {
        class: "zs-lead-title v21-hl-title",
        text: leadTitle,
        title: lead.title || leadTitle,
        onClick: () => cbs.onOpenWorkbench ? cbs.onOpenWorkbench(lead) : cbs.onOpenDetail && cbs.onOpenDetail(lead),
      }),
      leadIntent
        ? h("div", { class: "zs-intent-banner" },
            h("span", { class: "zs-intent-label", text: "分享目的" }),
            h("span", { class: "zs-intent-text", text: leadIntent }),
          )
        : null,
      h("p", { class: "zs-lead-conclusion", text: leadConclusion }),
      Array.isArray(lead.key_points) && lead.key_points.length > 0
        ? h("ul", { class: "zs-lead-points" },
            lead.key_points.slice(0, 3).map((pt) => h("li", { text: String(pt) }))
          )
        : null,
      leadFrames.length > 0
        ? h("div", { class: "zs-thumb-strip zs-thumb-strip-lead" },
            leadFrames.slice(0, 4).map((f, idx) =>
              h("button", {
                type: "button",
                class: "zs-thumb-item",
                title: f.caption || ("关键帧 " + (idx + 1)),
                onClick: () => cbs.onOpenFrame && cbs.onOpenFrame(lead, f, idx),
              },
                h("img", { src: f.url, alt: f.caption || ("分镜 " + (idx + 1)), loading: "lazy" }),
                f.ts ? h("span", { class: "zs-thumb-ts num", text: f.ts }) : null,
              )
            )
          )
        : null,
      h("div", { class: "zs-lead-foot" },
        h("div", { class: "zs-btn-group" },
          h("button", {
            type: "button",
            class: "zs-btn zs-btn-primary",
            text: "直达落地工作台",
            onClick: () => cbs.onOpenWorkbench && cbs.onOpenWorkbench(lead),
          }),
          cbs.onOpenDetail
            ? h("button", {
                type: "button",
                class: "zs-btn zs-btn-ghost",
                text: "速读详情",
                onClick: () => cbs.onOpenDetail(lead),
              })
            : null,
          leadLink
            ? h("a", {
                class: "zs-btn zs-btn-ghost",
                href: leadLink,
                target: "_blank",
                rel: "noopener noreferrer",
                text: "原平台查看",
              })
            : null,
        ),
        cbs.onBlock
          ? h("button", {
              type: "button",
              class: "icon-ban-btn",
              "aria-label": "剔除且不再收录",
              title: "剔除且不再收录（永不复录）",
              onClick: (e) => {
                e.stopPropagation();
                cbs.onBlock(lead);
              },
            }, makeSvgIcon("i-ban", "ic ic-sm"))
          : null,
      ),
    );

    const secondaryList = h("div", { class: "zs-secondary-col" },
      h("div", { class: "zs-secondary-head" },
        h("span", { class: "zs-eyebrow", text: "次头条速览 · EDITORS' PICKS" }),
        h("span", { class: "zs-meta-muted num", text: "跨平台高密 Top " + (1 + secondaries.length) }),
      ),
      secondaries.length
        ? secondaries.map((rec, i) => {
            const intent = getRecordIntent(rec);
            const secTitle = getEditorialTitle(rec, "未命名记录");
            return h("article", {
              class: "zs-sec-card",
              onClick: () => cbs.onOpenWorkbench ? cbs.onOpenWorkbench(rec) : cbs.onOpenDetail && cbs.onOpenDetail(rec),
            },
              h("div", { class: "zs-sec-meta" },
                h("span", { class: "zs-sec-rank num", text: "0" + (i + 2) }),
                makePlatformIcon(rec.platform, 15),
                h("span", { class: "zs-sec-plat", text: platformName(rec.platform) }),
                h("span", { class: "zs-density-pill num", text: String(getDensityScore(rec)) }),
                h("time", { class: "zs-date-text num", text: fmtShortDate(getRecordDateStr(rec)) }),
              ),
              h("h3", { class: "zs-sec-title v21-sub-title", text: secTitle, title: rec.title || secTitle }),
              intent
                ? h("div", { class: "zs-intent-chip", text: "目的：" + intent })
                : null,
              h("p", { class: "zs-sec-summary", text: rec.one_liner || rec.summary || "" }),
            );
          })
        : h("div", { class: "zs-sec-empty", text: "再收录 2–3 条高密度内容后，这里会自动排布次头条对比卡。" })
    );

    const section = h("section", { class: "zs-v21 zs-headline-frontpage", "aria-label": "头号新闻头版" },
      h("div", { class: "zs-front-masthead" },
        h("div", { class: "zs-masthead-left" },
          h("span", { class: "zs-eyebrow", text: "知枢头号新闻 · DAILY BRIEFING" }),
          h("span", { class: "zs-masthead-sub", text: "只保留跨平台信息密度最高的 1 条主头条与 " + secondaries.length + " 条次头条" }),
        ),
        h("span", { class: "zs-meta-muted num", text: fmtShortDate(new Date().toISOString()) }),
      ),
      h("div", { class: "zs-front-grid" }, leadCard, secondaryList),
    );

    return clearAndMount(container, section);
  }

  /* ==========================================================================
     2. 多平台严格分栏 + 抖音二级细分/私信联系人/日期排序 + 知识卡片与永久剔除
     renderPlatformPartitionBar(container, records, activePlatform, activeSubChannel, onChange, callbacks)
     ========================================================================== */
  const PRIMARY_PLATFORMS = [
    { key: "all", label: "全部高密" },
    { key: "douyin", label: "抖音" },
    { key: "bilibili", label: "B站" },
    { key: "xiaohongshu", label: "小红书" },
    { key: "zhihu", label: "知乎" },
    { key: "x", label: "X" },
    { key: "facebook", label: "Facebook" },
    { key: "wechat", label: "公众号" },
  ];

  const DOUYIN_SUBCHANNELS = [
    { key: "all", label: "全部抖音" },
    { key: "douyin_collection", label: "收藏夹" },
    { key: "douyin_like", label: "红心喜欢" },
    { key: "douyin_dm", label: "私信" },
  ];

  function renderKnowledgeCard(record, callbacks) {
    const cbs = isObj(callbacks) ? callbacks : {};
    const intent = getRecordIntent(record);
    const frames = getRecordFrames(record);
    const comments = getRecordComments(record);
    const density = getDensityScore(record);
    const link = safeUrl(record.source_url);
    const pKey = normPlatform(record.platform);

    const ex = getRecordExtra(record);
    const isRead = Boolean(record.is_read || record.read || ex._is_read);
    const cardTitle = getEditorialTitle(record, "未命名知识卡片");

    let confirmBlock = false;
    const blockBtn = h("button", {
      type: "button",
      class: "icon-ban-btn",
      "aria-label": "剔除且不再收录",
      title: "剔除且不再收录（永不复录）",
      onClick: (e) => {
        e.stopPropagation();
        if (cbs.instantBlock || confirmBlock) {
          if (cbs.onBlock) cbs.onBlock(record);
          card.classList.add("is-blocking");
          return;
        }
        confirmBlock = true;
        blockBtn.replaceChildren(makeSvgIcon("i-ban", "ic ic-xs"), document.createTextNode("确认"));
        blockBtn.classList.add("is-confirm");
        blockBtn.setAttribute("aria-label", "确认永久剔除");
        blockBtn.setAttribute("title", "再次点击确认永久剔除（永不复录）");
        setTimeout(() => {
          if (!card.classList.contains("is-blocking")) {
            confirmBlock = false;
            blockBtn.replaceChildren(makeSvgIcon("i-ban", "ic ic-sm"));
            blockBtn.classList.remove("is-confirm");
            blockBtn.setAttribute("aria-label", "剔除且不再收录");
            blockBtn.setAttribute("title", "剔除且不再收录（永不复录）");
          }
        }, 3200);
      },
    }, makeSvgIcon("i-ban", "ic ic-sm"));

    const card = h("article", {
      class: "zs-kcard " + (isRead ? "is-read" : "is-unread"),
      dataset: { platform: pKey, recordId: record.record_id || "" },
    },
      intent
        ? h("div", { class: "zs-intent-banner zs-intent-compact" },
            h("span", { class: "zs-intent-label", text: "分享目的" }),
            h("span", { class: "zs-intent-text", text: intent }),
          )
        : null,
      h("div", { class: "zs-kcard-head" },
        h("div", { class: "zs-kcard-source" },
          !isRead ? h("span", { class: "unread-dot", title: "未读", "aria-label": "未读" }) : null,
          makePlatformIcon(pKey, 18),
          h("span", { class: "zs-kcard-plat", text: platformName(pKey) }),
          h("span", { class: "zs-channel-tag", text: getChannelBadgeText(record) }),
          record.category
            ? h("span", { class: "zs-cat-pill" }, makeCategoryIcon(record.category, 13), h("span", { text: record.category }))
            : null,
        ),
        h("div", { class: "zs-kcard-meta-right" },
          h("span", {
            class: "zs-density-pill num" + (density >= 70 ? " is-high" : density < 35 ? " is-low" : ""),
            text: "密度 " + density,
          }),
          h("time", { class: "zs-date-text num", text: fmtExactDate(getRecordDateStr(record)) }),
        ),
      ),
      h("h3", {
        class: "zs-kcard-title v21-card-title",
        text: cardTitle,
        title: record.title || cardTitle,
        onClick: () => cbs.onOpenDetail ? cbs.onOpenDetail(record) : cbs.onOpenWorkbench && cbs.onOpenWorkbench(record),
      }),
      (record.one_liner || record.summary)
        ? h("p", { class: "zs-kcard-summary", text: record.one_liner || record.summary })
        : null,
      frames.length > 0
        ? h("div", { class: "zs-thumb-strip" },
            frames.slice(0, 5).map((f, idx) =>
              h("button", {
                type: "button",
                class: "zs-thumb-item",
                title: f.caption || ("关键帧 " + (idx + 1)),
                onClick: (e) => {
                  e.stopPropagation();
                  if (cbs.onOpenFrame) cbs.onOpenFrame(record, f, idx);
                },
              },
                h("img", { src: f.url, alt: f.caption || ("分镜 " + (idx + 1)), loading: "lazy" }),
                f.ts ? h("span", { class: "zs-thumb-ts num", text: f.ts }) : null,
              )
            )
          )
        : null,
      comments.length > 0
        ? h("details", { class: "zs-comment-thread" },
            h("summary", { class: "zs-comment-summary" },
              h("span", { text: "精华热评与子评论线程" }),
              h("span", { class: "zs-count-pill num", text: comments.length + " 条" }),
            ),
            h("div", { class: "zs-comment-list" },
              comments.slice(0, 4).map((c) =>
                h("div", { class: "zs-comment-item" },
                  h("div", { class: "zs-comment-head" },
                    h("span", { class: "zs-comment-author", text: c.author }),
                    c.likes > 0 ? h("span", { class: "zs-comment-likes num", text: "赞 " + c.likes }) : null,
                  ),
                  h("p", { class: "zs-comment-body", text: c.text }),
                  c.replies.length > 0
                    ? h("div", { class: "zs-comment-replies" },
                        c.replies.slice(0, 3).map((r) =>
                          h("div", { class: "zs-comment-reply" },
                            h("span", { class: "zs-comment-author", text: r.author + "：" }),
                            h("span", { text: r.text }),
                          )
                        )
                      )
                    : null,
                )
              )
            )
          )
        : null,
      h("div", { class: "zs-kcard-foot" },
        h("div", { class: "zs-btn-group" },
          h("button", {
            type: "button",
            class: "zs-btn zs-btn-xs zs-btn-secondary",
            text: "进入工作台",
            onClick: () => cbs.onOpenWorkbench && cbs.onOpenWorkbench(record),
          }),
          link
            ? h("a", {
                class: "zs-btn zs-btn-xs zs-btn-ghost",
                href: link,
                target: "_blank",
                rel: "noopener noreferrer",
                text: "原链接",
              })
            : null,
        ),
        blockBtn,
      ),
    );

    return card;
  }

  function renderPlatformPartitionBar(container, records, activePlatform, activeSubChannel, onChange, callbacks) {
    if (!container) return null;
    let changeHandler = typeof onChange === "function" ? onChange : null;
    let cbs = isObj(callbacks) ? callbacks : (isObj(onChange) ? onChange : {});
    if (!changeHandler && typeof cbs.onChange === "function") changeHandler = cbs.onChange;

    const allRecords = (Array.isArray(records) ? records : []).filter((r) => r && !r.blocked && !r.deleted);
    let curPlat = activePlatform ? (activePlatform === "all" ? "all" : normPlatform(activePlatform)) : "all";
    let curSub = activeSubChannel || "all";
    if (curSub === "collection") curSub = "douyin_collection";
    if (curSub === "like") curSub = "douyin_like";
    if (curSub === "dm") curSub = "douyin_dm";
    let curContact = cbs.activeContact || "all";
    let sortDir = cbs.sortOrder === "asc" ? "asc" : "desc";

    const counts = { all: 0 };
    allRecords.forEach((r) => {
      const pk = normPlatform(r.platform);
      counts[pk] = (counts[pk] || 0) + 1;
      if (getDensityScore(r) >= 70 || r.density_tier === "high") counts.all += 1;
    });
    if (counts.all === 0) counts.all = allRecords.length;

    const tabs = PRIMARY_PLATFORMS.slice();
    ["youtube", "xianyu", "web"].forEach((extraP) => {
      if ((counts[extraP] || 0) > 0) {
        tabs.push({ key: extraP, label: platformName(extraP) });
      }
    });

    function emitChange() {
      if (changeHandler) {
        changeHandler(curPlat, curSub, { contact: curContact, sortOrder: sortDir });
      }
      if (cbs.autoRerender !== false) renderInner();
    }

    function filterRecords() {
      let filtered = allRecords.slice();
      if (curPlat === "all") {
        const highOnly = filtered.filter((r) => getDensityScore(r) >= 70 || r.density_tier === "high");
        filtered = highOnly.length ? highOnly : filtered;
      } else {
        filtered = filtered.filter((r) => normPlatform(r.platform) === curPlat);
      }

      if (curPlat === "douyin" && curSub !== "all") {
        filtered = filtered.filter((r) => getRecordSubChannel(r) === curSub);
      }
      if (curPlat === "douyin" && curSub === "douyin_dm" && curContact !== "all") {
        filtered = filtered.filter((r) => (getDmContact(r) || "未注明联系人") === curContact);
      }

      filtered.sort((a, b) => {
        const diff = parseTimeMs(getRecordDateStr(b)) - parseTimeMs(getRecordDateStr(a));
        return sortDir === "asc" ? -diff : diff;
      });
      return filtered;
    }

    function renderInner() {
      const blockedCount = Array.isArray(cbs.blockedRecords) ? cbs.blockedRecords.length : Number(cbs.blockedCount || 0);

      // 顶部分平台 Tab 条
      const topBar = h("div", { class: "zs-plat-tabs", role: "tablist", "aria-label": "分平台严格分栏" },
        tabs.map((t) => {
          const isActive = curPlat === t.key;
          const cnt = counts[t.key] || 0;
          return h("button", {
            type: "button",
            role: "tab",
            "aria-selected": String(isActive),
            class: "zs-plat-tab" + (isActive ? " is-active" : ""),
            onClick: () => {
              curPlat = t.key;
              curSub = "all";
              curContact = "all";
              emitChange();
            },
          },
            t.key === "all"
              ? makeCategoryIcon("horizon", 15)
              : makePlatformIcon(t.key, 17),
            h("span", { class: "zs-plat-tab-label", text: t.label }),
            h("span", { class: "zs-count-pill num", text: String(cnt) }),
          );
        }),
        (cbs.onOpenRecycleBin || blockedCount > 0)
          ? h("button", {
              type: "button",
              class: "zs-plat-recycle-btn",
              title: "查看已永久剔除的内容回收站",
              onClick: () => cbs.onOpenRecycleBin && cbs.onOpenRecycleBin(),
            },
              h("span", { text: "回收站" }),
              blockedCount > 0 ? h("span", { class: "zs-count-pill num", text: String(blockedCount) }) : null,
            )
          : null,
      );

      // 抖音专属二级细分条（收藏夹 / 红心喜欢 / 私信）
      let douyinSubBar = null;
      let dmContactBar = null;
      if (curPlat === "douyin") {
        const dyRecords = allRecords.filter((r) => normPlatform(r.platform) === "douyin");
        const subCounts = {
          all: dyRecords.length,
          douyin_collection: dyRecords.filter((r) => getRecordSubChannel(r) === "douyin_collection").length,
          douyin_like: dyRecords.filter((r) => getRecordSubChannel(r) === "douyin_like").length,
          douyin_dm: dyRecords.filter((r) => getRecordSubChannel(r) === "douyin_dm").length,
        };
        douyinSubBar = h("div", { class: "zs-subchannel-bar", role: "tablist", "aria-label": "抖音通道细分" },
          h("span", { class: "zs-sub-label", text: "抖音细分：" }),
          DOUYIN_SUBCHANNELS.map((sc) => {
            const on = curSub === sc.key;
            return h("button", {
              type: "button",
              role: "tab",
              "aria-selected": String(on),
              class: "zs-sub-pill" + (on ? " is-active" : ""),
              onClick: () => {
                curSub = sc.key;
                curContact = "all";
                emitChange();
              },
            },
              h("span", { text: sc.label }),
              h("span", { class: "zs-count-pill num", text: String(subCounts[sc.key] || 0) }),
            );
          }),
          h("button", {
            type: "button",
            class: "zs-sort-btn",
            onClick: () => {
              sortDir = sortDir === "desc" ? "asc" : "desc";
              emitChange();
            },
            text: sortDir === "desc" ? "日期：最新优先 ↓" : "日期：最早优先 ↑",
          }),
        );

        // 私信联系人筛选胶囊条
        if (curSub === "douyin_dm") {
          const dmList = dyRecords.filter((r) => getRecordSubChannel(r) === "douyin_dm");
          const contactMap = new Map();
          dmList.forEach((r) => {
            const who = getDmContact(r) || "未注明联系人";
            contactMap.set(who, (contactMap.get(who) || 0) + 1);
          });
          const contacts = Array.from(contactMap.entries()).sort((a, b) => b[1] - a[1]);

          dmContactBar = h("div", { class: "zs-dm-bar", "aria-label": "私信联系人筛选" },
            h("span", { class: "zs-sub-label", text: "谁的私信：" }),
            h("button", {
              type: "button",
              class: "zs-contact-pill" + (curContact === "all" ? " is-active" : ""),
              onClick: () => { curContact = "all"; emitChange(); },
            }, h("span", { text: "全部联系人" }), h("span", { class: "zs-count-pill num", text: String(dmList.length) })),
            contacts.map(([name, cnt]) =>
              h("button", {
                type: "button",
                class: "zs-contact-pill" + (curContact === name ? " is-active" : ""),
                onClick: () => { curContact = name; emitChange(); },
              }, h("span", { text: name }), h("span", { class: "zs-count-pill num", text: String(cnt) }))
            ),
          );
        }
      }

      const nodes = [
        h("div", { class: "zs-platform-bar" }, topBar, douyinSubBar, dmContactBar),
      ];

      if (cbs.showCards !== false) {
        const filtered = filterRecords();
        if (filtered.length) {
          nodes.push(
            h("div", { class: "zs-kcard-grid" },
              filtered.map((rec) => renderKnowledgeCard(rec, cbs))
            )
          );
        } else {
          nodes.push(
            h("div", { class: "zs-empty-inline" },
              h("p", { class: "zs-empty-desc", text: "当前平台分栏下暂无可展示的知识卡片。" })
            )
          );
        }
      }

      clearAndMount(container, h("section", { class: "zs-v21 zs-partition-section" }, nodes));
    }

    renderInner();
    return container;
  }

  /* ==========================================================================
     3. 板块 × 博主细分 + 一键伏羲蒸馏实践方案 + SKILL.md 导出
     renderSectorAuthorDistiller(container, { authors, blueprints, activeScope, onDistill, onExportSkill })
     ========================================================================== */
  function blueprintToSkillMarkdown(bp) {
    const title = String(bp.title || bp.name || "综合实际实践方案").trim();
    const slug = title.toLowerCase().replace(/[^a-z0-9\u4e00-\u9fa5]+/g, "-").replace(/^-|-$/g, "") || "zhishu-blueprint";
    const lines = [
      "---",
      "name: " + slug,
      "description: " + JSON.stringify(String(bp.goal || bp.summary || title)),
      "generated_by: Zhishu Knowledge Studio V2.1 (Fuxi Distiller)",
      "created_at: " + (bp.created_at || new Date().toISOString()),
      "---",
      "",
      "# " + title,
      "",
    ];
    if (bp.goal) lines.push("> **实践目标**：" + bp.goal, "");
    if (bp.summary) lines.push(bp.summary, "");

    const rules = bp.decision_rules || bp.principles || [];
    if (rules.length) {
      lines.push("## 一、决策准则", "");
      rules.forEach((r, i) => {
        const txt = isObj(r) ? (r.rule || r.title || "") + (r.rationale ? " — " + r.rationale : "") : String(r);
        lines.push((i + 1) + ". " + txt);
      });
      lines.push("");
    }

    const steps = bp.action_steps || bp.steps || bp.sop_steps || [];
    if (steps.length) {
      lines.push("## 二、实操步骤", "");
      steps.forEach((s, i) => {
        if (isObj(s)) {
          lines.push("- [ ] **步骤 " + (i + 1) + " · " + (s.title || s.action || "") + "**" + (s.detail ? "：" + s.detail : ""));
        } else {
          lines.push("- [ ] " + String(s));
        }
      });
      lines.push("");
    }

    const sw = bp.software_stack || bp.tools || bp.toolchain || [];
    if (sw.length) {
      lines.push("## 三、软件工具链", "");
      sw.forEach((t) => {
        lines.push("- " + (isObj(t) ? "**" + (t.name || "") + "**（" + (t.role || t.category || "工具") + "）：" + (t.note || t.reason || "") : String(t)));
      });
      lines.push("");
    }

    const hw = bp.hardware_config || bp.hardware || [];
    if (hw.length) {
      lines.push("## 四、硬件配置搭配", "");
      hw.forEach((item) => {
        lines.push("- " + (isObj(item) ? "**" + (item.item || item.name || "") + "**：" + (item.spec || item.recommendation || "") + (item.budget ? "（" + item.budget + "）" : "") : String(item)));
      });
      lines.push("");
    }

    const bvb = bp.build_vs_buy || bp.buy_vs_build;
    if (bvb) {
      lines.push("## 五、买现成 vs 自研开发建议", "");
      if (isObj(bvb)) {
        if (bvb.recommendation) lines.push("- **核心结论**：" + bvb.recommendation);
        if (bvb.buy) lines.push("- **买现成**：" + bvb.buy);
        if (bvb.build) lines.push("- **自研开发**：" + bvb.build);
      } else {
        lines.push(String(bvb));
      }
      lines.push("");
    }

    const ev = bp.evidence_ledger || bp.evidence || bp.citations || [];
    if (ev.length) {
      lines.push("## 六、可回查证据账本", "");
      ev.forEach((e) => {
        lines.push("- " + (isObj(e) ? (e.claim || e.quote || "") + " —— 来源：《" + (e.source_title || e.source || "") + "》" + (e.author ? " @" + e.author : "") : String(e)));
      });
      lines.push("");
    }

    const bounds = bp.obsolescence_boundaries || bp.boundaries || bp.deprecation_triggers || [];
    if (bounds.length) {
      lines.push("## 七、淘汰边界与失效条件", "");
      bounds.forEach((b) => {
        lines.push("- " + (isObj(b) ? (b.condition || b.trigger || "") + (b.action ? " → " + b.action : "") : String(b)));
      });
      lines.push("");
    }

    return lines.join("\n");
  }

  function renderSectorAuthorDistiller(container, opts) {
    if (!container) return null;
    const cfg = isObj(opts) ? opts : {};
    const authors = Array.isArray(cfg.authors) ? cfg.authors : [];
    const blueprints = Array.isArray(cfg.blueprints) ? cfg.blueprints.slice() : [];
    const activeScope = isObj(cfg.activeScope) ? cfg.activeScope : {};

    const sectors = [];
    const sectorSet = new Set();
    authors.forEach((a) => {
      const s = String(a.sector || a.category || "综合板块");
      if (!sectorSet.has(s)) {
        sectorSet.add(s);
        sectors.push(s);
      }
    });

    let curSector = activeScope.sector || "all";
    let curAuthor = activeScope.author || "all";
    let selectedIds = new Set(Array.isArray(activeScope.selectedIds) ? activeScope.selectedIds : []);
    let activeBpIdx = 0;
    let goalText = activeScope.goal || "";
    let busy = false;
    let errorMsg = "";

    function getFilteredAuthors() {
      if (curSector === "all") return authors;
      return authors.filter((a) => String(a.sector || a.category || "综合板块") === curSector);
    }

    function getVisibleVideos() {
      const targetAuthors = curAuthor === "all"
        ? getFilteredAuthors()
        : getFilteredAuthors().filter((a) => String(a.author || a.name) === curAuthor);
      const videos = [];
      targetAuthors.forEach((a) => {
        const list = Array.isArray(a.records || a.videos || a.items) ? (a.records || a.videos || a.items) : [];
        list.forEach((v) => {
          videos.push(Object.assign({ author: a.author || a.name, platform: a.platform, sector: a.sector || a.category }, v));
        });
      });
      return videos;
    }

    async function handleDistill() {
      if (busy) return;
      const visible = getVisibleVideos();
      const ids = selectedIds.size > 0
        ? Array.from(selectedIds)
        : visible.slice(0, 6).map((v) => v.record_id || v.id).filter(Boolean);

      if (!ids.length) {
        errorMsg = "请先勾选至少 1 条视频或资料再启动蒸馏。";
        renderInner();
        return;
      }

      busy = true;
      errorMsg = "";
      renderInner();

      const payload = {
        record_ids: ids,
        goal: goalText.trim() || "提炼可直接落地的综合实践方案",
        sector: curSector === "all" ? "" : curSector,
        author: curAuthor === "all" ? "" : curAuthor,
      };

      try {
        let result = null;
        if (typeof cfg.onDistill === "function") {
          result = await cfg.onDistill(payload);
        } else {
          const resp = await fetch("/api/distill/blueprint", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          if (!resp.ok) throw new Error("蒸馏服务返回异常（HTTP " + resp.status + "）");
          result = await resp.json();
        }
        const bp = isObj(result && result.blueprint) ? result.blueprint : result;
        if (isObj(bp)) {
          blueprints.unshift(bp);
          activeBpIdx = 0;
        }
      } catch (err) {
        errorMsg = (err && err.message) ? err.message : "蒸馏失败，请稍后重试。";
      } finally {
        busy = false;
        renderInner();
      }
    }

    function renderBlueprintDetail(bp) {
      if (!bp) {
        return h("div", { class: "zs-bp-empty" },
          h("h3", { class: "zs-empty-title", text: "尚未生成综合实践方案" }),
          h("p", { class: "zs-empty-desc", text: "在左侧按板块与博主勾选多条高密视频，输入本次实践目标后点击「伏羲蒸馏」，即可生成带决策准则、软硬件配置与证据账本的方案。" }),
        );
      }

      const rules = bp.decision_rules || bp.principles || [];
      const steps = bp.action_steps || bp.steps || bp.sop_steps || [];
      const sw = bp.software_stack || bp.tools || bp.toolchain || [];
      const hw = bp.hardware_config || bp.hardware || [];
      const bvb = bp.build_vs_buy || bp.buy_vs_build || null;
      const evidence = bp.evidence_ledger || bp.evidence || bp.citations || [];
      const boundaries = bp.obsolescence_boundaries || bp.boundaries || bp.deprecation_triggers || [];

      const copyBtn = h("button", {
        type: "button",
        class: "zs-btn zs-btn-xs zs-btn-ghost",
        text: "复制 Markdown",
        onClick: async () => {
          const ok = await copyToClipboard(blueprintToSkillMarkdown(bp));
          flashButtonLabel(copyBtn, ok ? "已复制" : "复制失败");
        },
      });

      const exportBtn = h("button", {
        type: "button",
        class: "zs-btn zs-btn-xs zs-btn-primary",
        text: "导出 SKILL.md",
        onClick: () => {
          const md = blueprintToSkillMarkdown(bp);
          if (typeof cfg.onExportSkill === "function") {
            cfg.onExportSkill(bp, md);
          } else {
            downloadMarkdown("SKILL.md", md);
          }
          flashButtonLabel(exportBtn, "已导出 SKILL.md");
        },
      });

      return h("div", { class: "zs-bp-doc" },
        h("div", { class: "zs-bp-head" },
          h("div", { class: "zs-bp-head-main" },
            h("span", { class: "zs-eyebrow", text: "伏羲蒸馏 · 综合实际实践方案" }),
            h("h2", { class: "zs-bp-title", text: bp.title || "综合实践方案" }),
            bp.goal ? h("div", { class: "zs-intent-banner zs-intent-compact" },
              h("span", { class: "zs-intent-label", text: "实践目标" }),
              h("span", { class: "zs-intent-text", text: bp.goal }),
            ) : null,
          ),
          h("div", { class: "zs-btn-group" }, copyBtn, exportBtn),
        ),
        h("div", { class: "zs-bp-grid" },
          // 1. 决策准则
          h("section", { class: "zs-bp-card" },
            h("h4", { class: "zs-bp-card-title", text: "决策准则" }),
            rules.length
              ? h("ol", { class: "zs-bp-ol" },
                  rules.map((r) => {
                    const main = isObj(r) ? (r.rule || r.title || "") : String(r);
                    const sub = isObj(r) ? (r.rationale || r.reason || "") : "";
                    return h("li", {},
                      h("strong", { text: main }),
                      sub ? h("span", { class: "zs-bp-sub", text: " — " + sub }) : null,
                    );
                  })
                )
              : h("p", { class: "zs-meta-muted", text: "暂无决策准则" }),
          ),

          // 2. 实操步骤
          h("section", { class: "zs-bp-card zs-bp-card-wide" },
            h("h4", { class: "zs-bp-card-title", text: "实操步骤（可勾选执行）" }),
            steps.length
              ? h("div", { class: "zs-bp-steps" },
                  steps.map((s, idx) => {
                    const title = isObj(s) ? (s.title || s.action || ("步骤 " + (idx + 1))) : String(s);
                    const detail = isObj(s) ? (s.detail || s.pitfall || "") : "";
                    const est = isObj(s) && s.estimate ? s.estimate : "";
                    return h("label", { class: "zs-step-row" },
                      h("input", { type: "checkbox" }),
                      h("div", { class: "zs-step-body" },
                        h("div", { class: "zs-step-head" },
                          h("span", { class: "zs-step-num num", text: "0" + (idx + 1) }),
                          h("strong", { text: title }),
                          est ? h("span", { class: "zs-count-pill", text: est }) : null,
                        ),
                        detail ? h("p", { class: "zs-step-detail", text: detail }) : null,
                      ),
                    );
                  })
                )
              : h("p", { class: "zs-meta-muted", text: "暂无实操步骤" }),
          ),

          // 3. 软件工具链
          h("section", { class: "zs-bp-card" },
            h("h4", { class: "zs-bp-card-title", text: "软件工具链" }),
            sw.length
              ? h("div", { class: "zs-tool-list" },
                  sw.map((t) =>
                    h("div", { class: "zs-tool-item" },
                      h("div", { class: "zs-tool-top" },
                        h("strong", { text: isObj(t) ? (t.name || "工具") : String(t) }),
                        isObj(t) && (t.role || t.cost)
                          ? h("span", { class: "zs-count-pill", text: [t.role, t.cost].filter(Boolean).join(" · ") })
                          : null,
                      ),
                      isObj(t) && (t.note || t.reason)
                        ? h("p", { class: "zs-bp-sub", text: t.note || t.reason })
                        : null,
                    )
                  )
                )
              : h("p", { class: "zs-meta-muted", text: "未指定软件工具链" }),
          ),

          // 4. 硬件配置搭配
          h("section", { class: "zs-bp-card" },
            h("h4", { class: "zs-bp-card-title", text: "硬件配置搭配" }),
            hw.length
              ? h("div", { class: "zs-tool-list" },
                  hw.map((item) =>
                    h("div", { class: "zs-tool-item" },
                      h("div", { class: "zs-tool-top" },
                        h("strong", { text: isObj(item) ? (item.item || item.name || "硬件项") : String(item) }),
                        isObj(item) && item.budget ? h("span", { class: "zs-count-pill num", text: item.budget }) : null,
                      ),
                      isObj(item) && (item.spec || item.recommendation)
                        ? h("p", { class: "zs-bp-sub", text: item.spec || item.recommendation })
                        : null,
                    )
                  )
                )
              : h("p", { class: "zs-meta-muted", text: "纯软件方案，无额外硬件依赖" }),
          ),

          // 5. 买现成 vs 自研开发建议
          h("section", { class: "zs-bp-card zs-bp-card-wide" },
            h("h4", { class: "zs-bp-card-title", text: "买现成 vs 自研开发建议" }),
            isObj(bvb)
              ? h("div", { class: "zs-bvb-wrap" },
                  bvb.recommendation
                    ? h("div", { class: "zs-bvb-verdict" },
                        h("span", { class: "zs-intent-label", text: "推荐策略" }),
                        h("span", { text: bvb.recommendation }),
                      )
                    : null,
                  h("div", { class: "zs-bvb-cols" },
                    h("div", { class: "zs-bvb-col" },
                      h("strong", { text: "直接买现成" }),
                      h("p", { text: bvb.buy || "标准化、非核心差异化环节优先采购现成 SaaS 或硬件。" }),
                    ),
                    h("div", { class: "zs-bvb-col" },
                      h("strong", { text: "自研开发" }),
                      h("p", { text: bvb.build || "核心私有数据编排与高频自定义工作流优先自研沉淀。" }),
                    ),
                  ),
                )
              : h("p", { class: "zs-bp-sub", text: bvb ? String(bvb) : "暂无对比建议" }),
          ),

          // 6. 可回查证据账本
          h("section", { class: "zs-bp-card" },
            h("h4", { class: "zs-bp-card-title", text: "可回查证据账本" }),
            evidence.length
              ? h("ul", { class: "zs-evidence-list" },
                  evidence.map((ev) =>
                    h("li", { class: "zs-evidence-item" },
                      h("div", { class: "zs-evidence-claim", text: isObj(ev) ? (ev.claim || ev.quote || "") : String(ev) }),
                      isObj(ev)
                        ? h("div", { class: "zs-evidence-src" },
                            ev.platform ? makePlatformIcon(ev.platform, 13) : null,
                            h("span", { text: [ev.source_title || ev.source, ev.author ? "@" + ev.author : "", ev.ts].filter(Boolean).join(" · ") }),
                          )
                        : null,
                    )
                  )
                )
              : h("p", { class: "zs-meta-muted", text: "暂无证据引用记录" }),
          ),

          // 7. 淘汰边界
          h("section", { class: "zs-bp-card zs-bp-card-warn" },
            h("h4", { class: "zs-bp-card-title", text: "淘汰边界与失效条件" }),
            boundaries.length
              ? h("ul", { class: "zs-boundary-list" },
                  boundaries.map((b) =>
                    h("li", {
                      text: isObj(b)
                        ? [b.condition || b.trigger, b.action].filter(Boolean).join(" → ")
                        : String(b),
                    })
                  )
                )
              : h("p", { class: "zs-meta-muted", text: "暂无淘汰边界标注" }),
          ),
        ),
      );
    }

    function renderInner() {
      const filteredAuthors = getFilteredAuthors();
      const visibleVideos = getVisibleVideos();

      const sectorPills = h("div", { class: "zs-pill-row" },
        h("button", {
          type: "button",
          class: "zs-sub-pill" + (curSector === "all" ? " is-active" : ""),
          text: "全部板块",
          onClick: () => { curSector = "all"; curAuthor = "all"; renderInner(); },
        }),
        sectors.map((s) =>
          h("button", {
            type: "button",
            class: "zs-sub-pill" + (curSector === s ? " is-active" : ""),
            onClick: () => { curSector = s; curAuthor = "all"; renderInner(); },
          }, makeCategoryIcon(s, 13), h("span", { text: s }))
        ),
      );

      const authorList = h("div", { class: "zs-author-chips" },
        h("button", {
          type: "button",
          class: "zs-author-chip" + (curAuthor === "all" ? " is-active" : ""),
          onClick: () => { curAuthor = "all"; renderInner(); },
        }, h("span", { text: "全部博主" }), h("span", { class: "zs-count-pill num", text: String(filteredAuthors.length) })),
        filteredAuthors.map((a) => {
          const name = String(a.author || a.name || "未知博主");
          const cnt = Array.isArray(a.records || a.videos || a.items) ? (a.records || a.videos || a.items).length : (a.count || 0);
          return h("button", {
            type: "button",
            class: "zs-author-chip" + (curAuthor === name ? " is-active" : ""),
            onClick: () => { curAuthor = name; renderInner(); },
          },
            makePlatformIcon(a.platform, 15),
            h("span", { text: name }),
            h("span", { class: "zs-count-pill num", text: String(cnt) }),
          );
        }),
      );

      const videoChecklist = h("div", { class: "zs-distill-videos" },
        h("div", { class: "zs-distill-bar" },
          h("span", { class: "zs-sub-label num", text: "已选 " + selectedIds.size + " / " + visibleVideos.length + " 条" }),
          h("div", { class: "zs-btn-group" },
            h("button", {
              type: "button",
              class: "zs-link-btn",
              text: "全选当前",
              onClick: () => {
                visibleVideos.forEach((v) => { if (v.record_id || v.id) selectedIds.add(v.record_id || v.id); });
                renderInner();
              },
            }),
            h("button", {
              type: "button",
              class: "zs-link-btn",
              text: "清空",
              onClick: () => { selectedIds.clear(); renderInner(); },
            }),
          ),
        ),
        visibleVideos.length
          ? h("div", { class: "zs-video-check-list" },
              visibleVideos.map((v) => {
                const vid = v.record_id || v.id || v.title;
                const checked = selectedIds.has(vid);
                return h("label", { class: "zs-video-check-item" + (checked ? " is-selected" : "") },
                  h("input", {
                    type: "checkbox",
                    checked: checked,
                    onChange: (e) => {
                      if (e.target.checked) selectedIds.add(vid);
                      else selectedIds.delete(vid);
                      renderInner();
                    },
                  }),
                  h("div", { class: "zs-video-check-body" },
                    h("div", { class: "zs-video-check-title", text: v.title || "未命名视频" }),
                    h("div", { class: "zs-video-check-meta" },
                      makePlatformIcon(v.platform, 13),
                      h("span", { text: v.author || "" }),
                      h("span", { class: "zs-density-pill num", text: "密度 " + getDensityScore(v) }),
                      h("span", { class: "zs-date-text num", text: fmtShortDate(getRecordDateStr(v)) }),
                    ),
                  ),
                );
              })
            )
          : h("p", { class: "zs-meta-muted", text: "当前筛选条件下暂无可选视频。" }),
      );

      const goalInput = h("textarea", {
        class: "zs-textarea",
        rows: "2",
        placeholder: "输入本次实践目标，例如：综合所选视频，给出 3000 元内本地部署工作流与工具选型方案…",
        value: goalText,
        onInput: (e) => { goalText = e.target.value; },
      });

      const leftPane = h("aside", { class: "zs-distill-sidebar" },
        h("div", { class: "zs-panel-block" },
          h("span", { class: "zs-eyebrow", text: "1 · 选择知识板块" }),
          sectorPills,
        ),
        h("div", { class: "zs-panel-block" },
          h("span", { class: "zs-eyebrow", text: "2 · 锁定细分博主" }),
          authorList,
        ),
        h("div", { class: "zs-panel-block" },
          h("span", { class: "zs-eyebrow", text: "3 · 勾选多条参考资料" }),
          videoChecklist,
        ),
        h("div", { class: "zs-panel-block" },
          h("span", { class: "zs-eyebrow", text: "4 · 设定实践目标并蒸馏" }),
          goalInput,
          errorMsg ? h("div", { class: "zs-inline-error", text: errorMsg }) : null,
          h("button", {
            type: "button",
            class: "zs-btn zs-btn-primary zs-btn-block",
            disabled: busy,
            text: busy ? "伏羲正在交叉蒸馏方案…" : "一键伏羲蒸馏 · 生成实践方案",
            onClick: handleDistill,
          }),
        ),
      );

      const bpSwitcher = blueprints.length > 1
        ? h("div", { class: "zs-bp-tabs" },
            blueprints.map((bp, idx) =>
              h("button", {
                type: "button",
                class: "zs-sub-pill" + (idx === activeBpIdx ? " is-active" : ""),
                text: bp.title || ("方案 #" + (idx + 1)),
                onClick: () => { activeBpIdx = idx; renderInner(); },
              })
            )
          )
        : null;

      const rightPane = h("div", { class: "zs-distill-main" },
        bpSwitcher,
        renderBlueprintDetail(blueprints[activeBpIdx] || null),
      );

      clearAndMount(
        container,
        h("section", { class: "zs-v21 zs-distiller", "aria-label": "板块与博主伏羲蒸馏工作台" }, leftPane, rightPane)
      );
    }

    renderInner();
    return container;
  }

  /* ==========================================================================
     4. 知枢多维用户画像展示页（6 大维度）
     renderUserPortraitPanel(container, profile, { onRefresh, onOpenBlocklist })
     ========================================================================== */
  function renderUserPortraitPanel(container, profile, callbacks) {
    if (!container) return null;
    const p = isObj(profile) ? profile : {};
    const cbs = isObj(callbacks) ? callbacks : {};

    const identity = isObj(p.identity) ? p.identity : (isObj(p.persona) ? p.persona : {});
    const facets = Array.isArray(identity.facets || p.facets) ? (identity.facets || p.facets) : [];
    const shift = isObj(p.spectrum_shift) ? p.spectrum_shift : (isObj(p.attention_shift) ? p.attention_shift : {});
    const currentSpectrum = Array.isArray(shift.current || shift.recent_30d) ? (shift.current || shift.recent_30d) : [];
    const prevSpectrum = Array.isArray(shift.previous || shift.prior_30d) ? (shift.previous || shift.prior_30d) : [];
    const shiftDeltas = Array.isArray(shift.deltas) ? shift.deltas : [];
    const trustedAuthors = Array.isArray(p.trusted_authors || p.top_authors) ? (p.trusted_authors || p.top_authors) : [];
    const actionVsHoard = isObj(p.action_vs_hoarding) ? p.action_vs_hoarding : (isObj(p.execution_gap) ? p.execution_gap : {});
    const rejection = isObj(p.rejection_radar) ? p.rejection_radar : (isObj(p.repulsion_signals) ? p.repulsion_signals : {});
    const flywheel = isObj(p.algo_flywheel) ? p.algo_flywheel : (isObj(p.flywheel_preview) ? p.flywheel_preview : {});

    const SPECTRUM_COLORS = ["#2563EB", "#10B981", "#F59E0B", "#8B5CF6", "#EC4899", "#06B6D4"];

    function renderSpectrumTrack(label, items) {
      if (!items.length) return null;
      const total = items.reduce((acc, it) => acc + (Number(it.pct || it.share || it.weight || 0) || 0), 0) || 100;
      return h("div", { class: "zs-spectrum-row" },
        h("span", { class: "zs-spectrum-label", text: label }),
        h("div", { class: "zs-spectrum-bar" },
          items.map((it, idx) => {
            const val = Number(it.pct || it.share || it.weight || 0) || 0;
            const widthPct = Math.max(4, Math.round((val / total) * 100));
            return h("div", {
              class: "zs-spectrum-seg",
              style: { width: widthPct + "%", background: it.color || SPECTRUM_COLORS[idx % SPECTRUM_COLORS.length] },
              title: (it.name || it.sector || "分类") + " " + widthPct + "%",
            });
          })
        ),
      );
    }

    const header = h("div", { class: "zs-portrait-head" },
      h("div", {},
        h("span", { class: "zs-eyebrow", text: "知枢多维用户画像 · KNOWLEDGE PORTRAIT" }),
        h("h2", { class: "zs-portrait-title", text: identity.headline || p.archetype || "你的认知光谱与信息偏好镜像" }),
        p.updated_at ? h("span", { class: "zs-meta-muted num", text: "最近更新：" + fmtExactDate(p.updated_at) }) : null,
      ),
      h("div", { class: "zs-btn-group" },
        cbs.onOpenBlocklist
          ? h("button", { type: "button", class: "zs-btn zs-btn-ghost", text: "拉黑与回收站", onClick: () => cbs.onOpenBlocklist() })
          : null,
        cbs.onRefresh
          ? h("button", { type: "button", class: "zs-btn zs-btn-primary", text: "刷新画像", onClick: () => cbs.onRefresh() })
          : null,
      ),
    );

    // 维度 1：「你是怎样的人」多侧面镜像卡
    const dim1 = h("section", { class: "zs-pcard zs-pcard-wide" },
      h("div", { class: "zs-pcard-head" },
        h("span", { class: "zs-pcard-num num", text: "01" }),
        h("h3", { text: "你是怎样的人 · 多侧面镜像" }),
      ),
      identity.summary ? h("p", { class: "zs-portrait-summary", text: identity.summary }) : null,
      facets.length
        ? h("div", { class: "zs-facet-grid" },
            facets.map((f) =>
              h("div", { class: "zs-facet-card" },
                h("div", { class: "zs-facet-top" },
                  makeCategoryIcon(f.category || f.icon || f.title, 15),
                  h("strong", { text: isObj(f) ? (f.title || f.label || "侧面") : String(f) }),
                  isObj(f) && f.score != null ? h("span", { class: "zs-count-pill num", text: f.score + "%" }) : null,
                ),
                isObj(f) && f.desc ? h("p", { class: "zs-bp-sub", text: f.desc }) : null,
              )
            )
          )
        : h("p", { class: "zs-meta-muted", text: "积累更多高密度收藏与批注后，这里会生成你的多侧面认知镜像。" }),
    );

    // 维度 2：近 30 天关注光谱迁徙条
    const dim2 = h("section", { class: "zs-pcard zs-pcard-wide" },
      h("div", { class: "zs-pcard-head" },
        h("span", { class: "zs-pcard-num num", text: "02" }),
        h("h3", { text: "近 30 天关注光谱迁徙" }),
      ),
      currentSpectrum.length
        ? h("div", { class: "zs-spectrum-wrap" },
            prevSpectrum.length ? renderSpectrumTrack("上 30 天", prevSpectrum) : null,
            renderSpectrumTrack("近 30 天", currentSpectrum),
            h("div", { class: "zs-spectrum-legend" },
              currentSpectrum.map((it, idx) =>
                h("span", { class: "zs-legend-item" },
                  h("span", { class: "zs-legend-dot", style: { background: it.color || SPECTRUM_COLORS[idx % SPECTRUM_COLORS.length] } }),
                  h("span", { text: (it.name || it.sector || "板块") + " " + (it.pct || it.share || 0) + "%" }),
                )
              )
            ),
            shiftDeltas.length
              ? h("div", { class: "zs-pill-row" },
                  shiftDeltas.map((d) => {
                    const num = Number(d.delta || 0);
                    const cls = num > 0 ? "is-up" : num < 0 ? "is-down" : "";
                    return h("span", { class: "zs-delta-pill num " + cls, text: (num > 0 ? "+" : "") + num + "% " + (d.name || d.sector || "") });
                  })
                )
              : null,
          )
        : h("p", { class: "zs-meta-muted", text: "暂无近 30 天迁徙样本数据。" }),
    );

    // 维度 3：高频信任博主矩阵
    const dim3 = h("section", { class: "zs-pcard" },
      h("div", { class: "zs-pcard-head" },
        h("span", { class: "zs-pcard-num num", text: "03" }),
        h("h3", { text: "高频信任博主矩阵" }),
      ),
      trustedAuthors.length
        ? h("div", { class: "zs-trust-grid" },
            trustedAuthors.slice(0, 8).map((a) => {
              const avgD = Math.max(0, Math.min(100, Math.round(Number(a.avg_density || a.density || 75))));
              return h("div", { class: "zs-trust-card" },
                h("div", { class: "zs-trust-top" },
                  makePlatformIcon(a.platform, 16),
                  h("strong", { text: a.author || a.name || "博主" }),
                  h("span", { class: "zs-count-pill num", text: (a.count || 0) + " 条" }),
                ),
                h("div", { class: "zs-trust-meta" },
                  a.sector ? h("span", { text: a.sector }) : null,
                  h("span", { class: "num", text: "均密 " + avgD }),
                ),
                h("div", { class: "zs-mini-bar" },
                  h("div", { class: "zs-mini-bar-fill", style: { width: avgD + "%" } }),
                ),
              );
            })
          )
        : h("p", { class: "zs-meta-muted", text: "尚未识别高频信任博主。" }),
    );

    // 维度 4：行动力 vs 囤积盲区对比
    const actedCount = Number(actionVsHoard.acted_count || actionVsHoard.completed || 0);
    const hoardedCount = Number(actionVsHoard.hoarded_count || actionVsHoard.unread || 0);
    const totalAH = Math.max(1, actedCount + hoardedCount);
    const actionRate = actionVsHoard.action_rate != null ? Math.round(Number(actionVsHoard.action_rate)) : Math.round((actedCount / totalAH) * 100);
    const blindSpots = Array.isArray(actionVsHoard.blind_spots) ? actionVsHoard.blind_spots : [];

    const dim4 = h("section", { class: "zs-pcard" },
      h("div", { class: "zs-pcard-head" },
        h("span", { class: "zs-pcard-num num", text: "04" }),
        h("h3", { text: "行动力 vs 囤积盲区" }),
      ),
      h("div", { class: "zs-metric-split" },
        h("div", { class: "zs-metric-box is-ok" },
          h("span", { class: "zs-metric-label", text: "已转化行动 / 工作台" }),
          h("strong", { class: "zs-metric-val num", text: actedCount + " 条（" + actionRate + "%）" }),
        ),
        h("div", { class: "zs-metric-box is-warn" },
          h("span", { class: "zs-metric-label", text: "仅收藏未消化（囤积）" }),
          h("strong", { class: "zs-metric-val num", text: hoardedCount + " 条" }),
        ),
      ),
      h("div", { class: "zs-split-bar" },
        h("div", { class: "zs-split-ok", style: { width: Math.min(100, Math.max(4, actionRate)) + "%" } }),
      ),
      blindSpots.length
        ? h("div", { class: "zs-blind-list" },
            h("span", { class: "zs-sub-label", text: "囤积高发盲区：" }),
            blindSpots.map((b) =>
              h("span", { class: "zs-warn-chip", text: isObj(b) ? (b.sector || b.name) + "（未消化 " + (b.hoarded || b.count || 0) + "）" : String(b) })
            )
          )
        : null,
      actionVsHoard.advice ? h("p", { class: "zs-bp-sub", text: actionVsHoard.advice }) : null,
    );

    // 维度 5：信息洁癖排斥雷达
    const rejectedTopics = Array.isArray(rejection.topics || rejection.keywords) ? (rejection.topics || rejection.keywords) : [];
    const rejectedSources = Array.isArray(rejection.sources || rejection.authors) ? (rejection.sources || rejection.authors) : [];
    const totalBlocked = Number(rejection.blocked_total || rejection.count || 0);

    const dim5 = h("section", { class: "zs-pcard" },
      h("div", { class: "zs-pcard-head" },
        h("span", { class: "zs-pcard-num num", text: "05" }),
        h("h3", { text: "信息洁癖排斥雷达" }),
        h("span", { class: "zs-count-pill num", text: "已剔除 " + totalBlocked + " 条" }),
      ),
      rejectedTopics.length
        ? h("div", { class: "zs-radar-block" },
            h("span", { class: "zs-sub-label", text: "高频排斥题材与噪音特征：" }),
            h("div", { class: "zs-pill-row" },
              rejectedTopics.map((t) =>
                h("span", { class: "zs-reject-chip", text: isObj(t) ? (t.label || t.name) + (t.count ? " ×" + t.count : "") : String(t) })
              )
            ),
          )
        : null,
      rejectedSources.length
        ? h("div", { class: "zs-radar-block" },
            h("span", { class: "zs-sub-label", text: "屏蔽来源与低密通道：" }),
            h("div", { class: "zs-pill-row" },
              rejectedSources.map((s) =>
                h("span", { class: "zs-reject-chip", text: isObj(s) ? (s.name || s.author) : String(s) })
              )
            ),
          )
        : null,
      (!rejectedTopics.length && !rejectedSources.length)
        ? h("p", { class: "zs-meta-muted", text: "点击卡片上的「剔除且不再收录」后，系统会自动汇总你的信息洁癖排斥特征。" })
        : null,
      cbs.onOpenBlocklist
        ? h("button", { type: "button", class: "zs-link-btn", text: "管理永久屏蔽清单与回收站 →", onClick: () => cbs.onOpenBlocklist() })
        : null,
    );

    // 维度 6：V2.2 跨平台算法反向飞轮预览卡
    const posSignals = Array.isArray(flywheel.positive || flywheel.boost_signals) ? (flywheel.positive || flywheel.boost_signals) : [];
    const negSignals = Array.isArray(flywheel.negative || flywheel.suppress_signals) ? (flywheel.negative || flywheel.suppress_signals) : [];

    const dim6 = h("section", { class: "zs-pcard zs-pcard-flywheel" },
      h("div", { class: "zs-pcard-head" },
        h("span", { class: "zs-pcard-num num", text: "06" }),
        h("h3", { text: "V2.2 跨平台算法反向飞轮预览" }),
        h("span", { class: "zs-beta-badge", text: "PREVIEW" }),
      ),
      h("p", { class: "zs-bp-sub", text: flywheel.desc || "把你在知枢的高密度收藏与主动剔除行为，转化为面向各平台推荐算法的正向养号与负向降噪信号。" }),
      h("div", { class: "zs-flywheel-cols" },
        h("div", { class: "zs-fw-col is-pos" },
          h("strong", { text: "正向加权信号（喂给算法）" }),
          posSignals.length
            ? h("ul", { class: "zs-fw-list" },
                posSignals.map((s) =>
                  h("li", {},
                    isObj(s) && s.platform ? makePlatformIcon(s.platform, 14) : null,
                    h("span", { text: isObj(s) ? (s.signal || s.label || s.text || "") : String(s) }),
                  )
                )
              )
            : h("p", { class: "zs-meta-muted", text: "待积累高密正向偏好" }),
        ),
        h("div", { class: "zs-fw-col is-neg" },
          h("strong", { text: "负向降权信号（屏蔽噪音）" }),
          negSignals.length
            ? h("ul", { class: "zs-fw-list" },
                negSignals.map((s) =>
                  h("li", {},
                    isObj(s) && s.platform ? makePlatformIcon(s.platform, 14) : null,
                    h("span", { text: isObj(s) ? (s.signal || s.label || s.text || "") : String(s) }),
                  )
                )
              )
            : h("p", { class: "zs-meta-muted", text: "待积累剔除负向特征" }),
        ),
      ),
    );

    return clearAndMount(
      container,
      h("section", { class: "zs-v21 zs-portrait-page", "aria-label": "知枢多维用户画像" },
        header,
        h("div", { class: "zs-portrait-grid" }, dim1, dim2, dim3, dim4, dim5, dim6),
      )
    );
  }

  /* ==========================================================================
     5. 用户自主权与防风控控制面板
     renderAutonomyPolicyCard(container, settings, riskStatus, checkpoints, { onSave, onResumeRisk, onStartBackfill })
     ========================================================================== */
  function renderAutonomyPolicyCard(container, settings, riskStatus, checkpoints, callbacks) {
    if (!container) return null;
    const rawSettings = isObj(settings) ? settings : {};
    const autonomy = isObj(rawSettings.autonomy) ? rawSettings.autonomy : rawSettings;
    const risk = isObj(riskStatus) ? riskStatus : {};
    const cpList = Array.isArray(checkpoints)
      ? checkpoints
      : (isObj(checkpoints) ? Object.entries(checkpoints).map(([k, v]) => Object.assign({ platform: k }, isObj(v) ? v : {})) : []);
    const cbs = isObj(callbacks) ? callbacks : {};

    const draft = {
      ingest_scope: autonomy.ingest_scope || autonomy.scope || "incremental", // incremental | recent_days | full_backfill
      recent_days: Number(autonomy.recent_days || 30) || 30,
      visual_frames_upload: Boolean(autonomy.visual_frames_upload ?? autonomy.upload_frames ?? false),
      comments_with_replies: Boolean(autonomy.comments_with_replies ?? autonomy.hot_comments ?? true),
      autonomous_cruise: Boolean(autonomy.autonomous_cruise ?? autonomy.plus_cruise ?? false),
      daily_max_minutes: Number(autonomy.daily_max_minutes || 15) || 15,
      daily_max_items: Number(autonomy.daily_max_items || 40) || 40,
    };
    let dirty = false;
    let saving = false;

    function renderInner() {
      const isTripped = Boolean(risk.paused || risk.tripped || risk.status === "paused" || risk.status === "tripped");

      // 1. 风控熔断状态条
      const riskBanner = isTripped
        ? h("div", { class: "zs-risk-banner is-tripped", role: "alert" },
            h("div", { class: "zs-risk-info" },
              h("div", { class: "zs-risk-title" },
                risk.platform ? makePlatformIcon(risk.platform, 16) : null,
                h("strong", { text: "风控熔断已触发 · 采集任务已安全暂停" }),
              ),
              h("p", {
                class: "zs-risk-desc",
                text: risk.reason || "检测到平台验证码或 429 频率限制。为保护账号安全，系统已停止请求，请完成人工核验后点击恢复。",
              }),
              risk.paused_at ? h("span", { class: "zs-meta-muted num", text: "暂停时间：" + fmtExactDate(risk.paused_at) }) : null,
            ),
            h("button", {
              type: "button",
              class: "zs-btn zs-btn-danger",
              text: "我已完成验证 · 人工恢复",
              onClick: () => cbs.onResumeRisk && cbs.onResumeRisk(risk),
            }),
          )
        : h("div", { class: "zs-risk-banner is-healthy" },
            h("span", { class: "zs-status-dot is-ok", "aria-hidden": "true" }),
            h("div", { class: "zs-risk-info" },
              h("strong", { text: "防风控护栏正常运转中" }),
              h("span", { class: "zs-meta-muted", text: risk.message || "随机节流退避、断点续传与 429/验证码即时熔断保护已开启。" }),
            ),
          );

      // 2. 收录范围三选一
      const scopeOptions = [
        {
          key: "incremental",
          title: "日常最新增量",
          badge: "推荐 · 极低风控",
          desc: "仅同步上次断点之后的最新收藏与私信，省流高效且最不易触发频率限制。",
        },
        {
          key: "recent_days",
          title: "仅收录近期 XX 天",
          badge: "按窗控量",
          desc: "只抓取最近指定天数内的内容，兼顾近期记忆与账号安全。",
        },
        {
          key: "full_backfill",
          title: "创号至今全量回溯",
          badge: "断点续传",
          desc: "按低速安全节奏分段回溯历史全量收藏，支持随时暂停与断点续传。",
        },
      ];

      const scopeCards = h("div", { class: "zs-scope-grid" },
        scopeOptions.map((opt) => {
          const active = draft.ingest_scope === opt.key;
          return h("button", {
            type: "button",
            class: "zs-scope-card" + (active ? " is-active" : ""),
            onClick: () => {
              draft.ingest_scope = opt.key;
              dirty = true;
              renderInner();
            },
          },
            h("div", { class: "zs-scope-top" },
              h("span", { class: "zs-radio-dot" + (active ? " is-checked" : "") }),
              h("strong", { text: opt.title }),
              h("span", { class: "zs-count-pill", text: opt.badge }),
            ),
            h("p", { class: "zs-bp-sub", text: opt.desc }),
          );
        })
      );

      // 近期天数子配置
      const recentDaysPanel = draft.ingest_scope === "recent_days"
        ? h("div", { class: "zs-sub-config" },
            h("span", { class: "zs-sub-label", text: "回溯天数窗口：" }),
            [7, 30, 90].map((d) =>
              h("button", {
                type: "button",
                class: "zs-sub-pill" + (draft.recent_days === d ? " is-active" : ""),
                text: "近 " + d + " 天",
                onClick: () => { draft.recent_days = d; dirty = true; renderInner(); },
              })
            ),
            h("label", { class: "zs-inline-input" },
              h("span", { text: "自定义" }),
              h("input", {
                type: "number",
                min: "1",
                max: "3650",
                value: String(draft.recent_days),
                onInput: (e) => {
                  const v = parseInt(e.target.value, 10);
                  if (Number.isFinite(v) && v >= 1) {
                    draft.recent_days = Math.min(3650, v);
                    dirty = true;
                  }
                },
              }),
              h("span", { text: "天" }),
            ),
          )
        : null;

      // 全量回溯进度与断点续传卡片
      const backfillPanel = draft.ingest_scope === "full_backfill"
        ? h("div", { class: "zs-backfill-panel" },
            h("div", { class: "zs-backfill-head" },
              h("strong", { text: "全量回溯断点进度" }),
              cbs.onStartBackfill
                ? h("button", {
                    type: "button",
                    class: "zs-btn zs-btn-xs zs-btn-primary",
                    text: "启动 / 断点续传回溯",
                    onClick: () => cbs.onStartBackfill({ scope: "full_backfill", checkpoints: cpList }),
                  })
                : null,
            ),
            cpList.length
              ? h("div", { class: "zs-cp-grid" },
                  cpList.map((cp) => {
                    const scanned = Number(cp.scanned || 0);
                    const added = Number(cp.added || cp.inserted || 0);
                    const skipped = Number(cp.skipped || 0);
                    const total = Number(cp.total || 0);
                    const pct = total > 0 ? Math.min(100, Math.round((scanned / total) * 100)) : (cp.completed ? 100 : (scanned > 0 ? 45 : 0));
                    return h("div", { class: "zs-cp-card" },
                      h("div", { class: "zs-cp-top" },
                        makePlatformIcon(cp.platform, 16),
                        h("strong", { text: platformName(cp.platform) }),
                        h("span", { class: "zs-count-pill", text: cp.completed ? "已完成" : (cp.cursor ? "断点可续" : "待开始") }),
                      ),
                      h("div", { class: "zs-cp-stats num" },
                        h("span", { text: "已扫 " + scanned }),
                        h("span", { text: "新增 " + added }),
                        h("span", { text: "跳过 " + skipped }),
                      ),
                      h("div", { class: "zs-mini-bar" },
                        h("div", { class: "zs-mini-bar-fill", style: { width: pct + "%" } }),
                      ),
                      cp.updated_at ? h("span", { class: "zs-meta-muted num", text: "断点时间：" + fmtExactDate(cp.updated_at) }) : null,
                    );
                  })
                )
              : h("p", { class: "zs-meta-muted", text: "尚无平台回溯断点，点击右上角即可按安全限速从最新向历史逐步回溯。" }),
          )
        : null;

      // 3. 独立开关区
      function makeToggleRow(key, title, desc, privacyBadge, extraContent) {
        return h("div", { class: "zs-toggle-row" },
          h("div", { class: "zs-toggle-main" },
            h("div", { class: "zs-toggle-title-line" },
              h("strong", { text: title }),
              privacyBadge ? h("span", { class: "zs-privacy-pill", text: privacyBadge }) : null,
            ),
            h("p", { class: "zs-bp-sub", text: desc }),
            extraContent || null,
          ),
          h("label", { class: "zs-switch", "aria-label": title },
            h("input", {
              type: "checkbox",
              checked: draft[key],
              onChange: (e) => {
                draft[key] = Boolean(e.target.checked);
                dirty = true;
                renderInner();
              },
            }),
            h("span", { class: "zs-switch-track" }),
          ),
        );
      }

      const cruiseLimits = draft.autonomous_cruise
        ? h("div", { class: "zs-cruise-limits" },
            h("label", { class: "zs-inline-input" },
              h("span", { text: "每日上限时长" }),
              h("input", {
                type: "number",
                min: "1",
                max: "120",
                value: String(draft.daily_max_minutes),
                onInput: (e) => {
                  const v = parseInt(e.target.value, 10);
                  if (Number.isFinite(v) && v >= 1) { draft.daily_max_minutes = Math.min(120, v); dirty = true; }
                },
              }),
              h("span", { text: "分钟/日" }),
            ),
            h("label", { class: "zs-inline-input" },
              h("span", { text: "每日上限条数" }),
              h("input", {
                type: "number",
                min: "1",
                max: "500",
                value: String(draft.daily_max_items),
                onInput: (e) => {
                  const v = parseInt(e.target.value, 10);
                  if (Number.isFinite(v) && v >= 1) { draft.daily_max_items = Math.min(500, v); dirty = true; }
                },
              }),
              h("span", { text: "条/日" }),
            ),
          )
        : null;

      const togglesBlock = h("div", { class: "zs-toggle-list" },
        makeToggleRow(
          "visual_frames_upload",
          "分镜视觉关键帧上传",
          "允许将视频抽帧（PPT/板书/实操画面）提交至已配置的多模态视觉模型解析文字与图表；关闭后所有关键帧仅留存本地磁盘，绝不外发。",
          "隐私边界明确"
        ),
        makeToggleRow(
          "comments_with_replies",
          "少准全热评 + 子评论线程采集",
          "仅抓取消噪后的高赞精华评论及其核心子回复（如勘误、补充链接、避坑反馈），避免拉取灌水评论区。",
          "精准控量"
        ),
        makeToggleRow(
          "autonomous_cruise",
          "Plus 版有限自主巡航",
          "在严格日时长与日条数硬限内，于低峰时段自动巡检关注清单与高密专题，触发任意风控信号立即熔断。",
          "硬限护栏",
          cruiseLimits
        ),
      );

      const saveBtn = h("button", {
        type: "button",
        class: "zs-btn zs-btn-primary",
        disabled: saving,
        text: saving ? "保存中…" : "保存自主权与防风控策略",
        onClick: async () => {
          if (!cbs.onSave) {
            dirty = false;
            flashButtonLabel(saveBtn, "已应用");
            return;
          }
          saving = true;
          renderInner();
          try {
            await cbs.onSave(Object.assign({}, draft));
            dirty = false;
          } finally {
            saving = false;
            renderInner();
          }
        },
      });

      const foot = h("div", { class: "zs-policy-foot" },
        h("span", { class: "zs-meta-muted", text: dirty ? "有未保存的策略更改" : "当前策略已生效" }),
        saveBtn,
      );

      clearAndMount(
        container,
        h("section", { class: "zs-v21 zs-policy-card", "aria-label": "用户自主权与防风控控制面板" },
          h("div", { class: "zs-panel-head-v21" },
            h("div", {},
              h("span", { class: "zs-eyebrow", text: "自主权与防风控 · AUTONOMY & SAFETY" }),
              h("h2", { class: "zs-portrait-title", text: "收录边界、隐私控制与账号防风控护栏" }),
            ),
          ),
          riskBanner,
          h("div", { class: "zs-panel-block" },
            h("span", { class: "zs-eyebrow", text: "收录时间范围" }),
            scopeCards,
            recentDaysPanel,
            backfillPanel,
          ),
          h("div", { class: "zs-panel-block" },
            h("span", { class: "zs-eyebrow", text: "独立能力开关与隐私护栏" }),
            togglesBlock,
          ),
          foot,
        )
      );
    }

    renderInner();
    return container;
  }

  /* ==========================================================================
     6. 永久剔除回收站（Blocklist / Recycle Bin）
     renderRecycleBin(container, blockedRecords, { onRestore, onPermanentDelete, onClose })
     ========================================================================== */
  function renderRecycleBin(container, blockedRecords, callbacks) {
    if (!container) return null;
    const cbs = isObj(callbacks) ? callbacks : {};
    const list = Array.isArray(blockedRecords) ? blockedRecords : [];

    return clearAndMount(
      container,
      h("section", { class: "zs-v21 zs-recycle-bin", "aria-label": "永久剔除与回收站" },
        h("div", { class: "zs-panel-head-v21" },
          h("div", {},
            h("span", { class: "zs-eyebrow", text: "永久剔除清单 · RECYCLE BIN" }),
            h("h3", { class: "zs-recycle-title", text: "已屏蔽永不复录（" + list.length + " 条）" }),
          ),
          cbs.onClose
            ? h("button", { type: "button", class: "zs-btn zs-btn-xs zs-btn-ghost", text: "关闭", onClick: () => cbs.onClose() })
            : null,
        ),
        list.length
          ? h("div", { class: "zs-recycle-list" },
              list.map((rec) =>
                h("div", { class: "zs-recycle-row" },
                  makePlatformIcon(rec.platform, 17),
                  h("div", { class: "zs-recycle-body" },
                    h("div", { class: "zs-recycle-item-title", text: rec.title || rec.source_url || "已屏蔽条目" }),
                    h("div", { class: "zs-recycle-meta num" },
                      h("span", { text: platformName(rec.platform) }),
                      rec.reason ? h("span", { text: "原因：" + rec.reason }) : null,
                      rec.blocked_at ? h("span", { text: "屏蔽于 " + fmtExactDate(rec.blocked_at) }) : null,
                    ),
                  ),
                  h("div", { class: "zs-btn-group" },
                    cbs.onRestore
                      ? h("button", {
                          type: "button",
                          class: "zs-btn zs-btn-xs zs-btn-secondary",
                          text: "恢复收录",
                          onClick: () => cbs.onRestore(rec),
                        })
                      : null,
                    cbs.onPermanentDelete
                      ? h("button", {
                          type: "button",
                          class: "zs-btn zs-btn-xs zs-btn-subtle-danger",
                          text: "彻底清除",
                          onClick: () => cbs.onPermanentDelete(rec),
                        })
                      : null,
                  ),
                )
              )
            )
          : h("p", { class: "zs-meta-muted", text: "回收站为空。你在知识流中点击「剔除且不再收录」的条目会集中保存在这里，防止后续同步重复入库。" }),
      )
    );
  }

  const api = {
    cleanEditorialTitle: cleanEditorialTitle,
    renderHeadlineFrontPage: renderHeadlineFrontPage,
    renderPlatformPartitionBar: renderPlatformPartitionBar,
    renderKnowledgeCard: renderKnowledgeCard,
    renderSectorAuthorDistiller: renderSectorAuthorDistiller,
    renderUserPortraitPanel: renderUserPortraitPanel,
    renderAutonomyPolicyCard: renderAutonomyPolicyCard,
    renderRecycleBin: renderRecycleBin,
    blueprintToSkillMarkdown: blueprintToSkillMarkdown,
  };

  if (typeof window !== "undefined") {
    window.ZhishuV21 = api;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof window !== "undefined" ? window : globalThis);
