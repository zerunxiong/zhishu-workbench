// 知枢工作台 Knowledge Studio 前端交互主控（零外部 CDN 依赖，离线可用）
const state = {
  view: "workbench",
  wbFilter: "open_wb",
  wbSearch: "",
  activeRecordId: null,
  activeRecord: null,
  selectedActionKind: "verify",
  feedTier: "curated",
  summary: null,
  settings: null,
};

const PLAT_LABELS = {
  douyin: "抖音",
  bilibili: "B站",
  wechat: "公众号",
  xiaohongshu: "小红书",
  zhihu: "知乎",
  youtube: "YouTube",
  web: "网页",
  local: "本地",
};

const TIER_LABELS = {
  high: "🔥 高密精选",
  medium: "⚡ 15秒速读",
  low: "🗑️ 低密折叠",
  unrated: "⏳ 待AI精炼",
};

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// 轻量安全 Markdown 渲染器
function renderMarkdown(md) {
  if (!md) return "";
  const lines = String(md).split(/\r?\n/);
  let html = "";
  let inList = false;
  for (let raw of lines) {
    let line = esc(raw);
    line = line
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');

    if (/^####\s+(.+)/.test(line)) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h4>${line.replace(/^####\s+/, "")}</h4>`;
    } else if (/^###\s+(.+)/.test(line)) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h3>${line.replace(/^###\s+/, "")}</h3>`;
    } else if (/^##\s+(.+)/.test(line)) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h2>${line.replace(/^##\s+/, "")}</h2>`;
    } else if (/^#\s+(.+)/.test(line)) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h1>${line.replace(/^#\s+/, "")}</h1>`;
    } else if (/^\s*[-*]\s+(.+)/.test(line) || /^\s*\d+\.\s+(.+)/.test(line)) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${line.replace(/^\s*(?:[-*]|\d+\.)\s+/, "")}</li>`;
    } else if (!line.trim()) {
      if (inList) { html += "</ul>"; inList = false; }
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<p>${line}</p>`;
    }
  }
  if (inList) html += "</ul>";
  return html;
}

function toast(msg, isErr = false) {
  const box = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = "toast" + (isErr ? " err" : "");
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => el.remove(), 3600);
}

async function api(path, opts = {}) {
  const init = { headers: { "Content-Type": "application/json" }, ...opts };
  if (init.body && typeof init.body !== "string") {
    init.body = JSON.stringify(init.body);
  }
  const r = await fetch(path, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    throw new Error(data.error || `请求失败 (${r.status})`);
  }
  return data;
}

function fmtSec(sec) {
  if (sec == null) return "00:00";
  const t = Math.max(0, Math.floor(sec));
  const m = Math.floor(t / 60);
  const s = t % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

// ==================== 顶部导航与全局状态轮询 ====================
function switchView(viewName) {
  state.view = viewName;
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === viewName);
  });
  document.querySelectorAll(".view-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `view-${viewName}`);
  });
  if (viewName === "workbench") loadWorkbenchQueue();
  if (viewName === "feed") loadFeed();
  if (viewName === "horizon") loadHorizon();
  if (viewName === "channels") loadChannels();
  if (viewName === "settings") loadSettings();
}

async function pollSummary() {
  try {
    const d = await api("/api/summary");
    state.summary = d;
    const st = d.stats || {};
    document.getElementById("badge-wb").textContent = st.workbench_open ?? 0;
    document.getElementById("badge-total").textContent = st.total_records ?? 0;
    document.getElementById("badge-deliv").textContent = st.deliverables_count ?? 0;
    document.getElementById("st-total").textContent = st.total_records ?? 0;
    document.getElementById("st-steps").textContent = st.steps_open ?? 0;

    const w = d.worker || {};
    const dot = document.getElementById("worker-dot");
    const txt = document.getElementById("worker-text");
    if (w.busy && w.current_task) {
      dot.className = "status-dot busy";
      txt.textContent = w.current_task;
    } else {
      dot.className = "status-dot idle";
      txt.textContent = w.last_sync ? `已同步 (${w.last_sync}) · 静默守候` : "后台静默守候中";
    }

    if (state.view === "channels") {
      const unrated = (st.tiers || {}).unrated || 0;
      document.getElementById("backfill-desc").textContent =
        unrated > 0
          ? `当前共有 ${unrated} 条导入的历史记录尚未经过 AI 脱水打分，可按批精炼升级为速读卡与行动建议。`
          : `太棒了！全部 ${st.total_records} 条馆藏均已完成信息密度评级。`;
      document.getElementById("maint-media-mb").textContent = st.media_mb ?? 0;
      document.getElementById("maint-vault-mb").textContent = st.vault_mb ?? 0;
      document.getElementById("maint-lan-url").textContent = d.lan_url || "";
      const logBox = document.getElementById("server-logs");
      if (logBox) logBox.textContent = (w.recent_logs || []).slice(-35).join("\n") || "暂无运行日志";
    }
  } catch (_) {}
}

