"use strict";

const state = {
  currentProjectId: localStorage.getItem("ace-workbench-project") || null,
  data: null,
  filter: "all",
  polling: null,
  formInitialized: false,
};

const $ = (selector) => document.querySelector(selector);
const projectList = $("#project-list");
const workspace = $("#project-workspace");
const emptyState = $("#empty-state");
const candidateList = $("#candidate-list");
const jobList = $("#job-list");
const form = $("#generation-form");

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function shortId(value) {
  return String(value || "").slice(0, 8);
}

function toast(message, error = false) {
  const element = $("#toast");
  element.textContent = message;
  element.classList.toggle("error", error);
  element.hidden = false;
  clearTimeout(element._timer);
  element._timer = setTimeout(() => {
    element.hidden = true;
  }, error ? 8000 : 3500);
}

async function api(url, options = {}) {
  const headers = new Headers(options.headers || {});
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(url, { ...options, headers });
  const raw = await response.text();
  let payload = null;
  try {
    payload = raw ? JSON.parse(raw) : {};
  } catch {
    payload = { detail: raw };
  }
  if (!response.ok) {
    const detail = payload?.detail || payload?.error || `HTTP ${response.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return payload;
}

async function refreshHealth() {
  const element = $("#service-status");
  try {
    const health = await api("/api/health");
    const aceOk = Boolean(health.ace_step?.ok);
    element.className = `service-status ${aceOk ? "ok" : "error"}`;
    element.textContent = aceOk
      ? `Workbench / ACE-Step ready · queue ${health.queue_size}`
      : "Workbench ready / ACE-Step offline";
  } catch (error) {
    element.className = "service-status error";
    element.textContent = `Service error: ${error.message}`;
  }
}

async function refresh({ quiet = false } = {}) {
  const query = state.currentProjectId
    ? `?project_id=${encodeURIComponent(state.currentProjectId)}`
    : "";
  try {
    const data = await api(`/api/bootstrap${query}`);
    state.data = data;
    if (data.project && data.project.id !== state.currentProjectId) {
      state.currentProjectId = data.project.id;
      localStorage.setItem("ace-workbench-project", data.project.id);
    }
    if (!data.project && data.projects.length && state.currentProjectId) {
      state.currentProjectId = data.projects[0].id;
      return refresh({ quiet });
    }
    render();
  } catch (error) {
    if (!quiet) toast(error.message, true);
  }
}

function render() {
  renderProjects();
  if (!state.data?.project) {
    workspace.hidden = true;
    emptyState.hidden = false;
    return;
  }
  workspace.hidden = false;
  emptyState.hidden = true;
  renderProject();
  renderProfiles();
  renderCandidates();
  renderJobs();
}

function renderProjects() {
  const projects = state.data?.projects || [];
  if (!projects.length) {
    projectList.innerHTML = '<p class="hint">まだありません。</p>';
    return;
  }
  projectList.innerHTML = projects
    .map(
      (project) => `
        <button class="project-item ${project.id === state.currentProjectId ? "active" : ""}"
                data-project-id="${escapeHtml(project.id)}" type="button">
          <strong>${escapeHtml(project.name)}</strong>
          <small>${Number(project.candidate_count || 0)} candidates</small>
        </button>
      `,
    )
    .join("");
}

function renderProject() {
  const project = state.data.project;
  $("#project-name").textContent = project.name;
  const label = $("#reference-label");
  const player = $("#reference-player");
  const deleteButton = $("#delete-reference");
  if (project.reference_url) {
    label.textContent = project.reference_path.split("/").pop();
    player.src = project.reference_url;
    player.hidden = false;
    deleteButton.hidden = false;
  } else {
    label.textContent = "未設定";
    player.removeAttribute("src");
    player.hidden = true;
    deleteButton.hidden = true;
  }
}

function renderProfiles() {
  const select = $("#profile");
  const profiles = state.data.profiles;
  const previous = select.value || "draft";
  const signature = Object.keys(profiles).join("|");
  if (select.dataset.signature !== signature) {
    select.innerHTML = Object.values(profiles)
      .map(
        (profile) =>
          `<option value="${escapeHtml(profile.name)}">${escapeHtml(profile.label)}</option>`,
      )
      .join("");
    select.dataset.signature = signature;
  }
  if (profiles[previous]) select.value = previous;
  updateProfileDescription();

  if (!state.formInitialized) {
    const limits = state.data.limits;
    $("#duration").value = limits.default_duration;
    $("#batch-size").value = limits.default_batch_size;
    $("#reference-strength").value = limits.default_reference_strength;
    $("#duration").min = limits.min_duration;
    $("#duration").max = limits.max_duration;
    $("#batch-size").max = limits.max_batch_size;
    state.formInitialized = true;
  }
}

function updateProfileDescription() {
  const profile = state.data?.profiles?.[$("#profile").value];
  $("#profile-description").textContent = profile
    ? `${profile.description} ${profile.model} / ${profile.inference_steps} steps`
    : "";
}

function candidateVisible(candidate) {
  return state.filter === "all" || candidate.review_status === state.filter;
}

function renderCandidates() {
  const candidates = (state.data?.candidates || []).filter(candidateVisible);
  if (!candidates.length) {
    candidateList.innerHTML = '<div class="muted-empty">表示する候補がありません。</div>';
    return;
  }
  candidateList.innerHTML = candidates.map(candidateCardHtml).join("");
}

function candidateCardHtml(candidate) {
  const result = candidate.metadata?.ace_result || {};
  const metas = result.metas || {};
  const seed = result.seed_value || candidate.request?.ui?.seed || "—";
  const bpm = metas.bpm || candidate.request?.ui?.bpm || "auto";
  const duration = metas.duration || candidate.request?.ui?.duration || "—";
  const stems = candidate.stems || {};
  const hasStems = Object.keys(stems).length === 4;
  const hasExport = Boolean(candidate.export_path);

  const stemHtml = hasStems
    ? `
      <div class="stem-list">
        ${["drums", "bass", "other", "vocals"]
          .map(
            (stem) => `
              <div class="stem-row">
                <span>${stem}</span>
                <audio controls preload="metadata" src="${escapeHtml(stems[stem])}"></audio>
              </div>
            `,
          )
          .join("")}
      </div>
    `
    : "";

  return `
    <article class="candidate-card" data-candidate-id="${escapeHtml(candidate.id)}"
             data-status="${escapeHtml(candidate.review_status)}">
      <div>
        <div class="candidate-title">
          <div>
            <h3>${escapeHtml(candidate.profile)} / ${escapeHtml(candidate.model)}</h3>
            <code>${escapeHtml(shortId(candidate.id))}</code>
          </div>
          <span class="badge">${escapeHtml(candidate.review_status)}</span>
        </div>
        <div class="candidate-meta">
          <span class="badge">seed ${escapeHtml(seed)}</span>
          <span class="badge">${escapeHtml(bpm)} BPM</span>
          <span class="badge">${escapeHtml(duration)} sec</span>
          <span class="badge">${escapeHtml(metas.keyscale || candidate.request?.ui?.key_scale || "key auto")}</span>
        </div>
        ${
          candidate.audio_url
            ? `<audio controls preload="metadata" src="${escapeHtml(candidate.audio_url)}"></audio>`
            : '<p class="hint">Audio file missing</p>'
        }
        <div class="prompt-preview">${escapeHtml(candidate.prompt || "(prompt empty)")}</div>
        <div class="status-buttons">
          ${[
            ["unreviewed", "未評価"],
            ["starred", "★ Star"],
            ["kept", "✓ Keep"],
            ["rejected", "Reject"],
          ]
            .map(
              ([value, label]) => `
                <button type="button" class="status-button ${
                  candidate.review_status === value ? "active" : ""
                }" data-action="status" data-value="${value}">${label}</button>
              `,
            )
            .join("")}
        </div>
      </div>
      <div class="candidate-side">
        <textarea class="candidate-note" placeholder="メモ。blur時に保存します。">${escapeHtml(candidate.note || "")}</textarea>
        <div class="candidate-actions">
          <button class="button secondary" type="button" data-action="reuse">条件をフォームへ</button>
          <button class="button secondary" type="button" data-action="reveal" data-target="candidate">Finder</button>
          <button class="button primary" type="button" data-action="separate">4-stem分離</button>
          <button class="button secondary" type="button" data-action="reveal" data-target="stems" ${
            hasStems ? "" : "disabled"
          }>Stemsを表示</button>
          <button class="button primary" type="button" data-action="export" ${
            hasStems ? "" : "disabled"
          }>DAW書き出し</button>
          <button class="button secondary" type="button" data-action="reveal" data-target="export" ${
            hasExport ? "" : "disabled"
          }>Outputを表示</button>
        </div>
        ${stemHtml}
      </div>
    </article>
  `;
}

function renderJobs() {
  const jobs = state.data?.jobs || [];
  if (!jobs.length) {
    jobList.innerHTML = '<div class="muted-empty">ジョブはありません。</div>';
    return;
  }
  jobList.innerHTML = jobs
    .map(
      (job) => `
        <div class="job-row">
          <span class="kind">${escapeHtml(job.kind)}</span>
          <span class="message" title="${escapeHtml(job.message)}">${escapeHtml(job.message)}</span>
          <span class="job-status ${escapeHtml(job.status)}">${escapeHtml(job.status)}</span>
          <div class="progress"><span style="width:${Math.round(Number(job.progress) * 100)}%"></span></div>
        </div>
      `,
    )
    .join("");
}

function currentCandidate(candidateId) {
  return state.data?.candidates?.find((candidate) => candidate.id === candidateId);
}

function populateForm(candidate) {
  const request = candidate.request?.ui || {};
  for (const [name, value] of Object.entries(request)) {
    const element = form.elements.namedItem(name);
    if (!element || value === null || value === undefined) continue;
    if (element.type === "checkbox") {
      element.checked = Boolean(value);
    } else {
      element.value = value;
    }
  }
  $("#seed").disabled = $("#random-seed").checked;
  updateProfileDescription();
  window.scrollTo({ top: form.getBoundingClientRect().top + window.scrollY - 110, behavior: "smooth" });
  toast("候補の条件をフォームへ戻しました。");
}

projectList.addEventListener("click", (event) => {
  const button = event.target.closest("[data-project-id]");
  if (!button) return;
  state.currentProjectId = button.dataset.projectId;
  localStorage.setItem("ace-workbench-project", state.currentProjectId);
  refresh();
});

$("#new-project").addEventListener("click", async () => {
  const name = window.prompt("プロジェクト名");
  if (!name?.trim()) return;
  try {
    const project = await api("/api/projects", {
      method: "POST",
      body: JSON.stringify({ name: name.trim() }),
    });
    state.currentProjectId = project.id;
    localStorage.setItem("ace-workbench-project", project.id);
    state.formInitialized = false;
    await refresh();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#reference-file").addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file || !state.currentProjectId) return;
  const data = new FormData();
  data.append("file", file);
  try {
    toast("参照音源をアップロード中…");
    await api(`/api/projects/${state.currentProjectId}/reference`, {
      method: "POST",
      body: data,
    });
    await refresh();
    toast("参照音源を設定しました。");
  } catch (error) {
    toast(error.message, true);
  } finally {
    event.target.value = "";
  }
});

$("#delete-reference").addEventListener("click", async () => {
  if (!state.currentProjectId || !window.confirm("参照音源の設定を解除しますか？ 過去の生成再現用ファイルは保持されます。")) return;
  try {
    await api(`/api/projects/${state.currentProjectId}/reference`, { method: "DELETE" });
    await refresh();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#profile").addEventListener("change", updateProfileDescription);
$("#random-seed").addEventListener("change", (event) => {
  $("#seed").disabled = event.target.checked;
  if (event.target.checked) $("#seed").value = "-1";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!state.currentProjectId) return;
  const data = new FormData(form);
  const random = $("#random-seed").checked;
  const bpmText = String(data.get("bpm") || "").trim();
  const body = {
    profile: data.get("profile"),
    prompt: data.get("prompt"),
    lyrics: data.get("lyrics"),
    vocal_language: data.get("vocal_language"),
    duration: Number(data.get("duration")),
    bpm: bpmText ? Number(bpmText) : null,
    key_scale: data.get("key_scale"),
    time_signature: data.get("time_signature"),
    batch_size: Number(data.get("batch_size")),
    use_random_seed: random,
    seed: random ? -1 : Number(data.get("seed")),
    reference_strength: Number(data.get("reference_strength")),
    audio_format: "wav",
  };
  const button = $("#generate-button");
  button.disabled = true;
  $("#form-message").textContent = "キューへ登録中…";
  try {
    await api(`/api/projects/${state.currentProjectId}/generate`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    await refresh({ quiet: true });
    toast("生成ジョブをキューへ登録しました。");
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
    $("#form-message").textContent = "";
  }
});

candidateList.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button || button.disabled) return;
  const card = button.closest("[data-candidate-id]");
  const candidateId = card?.dataset.candidateId;
  const candidate = currentCandidate(candidateId);
  if (!candidate) return;

  const action = button.dataset.action;
  if (action === "reuse") {
    populateForm(candidate);
    return;
  }

  try {
    button.disabled = true;
    if (action === "status") {
      await api(`/api/candidates/${candidateId}`, {
        method: "PATCH",
        body: JSON.stringify({ status: button.dataset.value }),
      });
    } else if (action === "separate") {
      await api(`/api/candidates/${candidateId}/separate`, { method: "POST" });
      toast("4-stem分離ジョブを登録しました。");
    } else if (action === "export") {
      await api(`/api/candidates/${candidateId}/export`, { method: "POST" });
      toast("DAW書き出しジョブを登録しました。");
    } else if (action === "reveal") {
      await api(`/api/candidates/${candidateId}/reveal`, {
        method: "POST",
        body: JSON.stringify({ target: button.dataset.target }),
      });
    }
    await refresh({ quiet: true });
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
});

candidateList.addEventListener("change", async (event) => {
  if (!event.target.matches(".candidate-note")) return;
  const card = event.target.closest("[data-candidate-id]");
  try {
    await api(`/api/candidates/${card.dataset.candidateId}`, {
      method: "PATCH",
      body: JSON.stringify({ note: event.target.value }),
    });
    toast("メモを保存しました。");
  } catch (error) {
    toast(error.message, true);
  }
});

document.querySelector(".candidate-filters").addEventListener("click", (event) => {
  const button = event.target.closest("[data-filter]");
  if (!button) return;
  state.filter = button.dataset.filter;
  document.querySelectorAll(".filter").forEach((item) => {
    item.classList.toggle("active", item === button);
  });
  renderCandidates();
});

$("#open-ace-studio").addEventListener("click", async () => {
  try {
    await api("/api/open/ace-studio", { method: "POST" });
  } catch (error) {
    toast(error.message, true);
  }
});

async function poll() {
  await refresh({ quiet: true });
  const hasActive = state.data?.jobs?.some((job) => ["queued", "running"].includes(job.status));
  const delay = hasActive ? 1800 : 5000;
  clearTimeout(state.polling);
  state.polling = setTimeout(poll, delay);
}

document.addEventListener("visibilitychange", () => {
  if (!document.hidden) {
    refresh({ quiet: true });
    refreshHealth();
  }
});

(async () => {
  await Promise.all([refresh(), refreshHealth()]);
  state.polling = setTimeout(poll, 2500);
  setInterval(refreshHealth, 15000);
})();
