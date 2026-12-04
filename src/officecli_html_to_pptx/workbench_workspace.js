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

function enableWorkspaceResizing(savedSizes) {
  const workspace = ui("workspace");
  for (const handle of workspace.querySelectorAll(".workspace-divider")) {
    const pane = handle.dataset.pane;
    const panel = ui(handle.getAttribute("aria-controls"));
    const vertical = handle.getAttribute("aria-orientation") === "vertical";
    const dimension = vertical ? "width" : "height";
    const coordinate = vertical ? "clientX" : "clientY";
    const canvas = vertical ? ui("preview-panel") : viewport;
    const direction = pane === "rail" ? 1 : -1;
    const property = "--" + pane + "-size";
    let drag = null;
    let saving = Promise.resolve();

    if (Number.isInteger(savedSizes[pane])) workspace.style.setProperty(property, savedSizes[pane] + "px");

    function bounds() {
      const css = getComputedStyle(handle);
      const min = parseInt(css.getPropertyValue("--" + pane + "-min"), 10);
      const canvasMin = parseInt(css.getPropertyValue("--canvas-min-" + dimension), 10);
      const size = Math.round(panel.getBoundingClientRect()[dimension]);
      const max = Math.max(min, Math.floor(size + canvas.getBoundingClientRect()[dimension] - canvasMin));
      return {min, max, size};
    }
    function setSize(value) {
      const {min, max} = bounds();
      const size = Math.round(Math.max(min, Math.min(max, value)));
      workspace.style.setProperty(property, size + "px");
      return size;
    }
    function save(size) {
      saving = saving.then(() => api("/api/workspace/layout", {
        method: "POST", keepalive: true, body: JSON.stringify({pane, size}),
      })).catch(() => {
        message.dataset.tone = "error";
        message.textContent = "工作区尺寸已调整，未能保存到下次使用。";
      });
    }
    function reset() {
      workspace.style.removeProperty(property);
      save(null);
    }
    const observer = new ResizeObserver(() => {
      if (!handle.offsetWidth || !handle.offsetHeight) return;
      const {min, max, size} = bounds();
      handle.setAttribute("aria-valuemin", min);
      handle.setAttribute("aria-valuemax", max);
      handle.setAttribute("aria-valuenow", size);
      handle.setAttribute("aria-valuetext", size + " 像素");
    });
    observer.observe(panel);
    observer.observe(canvas);

    handle.addEventListener("pointerdown", event => {
      if (event.button !== 0 || !event.isPrimary || document.body.hasAttribute("data-resizing")) return;
      const {size} = bounds();
      drag = {id: event.pointerId, start: event[coordinate], size, last: size, previous: workspace.style.getPropertyValue(property)};
      handle.focus({preventScroll: true});
      handle.setPointerCapture(event.pointerId);
      document.body.dataset.resizing = dimension;
      event.preventDefault();
    });
    function move(event) {
      if (drag && event.pointerId === drag.id) {
        drag.last = setSize(drag.size + direction * (event[coordinate] - drag.start));
      }
    }
    function finish(pointerId, cancel) {
      if (!drag || drag.id !== pointerId) return;
      if (cancel || drag.size === drag.last) workspace.style.setProperty(property, drag.previous);
      else save(drag.last);
      drag = null;
      delete document.body.dataset.resizing;
      if (handle.hasPointerCapture(pointerId)) handle.releasePointerCapture(pointerId);
    }
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", event => { move(event); finish(event.pointerId, false); });
    handle.addEventListener("pointercancel", event => finish(event.pointerId, true));
    handle.addEventListener("lostpointercapture", event => finish(event.pointerId, true));
    window.addEventListener("blur", () => { if (drag) finish(drag.id, true); });
    handle.addEventListener("dblclick", reset);
    handle.addEventListener("keydown", event => {
      if (drag) {
        if (event.key === "Escape") finish(drag.id, true);
        return;
      }
      const {min, max, size} = bounds();
      const previous = vertical ? "ArrowLeft" : "ArrowUp";
      const next = vertical ? "ArrowRight" : "ArrowDown";
      if (event.key === "Enter") reset();
      else if (event.key === previous) save(setSize(size - direction * 16));
      else if (event.key === next) save(setSize(size + direction * 16));
      else if (event.key === "Home") save(setSize(min));
      else if (event.key === "End") save(setSize(max));
      else return;
      event.preventDefault();
    });
  }
}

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