// ==================== 视图 1：落地工作台 ====================
async function loadWorkbenchQueue() {
  const params = new URLSearchParams({ limit: "120" });
  if (state.wbFilter === "open_wb") params.set("workbench_state", "open_wb");
  else if (state.wbFilter === "archived") params.set("workbench_state", "archived");
  else if (state.wbFilter === "starred") params.set("starred", "1");
  else if (state.wbFilter === "all_high") params.set("tier", "high");
  if (state.wbSearch) params.set("q", state.wbSearch);

  let d = await api(`/api/records?${params.toString()}`);
  let items = d.items || [];
  // 若推进中队列首次为空，智能兜底展示最值得看的前 25 条精选记录
  if (items.length === 0 && state.wbFilter === "open_wb" && !state.wbSearch) {
    const fallback = await api("/api/records?exclude_low=1&limit=25");
    items = fallback.items || [];
  }

  const listEl = document.getElementById("wb-queue-list");
  if (!items.length) {
    listEl.innerHTML = `<div class="muted-sm" style="padding:18px;text-align:center;">该分类暂无课题卡片</div>`;
    return;
  }

  listEl.innerHTML = items
    .map((r) => {
      const active = r.record_id === state.activeRecordId ? "active" : "";
      const plat = PLAT_LABELS[r.platform] || r.platform;
      return `
      <div class="q-card ${active}" onclick="openRecordInWorkbench('${esc(r.record_id)}')">
        <div class="q-card-top">
          <span><span class="badge plat">${esc(plat)}</span> <span class="badge ${esc(r.density_tier)}">${r.density_score}分</span></span>
          <span>${esc(r.content_type_icon || "")} ${r.starred ? "⭐" : ""}</span>
        </div>
        <div class="q-card-title">${esc(r.title)}</div>
        <div class="q-card-sub">${esc(r.one_liner || r.summary || r.transcript_preview || "")}</div>
      </div>`;
    })
    .join("");

  if (!state.activeRecordId && items[0]) {
    openRecordInWorkbench(items[0].record_id);
  }
}

async function openRecordInWorkbench(recordId, switchTab = false) {
  if (switchTab && state.view !== "workbench") {
    switchView("workbench");
  }
  state.activeRecordId = recordId;
  document.querySelectorAll(".q-card").forEach((el) => {
    el.classList.toggle("active", el.getAttribute("onclick")?.includes(recordId));
  });

  const d = await api(`/api/record?id=${encodeURIComponent(recordId)}`);
  const rec = d.record;
  state.activeRecord = rec;

  document.getElementById("wb-empty").classList.add("hidden");
  document.getElementById("wb-detail").classList.remove("hidden");

  const plat = PLAT_LABELS[rec.platform] || rec.platform;
  const tierLbl = TIER_LABELS[rec.density_tier] || rec.density_tier;
  document.getElementById("wb-badges").innerHTML = `
    <span class="badge plat">${esc(plat)}</span>
    <span class="badge ${esc(rec.density_tier)}">${esc(tierLbl)} · ${rec.density_score}分</span>
    <span class="badge ctype">${esc(rec.content_type_icon)} ${esc(rec.content_type_label)}</span>
    ${rec.horizon_dim === "breadth" ? '<span class="badge breadth">🌍 跨界拓宽</span>' : '<span class="badge plat">🎯 纵向深耕</span>'}
    ${rec.category ? `<span class="badge plat">${esc(rec.category)}</span>` : ""}
  `;

  document.getElementById("btn-wb-star").textContent = rec.starred ? "⭐ 已星标" : "☆ 星标";
  document.getElementById("sel-wb-state").value = rec.workbench_state || "none";
  document.getElementById("wb-title").textContent = rec.title || rec.record_id;

  const linkHtml = rec.source_url && rec.source_url.startsWith("http")
    ? `<a href="${esc(rec.source_url)}" target="_blank" rel="noopener">🔗 打开原内容链接</a>`
    : "";
  document.getElementById("wb-meta").innerHTML = `
    <span>作者：${esc(rec.author || "未知")}</span>
    ${rec.duration_sec ? `<span>时长：${fmtSec(rec.duration_sec)}</span>` : ""}
    <span>字稿：${rec.transcript_chars || 0} 字 (${esc(rec.text_source || "asr")})</span>
    ${linkHtml}
  `;

  const olBox = document.getElementById("wb-oneliner-box");
  if (rec.one_liner) {
    olBox.classList.remove("hidden");
    document.getElementById("wb-oneliner").textContent = rec.one_liner;
  } else if (rec.density_tier === "unrated") {
    olBox.classList.remove("hidden");
    document.getElementById("wb-oneliner").textContent = "该条为导入的存量字稿，点击右上角「✨ 重新脱水」即可生成一句话核心结论与定制行动建议。";
  } else {
    olBox.classList.add("hidden");
  }

  document.getElementById("wb-summary").textContent =
    rec.summary || (rec.transcript ? rec.transcript.slice(0, 260) + "…" : "暂无摘要");

  const kpEl = document.getElementById("wb-keypoints");
  kpEl.innerHTML = (rec.key_points || []).map((p) => `<li>${esc(p)}</li>`).join("");

  const note = (rec.extra || {}).note || {};
  const chips = [];
  (rec.tags || []).forEach((t) => chips.push(`<span class="chip">#${esc(t)}</span>`));
  (note.tools || []).forEach((t) => chips.push(`<span class="chip tool">🧰 ${esc(t.name)}：${esc(t.use || "")}</span>`));
  (note.concepts || []).forEach((c) => chips.push(`<span class="chip">💡 ${esc(c.term)}：${esc(c.explain || "")}</span>`));
  document.getElementById("wb-extra-meta").innerHTML = chips.join("");

  renderSteps(d.steps || []);
  renderRelatedKb(d.related_kb || []);
  renderTranscript(rec);
  renderSuggestedActions(rec);
  renderDeliverables(d.deliverables || []);
  renderChatHistory(d.discussions || []);
}

