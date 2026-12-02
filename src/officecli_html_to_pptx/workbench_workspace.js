// Workspace chrome shares the editor's session and selection lifecycle.
const ui = id => document.getElementById(id);
const tabs = Array.from(document.querySelectorAll('[role="tab"][data-panel]'));
const baseName = path => (path || "").split(/[\\/]/).pop();
let sourceLines = [];
let renderedSource = null;
let activeLine = 0;
let sourceFrame = 0;
let latestArtifactPath = "";
let artifactActionBusy = false;

function selectPanel(name, focusTab = false) {
  setDockCollapsed(false);
  for (const tab of tabs) {
    const active = tab.dataset.panel === name;
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
    ui(tab.dataset.panel + "-panel").hidden = !active;
    if (active && focusTab) tab.focus();
  }
  if (name === "source") queueSourcePaint();
}

function setDockCollapsed(collapsed) {
  const toggle = ui("dock-toggle");
  ui("preview-panel").classList.toggle("dock-collapsed", collapsed);
  toggle.setAttribute("aria-expanded", String(!collapsed));
  toggle.title = collapsed ? "展开下方面板" : "收起下方面板";
  toggle.setAttribute("aria-label", toggle.title);
}
ui("dock-toggle").addEventListener("click", () => {
  setDockCollapsed(!ui("preview-panel").classList.contains("dock-collapsed"));
});

tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => selectPanel(tab.dataset.panel));
  tab.addEventListener("keydown", event => {
    const next = {ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1}[event.key];
    if (next === undefined) return;
    event.preventDefault();
    selectPanel(tabs[(next + tabs.length) % tabs.length].dataset.panel, true);
  });
});
ui("slide-picker").addEventListener("change", event => selectSlide(event.target.value));
ui("fit-canvas").addEventListener("click", () => { zoom.value = "fit"; sizeCanvas(); });
ui("rail-toggle").addEventListener("click", event => {
  const collapsed = document.body.classList.toggle("rail-collapsed");
  event.currentTarget.setAttribute("aria-expanded", String(!collapsed));
  event.currentTarget.setAttribute("aria-label", collapsed ? "展开页面栏" : "收起页面栏");
  event.currentTarget.title = event.currentTarget.getAttribute("aria-label");
});

// Paint only visible lines, including for source files containing large data images.
function sourceRow(text) {
  const row = document.createElement("div");
  if (text.length > 4096) { row.textContent = text; return row; }
  const tokens = /(<\/?[\w:-]+|\/?>)|([\w:-]+)(?=\s*=)|("[^"]*"|'[^']*')/g;
  let end = 0;
  for (const token of text.matchAll(tokens)) {
    row.append(text.slice(end, token.index));
    const span = document.createElement("span");
    span.className = token[1] ? "code-tag" : token[2] ? "code-attr" : "code-string";
    span.textContent = token[0];
    row.append(span);
    end = token.index + token[0].length;
  }
  row.append(text.slice(end) || (text ? "" : " "));
  return row;
}

function paintSource() {
  sourceFrame = 0;
  if (!editor.clientHeight) return;
  if (renderedSource !== editor.value) {
    renderedSource = editor.value;
    sourceLines = renderedSource.split("\n");
  }
  const height = parseFloat(getComputedStyle(editor).lineHeight);
  const first = Math.floor(editor.scrollTop / height);
  const end = Math.min(sourceLines.length, first + Math.ceil(editor.clientHeight / height) + 1);
  const code = document.createElement("div"), numbers = document.createElement("div");
  for (let i = first; i < end; i++) {
    const row = sourceRow(sourceLines[i]);
    const number = document.createElement("div");
    number.textContent = String(i + 1);
    if (i + 1 === activeLine) row.className = number.className = "code-active";
    code.append(row);
    numbers.append(number);
  }
  const dy = first * height - editor.scrollTop;
  code.style.transform = `translate(${-editor.scrollLeft}px, ${dy}px)`;
  numbers.style.transform = `translateY(${dy}px)`;
  ui("source-code").replaceChildren(code);
  ui("source-lines").replaceChildren(numbers);
}
function queueSourcePaint() {
  if (!sourceFrame) sourceFrame = requestAnimationFrame(paintSource);
}
function locateSourceLine(line) {
  activeLine = line || 0;
  if (line && editor.clientHeight) {
    const height = parseFloat(getComputedStyle(editor).lineHeight);
    editor.scrollTop = Math.max(0, (line - 1) * height - editor.clientHeight / 2 + height);
  }
  queueSourcePaint();
}
editor.addEventListener("scroll", queueSourcePaint);
new ResizeObserver(queueSourcePaint).observe(editor);