const diagnosticAdvice = {
  missing_slides: ["找不到幻灯片", "给每页内容的外层元素添加 slide 类，再点击「检查」。"],
  invalid_author_canvas: ["页面尺寸无法导出", "将这页的宽高设为 1920 × 1080 像素或 960 × 540 像素，再点击「检查」。"],
  unsupported_visible_tag: ["此类网页对象无法导出", "可将对象换成嵌入 HTML 的静态图片，或移除该对象，再点击「检查」。"],
  unsupported_picture_source: ["图片没有嵌入 HTML", "将图片嵌入 HTML（data:image 格式），再点击「检查」。"],
  external_resource: ["稿件引用了外部文件", "将图片、字体、样式或脚本嵌入 HTML，或移除相应的外部引用，再点击「检查」。"],
  unsupported_hyperlink: ["文字中的链接无法导出", "如需保留文字，移除链接的 href 属性，再点击「检查」。"],
  unsupported_line_height: ["文字行高无法导出", "将行高设为正数，例如 1.5 或 24px，再点击「检查」。"],
  unsupported_paragraph_margin: ["段落边距无法导出", "把边距改为 0 或非负的像素值，例如 12px，再点击「检查」。"],
  unsupported_text_alignment: ["文字对齐方式无法导出", "改用左对齐、居中、右对齐或两端对齐，再点击「检查」。"],
  unsupported_text_direction: ["文字方向无法导出", "将 direction 改为 ltr 或 rtl，再点击「检查」。"],
  unsupported_text_decoration: ["文字装饰无法导出", "移除文字装饰，或只保留下划线，再点击「检查」。"],
  invalid_table_matrix: ["表格缺少行或单元格", "补齐表格的行和单元格，再点击「检查」。"],
  table_hole: ["表格有一行缺少单元格", "检查该行与相邻行的列数及合并范围，补齐空缺后再检查。"],
  multi_paragraph_list_item: ["列表条目的结构无法导出", "将每个条目整理成一个段落，多段内容可拆成多个条目。"],
  invalid_chart_spec_json: ["图表数据格式有误", "打开图表的数据定义，检查引号、逗号和括号，修正后再检查。"],
  chart_category_limit: ["图表中的分类过多", "将分类减到 12 项以内，或拆成多张图表，再点击「检查」。"],
  nested_list: ["多层列表无法导出", "将嵌套的条目拆成单层列表，再点击「检查」。"],
  list_item_hard_break: ["列表条目里有硬换行", "将换行后的内容拆成单独的条目，再点击「检查」。"],
  dirty_draft: ["草稿还没有保存", "点击「保存 HTML」，再导出 PPTX。"],
  source_conflict: ["原文件已在其他程序中修改", "先保留当前草稿的副本，核对外部修改后重新打开文件。"],
  stale_contract_check: ["修改后需要重新检查", "保存当前 HTML，再点击「检查」。"],
  build_in_progress: ["正在导出这份稿件", "等待当前导出完成，可在「导出记录」中查看结果。"],
  runtime_not_ready: ["导出组件尚未就绪", "请确认桌面安装包已完整解压，再打开页幕重试。"],
};

function diagnosticAdviceFor(item, location, fromBuild = false) {
  if (location.gradient) {
    if (location.background_pages?.length) {
      const fallback = location.solid_color ? `，可沿用原稿底色 ${location.solid_color}` : "";
      return ["这种渐变背景无法导出", `点击下方问题页的背景按钮，改成纯色或双色线性渐变${fallback}，然后点击「应用背景」。`];
    }
    const open = location.line ? "点击「定位源码」" : "打开源码";
    return ["渐变背景无法导出", location.solid_color
      ? `${open}，删掉设置渐变的那条背景样式，保留已有的纯色底色 ${location.solid_color}，再点「检查」。`
      : `${open}，把渐变背景改成纯色，再点「检查」。`];
  }
  if (item.code === "unsupported_visible_tag") {
    const kind = {canvas:"网页画布", video:"视频", audio:"音频", iframe:"内嵌网页", object:"嵌入对象", embed:"嵌入对象"}[location.tag];
    if (kind) return [kind + "无法导出", diagnosticAdvice[item.code][1]];
  }
  if (item.code === "unsupported_visible_css") {
    const prop = location.property || "";
    const label = {background:"背景", "background-image":"背景图像", transform:"变形效果",
      "writing-mode":"文字排版方向", "box-shadow":"阴影", filter:"滤镜"}[prop];
    return [label ? `当前${label}样式无法导出` : `当前样式${prop ? "（" + prop + "）" : ""}无法导出`,
      `打开源码，调整或移除${prop ? " " + prop + " " : "对应的"}样式，再点击「检查」。`];
  }
  return diagnosticAdvice[item.code] || (item.blocking
    ? [fromBuild ? "PPTX 导出失败" : "此处内容未通过导出检查", "展开「技术详情」查看具体原因。反馈问题时，可附上其中的错误信息。"]
    : ["还有一项需要核对", "导出后，请在成品中核对这一项。可以展开「技术详情」查看原始提示。"]);
}

