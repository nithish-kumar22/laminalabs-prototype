// Simi Insights creator dashboard. Talks to the Insights API with the account
// API key and renders three surfaces: per-video analytics, the quiz editor,
// and the org-level Knowledge Gap Dashboard.

const API = window.location.origin;
const ORG_ID = "demo-org";
const DEFAULT_KEY = "lamina_live_demo_key";

const state = { videos: [], current: null, analytics: null, quiz: null };

// --- API helpers ------------------------------------------------------------

function apiKey() {
  return localStorage.getItem("simi_api_key") || DEFAULT_KEY;
}

async function api(path, opts = {}) {
  const res = await fetch(API + path, {
    ...opts,
    headers: {
      "Content-Type": "application/json",
      "x-api-key": apiKey(),
      ...(opts.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status}: ${text}`);
  }
  if (res.status === 204) return null;
  return res.json();
}

// --- Utilities --------------------------------------------------------------

const fmtPct = (x) => `${Math.round(x * 100)}%`;
const fmtTime = (s) => {
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return `${m}:${String(sec).padStart(2, "0")}`;
};

function toast(msg, ms = 4200) {
  const el = document.getElementById("toast");
  el.innerHTML = msg;
  el.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.add("hidden"), ms);
}

function el(tag, cls, html) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (html !== undefined) node.innerHTML = html;
  return node;
}

// --- View switching ---------------------------------------------------------

function showView(view) {
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === view);
  });
  document.getElementById("view-videos").classList.toggle("hidden", view !== "videos");
  document.getElementById("view-gaps").classList.toggle("hidden", view !== "gaps");
  if (view === "gaps") loadGaps();
}

// --- Videos list ------------------------------------------------------------

async function loadVideos() {
  try {
    state.videos = await api("/v1/videos");
  } catch (e) {
    toast("Could not load videos. Check your API key. " + e.message);
    return;
  }
  const list = document.getElementById("video-list");
  list.innerHTML = "";
  state.videos.forEach((v) => {
    const item = el("li", "video-item");
    item.innerHTML = `<div class="vi-title">${v.title}</div>
      <div class="vi-meta">${fmtTime(v.duration_sec)} · ${v.concepts.length} concepts</div>`;
    item.onclick = () => selectVideo(v.job_id, item);
    list.appendChild(item);
  });
  if (state.videos[0]) {
    selectVideo(state.videos[0].job_id, list.firstChild);
  }
}

async function selectVideo(jobId, itemEl) {
  document
    .querySelectorAll(".video-item")
    .forEach((i) => i.classList.remove("active"));
  if (itemEl) itemEl.classList.add("active");

  document.getElementById("video-empty").classList.add("hidden");
  document.getElementById("video-detail").classList.remove("hidden");

  const video = state.videos.find((v) => v.job_id === jobId);
  state.current = video;

  document.getElementById("v-title").textContent = video.title;
  await ensureShareLink(video);
  await loadAnalytics(jobId);
  await loadQuiz(jobId);
}

async function ensureShareLink(video) {
  let token = video.share_token;
  if (!token) {
    const links = await api(`/v1/videos/${video.job_id}/share-links`);
    if (links.length) token = links[0].token;
  }
  if (!token) {
    const link = await api(`/v1/videos/${video.job_id}/share-links`, {
      method: "POST",
    });
    token = link.token;
  }
  video.share_token = token;
  const url = `${API}/viewer/?t=${token}`;
  document.getElementById("open-viewer").href = url;
  document.getElementById("v-meta").textContent = `${fmtTime(
    video.duration_sec
  )} · job ${video.job_id}`;
  document.getElementById("copy-share").onclick = () => {
    navigator.clipboard.writeText(url);
    toast("Share link copied: " + url);
  };
}

// --- Analytics (Insights tab) ----------------------------------------------

async function loadAnalytics(jobId) {
  const a = await api(`/v1/videos/${jobId}/analytics`);
  state.analytics = a;
  renderKpis(a);
  renderRetention(a);
  renderSegments(a);
  await renderQuizAnalytics(jobId);
}

function renderKpis(a) {
  const kpis = [
    { val: a.total_views, label: "Total views" },
    { val: a.unique_views, label: "Unique viewers" },
    { val: fmtPct(a.completion_rate), label: "Completion rate" },
    {
      val: a.rewatch_segments.reduce((s, r) => s + r.count, 0),
      label: "Rewatch events",
    },
  ];
  const box = document.getElementById("kpis");
  box.innerHTML = "";
  kpis.forEach((k) => {
    box.appendChild(
      el("div", "kpi", `<div class="k-val">${k.val}</div><div class="k-label">${k.label}</div>`)
    );
  });
}

function renderRetention(a) {
  const W = 1000;
  const H = 220;
  const padL = 36;
  const padB = 26;
  const padT = 12;
  const dur = Math.max(1, a.duration_sec);
  const x = (sec) => padL + (sec / dur) * (W - padL - 8);
  const y = (pct) => padT + (1 - pct) * (H - padT - padB);

  const curve = a.retention_curve;
  let line = curve.map((p, i) => `${i ? "L" : "M"}${x(p.sec).toFixed(1)},${y(p.retained_pct).toFixed(1)}`).join(" ");
  const area = `${line} L${x(curve[curve.length - 1].sec).toFixed(1)},${y(0).toFixed(1)} L${x(0).toFixed(1)},${y(0).toFixed(1)} Z`;

  // Shade segments that need attention; draw concept boundaries.
  let bands = "";
  let rewatch = "";
  a.segments.forEach((s) => {
    if (s.needs_attention) {
      bands += `<rect x="${x(s.start_sec).toFixed(1)}" y="${padT}" width="${(x(s.end_sec) - x(s.start_sec)).toFixed(1)}" height="${H - padT - padB}" fill="rgba(255,92,108,0.12)"></rect>`;
    }
    bands += `<line x1="${x(s.start_sec).toFixed(1)}" y1="${padT}" x2="${x(s.start_sec).toFixed(1)}" y2="${H - padB}" stroke="#243044" stroke-dasharray="3 4"></line>`;
  });

  // Rewatch heatmap bars along the bottom.
  const maxRe = Math.max(1, ...a.rewatch_segments.map((r) => r.count));
  a.rewatch_segments.forEach((r) => {
    const h = (r.count / maxRe) * 16;
    rewatch += `<rect x="${x(r.start_sec).toFixed(1)}" y="${(H - padB - h).toFixed(1)}" width="${Math.max(2, x(1) - x(0)).toFixed(1)}" height="${h.toFixed(1)}" fill="#5b8cff" opacity="0.55"></rect>`;
  });

  // Gridlines at 0/50/100%.
  let grid = "";
  [0, 0.5, 1].forEach((g) => {
    grid += `<line x1="${padL}" y1="${y(g).toFixed(1)}" x2="${W - 8}" y2="${y(g).toFixed(1)}" stroke="#1a2130"></line>`;
    grid += `<text x="6" y="${(y(g) + 4).toFixed(1)}" fill="#8a96a8" font-size="11">${g * 100}%</text>`;
  });

  document.getElementById("retention-chart").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      ${grid}
      ${bands}
      <path d="${area}" fill="rgba(91,140,255,0.16)"></path>
      <path d="${line}" fill="none" stroke="#5b8cff" stroke-width="2.5"></path>
      ${rewatch}
    </svg>
    <div class="chart-legend">
      <span><span class="swatch" style="background:#5b8cff"></span>Retention</span>
      <span><span class="swatch" style="background:rgba(91,140,255,0.55)"></span>Rewatches</span>
      <span><span class="swatch" style="background:rgba(255,92,108,0.4)"></span>Drop-off hotspot</span>
    </div>`;
}

function renderSegments(a) {
  const box = document.getElementById("segment-list");
  box.innerHTML = "";
  a.segments.forEach((s) => {
    const row = el("div", "segment");
    row.appendChild(
      el(
        "div",
        "",
        `<div class="seg-name">${s.concept_name}</div>
         <div class="seg-time">${fmtTime(s.start_sec)}–${fmtTime(s.end_sec)}</div>`
      )
    );
    row.appendChild(
      el(
        "div",
        "seg-stat",
        `<div class="s-val">${fmtPct(s.retention)}</div><div class="s-lab">retention</div>`
      )
    );
    row.appendChild(
      el(
        "div",
        "seg-stat" + (s.needs_attention ? " alert" : ""),
        `<div class="s-val">${fmtPct(s.drop_off_pct)}</div><div class="s-lab">drop-off</div>`
      )
    );
    const action = el("div", "");
    if (s.needs_attention && s.fix_url) {
      const btn = el("a", "btn-fix", "Fix this section");
      btn.href = s.fix_url;
      btn.target = "_blank";
      action.appendChild(btn);
    } else {
      action.appendChild(el("span", "muted", "healthy"));
    }
    row.appendChild(action);
    box.appendChild(row);
  });
}

async function renderQuizAnalytics(jobId) {
  const box = document.getElementById("quiz-analytics");
  let q;
  try {
    q = await api(`/v1/videos/${jobId}/quiz/analytics`);
  } catch (e) {
    box.innerHTML = `<p class="muted">No quiz data yet.</p>`;
    return;
  }
  if (!q.attempts) {
    box.innerHTML = `<p class="muted">No quiz attempts yet.</p>`;
    return;
  }
  let html = `<div class="kpis" style="grid-template-columns:repeat(3,1fr);margin-bottom:14px">
    <div class="kpi"><div class="k-val">${q.attempts}</div><div class="k-label">Attempts</div></div>
    <div class="kpi"><div class="k-val">${fmtPct(q.pass_rate)}</div><div class="k-label">Pass rate</div></div>
    <div class="kpi"><div class="k-val">${fmtPct(q.average_score)}</div><div class="k-label">Average score</div></div>
  </div>`;
  html += `<p class="muted" style="margin:6px 0 10px">Most-missed questions</p>`;
  q.question_miss_rates
    .slice()
    .sort((a, b) => b.miss_rate - a.miss_rate)
    .forEach((m) => {
      const color = m.miss_rate >= 0.5 ? "#ff5c6c" : m.miss_rate >= 0.25 ? "#f5a623" : "#2ecc71";
      html += `<div class="bar-row">
        <div>${m.concept_name}</div>
        <div class="bar-track"><div class="bar-fill" style="width:${m.miss_rate * 100}%;background:${color}"></div></div>
        <div style="text-align:right">${fmtPct(m.miss_rate)}</div>
      </div>`;
    });
  box.innerHTML = html;
}

// --- Quiz editor (Knowledge check tab) -------------------------------------

async function loadQuiz(jobId) {
  const box = document.getElementById("quiz-editor");
  let quiz;
  try {
    quiz = await api(`/v1/videos/${jobId}/quiz`);
  } catch (e) {
    box.innerHTML = `<p class="muted">No quiz. Click Regenerate to create one from the concept map.</p>`;
    state.quiz = null;
    document.getElementById("quiz-status").textContent = "";
    return;
  }
  state.quiz = quiz;
  const badge = document.getElementById("quiz-status");
  badge.textContent = quiz.status;
  badge.className = "badge " + quiz.status;

  box.innerHTML = "";
  quiz.questions.forEach((q, i) => {
    box.appendChild(renderQuestionEditor(jobId, q, i));
  });
}

function renderQuestionEditor(jobId, q, i) {
  const wrap = el("div", "q-edit");
  const head = el("div", "q-head");
  head.appendChild(el("span", "badge tag", q.concept_name));
  if (q.tests_argument) head.appendChild(el("span", "muted", "tests the argument"));
  wrap.appendChild(head);

  const prompt = el("textarea");
  prompt.value = q.prompt;
  wrap.appendChild(prompt);

  const optInputs = [];
  q.options.forEach((opt, idx) => {
    const row = el("div", "q-opt");
    const radio = el("input");
    radio.type = "radio";
    radio.name = `correct_${q.id}`;
    radio.checked = idx === q.correct_index;
    const text = el("input");
    text.type = "text";
    text.value = opt;
    row.appendChild(radio);
    row.appendChild(text);
    wrap.appendChild(row);
    optInputs.push({ radio, text });
  });

  const save = el("button", "btn-ghost q-save", "Save");
  save.onclick = async () => {
    const options = optInputs.map((o) => o.text.value);
    const correct_index = optInputs.findIndex((o) => o.radio.checked);
    await api(`/v1/videos/${jobId}/quiz/questions/${q.id}`, {
      method: "PATCH",
      body: JSON.stringify({
        prompt: prompt.value,
        options,
        correct_index: correct_index < 0 ? 0 : correct_index,
      }),
    });
    toast("Question saved.");
  };
  wrap.appendChild(save);
  return wrap;
}

// --- Tabs -------------------------------------------------------------------

function setupTabs() {
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.onclick = () => {
      document.querySelectorAll(".tab").forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById("tab-insights").classList.toggle("hidden", tab.dataset.tab !== "insights");
      document.getElementById("tab-quiz").classList.toggle("hidden", tab.dataset.tab !== "quiz");
    };
  });

  document.getElementById("regen-quiz").onclick = async () => {
    await api(`/v1/videos/${state.current.job_id}/quiz/generate`, { method: "POST" });
    await loadQuiz(state.current.job_id);
    toast("Quiz regenerated from the concept map.");
  };
  document.getElementById("publish-quiz").onclick = async () => {
    await api(`/v1/videos/${state.current.job_id}/quiz/publish`, { method: "POST" });
    await loadQuiz(state.current.job_id);
    toast("Quiz published. It now appears at the end of the video.");
  };
}

// --- Knowledge Gap Dashboard ------------------------------------------------

async function loadGaps() {
  const box = document.getElementById("gaps-table");
  let data;
  try {
    data = await api(`/v1/orgs/${ORG_ID}/knowledge-gaps`);
  } catch (e) {
    box.innerHTML = `<p class="muted">${e.message}</p>`;
    return;
  }
  box.innerHTML = "";
  const header = el("div", "gap-row header");
  header.innerHTML = `<div>Concept</div><div>Severity</div><div>Avg score</div><div>Missed by</div><div></div>`;
  box.appendChild(header);

  if (!data.gaps.length) {
    box.appendChild(el("p", "muted", "No quiz data across the org yet."));
    return;
  }

  data.gaps.forEach((g) => {
    const row = el("div", "gap-row");
    row.appendChild(
      el(
        "div",
        "",
        `<div style="font-weight:550">${g.concept_name}</div>
         <div class="muted" style="font-size:12px">from “${g.source_video_title}”</div>`
      )
    );
    row.appendChild(el("div", "", `<span class="sev ${g.severity}">${g.severity.replace("_", " ")}</span>`));

    const color = g.avg_score >= 0.8 ? "#2ecc71" : g.avg_score >= 0.6 ? "#f5a623" : "#ff5c6c";
    row.appendChild(
      el(
        "div",
        "",
        `<div class="bar-track"><div class="bar-fill" style="width:${g.avg_score * 100}%;background:${color}"></div></div>
         <div class="muted" style="font-size:12px;margin-top:4px">${fmtPct(g.avg_score)}</div>`
      )
    );
    row.appendChild(el("div", "", `${g.miss_count} learners`));

    const action = el("div", "");
    const btn = el("button", "btn-primary", "Fix this gap");
    btn.onclick = () => remediate(g);
    action.appendChild(btn);
    row.appendChild(action);
    box.appendChild(row);
  });
}

async function remediate(gap) {
  const res = await api(
    `/v1/orgs/${ORG_ID}/knowledge-gaps/${gap.concept_id}/remediate`,
    { method: "POST" }
  );
  toast(
    `Targeted video prompt ready for “${gap.concept_name}”:<br><br>
     <em>${res.prompt}</em><br><br>
     <a class="btn-primary" href="${res.studio_url}" target="_blank">Open in Simi Studio →</a>`,
    9000
  );
}

// --- Boot -------------------------------------------------------------------

function init() {
  const keyInput = document.getElementById("apikey");
  keyInput.value = apiKey();
  keyInput.onchange = () => {
    localStorage.setItem("simi_api_key", keyInput.value.trim());
    loadVideos();
  };

  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.onclick = () => showView(b.dataset.view);
  });

  setupTabs();
  loadVideos();
}

init();
