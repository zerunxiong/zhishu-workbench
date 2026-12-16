"use strict";
/* ==========================================================================
   知枢工作台 V2.1 · 独立聚光高亮 + 精准箭头 + 实操推进新人指引引擎
   挂载对象：window.ZhishuTour
   特点：零依赖、纯 DOM 防 XSS、4向遮罩真实可点、键盘导航、自动滚动、缺失优雅降级
   ========================================================================== */
(function (global) {
  const STORAGE_KEY = "zhishu_tour_v21_done";
  const PAD = 8;
  const GAP = 14;
  const VIEWPORT_MARGIN = 14;

  const DEFAULT_STEPS = [
    {
      selector: "#qi-form",
      title: "一键智能投递，全平台自动脱水",
      body: "粘贴抖音、B站、小红书、知乎、公众号链接，或直接把音视频与文档拖进来，系统会自动提取核心结论与信息密度。",
      placement: "bottom",
      actionHint: "可以现在点一下输入框试试，或直接点击下一步",
      waitForEvent: "focusin",
    },
    {
      selector: "#ov-hero, .zs-headline-frontpage",
      title: "头号新闻头版：只看最值得读的",
      body: "跨平台按信息密度精选 1 条主头条与 2–3 条次头条，打开工作台的第一眼先抓高价值情报，不被碎片信息流淹没。",
      placement: "bottom",
      actionHint: "点击主头条可直达落地工作台深挖",
    },
    {
      selector: ".zs-platform-bar, #feed-modes",
      title: "严格分平台分栏，私信按联系人归档",
      body: "不同平台内容互不混杂；切到抖音可按收藏、红心喜欢、私信联系人与精确日期检索，无用内容可一键「剔除且不再收录」。",
      placement: "bottom",
    },
    {
      selector: "#tax-tree",
      title: "极简线性分类目录树",
      body: "按 AI 与工程、科研、效率工具、商业、视野等板块沉淀知识资产，支持自定义分类与一键归属。",
      placement: "right",
    },
    {
      selector: "#btn-cmdk",
      title: "全局快速检索与指令面板",
      body: "随时按 Ctrl+K（macOS 为 ⌘K）秒搜标题、核心结论与全文逐字稿，或快速切换视图与蒸馏方案。",
      placement: "bottom",
      actionHint: "点击搜索栏或按快捷键即可唤起",
    },
    {
      selector: "#theme-seg",
      title: "明暗双主题与界面偏好",
      body: "一键切换跟随系统、亮色或暗色护眼模式，全部 V2.1 视图与聚光指引均深度适配双主题。",
      placement: "bottom",
    },
  ];

  let state = {
    active: false,
    steps: [],
    index: -1,
    options: {},
    root: null,
    spotlight: null,
    blockers: [],
    popover: null,
    arrow: null,
    cleanupWait: null,
    rafId: 0,
    resizeObserver: null,
    currentTarget: null,
  };

  function lsGet(key) {
    try { return window.localStorage.getItem(key); } catch (_) { return null; }
  }
  function lsSet(key, val) {
    try { window.localStorage.setItem(key, val); } catch (_) { /* ignore */ }
  }
  function lsRemove(key) {
    try { window.localStorage.removeItem(key); } catch (_) { /* ignore */ }
  }

  function isDone() {
    const v = lsGet(STORAGE_KEY);
    return v === "done" || v === "skipped";
  }

  function reset() {
    lsRemove(STORAGE_KEY);
  }

  function isTypingTarget(el) {
    if (!el || el === document.body) return false;
    const tag = (el.tagName || "").toUpperCase();
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return true;
    return !!el.isContentEditable;
  }

  function clamp(n, lo, hi) {
    return Math.min(hi, Math.max(lo, n));
  }

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach((k) => {
        const v = attrs[k];
        if (v === undefined || v === null || v === false) return;
        if (k === "class") node.className = v;
        else if (k === "text") node.textContent = String(v);
        else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2).toLowerCase(), v);
        else node.setAttribute(k, v === true ? "" : String(v));
      });
    }
    children.forEach((c) => {
      if (c === null || c === undefined || c === false) return;
      if (typeof c === "string") node.appendChild(document.createTextNode(c));
      else if (c instanceof Node) node.appendChild(c);
    });
    return node;
  }

  function resolveTarget(step) {
    if (!step || !step.selector) return null;
    try {
      const candidates = document.querySelectorAll(step.selector);
      for (let i = 0; i < candidates.length; i += 1) {
        const node = candidates[i];
        const rect = node.getBoundingClientRect();
        const cs = window.getComputedStyle(node);
        if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) === 0) continue;
        if (rect.width > 2 && rect.height > 2) return node;
      }
    } catch (_) {
      return null;
    }
    return null;
  }

  function getActiveStepList(rawSteps) {
    const list = Array.isArray(rawSteps) ? rawSteps : [];
    const valid = [];
    for (let i = 0; i < list.length; i += 1) {
      const s = list[i];
      if (!s || typeof s !== "object") continue;
      if (!s.selector) {
        valid.push(s);
      } else if (resolveTarget(s)) {
        valid.push(s);
      }
    }
    return valid;
  }

  function clearWaitListener() {
    if (typeof state.cleanupWait === "function") {
      try { state.cleanupWait(); } catch (_) { /* ignore */ }
    }
    state.cleanupWait = null;
  }

  function detachResizeObserver() {
    if (state.resizeObserver) {
      try { state.resizeObserver.disconnect(); } catch (_) { /* ignore */ }
      state.resizeObserver = null;
    }
  }

  function mountShell() {
    if (state.root) return;
    const root = el("div", { class: "zs-tour-root", "aria-live": "polite" });

    // 四向透明点击拦截层：允许聚光框内真实元素可交互，框外轻点时仅做轻微提示
    const blockers = ["top", "right", "bottom", "left"].map((side) => {
      const b = el("div", { class: "zs-tour-blocker zs-tour-blocker-" + side });
      b.addEventListener("click", (e) => {
        e.stopPropagation();
        if (state.popover) {
          state.popover.classList.remove("is-nudge");
          void state.popover.offsetWidth;
          state.popover.classList.add("is-nudge");
        }
      });
      root.appendChild(b);
      return b;
    });

    const spotlight = el("div", { class: "zs-tour-spotlight", "aria-hidden": "true" });
    const arrow = el("div", { class: "zs-tour-arrow", "aria-hidden": "true" });
    const popover = el("div", {
      class: "zs-tour-popover",
      role: "dialog",
      "aria-modal": "false",
      tabindex: "-1",
    });

    root.appendChild(spotlight);
    popover.appendChild(arrow);
    root.appendChild(popover);
    document.body.appendChild(root);

    state.root = root;
    state.spotlight = spotlight;
    state.blockers = blockers;
    state.popover = popover;
    state.arrow = arrow;

    window.addEventListener("resize", scheduleReposition, { passive: true });
    window.addEventListener("scroll", scheduleReposition, true);
    window.addEventListener("keydown", onKeyDown, true);
  }

  function unmountShell() {
    clearWaitListener();
    detachResizeObserver();
    if (state.rafId) {
      cancelAnimationFrame(state.rafId);
      state.rafId = 0;
    }
    window.removeEventListener("resize", scheduleReposition);
    window.removeEventListener("scroll", scheduleReposition, true);
    window.removeEventListener("keydown", onKeyDown, true);
    if (state.root && state.root.parentNode) {
      state.root.parentNode.removeChild(state.root);
    }
    state.root = null;
    state.spotlight = null;
    state.blockers = [];
    state.popover = null;
    state.arrow = null;
    state.currentTarget = null;
  }

  function onKeyDown(e) {
    if (!state.active) return;
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      stop("skipped");
      return;
    }
    if (isTypingTarget(e.target)) return;
    if (e.key === "ArrowRight" || e.key === "Enter") {
      e.preventDefault();
      next();
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      prev();
    }
  }

  function scheduleReposition() {
    if (!state.active || state.rafId) return;
    state.rafId = requestAnimationFrame(() => {
      state.rafId = 0;
      positionCurrent();
    });
  }

  function choosePlacement(preferred, targetRect, popW, popH, vw, vh) {
    const spaces = {
      bottom: vh - targetRect.bottom - GAP - VIEWPORT_MARGIN,
      top: targetRect.top - GAP - VIEWPORT_MARGIN,
      right: vw - targetRect.right - GAP - VIEWPORT_MARGIN,
      left: targetRect.left - GAP - VIEWPORT_MARGIN,
    };
    const fits = {
      bottom: spaces.bottom >= popH,
      top: spaces.top >= popH,
      right: spaces.right >= popW,
      left: spaces.left >= popW,
    };
    if (preferred && preferred !== "auto" && fits[preferred]) return preferred;
    const order = ["bottom", "top", "right", "left"];
    for (let i = 0; i < order.length; i += 1) {
      if (fits[order[i]]) return order[i];
    }
    // 均不完全充裕时取空间最大的方向
    return order.reduce((best, dir) => (spaces[dir] > spaces[best] ? dir : best), "bottom");
  }

  function positionCurrent() {
    if (!state.active || !state.popover || !state.spotlight) return;
    const step = state.steps[state.index];
    if (!step) return;

    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const target = step.selector ? resolveTarget(step) : null;
    state.currentTarget = target;

    const pop = state.popover;
    const arrow = state.arrow;
    const spot = state.spotlight;

    if (!target) {
      // 优雅降级：居中展示模态指引卡片，无聚光洞
      spot.classList.add("is-centered");
      spot.style.top = "50%";
      spot.style.left = "50%";
      spot.style.width = "0px";
      spot.style.height = "0px";
      spot.style.borderRadius = "999px";
      state.blockers.forEach((b) => { b.style.display = "none"; });
      arrow.style.display = "none";
      const popRect = pop.getBoundingClientRect();
      pop.style.top = Math.max(VIEWPORT_MARGIN, Math.round((vh - popRect.height) / 2)) + "px";
      pop.style.left = Math.max(VIEWPORT_MARGIN, Math.round((vw - popRect.width) / 2)) + "px";
      pop.dataset.placement = "center";
      return;
    }

    spot.classList.remove("is-centered");
    const rect = target.getBoundingClientRect();
    const pad = typeof step.padding === "number" ? step.padding : PAD;
    const sx = clamp(rect.left - pad, 2, vw - 4);
    const sy = clamp(rect.top - pad, 2, vh - 4);
    const sw = clamp(rect.width + pad * 2, 16, vw - sx - 2);
    const sh = clamp(rect.height + pad * 2, 16, vh - sy - 2);

    const cs = window.getComputedStyle(target);
    const targetRadius = parseFloat(cs.borderRadius) || 10;
    const spotRadius = Math.min(20, Math.max(8, targetRadius + 4));

    spot.style.left = Math.round(sx) + "px";
    spot.style.top = Math.round(sy) + "px";
    spot.style.width = Math.round(sw) + "px";
    spot.style.height = Math.round(sh) + "px";
    spot.style.borderRadius = spotRadius + "px";

    // 更新四向拦截层，精准避开聚光高亮框
    const [bTop, bRight, bBottom, bLeft] = state.blockers;
    if (bTop && bRight && bBottom && bLeft) {
      bTop.style.display = bRight.style.display = bBottom.style.display = bLeft.style.display = "block";
      bTop.style.cssText = `top:0;left:0;width:100vw;height:${Math.max(0, sy)}px`;
      bBottom.style.cssText = `top:${Math.min(vh, sy + sh)}px;left:0;width:100vw;height:${Math.max(0, vh - (sy + sh))}px`;
      bLeft.style.cssText = `top:${sy}px;left:0;width:${Math.max(0, sx)}px;height:${sh}px`;
      bRight.style.cssText = `top:${sy}px;left:${Math.min(vw, sx + sw)}px;width:${Math.max(0, vw - (sx + sw))}px;height:${sh}px`;
    }

    const popRect = pop.getBoundingClientRect();
    const popW = popRect.width || 340;
    const popH = popRect.height || 180;
    const spotRect = { left: sx, top: sy, right: sx + sw, bottom: sy + sh, width: sw, height: sh };
    const placement = choosePlacement(step.placement || "auto", spotRect, popW, popH, vw, vh);
    pop.dataset.placement = placement;

    let top = 0;
    let left = 0;
    const cx = sx + sw / 2;
    const cy = sy + sh / 2;

    if (placement === "bottom") {
      top = sy + sh + GAP;
      left = cx - popW / 2;
    } else if (placement === "top") {
      top = sy - popH - GAP;
      left = cx - popW / 2;
    } else if (placement === "right") {
      top = cy - popH / 2;
      left = sx + sw + GAP;
    } else {
      top = cy - popH / 2;
      left = sx - popW - GAP;
    }

    top = clamp(top, VIEWPORT_MARGIN, Math.max(VIEWPORT_MARGIN, vh - popH - VIEWPORT_MARGIN));
    left = clamp(left, VIEWPORT_MARGIN, Math.max(VIEWPORT_MARGIN, vw - popW - VIEWPORT_MARGIN));

    pop.style.top = Math.round(top) + "px";
    pop.style.left = Math.round(left) + "px";

    // 精准指向箭头：严格对准目标中心
    arrow.style.display = "block";
    arrow.className = "zs-tour-arrow zs-tour-arrow-" + placement;
    arrow.style.left = "";
    arrow.style.top = "";
    if (placement === "bottom" || placement === "top") {
      const arrowLeft = clamp(cx - left, 22, popW - 22);
      arrow.style.left = Math.round(arrowLeft) + "px";
    } else {
      const arrowTop = clamp(cy - top, 22, popH - 22);
      arrow.style.top = Math.round(arrowTop) + "px";
    }
  }

  function bindWaitForEvent(step, target) {
    clearWaitListener();
    if (!step.waitForEvent) return;

    let eventName = "";
    let eventTarget = target;
    if (typeof step.waitForEvent === "string") {
      eventName = step.waitForEvent;
      if (eventName.includes(":")) eventTarget = window;
    } else if (typeof step.waitForEvent === "object") {
      eventName = step.waitForEvent.event || "click";
      if (step.waitForEvent.selector) {
        eventTarget = document.querySelector(step.waitForEvent.selector) || target;
      } else if (step.waitForEvent.target === "window") {
        eventTarget = window;
      }
    }
    if (!eventName || !eventTarget) return;

    const handler = () => {
      clearWaitListener();
      setTimeout(() => {
        if (state.active) next();
      }, 220);
    };
    eventTarget.addEventListener(eventName, handler, { once: true });
    state.cleanupWait = () => eventTarget.removeEventListener(eventName, handler);
  }

  function renderStep(idx) {
    if (!state.active) return;
    const step = state.steps[idx];
    if (!step) {
      stop("done");
      return;
    }
    state.index = idx;
    const total = state.steps.length;
    const isFirst = idx === 0;
    const isLast = idx === total - 1;

    const target = step.selector ? resolveTarget(step) : null;
    if (target && typeof target.scrollIntoView === "function") {
      const r = target.getBoundingClientRect();
      const inView = r.top >= 64 && r.bottom <= window.innerHeight - 64;
      if (!inView) {
        try {
          target.scrollIntoView({ behavior: "smooth", block: "center", inline: "nearest" });
        } catch (_) {
          target.scrollIntoView();
        }
      }
    }

    detachResizeObserver();
    if (target && typeof ResizeObserver !== "undefined") {
      state.resizeObserver = new ResizeObserver(scheduleReposition);
      state.resizeObserver.observe(target);
    }

    const pop = state.popover;
    const arrow = state.arrow;
    pop.replaceChildren();
    pop.appendChild(arrow);

    const head = el("div", { class: "zs-tour-head" },
      el("span", { class: "zs-tour-step-badge", text: "新手引导 · 第 " + (idx + 1) + " / " + total + " 步" }),
      el("button", {
        type: "button",
        class: "zs-tour-close",
        title: "关闭指引（Esc）",
        "aria-label": "关闭指引",
        onClick: () => stop("skipped"),
        text: "×",
      }),
    );

    const titleEl = el("h3", { class: "zs-tour-title", text: step.title || "功能导览" });
    const bodyEl = el("p", { class: "zs-tour-body", text: step.body || "" });

    pop.appendChild(head);
    pop.appendChild(titleEl);
    pop.appendChild(bodyEl);

    if (step.actionHint) {
      const hintBox = el("div", { class: "zs-tour-hint" },
        el("span", { class: "zs-tour-hint-dot", "aria-hidden": "true" }),
        el("span", { class: "zs-tour-hint-text", text: step.actionHint }),
      );
      pop.appendChild(hintBox);
    }

    // 进度圆点
    const dots = el("div", { class: "zs-tour-dots", role: "tablist", "aria-label": "引导进度" });
    for (let i = 0; i < total; i += 1) {
      const d = el("button", {
        type: "button",
        class: "zs-tour-dot" + (i === idx ? " is-active" : i < idx ? " is-done" : ""),
        "aria-label": "跳至第 " + (i + 1) + " 步",
        onClick: () => renderStep(i),
      });
      dots.appendChild(d);
    }

    const foot = el("div", { class: "zs-tour-foot" },
      el("button", {
        type: "button",
        class: "zs-tour-skip",
        text: "跳过指引",
        onClick: () => stop("skipped"),
      }),
      dots,
      el("div", { class: "zs-tour-actions" },
        !isFirst
          ? el("button", { type: "button", class: "zs-tour-btn zs-tour-btn-ghost", text: "上一步", onClick: prev })
          : null,
        el("button", {
          type: "button",
          class: "zs-tour-btn zs-tour-btn-primary",
          text: isLast ? "完成体验" : "下一步",
          onClick: next,
        }),
      ),
    );
    pop.appendChild(foot);

    bindWaitForEvent(step, target);

    // 立即定位并在平滑滚动后二次校准
    positionCurrent();
    setTimeout(positionCurrent, 280);

    if (typeof state.options.onStepChange === "function") {
      try { state.options.onStepChange(idx, step, total); } catch (_) { /* ignore */ }
    }
  }

  function start(steps, options) {
    const opts = options && typeof options === "object" ? options : {};
    if (opts.respectDone && isDone()) return false;

    const validSteps = getActiveStepList(steps);
    if (!validSteps.length) {
      return false;
    }

    if (state.active) unmountShell();

    state.active = true;
    state.steps = validSteps;
    state.index = 0;
    state.options = opts;

    mountShell();
    renderStep(0);
    return true;
  }

  function startDefault(options) {
    return start(DEFAULT_STEPS, options);
  }

  function next() {
    if (!state.active) return;
    if (state.index + 1 >= state.steps.length) {
      stop("done");
      return;
    }
    // 跳过中途动态不可见的步骤
    let cursor = state.index + 1;
    while (cursor < state.steps.length) {
      const s = state.steps[cursor];
      if (!s.selector || resolveTarget(s)) {
        renderStep(cursor);
        return;
      }
      cursor += 1;
    }
    stop("done");
  }

  function prev() {
    if (!state.active) return;
    let cursor = state.index - 1;
    while (cursor >= 0) {
      const s = state.steps[cursor];
      if (!s.selector || resolveTarget(s)) {
        renderStep(cursor);
        return;
      }
      cursor -= 1;
    }
  }

  function stop(reason) {
    if (!state.active) return;
    const status = reason === "done" ? "done" : "skipped";
    lsSet(STORAGE_KEY, status);
    const cb = state.options && (status === "done" ? state.options.onComplete : state.options.onSkip);
    const onClose = state.options && state.options.onClose;
    state.active = false;
    unmountShell();
    if (typeof cb === "function") { try { cb(status); } catch (_) { /* ignore */ } }
    if (typeof onClose === "function") { try { onClose(status); } catch (_) { /* ignore */ } }
  }

  function getState() {
    return {
      active: state.active,
      index: state.index,
      total: state.steps.length,
      done: isDone(),
      storageKey: STORAGE_KEY,
    };
  }

  const api = {
    STORAGE_KEY: STORAGE_KEY,
    DEFAULT_STEPS: DEFAULT_STEPS,
    start: start,
    startDefault: startDefault,
    reset: reset,
    stop: stop,
    next: next,
    prev: prev,
    isDone: isDone,
    getState: getState,
  };

  if (typeof window !== "undefined") {
    window.ZhishuTour = api;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof window !== "undefined" ? window : globalThis);