function diagnosticButton(label, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.addEventListener("click", action);
  return button;
}

async function showDiagnosticSlide(number, sha, editBackground = false) {
  if (!requireAppliedInspector("前往问题页") || !await finishCanvasText()) return;
  if (preview?.draft_sha256 !== sha || previewStatus.dataset.status !== "CURRENT") await refreshPreview();
  if (preview?.status === "CURRENT" && preview.draft_sha256 === sha && number <= preview.slide_count &&
      snapshot.draft_sha256 === sha && editorMatchesText(editor.value, snapshot.text)) {
    selectSlide(number);
    if (editBackground) tellCanvas("reselect", {marker: `wb-slide-${number}`});
  }
}

function paintBackgroundControls() {
  const mode = ui("bg-mode").value;
  ui("bg-color").parentElement.hidden = mode !== "solid";
  for (const key of ["start", "end", "angle"]) ui("bg-" + key).parentElement.hidden = mode !== "linear";
  const swatch = ui("background-swatch");
  swatch.hidden = mode === "other";
  swatch.style.background = mode === "linear"
    ? `linear-gradient(${ui("bg-angle").value || 0}deg, ${ui("bg-start").value}, ${ui("bg-end").value})`
    : ui("bg-color").value;
}

function showPageBackground(values) {
  ui("page-background-fields").hidden = !values;
  inspectorContent.hidden = inspectorAppearance.hidden = Boolean(values);
  inspectorApply.textContent = values ? "应用背景" : "应用到草稿";
  if (!values) return;
  for (const key of ["mode", "color", "start", "end", "angle"]) ui("bg-" + key).value = values[key];
  ui("bg-mode").options[0].hidden = values.mode !== "other";
  paintBackgroundControls();
}

function stageBackground(event) {
  paintBackgroundControls();
  stageInspectorEdit(event.target, "page-background", {kind: "page-background", mode: ui("bg-mode").value,
    color: ui("bg-color").value, start: ui("bg-start").value, end: ui("bg-end").value, angle: ui("bg-angle").valueAsNumber});
}
ui("page-background-fields").addEventListener("input", stageBackground);
ui("page-background-fields").addEventListener("change", stageBackground);
ui("edit-page-background").addEventListener("click", () => {
  if (snapshot) showDiagnosticSlide(requestedSlide, snapshot.draft_sha256, true);
});

function showDiagnosticLine(line) {
  selectPanel("source");
  const lines = editor.value.split("\n", line);
  if (lines.length !== line) return;
  const offset = lines.join("\n").length - lines[line - 1].trimStart().length;
  editor.focus({preventScroll:true});
  editor.setSelectionRange(offset, offset);
  locateSourceLine(line);
}

