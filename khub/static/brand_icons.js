"use strict";
/* ==========================================================================
   知枢工作台 V2.1 · 官方平台矢量标志 & 极简线性分类图标库
   挂载对象：window.ZhishuIcons
   特点：零外部依赖、官方标准多色矢量标志、Lucide/Linear 风格 1.75px 线性分类图标、防 XSS 安全 DOM 输出
   ========================================================================== */
(function (global) {
  const PLATFORM_ALIASES = {
    dy: "douyin",
    tiktok: "douyin",
    douyin_collection: "douyin",
    douyin_like: "douyin",
    douyin_dm: "douyin",
    bili: "bilibili",
    bilibili_favorites: "bilibili",
    bilibili_toview: "bilibili",
    xhs: "xiaohongshu",
    red: "xiaohongshu",
    rednote: "xiaohongshu",
    zh: "zhihu",
    twitter: "x",
    x_twitter: "x",
    fb: "facebook",
    yt: "youtube",
    ytb: "youtube",
    wx: "wechat",
    mp: "wechat",
    wechat_mp: "wechat",
    rss: "wechat",
    xy: "xianyu",
    idlefish: "xianyu",
    website: "web",
    article: "web",
    local: "web",
    notice: "web",
  };

  const PLATFORM_META = {
    douyin: { key: "douyin", name: "抖音", color: "#FE2C55", accent: "#25F4EE" },
    bilibili: { key: "bilibili", name: "B站", color: "#FB7299", accent: "#00AEEC" },
    xiaohongshu: { key: "xiaohongshu", name: "小红书", color: "#FF2442", accent: "#FF2442" },
    zhihu: { key: "zhihu", name: "知乎", color: "#0066FF", accent: "#0066FF" },
    x: { key: "x", name: "X", color: "#0F1115", accent: "#E5E7EB" },
    facebook: { key: "facebook", name: "Facebook", color: "#1877F2", accent: "#1877F2" },
    youtube: { key: "youtube", name: "YouTube", color: "#FF0000", accent: "#FF0000" },
    wechat: { key: "wechat", name: "公众号", color: "#07C160", accent: "#07C160" },
    xianyu: { key: "xianyu", name: "闲鱼", color: "#FFE411", accent: "#18181B" },
    web: { key: "web", name: "网页", color: "#64748B", accent: "#64748B" },
  };

  function normalizePlatform(raw) {
    const key = String(raw || "web").trim().toLowerCase().replace(/^src:/, "");
    if (PLATFORM_META[key]) return key;
    if (PLATFORM_ALIASES[key]) return PLATFORM_ALIASES[key];
    if (key.includes("douyin") || key.includes("抖音")) return "douyin";
    if (key.includes("bili") || key.includes("b站")) return "bilibili";
    if (key.includes("xiaohongshu") || key.includes("xhs") || key.includes("小红书")) return "xiaohongshu";
    if (key.includes("zhihu") || key.includes("知乎")) return "zhihu";
    if (key === "x" || key.includes("twitter")) return "x";
    if (key.includes("facebook") || key === "fb") return "facebook";
    if (key.includes("youtube") || key.includes("youtu")) return "youtube";
    if (key.includes("wechat") || key.includes("weixin") || key.includes("微信") || key.includes("公众号")) return "wechat";
    if (key.includes("xianyu") || key.includes("闲鱼")) return "xianyu";
    return "web";
  }

  function sanitizeSize(size, fallback) {
    const n = Number(size);
    if (!Number.isFinite(n) || n <= 0) return fallback;
    return Math.max(10, Math.min(128, Math.round(n)));
  }

  /* 官方标准多色平台标志矢量内容（统一 24x24 viewBox） */
  const PLATFORM_SVG_BODY = {
    // 抖音：官方暗底圆角徽章 + 标志性青/红双色错位音符与纯白主体
    douyin:
      '<rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#111216" stroke="rgba(255,255,255,0.14)" stroke-width="0.7"/>' +
      '<path fill="#25F4EE" transform="translate(-0.65 -0.5)" d="M13.6 5.2h2.25c.28 1.9 1.42 3.15 3.15 3.45v2.25c-1.26-.04-2.36-.45-3.15-1.08v4.58a4.5 4.5 0 1 1-4.5-4.5v2.25a2.25 2.25 0 1 0 2.25 2.25V5.2z"/>' +
      '<path fill="#FE2C55" transform="translate(0.65 0.5)" d="M13.6 5.2h2.25c.28 1.9 1.42 3.15 3.15 3.45v2.25c-1.26-.04-2.36-.45-3.15-1.08v4.58a4.5 4.5 0 1 1-4.5-4.5v2.25a2.25 2.25 0 1 0 2.25 2.25V5.2z"/>' +
      '<path fill="#FFFFFF" d="M13.6 5.2h2.25c.28 1.9 1.42 3.15 3.15 3.45v2.25c-1.26-.04-2.36-.45-3.15-1.08v4.58a4.5 4.5 0 1 1-4.5-4.5v2.25a2.25 2.25 0 1 0 2.25 2.25V5.2z"/>',

    // B站：官方品牌粉经典小电视（双天线 + 电视机身 + 斜眼与 ω 笑脸）
    bilibili:
      '<path stroke="#FB7299" stroke-width="2" stroke-linecap="round" fill="none" d="M7.2 3.6l2.9 3.1M16.8 3.6l-2.9 3.1"/>' +
      '<rect x="2.2" y="6.4" width="19.6" height="14" rx="4.2" fill="#FB7299"/>' +
      '<rect x="4.4" y="8.6" width="15.2" height="9.6" rx="2.4" fill="#FFFFFF"/>' +
      '<path stroke="#FB7299" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M7.5 12.6l2.4-.8M16.5 12.6l-2.4-.8"/>' +
      '<path stroke="#FB7299" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M10.1 15.2c.55.75 1.35.75 1.9 0 .55.75 1.35.75 1.9 0"/>',

    // 小红书：品牌正红圆角方标 + 锐利纯白几何「红」字标
    xiaohongshu:
      '<rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#FF2442"/>' +
      '<path stroke="#FFFFFF" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M8.5 6.8L6.2 10.6h3.3M9.7 8.8l-3.3 4.6h3.3M6.0 16.7l4.1-1.45M11.9 8.7h6.2M15.0 8.7v7.5M11.3 16.2h7.4"/>',

    // 知乎：品牌蓝圆角方标 + 纯白几何「知」标
    zhihu:
      '<rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#0066FF"/>' +
      '<path stroke="#FFFFFF" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" fill="none" d="M7.6 6.4L5.7 10.2M6.9 8.9h4.5M5.5 12.3h6.1M8.9 8.9v2.3c0 2.8-1.2 4.8-3.3 6.1M9.2 13.7l2.2 2.7"/>' +
      '<rect x="13.2" y="8.5" width="5.2" height="7.9" rx="0.8" stroke="#FFFFFF" stroke-width="1.65" fill="none"/>',

    // X：官方双线斜叉徽标
    x:
      '<rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#0F1115" stroke="rgba(255,255,255,0.16)" stroke-width="0.7"/>' +
      '<path fill="#FFFFFF" transform="translate(4.1 4.1) scale(0.658)" d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/>',

    // Facebook：官方品牌蓝圆形 + 纯白小写 f
    facebook:
      '<circle cx="12" cy="12" r="10.5" fill="#1877F2"/>' +
      '<path fill="#FFFFFF" d="M15.8 15.2l.46-3.02h-2.9v-1.96c0-.83.41-1.63 1.71-1.63h1.33V6.02s-1.2-.2-2.36-.2c-2.41 0-3.98 1.46-3.98 4.1v2.26H7.4v3.02h2.66v7.15a10.6 10.6 0 0 0 3.3 0V15.2h2.44z"/>',

    // YouTube：官方红色圆角播放标
    youtube:
      '<path fill="#FF0000" d="M22.1 7.3a2.7 2.7 0 0 0-1.9-1.92C18.5 4.9 12 4.9 12 4.9s-6.5 0-8.2.48A2.7 2.7 0 0 0 1.9 7.3C1.45 9 1.45 12 1.45 12s0 3 .45 4.7a2.7 2.7 0 0 0 1.9 1.92c1.7.48 8.2.48 8.2.48s6.5 0 8.2-.48a2.7 2.7 0 0 0 1.9-1.92c.45-1.7.45-4.7.45-4.7s0-3-.45-4.7z"/>' +
      '<path fill="#FFFFFF" d="M9.9 15.05V8.95L15.35 12 9.9 15.05z"/>',

    // 微信 / 公众号：品牌绿圆角方标 + 经典双对话气泡
    wechat:
      '<rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#07C160"/>' +
      '<path fill="#FFFFFF" d="M9.6 5.6c-3.15 0-5.7 2.12-5.7 4.74 0 1.48.82 2.8 2.1 3.67l-.54 1.65 1.88-.94c.71.22 1.47.35 2.26.35.19 0 .37-.01.56-.03a4.2 4.2 0 0 1-.2-1.28c0-2.46 2.34-4.46 5.24-4.46.1 0 .2 0 .3.01C14.95 7.15 12.52 5.6 9.6 5.6z"/>' +
      '<circle cx="7.7" cy="9.4" r="0.72" fill="#07C160"/>' +
      '<circle cx="11.3" cy="9.4" r="0.72" fill="#07C160"/>' +
      '<path fill="#FFFFFF" d="M15.2 10.3c-2.58 0-4.68 1.72-4.68 3.84 0 2.12 2.1 3.84 4.68 3.84.56 0 1.1-.08 1.6-.23l1.46.74-.41-1.31c1.02-.7 1.68-1.77 1.68-3.04 0-2.12-2.09-3.84-4.33-3.84z"/>' +
      '<circle cx="13.6" cy="13.5" r="0.62" fill="#07C160"/>' +
      '<circle cx="16.8" cy="13.5" r="0.62" fill="#07C160"/>',

    // 闲鱼：官方明黄圆角标 + 标志性俏皮小鱼剪影
    xianyu:
      '<rect x="1.5" y="1.5" width="21" height="21" rx="5.5" fill="#FFE411" stroke="rgba(24,24,27,0.14)" stroke-width="0.7"/>' +
      '<path fill="#18181B" d="M16.2 11.9c-.6-2.7-3.1-4.6-6.1-4.6-2.7 0-4.8 1.8-5.1 4.4-.15 1.3.3 2.5 1.1 3.4-.35.85-.8 1.4-1.2 1.75 1.15.1 2.25-.22 3.15-.78.65.22 1.35.33 2.05.33 2.9 0 5.3-1.8 6.0-4.5z"/>' +
      '<path fill="#18181B" d="M15.5 11.9l3.6-2.8c.4-.3.95.02.88.52l-.38 2.28.38 2.28c.07.5-.48.82-.88.52l-3.6-2.8z"/>' +
      '<circle cx="8.5" cy="10.8" r="1.05" fill="#FFE411"/>' +
      '<path stroke="#FFE411" stroke-width="1.25" stroke-linecap="round" fill="none" d="M10.7 13.4c.85.55 1.95.45 2.65-.25"/>',

    // 网页：极简线性地球仪
    web:
      '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.75"/>' +
      '<ellipse cx="12" cy="12" rx="4" ry="9" fill="none" stroke="currentColor" stroke-width="1.75"/>' +
      '<path fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" d="M3.4 9.2h17.2M3.4 14.8h17.2"/>',
  };

  /* 极简单色线性分类图标库（Lucide / Linear 风格，stroke-width="1.75"） */
  const CATEGORY_SVG_PATHS = {
    // AI 与工程：芯片与算力节点
    ai:
      '<rect x="7" y="7" width="10" height="10" rx="2"/>' +
      '<rect x="10" y="10" width="4" height="4" rx="0.8"/>' +
      '<path d="M9.5 3.5V7M14.5 3.5V7M9.5 17v3.5M14.5 17v3.5M3.5 9.5H7M3.5 14.5H7M17 9.5h3.5M17 14.5h3.5"/>',

    // 科研与论文：实验锥形瓶
    research:
      '<path d="M9.5 3.5h5M10.5 3.5v5.2L5.3 17.6A2 2 0 0 0 7 20.5h10a2 2 0 0 0 1.7-2.9l-5.2-8.9V3.5"/>' +
      '<path d="M7.6 15.2h8.8"/>',

    // 效率与工具：极简滑块控制 / 工作流
    efficiency:
      '<path d="M4 6.5h9M17 6.5h3M4 12h3M11 12h9M4 17.5h11M19 17.5h1"/>' +
      '<circle cx="15" cy="6.5" r="2"/>' +
      '<circle cx="9" cy="12" r="2"/>' +
      '<circle cx="17" cy="17.5" r="2"/>',

    // 商业与财经：趋势折线与坐标
    business:
      '<path d="M4 19.5h16"/>' +
      '<path d="M5.5 15.5l4.2-4.2 3.2 2.8 5.6-6.6"/>' +
      '<path d="M15.2 7.5h3.3v3.3"/>',

    // 生活与健康：极简叶片 / 生命律动
    life:
      '<path d="M19.5 4.5c-5.8.2-10.8 2.6-12.7 7.6-.8 2.1-.6 4.4.4 6.1 1.7 1 4 1.2 6.1.4 5-1.9 7.4-6.9 7.6-12.7z"/>' +
      '<path d="M5 19l6.5-6.5"/>',

    // 视野与人文：极简罗盘
    horizon:
      '<circle cx="12" cy="12" r="8.8"/>' +
      '<polygon points="15.4 8.6 13.4 13.4 8.6 15.4 10.6 10.6 15.4 8.6"/>',

    // 娱乐与休闲预览：极简胶片放映帧
    entertainment:
      '<rect x="3.5" y="5" width="17" height="14" rx="2.5"/>' +
      '<path d="M7.5 5v14M16.5 5v14M3.5 9.5h4M3.5 14.5h4M16.5 9.5h4M16.5 14.5h4"/>' +
      '<path d="M10.8 9.8l3.2 2.2-3.2 2.2z"/>',

    // 语言与词汇积累：书签与语料卡
    vocab:
      '<path d="M5.5 4.5h11A2 2 0 0 1 18.5 6.5v13l-2.2-1.3H5.5a2 2 0 0 1-2-2v-9.7a2 2 0 0 1 2-2z"/>' +
      '<path d="M8.2 13.6l2.3-5.6 2.3 5.6M9 11.8h3"/>',

    // 默认自定义分类：极简叠层标签
    custom:
      '<path d="M12 3.8L3.8 8.3 12 12.8l8.2-4.5z"/>' +
      '<path d="M3.8 12.5L12 17l8.2-4.5"/>' +
      '<path d="M3.8 16.5L12 21l8.2-4.5"/>',
  };

  function normalizeCategory(categoryIdOrName) {
    const raw = String(categoryIdOrName || "").trim().toLowerCase();
    if (!raw) return "custom";
    if (raw === "ai" || raw.includes("ai") || raw.includes("智能") || raw.includes("工程") || raw.includes("算法") || raw.includes("编程")) {
      return "ai";
    }
    if (raw === "research" || raw.includes("科研") || raw.includes("论文") || raw.includes("学术") || raw.includes("实验")) {
      return "research";
    }
    if (raw === "efficiency" || raw === "tools" || raw.includes("效率") || raw.includes("工具") || raw.includes("软件") || raw.includes("工作流")) {
      return "efficiency";
    }
    if (raw === "business" || raw === "biz" || raw.includes("商业") || raw.includes("财经") || raw.includes("理财") || raw.includes("投资") || raw.includes("产品")) {
      return "business";
    }
    if (raw === "life" || raw.includes("生活") || raw.includes("健康") || raw.includes("健身") || raw.includes("家居") || raw.includes("消费")) {
      return "life";
    }
    if (raw === "horizon" || raw.includes("视野") || raw.includes("人文") || raw.includes("历史") || raw.includes("思想") || raw.includes("社会")) {
      return "horizon";
    }
    if (raw === "entertainment" || raw.includes("娱乐") || raw.includes("休闲") || raw.includes("影视") || raw.includes("音乐")) {
      return "entertainment";
    }
    if (raw === "vocab" || raw.includes("语言") || raw.includes("词汇") || raw.includes("英语") || raw.includes("单词")) {
      return "vocab";
    }
    return "custom";
  }

  /**
   * 输出各平台辨识度极高的标准官方标志矢量 SVG 字符串
   * @param {string} platform
   * @param {number} [size=18]
   * @returns {string}
   */
  function platformLogoSvg(platform, size) {
    const key = normalizePlatform(platform);
    const s = sanitizeSize(size, 18);
    const body = PLATFORM_SVG_BODY[key] || PLATFORM_SVG_BODY.web;
    return (
      '<svg xmlns="http://www.w3.org/2000/svg" width="' + s + '" height="' + s +
      '" viewBox="0 0 24 24" class="zs-platform-svg zs-platform-' + key +
      '" aria-hidden="true" focusable="false">' + body + "</svg>"
    );
  }

  /**
   * 输出极简克制的单色线性分类 SVG 图标（stroke-width="1.75"）
   * @param {string} categoryIdOrName
   * @param {number} [size=15]
   * @returns {string}
   */
  function categoryIconSvg(categoryIdOrName, size) {
    const key = normalizeCategory(categoryIdOrName);
    const s = sanitizeSize(size, 15);
    const paths = CATEGORY_SVG_PATHS[key] || CATEGORY_SVG_PATHS.custom;
    return (
      '<svg xmlns="http://www.w3.org/2000/svg" width="' + s + '" height="' + s +
      '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" ' +
      'stroke-linecap="round" stroke-linejoin="round" class="zs-cat-svg zs-cat-' + key +
      '" aria-hidden="true" focusable="false">' + paths + "</svg>"
    );
  }

  /* 仅用于解析本文件内部生成的受信任静态 SVG，绝不处理用户输入 */
  function parseInternalSvg(svgMarkup) {
    if (typeof document === "undefined") return null;
    const tpl = document.createElement("template");
    tpl.innerHTML = svgMarkup;
    return tpl.content.firstElementChild;
  }

  function platformLogoNode(platform, size) {
    return parseInternalSvg(platformLogoSvg(platform, size));
  }

  function categoryIconNode(categoryIdOrName, size) {
    return parseInternalSvg(categoryIconSvg(categoryIdOrName, size));
  }

  function platformMeta(platform) {
    const key = normalizePlatform(platform);
    return Object.assign({}, PLATFORM_META[key] || PLATFORM_META.web);
  }

  function platformLabel(platform) {
    return platformMeta(platform).name;
  }

  const api = {
    platformLogoSvg: platformLogoSvg,
    categoryIconSvg: categoryIconSvg,
    platformLogoNode: platformLogoNode,
    categoryIconNode: categoryIconNode,
    normalizePlatform: normalizePlatform,
    normalizeCategory: normalizeCategory,
    platformMeta: platformMeta,
    platformLabel: platformLabel,
    PLATFORMS: Object.keys(PLATFORM_META),
    CATEGORIES: Object.keys(CATEGORY_SVG_PATHS),
  };

  if (typeof window !== "undefined") {
    window.ZhishuIcons = api;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof window !== "undefined" ? window : globalThis);