const buildLabels = {
  IDLE:"待构建", BUILDING:"构建中", ERROR:"构建失败", BLOCK:"构建受阻",
  STALE:"已有旧版本", PASS:"已生成", PASS_WITH_FINDINGS:"已生成", VISUAL_REVIEW_REQUIRED:"已生成",
};
const fileLabels = {
  CLEAN:"已保存", SAVED:"已保存", DIRTY:"未保存", SAVING:"保存中", CONFLICT:"文件冲突",
  ERROR:"操作失败", STALE:"版本已过期", CHECKING:"检查中", BUILDING:"构建中",
};
function badge(id, text, tone) {
  const node = ui(id);
  node.textContent = text;
  node.dataset.tone = tone;
}
function fileState(status) {
  state.textContent = status;
  const tone = ["CLEAN","SAVED"].includes(status) ? "ok" :
    ["CONFLICT","ERROR"].includes(status) ? "error" : "warn";
  badge("file-state", fileLabels[status] || status, tone);
  badge("workflow-save", tone === "ok" ? "草稿已保存" : fileLabels[status] || status, tone);
}
function paintWorkflow(documentState, matchesDraft) {
  const checkState = matchesDraft ? documentState.contract_status : "STALE";
  badge("workflow-check", ({PASS:"检查通过", UNKNOWN:"待检查", STALE:"需重新检查", BLOCK:"检查未通过", ERROR:"检查失败"})[checkState] || checkState,
    checkState === "PASS" ? "ok" : ["BLOCK","ERROR"].includes(checkState) ? "error" : "idle");
  const latest = documentState.build || {};
  const isOld = latest.artifact_pair_complete && (!matchesDraft ||
    latest.initiating_sha256 !== documentState.draft_sha256 || latest.initiating_sha256 !== documentState.disk_sha256);
  const status = isOld ? "STALE" : latest.status || "IDLE";
  const revision = baseName(latest.target_pptx).match(/-(r\d+)\.pptx$/i)?.[1];
  const caption = buildLabels[status] || status;
  badge("workflow-build", revision ? revision + " " + caption : caption,
    ["PASS","PASS_WITH_FINDINGS","VISUAL_REVIEW_REQUIRED"].includes(status) ? "ok" :
    ["ERROR","BLOCK"].includes(status) ? "error" : status === "STALE" ? "warn" : "idle");
  const review = ui("workflow-review");
  review.hidden = !latest.artifact_pair_complete || isOld || !["VISUAL_REVIEW_REQUIRED","PASS","PASS_WITH_FINDINGS"].includes(status);
  badge("workflow-review", status === "VISUAL_REVIEW_REQUIRED" ? "待视觉复核" : status === "PASS_WITH_FINDINGS" ? "复核有发现" : "复核通过",
    status === "PASS" ? "ok" : "warn");
}
function paintBuildRecords(records) {
  ui("build-count").textContent = String(records.length);
  const latest = records.slice().reverse().find(record => record.artifact_pair_complete);
  latestArtifactPath = latest?.target_pptx || "";
  ui("open-build").hidden = !latestArtifactPath;
  ui("reveal-build").hidden = !latestArtifactPath;
  const list = ui("build-records");
  list.replaceChildren();
  if (!records.length) { list.textContent = "本次会话暂无构建记录。"; return; }
  for (const record of records.slice().reverse()) {
    const row = document.createElement("div");
    row.className = "build-record";
    const name = document.createElement("strong");
    name.textContent = baseName(record.target_pptx);
    const status = document.createElement("span");
    status.textContent = record.status === "VISUAL_REVIEW_REQUIRED" ? "待视觉复核" : buildLabels[record.status] || record.status;
    row.append(name, status);
    if (record.artifact_pair_complete) {
      for (const [caption, path] of [["PPTX", record.target_pptx], ["证据目录", record.target_evidence]]) {
        const line = document.createElement("code");
        line.textContent = caption + " · " + path;
        row.append(line);
      }
      const actions = document.createElement("div");
      actions.className = "build-record-actions";
      for (const [action, label] of [["open", "打开 PPTX"], ["reveal", "在文件管理器中定位"]]) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = label;
        button.addEventListener("click", () => performArtifactAction(action, record.target_pptx));
        actions.append(button);
      }
      row.append(actions);
    }
    list.append(row);
  }
}

async function performArtifactAction(action, target = latestArtifactPath) {
  if (!target || artifactActionBusy) return;
  artifactActionBusy = true;
  ui("open-build").disabled = true;
  ui("reveal-build").disabled = true;
  message.dataset.tone = "";
  message.textContent = action === "open" ? "正在请求系统打开 PPTX。" : "正在定位 PPTX。";
  try {
    const result = await api("/api/build-artifact-action", {
      method: "POST",
      body: JSON.stringify({action, target_pptx: target}),
    });
    message.dataset.tone = "";
    message.textContent = action === "open" ? "已请求系统打开 PPTX。" : result.mode === "directory"
      ? "已请求打开 PPTX 所在目录。" : "已请求在文件管理器中定位 PPTX。";
  } catch (error) {
    showError(error);
  } finally {
    artifactActionBusy = false;
    ui("open-build").disabled = false;
    ui("reveal-build").disabled = false;
  }
}

ui("open-build").addEventListener("click", () => performArtifactAction("open"));
ui("reveal-build").addEventListener("click", () => performArtifactAction("reveal"));
document.addEventListener("keydown", event => {
  if (event.defaultPrevented || event.repeat || !event.altKey || !event.shiftKey || event.ctrlKey || event.metaKey ||
      event.target.closest?.("input, textarea, select, [contenteditable='true'], [role='textbox']")) return;
  const action = event.code === "KeyO" ? "open" : event.code === "KeyF" ? "reveal" : null;
  if (!action || !latestArtifactPath) return;
  event.preventDefault();
  performArtifactAction(action);
});