let lastDiagnosticView = "";
function paintDiagnostics(documentState, matchesDraft, buildResult) {
  const checked = documentState.contract_check || {};
  const stale = !matchesDraft || checked.stale;
  const latest = documentState.build;
  const buildItems = buildResult?.diagnostics || (latest?.initiating_sha256 === documentState.draft_sha256 && latest.diagnostics);
  const fromBuild = matchesDraft && Boolean(buildItems?.length);
  const checkedItems = checked.diagnostics || [];
  const items = fromBuild ? buildItems : stale ? [] : checkedItems;
  const places = checked.source_navigation || [];
  const viewKey = stale && !fromBuild ? "stale" : JSON.stringify([documentState.draft_sha256, stale, checked.status, fromBuild, items, places]);
  if (viewKey === lastDiagnosticView) return;
  lastDiagnosticView = viewKey;
  diagnostics.replaceChildren();
  ui("diagnostics-count").textContent = String(items.length);
  if (!items.length) {
    diagnostics.textContent = stale ? "草稿已修改，请重新检查以查看当前问题。" : checked.status === "PASS"
      ? "检查通过，没有发现阻止导出的问题。" : "点击上方「检查」，查看哪些内容可以导出到 PPTX。";
    return;
  }
  items.forEach((item, index) => {
    const checkIndex = fromBuild ? checkedItems.findIndex(d => d.code === item.code &&
      d.source_object === item.source_object && d.message === item.message) : index;
    const location = !stale && places[checkIndex] || {};
    const [title, fix] = diagnosticAdviceFor(item, location, fromBuild);
    const card = ui("diagnostic-card").content.firstElementChild.cloneNode(true);
    card.classList.toggle("blocking", item.blocking);
    card.querySelector(".diagnostic-impact").textContent = item.blocking ? "阻止导出" : "提醒";
    card.querySelector("h3").textContent = title;
    card.querySelector("p").textContent = fix;
    const actions = card.querySelector("nav");
    const pages = location.slides || (item.source_slide > 0 ? [item.source_slide] : []);
    const jump = page => showDiagnosticSlide(page, documentState.draft_sha256);
    for (const page of location.background_pages || []) {
      actions.append(diagnosticButton(`修改第 ${page} 页背景`, () => showDiagnosticSlide(page, documentState.draft_sha256, true)));
    }
    if (pages.length === 1) actions.append(diagnosticButton(`查看第 ${pages[0]} 页`, () => jump(pages[0])));
    if (pages.length > 1) {
      const picker = document.createElement("select");
      picker.setAttribute("aria-label", "查看相关页面");
      picker.add(new Option(`查看相关的 ${pages.length} 页…`, ""));
      for (const page of pages) picker.add(new Option(`第 ${page} 页`, page));
      picker.addEventListener("change", () => {
        if (picker.value) jump(Number(picker.value));
        picker.value = "";
      });
      actions.append(picker);
    }
    if (location.line) actions.append(diagnosticButton(`定位源码 · 第 ${location.line} 行`, () => showDiagnosticLine(location.line)));
    card.querySelector("pre").textContent = [[item.code, item.severity, item.blocking ? "BLOCK" : ""].filter(Boolean).join(" · "), item.message, item.source_object, item.remediation].filter(Boolean).join("\n");
    diagnostics.append(card);
  });
}
ui("workflow-check").addEventListener("click", () => selectPanel("diagnostics", true));

const buildLabels = {
  IDLE:"待导出 PPTX", BUILDING:"正在导出 PPTX", ERROR:"导出失败", BLOCK:"导出受阻",
  STALE:"已有旧版本", PASS:"已导出", PASS_WITH_FINDINGS:"已导出", VISUAL_REVIEW_REQUIRED:"已导出",
};
const fileLabels = {
  CLEAN:"已保存", SAVED:"已保存", DIRTY:"未保存", SAVING:"保存中", CONFLICT:"文件冲突",
  ERROR:"操作失败", STALE:"版本已过期", CHECKING:"检查中", BUILDING:"正在导出 PPTX",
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
  let captionCheck = ({PASS:"检查通过", UNKNOWN:"待检查", STALE:"需重新检查", BLOCK:"检查未通过", ERROR:"检查失败"})[checkState] || checkState;
  if (checkState === "BLOCK") {
    const checked = documentState.contract_check;
    const blockers = (checked?.diagnostics || []).filter(item => item.blocking);
    if (blockers.length === 1) {
      const place = checked.source_navigation?.[checked.diagnostics.indexOf(blockers[0])] || {};
      const where = place.slides?.length === 1 ? `第 ${place.slides[0]} 页 · ` : "";
      captionCheck = where + diagnosticAdviceFor(blockers[0], place)[0] + " ›";
    } else if (blockers.length) captionCheck = `${blockers.length} 个问题阻止导出 · 查看 ›`;
  }
  badge("workflow-check", captionCheck, checkState === "PASS" ? "ok" : ["BLOCK","ERROR"].includes(checkState) ? "error" : "idle");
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
  if (!records.length) { list.textContent = "本次会话尚未导出 PPTX。"; return; }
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