function renderSteps(steps) {
  const doneCnt = steps.filter((s) => s.status === "done").length;
  document.getElementById("wb-steps-progress").textContent = `${doneCnt}/${steps.length} 已完成`;
  const box = document.getElementById("wb-steps-list");
  if (!steps.length) {
    box.innerHTML = `<div class="muted-sm">暂无步骤——可点击右侧「🛠️ 拆解SOP」让 AI 自动拆解，或在下方手动添加。</div>`;
    return;
  }
  box.innerHTML = steps
    .map(
      (s) => `
    <div class="step-row ${s.status === "done" ? "done" : ""}">
      <input type="checkbox" ${s.status === "done" ? "checked" : ""} onchange="toggleStep(${s.id}, this.checked)" />
      <div class="step-txt">${esc(s.title)}${s.detail ? ` <span class="muted-sm">(${esc(s.detail)})</span>` : ""}</div>
      <button class="step-del" onclick="deleteStep(${s.id})" title="删除步骤">✕</button>
    </div>`
    )
    .join("");
}

function renderRelatedKb(items) {
  const card = document.getElementById("wb-related-card");
  if (!items.length) {
    card.classList.add("hidden");
    return;
  }
  card.classList.remove("hidden");
  document.getElementById("wb-related-list").innerHTML = items
    .map(
      (r) => `
    <div class="rel-item" onclick="openRecordInWorkbench('${esc(r.record_id)}')">
      <span><strong>[${esc(PLAT_LABELS[r.platform] || r.platform)}]</strong> ${esc(r.title)}</span>
      <span class="muted-sm">查看 →</span>
    </div>`
    )
    .join("");
}

function renderTranscript(rec, filterKw = "") {
  document.getElementById("wb-chars").textContent = rec.transcript_chars || (rec.transcript || "").length;
  const body = document.getElementById("wb-transcript");
  const kw = (filterKw || "").trim().toLowerCase();
  if (rec.segments && rec.segments.length) {
    const filtered = kw
      ? rec.segments.filter((s) => (s.text || "").toLowerCase().includes(kw))
      : rec.segments;
    body.innerHTML = filtered
      .map((s) => `<div class="seg-line"><span class="seg-ts">${fmtSec(s.start)}</span>${esc(s.text)}</div>`)
      .join("");
  } else {
    body.textContent = rec.transcript || "暂无原文字稿";
  }
}

function renderSuggestedActions(rec) {
  document.getElementById("wb-type-hint").textContent =
    `${rec.content_type_icon} 已识别为「${rec.content_type_label}」，为你定制以下落地动作：`;
  const acts = rec.suggested_actions || [];
  const box = document.getElementById("wb-suggested-actions");
  box.innerHTML = acts
    .map(
      (a, idx) => `
    <button class="sug-act-btn" onclick="runSuggestedAction(${idx})">
      <div class="sug-act-title">▶ ${esc(a.label)}</div>
      <div class="sug-act-desc">${esc(a.prompt || "")}</div>
    </button>`
    )
    .join("");
}

function renderDeliverables(items) {
  document.getElementById("wb-deliv-count").textContent = `${items.length} 份`;
  const box = document.getElementById("wb-deliverables");
  if (!items.length) {
    box.innerHTML = `<div class="muted-sm" style="padding:16px;text-align:center;background:#fff;border-radius:8px;border:1px dashed #cbd5e1;">点击上方任一行动建议，AI 将联网查证或拆解步骤，在此生成可永久保存的落地报告。</div>`;
    return;
  }
  box.innerHTML = items
    .map(
      (d) => `
    <div class="deliv-card">
      <div class="deliv-head">
        <span class="deliv-title">📑 ${esc(d.title)}</span>
        ${d.md_path ? `<button class="btn-ghost btn-xs" onclick="openLocalPath('${esc(d.md_path.replace(/\\/g, "\\\\"))}')">打开文件</button>` : ""}
      </div>
      <div class="md-render">${renderMarkdown(d.markdown)}</div>
    </div>`
    )
    .join("");
}

