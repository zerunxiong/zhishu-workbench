// 知枢工作台 v2 · 温润书房风交互主控（今日简报 / 三列看板 / 两态 5:5 交付画布 / 词汇子库隔离）
const state = {
  view: "briefing",
  prevView: "briefing",
  splitOpen: false,
  canvasMode: "canvas", // canvas | chat
  selectedActionKind: "verify",
  activeRecordId: null,
  activeRecord: null,
  activeDeliverables: [],
  activeDeliverableIdx: 0,
  archiveMode: "curated",
  noiseExpanded: false,
  summary: null,
};

const PLAT = {
  douyin: "抖音", bilibili: "B站", wechat: "公众号", xiaohongshu: "小红书",
  zhihu: "知乎", youtube: "YouTube", web: "网页", local: "本地",
};

const TIER = {
  high: "高密精选", medium: "15秒速读", low: "低密折叠", unrated: "待AI精炼",
};

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function svg(id, cls = "ic ic-sm") {
  return `<svg class="${cls}"><use href="#${id}"/></svg>`;
}

function fmtSec(sec) {
  if (sec == null) return "00:00";
  const t = Math.max(0, Math.floor(sec));
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
}

function renderMarkdown(md) {
  if (!md) return "";
  const lines = String(md).split(/\r?\n/);
  let html = "";
  let inList = false;
  for (const raw of lines) {
    let line = esc(raw)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    if (/^####\s+/.test(line)) { if (inList) { html += "</ul>"; inList = false; } html += `<h4>${line.replace(/^####\s+/, "")}</h4>`; }
    else if (/^###\s+/.test(line)) { if (inList) { html += "</ul>"; inList = false; } html += `<h3>${line.replace(/^###\s+/, "")}</h3>`; }
    else if (/^##\s+/.test(line)) { if (inList) { html += "</ul>"; inList = false; } html += `<h2>${line.replace(/^##\s+/, "")}</h2>`; }
    else if (/^#\s+/.test(line)) { if (inList) { html += "</ul>"; inList = false; } html += `<h1>${line.replace(/^#\s+/, "")}</h1>`; }
    else if (/^\s*[-*]\s+/.test(line) || /^\s*\d+\.\s+/.test(line)) {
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
  setTimeout(() => el.remove(), 3400);
}

async function api(path, opts = {}) {
  const init = { headers: { "Content-Type": "application/json" }, ...opts };
  if (init.body && typeof init.body !== "string") init.body = JSON.stringify(init.body);
  const r = await fetch(path, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `请求失败 (${r.status})`);
  return data;
}

// ==================== 主题与导航 ====================
function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem("khub_theme", theme);
  const isDark = theme === "dark";
  document.getElementById("theme-icon").innerHTML = `<use href="#${isDark ? "i-sun" : "i-moon"}"/>`;
  document.getElementById("theme-label").textContent = isDark ? "日间" : "夜间";
}

function switchView(viewName) {
  if (state.view !== "studio") state.prevView = state.view;
  state.view = viewName;
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === viewName);
  });
  document.querySelectorAll(".view-panel").forEach((p) => {
    p.classList.toggle("active", p.id === `view-${viewName}`);
  });
  if (viewName === "briefing") loadBriefing();
  if (viewName === "kanban") loadKanban();
  if (viewName === "archive") loadArchive();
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
    document.getElementById("badge-main").textContent = st.main_records ?? st.total_records ?? 0;
    const vc = document.getElementById("arc-vocab-cnt");
    if (vc) vc.textContent = st.vocab_records ?? 0;

    const w = d.worker || {};
    const dot = document.getElementById("worker-dot");
    const txt = document.getElementById("worker-text");
    if (w.busy && w.current_task) {
      dot.className = "status-dot busy";
      txt.textContent = w.current_task;
    } else {
      dot.className = "status-dot idle";
      txt.textContent = w.last_sync ? `已同步 ${w.last_sync}` : "后台静默守候";
    }

    if (state.view === "channels") {
      document.getElementById("ch-backfill-desc").textContent =
        st.unrated_main > 0
          ? `综合馆藏中还有 ${st.unrated_main} 条历史记录尚未经过大模型脱水评分，可按批升级为 15 秒速读卡。`
          : `综合馆藏已全部完成脱水评级。`;
      document.getElementById("m-media-mb").textContent = st.media_mb ?? 0;
      document.getElementById("m-vault-mb").textContent = st.vault_mb ?? 0;
      document.getElementById("m-lan-url").textContent = d.lan_url || "";
      document.getElementById("ch-logs").textContent = (w.recent_logs || []).slice(-30).join("\n") || "暂无运行日志";
    }
  } catch (_) {}
}

// ==================== 15 秒速读卡渲染器（简报与馆藏共用） ====================
function renderSkimCard(r, showReadBtn = true) {
  const plat = PLAT[r.platform] || r.platform;
  const tierLbl = TIER[r.density_tier] || r.density_tier;
  const pts = (r.key_points || []).slice(0, 3);
  const bodyBlock = r.one_liner
    ? `<div class="skim-oneliner">${esc(r.one_liner)}</div>`
    : r.noise_reason
    ? `<div class="muted-sm">折叠说明：${esc(r.noise_reason)}</div>`
    : `<div class="muted-sm">${esc(r.summary || r.transcript_preview || "")}</div>`;

  const isRead = !!(r.extra && r.extra._is_read);
  return `
    <article class="skim-card" style="${isRead ? "opacity:0.72;" : ""}">
      <div class="skim-head">
        <div class="skim-badges">
          <span class="badge plat">${esc(plat)}</span>
          <span class="badge ${esc(r.density_tier)}">${esc(tierLbl)} · ${r.density_score}</span>
          <span class="badge ctype">${esc(r.content_type_label || "")}</span>
          ${r.horizon_dim === "breadth" ? '<span class="badge breadth">跨界视野</span>' : ""}
        </div>
        <span class="muted-sm">${r.transcript_chars || 0}字</span>
      </div>
      <div class="skim-title" onclick="openStudio('${esc(r.record_id)}', false)">${esc(r.title)}</div>
      ${bodyBlock}
      ${pts.length ? `<ul class="skim-points">${pts.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : ""}
      <div class="skim-foot">
        <span class="muted-sm">${esc(r.author || "")}</span>
        <div class="btn-row">
          ${showReadBtn && !isRead ? `<button class="btn-ghost btn-xs" onclick="markRead('${esc(r.record_id)}')">${svg("i-check")} 已阅清零</button>` : ""}
          ${r.density_tier === "unrated" && r.source !== "codex-vocab" ? `<button class="btn-ghost btn-xs" onclick="rehydrateCard('${esc(r.record_id)}')">${svg("i-spark")} AI脱水</button>` : ""}
          <button class="btn-secondary btn-xs" onclick="sendToWorkbenchAndOpen('${esc(r.record_id)}')">送入工作台 ${svg("i-arrow-right")}</button>
        </div>
      </div>
    </article>`;
}

// ==================== 视图 1：今日知枢简报 ====================
async function loadBriefing() {
  const hr = new Date().getHours();
  const greet = hr < 12 ? "早安，今日知枢简报" : hr < 18 ? "午后好，今日知枢简报" : "晚安书房，今日知枢简报";
  document.getElementById("brief-greeting").textContent = greet;

  const d = await api("/api/briefing");
  const st = d.stats || {};
  document.getElementById("brief-sub").textContent =
    `综合馆藏 ${st.main_records ?? 0} 条 · 已自动挡掉 ${st.low_main ?? 0} 条低密水文 · 手头待推进 ${st.workbench_open ?? 0} 项课题`;

  // 温和内联提示条 (Q9-A)
  const alertsEl = document.getElementById("briefing-alerts");
  alertsEl.innerHTML = (d.alerts || [])
    .map(
      (a) => `
      <div class="alert-bar">
        <div class="alert-msg">${svg("i-alert")}<span>${esc(a.message)}</span></div>
        <button class="btn-secondary btn-xs" onclick="switchView('${esc(a.action_target)}')">${esc(a.action_label)}</button>
      </div>`
    )
    .join("");

  // 今日 15 秒速读精选
  const picksBox = document.getElementById("brief-picks");
  const picks = d.picks || [];
  picksBox.innerHTML = picks.length
    ? picks.map((r) => renderSkimCard(r, true)).join("")
    : `<div class="card-box muted-sm" style="grid-column:1/-1;text-align:center;padding:28px;">今日精选已全部消化清零。可前往「全量馆藏」查阅或粘贴新链接。</div>`;

  // 正在推进的落地课题
  const actBox = document.getElementById("brief-active");
  const acts = d.active_tasks || [];
  actBox.innerHTML = acts.length
    ? acts
        .map((r) => {
          const p = r.progress || { steps_total: 0, steps_done: 0, deliverables: 0 };
          const pct = p.steps_total ? Math.round((p.steps_done / p.steps_total) * 100) : 0;
          return `
          <div class="mini-task-card" onclick="openStudio('${esc(r.record_id)}', true)">
            <div class="skim-head">
              <span class="badge ${r.workbench_state === "active" ? "high" : "unrated"}">${r.workbench_state === "active" ? "核查/实操中" : "待深挖"}</span>
              <span class="muted-sm">${p.steps_total ? `步骤 ${p.steps_done}/${p.steps_total}` : "待拆解"} · 成果 ${p.deliverables}</span>
            </div>
            <div style="font-weight:700;font-size:14px;line-height:1.45;">${esc(r.title)}</div>
            <div class="prog-bar"><div class="prog-fill" style="width:${pct}%"></div></div>
          </div>`;
        })
        .join("")
    : `<div class="card-box muted-sm" style="grid-column:1/-1;">暂无推进中的课题——点击上方卡片的「送入工作台」即可开始落地。</div>`;

  // 底部低密水文折叠抽屉 (Q6-B)
  const low = d.folded_low || [];
  document.getElementById("noise-summary-text").textContent =
    `已自动折叠 ${low.length} 条低密度 / 无干货内容（点击展开抽查，防误杀）`;
  const lowList = document.getElementById("noise-list");
  lowList.innerHTML = low.length
    ? low
        .map(
          (r) => `
        <div class="noise-row">
          <div class="noise-row-info">
            <div class="noise-row-title">[${esc(PLAT[r.platform] || r.platform)}] ${esc(r.title)}</div>
            <div class="noise-row-reason">${esc(r.noise_reason || "信息密度低于阈值")}</div>
          </div>
          <button class="btn-ghost btn-xs" onclick="rescueNoise('${esc(r.record_id)}')">捞回精选</button>
        </div>`
        )
        .join("")
    : `<div class="muted-sm" style="padding:8px 10px;">当前没有被折叠的低密条目。</div>`;
}

async function markRead(recordId) {
  await api("/api/record/read", { method: "POST", body: { record_id: recordId, is_read: true } });
  toast("已阅归档，保持今日简报清爽");
  if (state.view === "briefing") loadBriefing();
  if (state.view === "archive") loadArchive();
}

async function rescueNoise(recordId) {
  await api("/api/record/rescue", { method: "POST", body: { record_id: recordId } });
  toast("已捞回精选流");
  loadBriefing();
}

async function sendToWorkbenchAndOpen(recordId) {
  await api("/api/record/state", { method: "POST", body: { record_id: recordId, workbench_state: "inbox" } });
  pollSummary();
  openStudio(recordId, true);
}

async function rehydrateCard(recordId) {
  toast("正在调用大模型脱水分析…");
  try {
    await api("/api/record/rehydrate", { method: "POST", body: { record_id: recordId } });
    toast("已完成脱水精炼");
    if (state.view === "briefing") loadBriefing();
    if (state.view === "archive") loadArchive();
    pollSummary();
  } catch (e) {
    toast(e.message, true);
  }
}

// ==================== 视图 2：三列轻量阶段看板 ====================
async function loadKanban() {
  const d = await api("/api/kanban");
  for (const col of ["inbox", "active", "archived"]) {
    const items = d[col] || [];
    document.getElementById(`kcnt-${col}`).textContent = items.length;
    const box = document.getElementById(`klist-${col}`);
    box.innerHTML = items.length
      ? items
          .map((r) => {
            const p = r.progress || { steps_total: 0, steps_done: 0, deliverables: 0 };
            const pct = p.steps_total ? Math.round((p.steps_done / p.steps_total) * 100) : 0;
            return `
            <div class="k-card" onclick="openStudio('${esc(r.record_id)}', true)">
              <div class="skim-badges">
                <span class="badge plat">${esc(PLAT[r.platform] || r.platform)}</span>
                <span class="badge ctype">${esc(r.content_type_label || "")}</span>
              </div>
              <div class="k-card-title">${esc(r.title)}</div>
              ${r.one_liner ? `<div class="muted-sm">${esc(r.one_liner)}</div>` : ""}
              ${p.steps_total ? `<div class="prog-bar"><div class="prog-fill" style="width:${pct}%"></div></div>` : ""}
              <div class="k-card-meta">
                <span>${p.steps_total ? `步骤 ${p.steps_done}/${p.steps_total}` : "点击进入对开执行"}</span>
                <span>成果 ${p.deliverables} 份</span>
              </div>
            </div>`;
          })
          .join("")
      : `<div class="muted-sm" style="text-align:center;padding:24px 8px;">暂无课题</div>`;
  }
}

// ==================== 视图 3：两态渐进 5:5 对开执行室 (Q2-A + Q7-A) ====================
function setSplitOpen(open) {
  state.splitOpen = !!open;
  document.getElementById("studio-body").classList.toggle("split-open", state.splitOpen);
  document.getElementById("lbl-toggle-canvas").textContent = state.splitOpen ? "收起右侧画布" : "展开 AI 执行画布";
}

function setCanvasMode(mode) {
  state.canvasMode = mode;
  document.querySelectorAll(".cm-tab").forEach((t) => t.classList.toggle("active", t.dataset.cm === mode));
  document.getElementById("cm-pane-canvas").classList.toggle("hidden", mode !== "canvas");
  document.getElementById("cm-pane-chat").classList.toggle("hidden", mode !== "chat");
  document.getElementById("composer-hint").textContent =
    mode === "canvas" ? "画布模式：补充核查或拆解要求，生成结构化成果文档" : "思辨模式：围绕原文展开连续追问与反驳";
  document.getElementById("btn-composer-lbl").textContent = mode === "canvas" ? "执行产出" : "发送追问";
}

async function openStudio(recordId, openSplit = false) {
  if (state.view !== "studio") state.prevView = state.view;
  state.activeRecordId = recordId;
  state.view = "studio";
  document.querySelectorAll(".view-panel").forEach((p) => p.classList.toggle("active", p.id === "view-studio"));

  const d = await api(`/api/record?id=${encodeURIComponent(recordId)}`);
  const rec = d.record;
  state.activeRecord = rec;
  state.activeDeliverables = d.deliverables || [];
  state.activeDeliverableIdx = 0;

  // 若已有交付物或明确要求展开，进入 5:5 对开；否则先居中宽屏阅读
  setSplitOpen(openSplit || state.activeDeliverables.length > 0);
  setCanvasMode("canvas");

  document.getElementById("sel-studio-state").value = rec.workbench_state || "none";
  document.getElementById("btn-studio-star").querySelector("span").textContent = rec.starred ? "已星标" : "星标";

  document.getElementById("st-badges").innerHTML = `
    <span class="badge plat">${esc(PLAT[rec.platform] || rec.platform)}</span>
    <span class="badge ${esc(rec.density_tier)}">${esc(TIER[rec.density_tier] || "")} · ${rec.density_score}分</span>
    <span class="badge ctype">${esc(rec.content_type_label || "")}</span>
    ${rec.horizon_dim === "breadth" ? '<span class="badge breadth">横向跨界</span>' : '<span class="badge plat">纵向深耕</span>'}
    ${rec.category ? `<span class="badge plat">${esc(rec.category)}</span>` : ""}
  `;
  document.getElementById("st-title").textContent = rec.title || rec.record_id;
  const linkHtml = rec.source_url && rec.source_url.startsWith("http")
    ? `<a href="${esc(rec.source_url)}" target="_blank" rel="noopener">原内容链接 ${svg("i-ext")}</a>` : "";
  document.getElementById("st-meta").innerHTML = `
    <span>作者：${esc(rec.author || "未知")}</span>
    ${rec.duration_sec ? `<span>时长：${fmtSec(rec.duration_sec)}</span>` : ""}
    <span>字稿：${rec.transcript_chars || 0} 字</span>
    ${linkHtml}
  `;

  const ol = document.getElementById("st-oneliner");
  ol.textContent = rec.one_liner || (rec.density_tier === "unrated" ? "该条为存量字稿，点击顶部「重新脱水」生成一句话核心结论与体裁建议。" : (rec.summary || "").slice(0, 80));

  // 中栏内联触发条（按体裁推荐）
  document.getElementById("st-type-prompt").textContent = `已识别为「${rec.content_type_label}」· 点击直接展开右侧 AI 画布执行`;
  const acts = rec.suggested_actions || [];
  document.getElementById("st-inline-actions").innerHTML = acts
    .map((a, i) => `<button class="act-chip" onclick="runSuggested(${i})">${svg("i-spark")} ${esc(a.label)}</button>`)
    .join("");

  renderStudioSteps(d.steps || []);
  document.getElementById("st-summary").textContent = rec.summary || (rec.transcript || "").slice(0, 280) + "…";
  document.getElementById("st-points").innerHTML = (rec.key_points || []).map((p) => `<li>${esc(p)}</li>`).join("");

  const note = (rec.extra || {}).note || {};
  const chips = [];
  (rec.tags || []).forEach((t) => chips.push(`<span class="badge plat">#${esc(t)}</span>`));
  (note.tools || []).forEach((t) => chips.push(`<span class="badge breadth">工具 · ${esc(t.name)}</span>`));
  document.getElementById("st-chips").innerHTML = chips.join("");

  const relBox = document.getElementById("st-related-box");
  const rels = d.related_kb || [];
  if (rels.length) {
    relBox.classList.remove("hidden");
    document.getElementById("st-related-list").innerHTML = rels
      .map((r) => `<div style="display:flex;justify-content:space-between;padding:6px 8px;border-radius:6px;background:var(--bg-canvas);cursor:pointer;font-size:13px;" onclick="openStudio('${esc(r.record_id)}', false)"><span>[${esc(PLAT[r.platform] || r.platform)}] ${esc(r.title)}</span><span class="muted-sm">查看 →</span></div>`)
      .join("");
  } else {
    relBox.classList.add("hidden");
  }

  renderStudioTranscript(rec);
  renderArtifactCanvas();
  renderStudioChat(d.discussions || []);
}

function renderStudioSteps(steps) {
  const doneCnt = steps.filter((s) => s.status === "done").length;
  document.getElementById("st-steps-prog").textContent = `${doneCnt}/${steps.length} 已完成`;
  const box = document.getElementById("st-steps-list");
  box.innerHTML = steps.length
    ? steps
        .map(
          (s) => `
        <div class="step-row ${s.status === "done" ? "done" : ""}">
          <input type="checkbox" ${s.status === "done" ? "checked" : ""} onchange="toggleStudioStep(${s.id}, this.checked)" />
          <div class="step-txt">${esc(s.title)}${s.detail ? ` <span class="muted-sm">(${esc(s.detail)})</span>` : ""}</div>
          <button class="step-del" onclick="deleteStudioStep(${s.id})">${svg("i-x")}</button>
        </div>`
        )
        .join("")
    : `<div class="muted-sm">暂无步骤——可让右侧 AI 执行「拆解 SOP 清单」自动填充，或在下方手动添加。</div>`;
}

function renderStudioTranscript(rec, kw = "") {
  document.getElementById("st-chars").textContent = rec.transcript_chars || (rec.transcript || "").length;
  const el = document.getElementById("st-transcript");
  const f = (kw || "").trim().toLowerCase();
  if (rec.segments && rec.segments.length) {
    const arr = f ? rec.segments.filter((s) => (s.text || "").toLowerCase().includes(f)) : rec.segments;
    el.innerHTML = arr.map((s) => `<div style="margin-bottom:5px;"><span class="seg-ts">${fmtSec(s.start)}</span>${esc(s.text)}</div>`).join("");
  } else {
    el.textContent = rec.transcript || "暂无原文字稿";
  }
}

function renderArtifactCanvas() {
  const list = state.activeDeliverables || [];
  const tabsEl = document.getElementById("canvas-deliv-tabs");
  const bodyEl = document.getElementById("canvas-artifact-body");
  const btnCopy = document.getElementById("btn-copy-artifact");
  const btnOpen = document.getElementById("btn-open-artifact");

  if (!list.length) {
    tabsEl.classList.add("hidden");
    btnCopy.classList.add("hidden");
    btnOpen.classList.add("hidden");
    const acts = (state.activeRecord && state.activeRecord.suggested_actions) || [];
    bodyEl.innerHTML = `
      <div style="margin-bottom:10px;font-weight:600;font-size:13px;color:var(--ink-sec);">画布就绪：点击下方定制动作，AI 将联网核查或拆解并生成持久化文档</div>
      <div class="suggested-cards">
        ${acts
          .map(
            (a, i) => `
          <button class="sug-card" onclick="runSuggested(${i})">
            <div class="sug-card-t">${esc(a.label)}</div>
            <div class="sug-card-d">${esc(a.prompt || "")}</div>
          </button>`
          )
          .join("")}
      </div>`;
    return;
  }

  tabsEl.classList.remove("hidden");
  btnCopy.classList.remove("hidden");
  btnOpen.classList.remove("hidden");
  tabsEl.innerHTML = list
    .map((d, i) => `<button class="deliv-tab ${i === state.activeDeliverableIdx ? "active" : ""}" onclick="selectDeliverable(${i})">${esc(d.title)}</button>`)
    .join("");
  const cur = list[state.activeDeliverableIdx] || list[0];
  bodyEl.innerHTML = `<div class="artifact-doc">${renderMarkdown(cur.markdown)}</div>`;
}

function selectDeliverable(idx) {
  state.activeDeliverableIdx = idx;
  renderArtifactCanvas();
}

function renderStudioChat(items) {
  document.getElementById("st-chat-cnt").textContent = items.length;
  const box = document.getElementById("st-chat-list");
  box.innerHTML = items.length
    ? items
        .map((m) => {
          if (m.role === "user") return `<div class="chat-msg user">${esc(m.content)}</div>`;
          const firstLine = (m.content.split(/\r?\n/).find((l) => l.trim().length > 4) || m.content.slice(0, 40)).replace(/^[#*\-\d.\s]+/, "").slice(0, 50);
          return `
          <div class="chat-msg assistant">
            <div class="artifact-doc">${renderMarkdown(m.content)}</div>
            <div style="margin-top:6px;text-align:right;">
              <button class="btn-ghost btn-xs" onclick="addStepFromChat('${esc(firstLine)}')">转为待办步骤</button>
            </div>
          </div>`;
        })
        .join("")
    : `<div class="muted-sm" style="text-align:center;padding:24px;">点选上方快捷思辨问题，或在底部输入框展开讨论。</div>`;
}

async function runSuggested(idx) {
  if (!state.activeRecord) return;
  const act = (state.activeRecord.suggested_actions || [])[idx];
  if (!act) return;
  setSplitOpen(true);
  setCanvasMode("canvas");
  await runActionExecution(act.kind, act.prompt);
}

async function runActionExecution(kind, promptText) {
  if (!state.activeRecordId) return;
  const btn = document.getElementById("btn-composer-go");
  btn.disabled = true;
  toast("AI 正在联网检索核实并撰写成果文档…");
  try {
    const res = await api("/api/workbench/execute", {
      method: "POST",
      body: { record_id: state.activeRecordId, action_kind: kind, prompt: promptText || "" },
    });
    toast(`已生成《${res.deliverable.title}》` + (res.added_steps_count ? `，新增 ${res.added_steps_count} 项步骤` : ""));
    await openStudio(state.activeRecordId, true);
    pollSummary();
  } catch (e) {
    toast(e.message, true);
  } finally {
    btn.disabled = false;
  }
}

async function sendStudioChat(overrideText = null) {
  if (!state.activeRecordId) return;
  const inp = document.getElementById("inp-composer");
  const msg = overrideText ?? inp.value.trim();
  if (!msg) return;
  if (!overrideText) inp.value = "";
  const btn = document.getElementById("btn-composer-go");
  btn.disabled = true;
  try {
    const res = await api("/api/workbench/chat", {
      method: "POST",
      body: {
        record_id: state.activeRecordId,
        message: msg,
        with_web: document.getElementById("chk-canvas-web").checked,
      },
    });
    renderStudioChat(res.history || []);
  } catch (e) {
    toast(e.message, true);
  } finally {
    btn.disabled = false;
  }
}

async function toggleStudioStep(sid, done) {
  await api("/api/steps/toggle", { method: "POST", body: { step_id: sid, done } });
  const d = await api(`/api/steps?record_id=${encodeURIComponent(state.activeRecordId)}`);
  renderStudioSteps(d.items || []);
  pollSummary();
}

async function deleteStudioStep(sid) {
  await api("/api/steps/delete", { method: "POST", body: { step_id: sid } });
  const d = await api(`/api/steps?record_id=${encodeURIComponent(state.activeRecordId)}`);
  renderStudioSteps(d.items || []);
  pollSummary();
}

async function addStepFromChat(title) {
  await api("/api/steps/add", { method: "POST", body: { record_id: state.activeRecordId, title, detail: "源自思辨讨论" } });
  toast("已加入左侧落地执行步骤");
  const d = await api(`/api/steps?record_id=${encodeURIComponent(state.activeRecordId)}`);
  renderStudioSteps(d.items || []);
  pollSummary();
}

// ==================== 视图 4：全量馆藏 & 独立词汇子库 ====================
async function loadArchive() {
  const params = new URLSearchParams({ limit: "120" });
  if (state.archiveMode === "vocab") {
    params.set("vocab_mode", "only");
  } else {
    params.set("vocab_mode", "exclude");
    if (state.archiveMode === "curated") params.set("exclude_low", "1");
    else params.set("tier", state.archiveMode);
  }
  const plat = document.getElementById("arc-platform").value;
  const ct = document.getElementById("arc-ctype").value;
  const q = document.getElementById("arc-q").value.trim();
  if (plat !== "all") params.set("platform", plat);
  if (ct !== "all") params.set("content_type", ct);
  if (q) params.set("q", q);

  const d = await api(`/api/records?${params.toString()}`);
  const grid = document.getElementById("arc-grid");
  const items = d.items || [];
  grid.innerHTML = items.length
    ? items.map((r) => renderSkimCard(r, state.archiveMode !== "vocab")).join("")
    : `<div class="card-box muted-sm" style="grid-column:1/-1;text-align:center;padding:36px;">暂无匹配记录</div>`;
}

// ==================== 视图 5：深度与宽度 ====================
async function loadHorizon() {
  const d = await api("/api/topics");
  const cl = d.clusters || [];
  document.getElementById("hz-clusters").innerHTML = cl.length
    ? cl
        .map(
          (c) => `
        <div class="card-box">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
            <span style="font-weight:700;">${esc(c.name)}</span>
            <span class="badge high">${c.count} 篇</span>
          </div>
          <div class="muted-sm" style="margin-bottom:10px;line-height:1.5;">${(c.sample_titles || []).map((t) => `· ${esc(t)}`).join("<br/>")}</div>
          <button class="btn-secondary btn-xs" onclick='synthCluster(${JSON.stringify(c.record_ids)}, ${JSON.stringify(c.name)})'>跨篇合成专题</button>
        </div>`
        )
        .join("")
    : `<div class="card-box muted-sm">随着综合馆藏积累与精炼，同主题内容将自动聚合成专题夹。</div>`;

  const gems = d.breadth_gems || [];
  document.getElementById("hz-gems").innerHTML = gems.length
    ? gems
        .slice(0, 10)
        .map(
          (g) => `
        <div class="card-box" style="cursor:pointer;" onclick="openStudio('${esc(g.record_id)}', false)">
          <div class="skim-badges" style="margin-bottom:5px;">
            <span class="badge breadth">跨界 · ${g.density_score}分</span>
            <span class="badge plat">${esc(PLAT[g.platform] || g.platform)}</span>
          </div>
          <div style="font-weight:700;font-size:14px;">${esc(g.title)}</div>
          <div class="muted-sm" style="margin-top:4px;">${esc(g.one_liner || g.summary || g.transcript_preview || "")}</div>
        </div>`
        )
        .join("")
    : `<div class="card-box muted-sm">暂无跨学科高密灵感记录</div>`;

  const reps = d.synthesized_reports || [];
  document.getElementById("hz-reports").innerHTML = reps.length
    ? reps
        .map(
          (r) => `
        <div class="card-box">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <span style="font-weight:700;">${esc(r.title)}</span>
            ${r.md_path ? `<button class="btn-ghost btn-xs" onclick="openLocalPath('${esc(r.md_path.replace(/\\/g, "\\\\"))}')">本地文件</button>` : ""}
          </div>
          <div class="artifact-doc">${renderMarkdown(r.markdown)}</div>
        </div>`
        )
        .join("")
    : `<div class="card-box muted-sm">点击左侧专题的「跨篇合成专题」，或右上角生成周期盘点，报告将展示在此并同步落盘。</div>`;
}

async function synthCluster(ids, name) {
  toast(`正在围绕「${name}」合成体系化专题综述…`);
  try {
    await api("/api/workbench/execute", {
      method: "POST",
      body: { record_id: ids[0], extra_record_ids: ids.slice(1), action_kind: "synthesize", prompt: `整合「${name}」多篇共识与落地框架` },
    });
    toast(`专题《${name}》已合成完毕`);
    loadHorizon();
  } catch (e) {
    toast(e.message, true);
  }
}

// ==================== 视图 6：渠道与管家 ====================
async function loadChannels() {
  await pollSummary();
  const d = await api("/api/channels");
  document.getElementById("ch-grid").innerHTML = (d.channels || [])
    .map((c) => {
      const st = c.health?.state || "ready";
      const msg = c.health?.message || "就绪";
      return `
      <div class="card-box" style="display:flex;flex-direction:column;gap:8px;">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <span style="font-weight:700;display:flex;align-items:center;gap:7px;"><span class="light-dot ${esc(st)}"></span>${esc(c.title)}</span>
          <label class="chk-row" style="font-size:12px;"><input type="checkbox" ${c.enabled ? "checked" : ""} onchange="toggleChannel('${esc(c.setting_key)}', this.checked)" />自动</label>
        </div>
        <div class="muted-sm">${esc(c.desc)}</div>
        <div class="muted-sm" style="background:var(--bg-inset);padding:6px 9px;border-radius:6px;">${esc(msg)}</div>
        <div style="margin-top:auto;"><button class="btn-secondary btn-xs" onclick="syncLane('${esc(c.key)}')">立即同步</button></div>
      </div>`;
    })
    .join("");
}

async function toggleChannel(skey, enabled) {
  await api("/api/settings", { method: "POST", body: { channels: { [skey]: enabled } } });
  toast("渠道自动同步已更新");
}

async function syncLane(lane) {
  await api("/api/channels/sync", { method: "POST", body: { lane, interactive: false } });
  toast(`已排入同步队列：${lane}`);
  setTimeout(loadChannels, 1200);
}

async function triggerBackfill(limit) {
  await api("/api/maintenance/backfill", { method: "POST", body: { limit } });
  toast(`已排入后台队列：批量 AI 脱水 ${limit} 条综合存量`);
  pollSummary();
}

// ==================== 视图 7：偏好设置 ====================
async function loadSettings() {
  const s = await api("/api/settings");
  document.getElementById("set-focus").value = s.focus_topics || "";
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
  const feeds = document.getElementById("set-rss-feeds").value.split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
  await api("/api/settings", {
    method: "POST",
    body: {
      focus_topics: document.getElementById("set-focus").value.trim(),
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
    },
  });
  toast("设置已保存生效");
  loadSettings();
}

// ==================== 上传与本地打开 ====================
async function uploadFiles(files) {
  for (const f of files) {
    toast(`正在上传并排队脱水：${f.name}`);
    const bytes = new Uint8Array(await f.arrayBuffer());
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    await api("/api/upload", { method: "POST", body: { filename: f.name, data_base64: btoa(bin) } });
    toast(`已加入脱水队列：${f.name}`);
  }
  pollSummary();
}

async function openLocalPath(p) {
  try { await api("/api/open_local", { method: "POST", body: { path: p } }); }
  catch (e) { toast(e.message, true); }
}

// ==================== 初始化事件绑定 ====================
document.addEventListener("DOMContentLoaded", () => {
  applyTheme(localStorage.getItem("khub_theme") || "light");

  document.getElementById("btn-toggle-theme").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme") || "light";
    applyTheme(cur === "dark" ? "light" : "dark");
  });
  document.getElementById("btn-toggle-sidebar").addEventListener("click", () => {
    document.getElementById("sidebar").classList.toggle("collapsed");
  });

  document.querySelectorAll(".nav-item").forEach((b) => {
    b.addEventListener("click", () => switchView(b.dataset.view));
  });

  // 简报快速投递与低密抽屉
  const briefIngest = async () => {
    const inp = document.getElementById("inp-brief-url");
    const v = inp.value.trim();
    if (!v) return toast("请先粘贴链接或分享口令", true);
    inp.value = "";
    await api("/api/ingest", { method: "POST", body: { input: v, source: "briefing" } });
    toast("已送入后台脱水队列");
    pollSummary();
  };
  document.getElementById("btn-brief-ingest").addEventListener("click", briefIngest);
  document.getElementById("inp-brief-url").addEventListener("keydown", (e) => { if (e.key === "Enter") briefIngest(); });
  document.getElementById("inp-brief-file").addEventListener("change", (e) => { if (e.target.files?.length) uploadFiles(e.target.files); });
  document.getElementById("btn-brief-sync").addEventListener("click", async () => {
    await api("/api/channels/sync", { method: "POST", body: {} });
    toast("已触发收藏夹静默同步");
    pollSummary();
  });
  document.getElementById("btn-toggle-noise").addEventListener("click", () => {
    state.noiseExpanded = !state.noiseExpanded;
    document.getElementById("noise-list").classList.toggle("hidden", !state.noiseExpanded);
  });

  // 对开执行室事件
  document.getElementById("btn-studio-back").addEventListener("click", () => switchView(state.prevView || "briefing"));
  document.getElementById("btn-toggle-canvas").addEventListener("click", () => setSplitOpen(!state.splitOpen));
  document.getElementById("sel-studio-state").addEventListener("change", async (e) => {
    if (!state.activeRecordId) return;
    await api("/api/record/state", { method: "POST", body: { record_id: state.activeRecordId, workbench_state: e.target.value } });
    toast("课题阶段已更新");
    pollSummary();
  });
  document.getElementById("btn-studio-star").addEventListener("click", async () => {
    if (!state.activeRecordId) return;
    const r = await api("/api/record/star", { method: "POST", body: { record_id: state.activeRecordId } });
    document.getElementById("btn-studio-star").querySelector("span").textContent = r.starred ? "已星标" : "星标";
  });
  document.getElementById("btn-studio-rehydrate").addEventListener("click", async () => {
    if (!state.activeRecordId) return;
    toast("正在重新脱水…");
    try {
      await api("/api/record/rehydrate", { method: "POST", body: { record_id: state.activeRecordId } });
      await openStudio(state.activeRecordId, state.splitOpen);
      toast("脱水已更新");
    } catch (e) { toast(e.message, true); }
  });
  document.getElementById("btn-studio-md").addEventListener("click", () => {
    if (state.activeRecord?.md_path) openLocalPath(state.activeRecord.md_path);
  });

  const addStep = async () => {
    const inp = document.getElementById("inp-step-new");
    const t = inp.value.trim();
    if (!t || !state.activeRecordId) return;
    inp.value = "";
    const res = await api("/api/steps/add", { method: "POST", body: { record_id: state.activeRecordId, title: t } });
    renderStudioSteps(res.steps || []);
    pollSummary();
  };
  document.getElementById("btn-step-add").addEventListener("click", addStep);
  document.getElementById("inp-step-new").addEventListener("keydown", (e) => { if (e.key === "Enter") addStep(); });
  document.getElementById("inp-trans-search").addEventListener("input", (e) => {
    if (state.activeRecord) renderStudioTranscript(state.activeRecord, e.target.value);
  });

  // 右侧画布切换与底部直连指令栏
  document.querySelectorAll(".cm-tab").forEach((t) => {
    t.addEventListener("click", () => setCanvasMode(t.dataset.cm));
  });
  document.querySelectorAll("#canvas-action-pills .act-chip").forEach((c) => {
    c.addEventListener("click", () => {
      document.querySelectorAll("#canvas-action-pills .act-chip").forEach((x) => x.classList.remove("active"));
      c.classList.add("active");
      state.selectedActionKind = c.dataset.akind;
    });
  });
  document.querySelectorAll(".starter-q").forEach((b) => {
    b.addEventListener("click", () => sendStudioChat(b.dataset.q));
  });

  const runComposer = () => {
    const val = document.getElementById("inp-composer").value.trim();
    if (state.canvasMode === "canvas") {
      document.getElementById("inp-composer").value = "";
      runActionExecution(state.selectedActionKind, val);
    } else {
      sendStudioChat();
    }
  };
  document.getElementById("btn-composer-go").addEventListener("click", runComposer);
  document.getElementById("inp-composer").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) runComposer();
  });
  document.getElementById("btn-copy-artifact").addEventListener("click", async () => {
    const cur = state.activeDeliverables[state.activeDeliverableIdx];
    if (cur && navigator.clipboard) {
      await navigator.clipboard.writeText(cur.markdown || "");
      toast("已复制报告 Markdown");
    }
  });
  document.getElementById("btn-open-artifact").addEventListener("click", () => {
    const cur = state.activeDeliverables[state.activeDeliverableIdx];
    if (cur?.md_path) openLocalPath(cur.md_path);
  });

  // 全量馆藏筛选
  document.querySelectorAll("#arc-tabs .ptab").forEach((t) => {
    t.addEventListener("click", () => {
      document.querySelectorAll("#arc-tabs .ptab").forEach((x) => x.classList.remove("active"));
      t.classList.add("active");
      state.archiveMode = t.dataset.mode;
      loadArchive();
    });
  });
  ["arc-platform", "arc-ctype"].forEach((id) => document.getElementById(id).addEventListener("change", loadArchive));
  let qTimer = null;
  document.getElementById("arc-q").addEventListener("input", () => { clearTimeout(qTimer); qTimer = setTimeout(loadArchive, 240); });

  // 深度与宽度 / 渠道 / 设置按钮
  document.getElementById("btn-horizon-digest").addEventListener("click", async () => {
    toast("正在生成周期深度与宽度盘点简报…");
    try { await api("/api/topics/digest", { method: "POST", body: {} }); toast("简报已生成"); loadHorizon(); }
    catch (e) { toast(e.message, true); }
  });
  document.getElementById("btn-ch-sync-all").addEventListener("click", async () => {
    await api("/api/channels/sync", { method: "POST", body: {} });
    toast("已开始静默同步全部开启渠道");
    setTimeout(loadChannels, 1000);
  });
  document.getElementById("btn-login-dy").addEventListener("click", async () => {
    const r = await api("/api/channels/login", { method: "POST", body: { platform: "douyin" } });
    toast(r.message);
  });
  document.getElementById("btn-login-bili").addEventListener("click", async () => {
    const r = await api("/api/channels/login", { method: "POST", body: { platform: "bilibili" } });
    toast(r.message);
  });
  document.getElementById("btn-purge-media").addEventListener("click", async () => {
    const r = await api("/api/maintenance/purge_media", { method: "POST", body: { keep_days: 0 } });
    toast(`已清理 ${r.deleted_files} 个临时缓存，释放 ${r.freed_mb} MB`);
    loadChannels();
  });
  document.getElementById("btn-open-vault").addEventListener("click", () => {
    if (state.summary?.vault_dir) openLocalPath(state.summary.vault_dir);
  });
  document.getElementById("btn-backup-db").addEventListener("click", async () => {
    const r = await api("/api/maintenance/backup", { method: "POST", body: {} });
    toast(`备份成功：${r.backup_path}`);
  });
  document.getElementById("btn-retry-jobs").addEventListener("click", async () => {
    const r = await api("/api/jobs/retry", { method: "POST", body: {} });
    toast(`已重试 ${r.retried} 个失败任务`);
    loadChannels();
  });
  document.getElementById("btn-save-settings").addEventListener("click", saveSettings);

  // 投递模态框
  const modal = document.getElementById("capture-modal");
  const closeM = () => modal.classList.add("hidden");
  document.getElementById("btn-open-capture").addEventListener("click", () => { modal.classList.remove("hidden"); document.getElementById("modal-capture-text").focus(); });
  document.getElementById("btn-close-capture").addEventListener("click", closeM);
  document.getElementById("btn-cancel-capture").addEventListener("click", closeM);
  document.getElementById("btn-submit-capture").addEventListener("click", async () => {
    const v = document.getElementById("modal-capture-text").value.trim();
    if (!v) return toast("请输入有效链接或口令", true);
    await api("/api/ingest", { method: "POST", body: { input: v, force: document.getElementById("modal-force").checked, source: "modal" } });
    document.getElementById("modal-capture-text").value = "";
    closeM();
    toast("已送入后台脱水队列");
    pollSummary();
  });

  // 全局文件拖拽
  const ov = document.getElementById("drop-overlay");
  let depth = 0;
  window.addEventListener("dragenter", (e) => { if (e.dataTransfer?.types?.includes("Files")) { depth++; ov.classList.remove("hidden"); } });
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (depth === 0) ov.classList.add("hidden"); });
  window.addEventListener("drop", (e) => { e.preventDefault(); depth = 0; ov.classList.add("hidden"); if (e.dataTransfer?.files?.length) uploadFiles(e.dataTransfer.files); });

  // 首次启动加载「今日知枢简报」
  pollSummary();
  loadBriefing();
  setInterval(pollSummary, 4000);
});