function renderChatHistory(items) {
  const box = document.getElementById("wb-chat-list");
  if (!items.length) {
    box.innerHTML = `<div class="muted-sm" style="text-align:center;padding:24px;">点选上方快捷思辨问题，或输入你的疑问开始深度探讨。</div>`;
    return;
  }
  box.innerHTML = items
    .map((m) => {
      if (m.role === "user") {
        return `<div class="msg-bubble user">${esc(m.content)}</div>`;
      }
      const firstLine = m.content.split(/\r?\n/).find((l) => l.trim().length > 4) || m.content.slice(0, 40);
      const cleanStep = firstLine.replace(/^[#*\-\d.\s]+/, "").slice(0, 50);
      return `
      <div class="msg-bubble assistant">
        <div class="md-render">${renderMarkdown(m.content)}</div>
        <div class="msg-foot">
          <button class="btn-ghost btn-xs" onclick="promoteTextToStep('${esc(cleanStep)}')">📌 转为待办步骤</button>
        </div>
      </div>`;
    })
    .join("");
  box.scrollTop = box.scrollHeight;
}

async function runSuggestedAction(idx) {
  if (!state.activeRecord) return;
  const act = (state.activeRecord.suggested_actions || [])[idx];
  if (!act) return;
  await executeWorkbenchAction(act.kind, act.prompt);
}

async function executeWorkbenchAction(kind, promptText) {
  if (!state.activeRecordId) return toast("请先选择一条记录", true);
  const btn = document.getElementById("btn-run-action");
  btn.disabled = true;
  const origTxt = btn.textContent;
  btn.textContent = "AI 正在执行…";
  toast("已派发任务，AI 正在检索核实并撰写成果…");
  try {
    const res = await api("/api/workbench/execute", {
      method: "POST",
      body: { record_id: state.activeRecordId, action_kind: kind, prompt: promptText || "" },
    });
    toast(`✅ 已产出《${res.deliverable.title}》` + (res.added_steps_count ? `，并新增 ${res.added_steps_count} 条执行步骤` : ""));
    await openRecordInWorkbench(state.activeRecordId);
    pollSummary();
  } catch (e) {
    toast(e.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = origTxt;
  }
}

async function toggleStep(stepId, done) {
  await api("/api/steps/toggle", { method: "POST", body: { step_id: stepId, done } });
  const d = await api(`/api/steps?record_id=${encodeURIComponent(state.activeRecordId)}`);
  renderSteps(d.items || []);
  pollSummary();
}

async function deleteStep(stepId) {
  await api("/api/steps/delete", { method: "POST", body: { step_id: stepId } });
  const d = await api(`/api/steps?record_id=${encodeURIComponent(state.activeRecordId)}`);
  renderSteps(d.items || []);
  pollSummary();
}

async function promoteTextToStep(title) {
  if (!state.activeRecordId) return;
  await api("/api/steps/add", {
    method: "POST",
    body: { record_id: state.activeRecordId, title, detail: "从思辨对话提炼" },
  });
  toast("✅ 已加入左侧落地执行步骤清单");
  const d = await api(`/api/steps?record_id=${encodeURIComponent(state.activeRecordId)}`);
  renderSteps(d.items || []);
  pollSummary();
}

// ==================== 视图 2：脱水收件流 ====================
async function loadFeed() {
  const params = new URLSearchParams({ limit: "120" });
  if (state.feedTier === "curated") params.set("exclude_low", "1");
  else params.set("tier", state.feedTier);

  const plat = document.getElementById("flt-platform").value;
  const ctype = document.getElementById("flt-ctype").value;
  const hdim = document.getElementById("flt-horizon").value;
  const q = document.getElementById("flt-q").value.trim();

  if (plat !== "all") params.set("platform", plat);
  if (ctype !== "all") params.set("content_type", ctype);
  if (hdim !== "all") params.set("horizon_dim", hdim);
  if (q) params.set("q", q);

  const d = await api(`/api/records?${params.toString()}`);
  const grid = document.getElementById("feed-grid");
  const items = d.items || [];
  if (!items.length) {
    grid.innerHTML = `<div class="muted-sm" style="grid-column:1/-1;text-align:center;padding:48px;">没有匹配的记录，试试切换筛选条件或在上方粘贴新链接。</div>`;
    return;
  }

  grid.innerHTML = items
    .map((r) => {
      const platLbl = PLAT_LABELS[r.platform] || r.platform;
      const tierLbl = TIER_LABELS[r.density_tier] || r.density_tier;
      const pts = (r.key_points || []).slice(0, 3);
      const bodyPreview = r.one_liner
        ? `<div class="fc-oneliner">${esc(r.one_liner)}</div>`
        : r.noise_reason
        ? `<div class="muted-sm">折叠原因：${esc(r.noise_reason)}</div>`
        : `<div class="muted-sm">${esc(r.summary || r.transcript_preview || "")}</div>`;

      return `
      <div class="feed-card ${r.density_tier === "low" ? "low-card" : ""}">
        <div class="fc-head">
          <div>
            <span class="badge plat">${esc(platLbl)}</span>
            <span class="badge ${esc(r.density_tier)}">${esc(tierLbl)} · ${r.density_score}</span>
            <span class="badge ctype">${esc(r.content_type_icon)} ${esc(r.content_type_label)}</span>
          </div>
          ${r.horizon_dim === "breadth" ? '<span class="badge breadth">跨界</span>' : ""}
        </div>
        <div class="fc-title" onclick="openRecordInWorkbench('${esc(r.record_id)}', true)">${esc(r.title)}</div>
        ${bodyPreview}
        ${pts.length ? `<ul class="fc-points">${pts.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}
        <div class="fc-foot">
          <span>${esc(r.author || "")} · ${r.transcript_chars || 0}字</span>
          <div class="btn-row">
            ${r.density_tier === "unrated" ? `<button class="btn-ghost btn-xs" onclick="rehydrateSingle('${esc(r.record_id)}')">✨ AI脱水</button>` : ""}
            <button class="btn-secondary btn-xs" onclick="sendToWorkbench('${esc(r.record_id)}')">🛠️ 送入工作台</button>
          </div>
        </div>
      </div>`;
    })
    .join("");
}

async function sendToWorkbench(recordId) {
  await api("/api/record/state", {
    method: "POST",
    body: { record_id: recordId, workbench_state: "inbox" },
  });
  toast("已加入落地工作台队列");
  openRecordInWorkbench(recordId, true);
  pollSummary();
}

async function rehydrateSingle(recordId) {
  toast("正在调用大模型对该条内容脱水评分…");
  try {
    await api("/api/record/rehydrate", { method: "POST", body: { record_id: recordId } });
    toast("✅ 脱水精炼完成");
    loadFeed();
    pollSummary();
  } catch (e) {
    toast(e.message, true);
  }
}

// ==================== 视图 3：深度与宽度 ====================
async function loadHorizon() {
  const d = await api("/api/topics");
  const clBox = document.getElementById("topic-clusters");
  const clusters = d.clusters || [];
  clBox.innerHTML = clusters.length
    ? clusters
        .map(
          (c, i) => `
      <div class="cluster-card">
        <div class="cluster-head">
          <span class="cluster-name">${esc(c.name)}</span>
          <span class="badge high">${c.count} 篇 · 均分 ${c.avg_density}</span>
        </div>
        <div class="cluster-samples">${(c.sample_titles || []).map((t) => `· ${esc(t)}`).join("<br/>")}</div>
        <div class="btn-row">
          <button class="btn-primary btn-xs" onclick='synthesizeCluster(${JSON.stringify(c.record_ids)}, ${JSON.stringify(c.name)})'>🧩 跨篇合成专题报告</button>
        </div>
      </div>`
        )
        .join("")
    : `<div class="muted-sm">积累更多分类标签后将自动浮现专题簇。</div>`;

  const gemBox = document.getElementById("breadth-gems");
  const gems = d.breadth_gems || [];
  gemBox.innerHTML = gems.length
    ? gems
        .slice(0, 12)
        .map(
          (g) => `
      <div class="gem-card">
        <div class="fc-head">
          <span class="badge breadth">🌍 跨界高密 · ${g.density_score}分</span>
          <span class="badge plat">${esc(PLAT_LABELS[g.platform] || g.platform)}</span>
        </div>
        <div class="fc-title" style="margin-top:5px;" onclick="openRecordInWorkbench('${esc(g.record_id)}', true)">${esc(g.title)}</div>
        <div class="muted-sm" style="margin-top:4px;">${esc(g.one_liner || g.summary || g.transcript_preview || "")}</div>
      </div>`
        )
        .join("")
    : `<div class="muted-sm">暂无跨界高密卡片</div>`;

  const repBox = document.getElementById("synth-reports");
  const reps = d.synthesized_reports || [];
  repBox.innerHTML = reps.length
    ? reps
        .map(
          (r) => `
      <div class="deliv-card">
        <div class="deliv-head">
          <span class="deliv-title">📘 ${esc(r.title)}</span>
          ${r.md_path ? `<button class="btn-ghost btn-xs" onclick="openLocalPath('${esc(r.md_path.replace(/\\/g, "\\\\"))}')">本地文件</button>` : ""}
        </div>
        <div class="md-render">${renderMarkdown(r.markdown)}</div>
      </div>`
        )
        .join("")
    : `<div class="muted-sm" style="padding:24px;background:#fff;border-radius:9px;border:1px dashed #cbd5e1;">点击左侧任一专题的「跨篇合成专题报告」，或右上角「生成近期盘点简报」，成果将展示在此并同步落盘到 vault/topics 目录。</div>`;
}

async function synthesizeCluster(recordIds, topicName) {
  if (!recordIds || !recordIds.length) return;
  toast(`正在围绕「${topicName}」跨篇比对合成深度专题…`);
  try {
    await api("/api/workbench/execute", {
      method: "POST",
      body: {
        record_id: recordIds[0],
        extra_record_ids: recordIds.slice(1),
        action_kind: "synthesize",
        prompt: `围绕主题「${topicName}」整合多篇共识、分歧与落地框架`,
      },
    });
    toast(`✅ 专题《${topicName}》合成完毕！`);
    loadHorizon();
    pollSummary();
  } catch (e) {
    toast(e.message, true);
  }
}

// ==================== 视图 4：渠道与管家 ====================
async function loadChannels() {
  await pollSummary();
  const d = await api("/api/channels");
  const grid = document.getElementById("channels-grid");
  grid.innerHTML = (d.channels || [])
    .map((ch) => {
      const st = ch.health?.state || "ready";
      const msg = ch.health?.message || "就绪";
      return `
      <div class="ch-card">
        <div class="ch-head">
          <span class="ch-title"><span class="light ${esc(st)}"></span>${esc(ch.title)}</span>
          <label class="chk-row" style="font-size:12px;">
            <input type="checkbox" ${ch.enabled ? "checked" : ""} onchange="toggleChannel('${esc(ch.setting_key)}', this.checked)" />
            自动
          </label>
        </div>
        <div class="muted-sm">${esc(ch.desc)}</div>
        <div class="muted-sm" style="color:#334155;background:#f8fafc;padding:5px 8px;border-radius:5px;">状态：${esc(msg)}</div>
        <div class="btn-row" style="margin-top:auto;padding-top:4px;">
          <button class="btn-secondary btn-xs" onclick="syncSingleLane('${esc(ch.key)}')">立即同步此渠道</button>
        </div>
      </div>`;
    })
    .join("");

  const jb = await api("/api/jobs");
  const jbox = document.getElementById("jobs-list");
  jbox.innerHTML =
    (jb.items || [])
      .map(
        (j) => `
      <div class="job-row">
        <span><b>#${j.id}</b> [${esc(j.kind)}]</span>
        <span class="badge ${j.status === "done" ? "high" : j.status === "failed" ? "low" : "unrated"}">${esc(j.status)}</span>
      </div>`
      )
      .join("") || '<div class="muted-sm">暂无后台队列任务</div>';
}

async function toggleChannel(settingKey, enabled) {
  await api("/api/settings", { method: "POST", body: { channels: { [settingKey]: enabled } } });
  toast("渠道自动同步开关已更新");
}

async function syncSingleLane(lane) {
  await api("/api/channels/sync", { method: "POST", body: { lane, interactive: false } });
  toast(`已将渠道 ${lane} 加入同步队列`);
  setTimeout(loadChannels, 1200);
}

async function triggerBackfill(limit) {
  await api("/api/maintenance/backfill", { method: "POST", body: { limit } });
  toast(`已排入后台队列：批量 AI 脱水精炼 ${limit} 条存量记录`);
  pollSummary();
}

// ==================== 视图 5：偏好与模型设置 ====================
async function loadSettings() {
  const s = await api("/api/settings");
  state.settings = s;
  document.getElementById("set-focus-topics").value = s.focus_topics || "";
  document.getElementById("set-auto-dehydrate").checked = !!s.auto_dehydrate;
  document.getElementById("set-auto-workbench").checked = !!s.auto_workbench;
  document.getElementById("set-breadth-mode").checked = !!s.breadth_mode;
  document.getElementById("set-auto-clean").checked = !!s.auto_clean_media;
  document.getElementById("set-llm-provider").value = s.llm_provider || "openai_compat";
  document.getElementById("set-llm-base").value = s.llm_base_url || "";
  document.getElementById("set-llm-model").value = s.llm_model || "";
  document.getElementById("set-key-hint").textContent = s.llm_api_key_masked || "未配置";
  document.getElementById("set-llm-key").value = "";
  document.getElementById("set-whisper").value = s.whisper_model || "medium";
  document.getElementById("set-poll-min").value = s.poll_minutes ?? 30;
  document.getElementById("set-max-min").value = s.max_minutes ?? 35;
  document.getElementById("set-rss-feeds").value = ((s.channels || {}).rss_feeds || []).join("\n");
  document.getElementById("set-bili-cookie").value = s.bilibili_cookie || "";
  document.getElementById("set-xhs-cookie").value = s.xiaohongshu_cookie || "";
  document.getElementById("set-zhihu-cookie").value = s.zhihu_cookie || "";
}

async function saveSettings() {
  const feeds = document
    .getElementById("set-rss-feeds")
    .value.split(/\r?\n/)
    .map((x) => x.trim())
    .filter(Boolean);
  const patch = {
    focus_topics: document.getElementById("set-focus-topics").value.trim(),
    auto_dehydrate: document.getElementById("set-auto-dehydrate").checked,
    auto_workbench: document.getElementById("set-auto-workbench").checked,
    breadth_mode: document.getElementById("set-breadth-mode").checked,
    auto_clean_media: document.getElementById("set-auto-clean").checked,
    llm_provider: document.getElementById("set-llm-provider").value,
    llm_base_url: document.getElementById("set-llm-base").value.trim(),
    llm_model: document.getElementById("set-llm-model").value.trim(),
    llm_api_key: document.getElementById("set-llm-key").value.trim(),
    whisper_model: document.getElementById("set-whisper").value,
    poll_minutes: Number(document.getElementById("set-poll-min").value || 0),
    max_minutes: Number(document.getElementById("set-max-min").value || 35),
    bilibili_cookie: document.getElementById("set-bili-cookie").value.trim(),
    xiaohongshu_cookie: document.getElementById("set-xhs-cookie").value.trim(),
    zhihu_cookie: document.getElementById("set-zhihu-cookie").value.trim(),
    channels: { rss_feeds: feeds },
  };
  await api("/api/settings", { method: "POST", body: patch });
  toast("✅ 设置已保存生效");
  loadSettings();
}

// ==================== 本地文件上传与打开本地路径 ====================
async function uploadFiles(fileList) {
  for (const file of fileList) {
    toast(`正在上传并排入脱水队列：${file.name}…`);
    const buf = await file.arrayBuffer();
    let binary = "";
    const bytes = new Uint8Array(buf);
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    const b64 = btoa(binary);
    await api("/api/upload", {
      method: "POST",
      body: { filename: file.name, data_base64: b64 },
    });
    toast(`✅ 已加入后台脱水处理：${file.name}`);
  }
  pollSummary();
}

async function openLocalPath(p) {
  try {
    await api("/api/open_local", { method: "POST", body: { path: p } });
  } catch (e) {
    toast(e.message, true);
  }
}

// ==================== 事件绑定初始化 ====================
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  // 工作台队列切换
  document.querySelectorAll("#wb-filter-tabs .seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#wb-filter-tabs .seg-btn").forEach((x) => x.classList.remove("active"));
      btn.classList.add("active");
      state.wbFilter = btn.dataset.wb;
      loadWorkbenchQueue();
    });
  });
  document.getElementById("wb-search").addEventListener("input", (e) => {
    state.wbSearch = e.target.value.trim();
    loadWorkbenchQueue();
  });

  // 工作台详情顶栏动作
  document.getElementById("btn-wb-star").addEventListener("click", async () => {
    if (!state.activeRecordId) return;
    const r = await api("/api/record/star", { method: "POST", body: { record_id: state.activeRecordId } });
    document.getElementById("btn-wb-star").textContent = r.starred ? "⭐ 已星标" : "☆ 星标";
    loadWorkbenchQueue();
  });

  document.getElementById("btn-wb-rehydrate").addEventListener("click", async () => {
    if (!state.activeRecordId) return;
    toast("正在调用大模型重新脱水并定制行动建议…");
    try {
      await api("/api/record/rehydrate", { method: "POST", body: { record_id: state.activeRecordId } });
      toast("✅ 已完成深度脱水更新");
      await openRecordInWorkbench(state.activeRecordId);
      loadWorkbenchQueue();
    } catch (e) {
      toast(e.message, true);
    }
  });

  document.getElementById("btn-wb-open-md").addEventListener("click", () => {
    if (state.activeRecord?.md_path) openLocalPath(state.activeRecord.md_path);
  });

  document.getElementById("sel-wb-state").addEventListener("change", async (e) => {
    if (!state.activeRecordId) return;
    await api("/api/record/state", {
      method: "POST",
      body: { record_id: state.activeRecordId, workbench_state: e.target.value },
    });
    toast("工作台状态已更新");
    loadWorkbenchQueue();
    pollSummary();
  });

  // 添加步骤
  const addStepFn = async () => {
    const inp = document.getElementById("inp-new-step");
    const title = inp.value.trim();
    if (!title || !state.activeRecordId) return;
    inp.value = "";
    const res = await api("/api/steps/add", {
      method: "POST",
      body: { record_id: state.activeRecordId, title },
    });
    renderSteps(res.steps || []);
    pollSummary();
  };
  document.getElementById("btn-add-step").addEventListener("click", addStepFn);
  document.getElementById("inp-new-step").addEventListener("keydown", (e) => {
    if (e.key === "Enter") addStepFn();
  });

  document.getElementById("inp-trans-filter").addEventListener("input", (e) => {
    if (state.activeRecord) renderTranscript(state.activeRecord, e.target.value);
  });

  // 右侧工作台子标签页
  document.querySelectorAll(".studio-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".studio-tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".studio-pane").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById(`spane-${tab.dataset.stab}`).classList.add("active");
    });
  });

  document.querySelectorAll(".pill-btn").forEach((b) => {
    b.addEventListener("click", () => {
      document.querySelectorAll(".pill-btn").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      state.selectedActionKind = b.dataset.akind;
    });
  });

  document.getElementById("btn-run-action").addEventListener("click", () => {
    const p = document.getElementById("inp-action-prompt").value.trim();
    executeWorkbenchAction(state.selectedActionKind, p);
  });

  // 聊天与思辨
  const sendChatFn = async (overrideMsg = null) => {
    if (!state.activeRecordId) return toast("请先在左侧选择一条课题记录", true);
    const inp = document.getElementById("inp-chat-msg");
    const msg = overrideMsg ?? inp.value.trim();
    if (!msg) return;
    if (!overrideMsg) inp.value = "";
    const btn = document.getElementById("btn-send-chat");
    btn.disabled = true;
    try {
      const res = await api("/api/workbench/chat", {
        method: "POST",
        body: {
          record_id: state.activeRecordId,
          message: msg,
          with_web: document.getElementById("chk-chat-web").checked,
        },
      });
      renderChatHistory(res.history || []);
    } catch (e) {
      toast(e.message, true);
    } finally {
      btn.disabled = false;
    }
  };
  document.getElementById("btn-send-chat").addEventListener("click", () => sendChatFn());
  document.getElementById("inp-chat-msg").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) sendChatFn();
  });
  document.querySelectorAll(".starter-chip").forEach((chip) => {
    chip.addEventListener("click", () => sendChatFn(chip.dataset.q));
  });

  // 脱水流投递与过滤
  document.querySelectorAll("#feed-tier-tabs .tier-tab").forEach((t) => {
    t.addEventListener("click", () => {
      document.querySelectorAll("#feed-tier-tabs .tier-tab").forEach((x) => x.classList.remove("active"));
      t.classList.add("active");
      state.feedTier = t.dataset.tier;
      loadFeed();
    });
  });
  ["flt-platform", "flt-ctype", "flt-horizon"].forEach((id) => {
    document.getElementById(id).addEventListener("change", loadFeed);
  });
  let searchTimer = null;
  document.getElementById("flt-q").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(loadFeed, 260);
  });

  const quickIngestFn = async () => {
    const inp = document.getElementById("inp-quick-url");
    const val = inp.value.trim();
    if (!val) return toast("请先粘贴链接或分享口令", true);
    inp.value = "";
    await api("/api/ingest", { method: "POST", body: { input: val, source: "feed_bar" } });
    toast("✅ 已加入后台脱水队列，处理完成后自动出现在列表");
    pollSummary();
  };
  document.getElementById("btn-quick-ingest").addEventListener("click", quickIngestFn);
  document.getElementById("inp-quick-url").addEventListener("keydown", (e) => {
    if (e.key === "Enter") quickIngestFn();
  });
  document.getElementById("inp-quick-file").addEventListener("change", (e) => {
    if (e.target.files?.length) uploadFiles(e.target.files);
  });
  document.getElementById("btn-feed-sync").addEventListener("click", async () => {
    await api("/api/channels/sync", { method: "POST", body: {} });
    toast("🔄 已触发全部开启收藏夹后台静默同步");
    pollSummary();
  });

  // 深度与宽度简报
  document.getElementById("btn-gen-digest").addEventListener("click", async () => {
    toast("正在梳理近期收藏生成《认知深度与视野宽度简报》…");
    try {
      await api("/api/topics/digest", { method: "POST", body: {} });
      toast("✅ 周期认知简报已生成！");
      loadHorizon();
    } catch (e) {
      toast(e.message, true);
    }
  });

  // 渠道与管家按钮
  document.getElementById("btn-sync-all").addEventListener("click", async () => {
    await api("/api/channels/sync", { method: "POST", body: {} });
    toast("🔄 已开始后台同步所有开启渠道");
    setTimeout(loadChannels, 1000);
  });
  document.getElementById("btn-login-douyin").addEventListener("click", async () => {
    const r = await api("/api/channels/login", { method: "POST", body: { platform: "douyin" } });
    toast(r.message);
  });
  document.getElementById("btn-login-bili").addEventListener("click", async () => {
    const r = await api("/api/channels/login", { method: "POST", body: { platform: "bilibili" } });
    toast(r.message);
  });
  document.getElementById("btn-purge-media").addEventListener("click", async () => {
    const r = await api("/api/maintenance/purge_media", { method: "POST", body: { keep_days: 0 } });
    toast(`🧹 已清理 ${r.deleted_files} 个临时缓存文件，释放 ${r.freed_mb} MB`);
    loadChannels();
  });
  document.getElementById("btn-open-vault").addEventListener("click", () => {
    if (state.summary?.vault_dir) openLocalPath(state.summary.vault_dir);
  });
  document.getElementById("btn-backup-db").addEventListener("click", async () => {
    const r = await api("/api/maintenance/backup", { method: "POST", body: {} });
    toast(`💾 备份成功：${r.backup_path}`);
  });
  document.getElementById("btn-retry-jobs").addEventListener("click", async () => {
    const r = await api("/api/jobs/retry", { method: "POST", body: {} });
    toast(`已重新排队 ${r.retried} 个失败任务`);
    loadChannels();
  });

  document.getElementById("btn-save-settings").addEventListener("click", saveSettings);

  // 投递模态框
  const modal = document.getElementById("capture-modal");
  const closeCap = () => modal.classList.add("hidden");
  document.getElementById("btn-open-capture").addEventListener("click", () => {
    modal.classList.remove("hidden");
    document.getElementById("modal-capture-text").focus();
  });
  document.getElementById("btn-close-capture").addEventListener("click", closeCap);
  document.getElementById("btn-cancel-capture").addEventListener("click", closeCap);
  document.getElementById("btn-submit-capture").addEventListener("click", async () => {
    const txt = document.getElementById("modal-capture-text").value.trim();
    if (!txt) return toast("请粘贴至少一条链接或分享口令", true);
    const force = document.getElementById("modal-force").checked;
    await api("/api/ingest", { method: "POST", body: { input: txt, force, source: "modal" } });
    document.getElementById("modal-capture-text").value = "";
    closeCap();
    toast("✅ 已送入脱水队列，后台正在处理");
    pollSummary();
  });

  // 全局拖拽上传文件支持
  const overlay = document.getElementById("drop-overlay");
  let dragDepth = 0;
  window.addEventListener("dragenter", (e) => {
    if (e.dataTransfer?.types?.includes("Files")) {
      dragDepth++;
      overlay.classList.remove("hidden");
    }
  });
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("dragleave", () => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) overlay.classList.add("hidden");
  });
  window.addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    overlay.classList.add("hidden");
    if (e.dataTransfer?.files?.length) {
      uploadFiles(e.dataTransfer.files);
    }
  });

  // 初次加载
  pollSummary();
  loadWorkbenchQueue();
  setInterval(pollSummary, 3500);
});
