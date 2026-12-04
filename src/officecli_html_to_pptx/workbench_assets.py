"""Embedded, dependency-free assets for the source-authoritative Workbench."""

from __future__ import annotations

from base64 import b64encode
from importlib.resources import files


INDEX_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>页幕 Yemu · HTML 幻灯片编辑与 PPTX 导出</title>
  <link rel="icon" type="image/png" href="__YEMU_ICON__">
  <style>
    :root {
      color-scheme: light;
      font: 14px/1.45 Inter, "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
      --canvas: #e9eef8;
      --surface: #fff;
      --surface-soft: #f6f8fc;
      --border: #d8e0ef;
      --ink: #17233a;
      --muted: #61708b;
      --accent: #4f46e5;
      --accent-soft: #eef0ff;
      --good: #168a43;
      --good-soft: #e1f4e8;
      --warning: #aa6100;
      --warning-soft: #fff0ca;
      --bad: #b42318;
      --shadow: 0 8px 28px rgb(25 48 84 / 12%);
    }
    * { box-sizing: border-box; }
    [hidden] { display: none !important; }
    body { margin: 0; width: 100%; height: 100vh; min-height: 620px; display: grid; grid-template-rows: auto minmax(0,1fr) 40px; overflow: hidden; background: var(--canvas); color: var(--ink); }
    button, input, select, textarea { font: inherit; }
    button { min-height: 36px; border: 1px solid var(--border); border-radius: 7px; padding: 6px 12px; background: var(--surface); color: var(--ink); cursor: pointer; transition: border-color .14s,box-shadow .14s; }
    button:hover:not(:disabled) { border-color: #9ba9c5; background: #f9faff; }
    button:active:not(:disabled) { transform: translateY(1px); }
    button:disabled { cursor: not-allowed; opacity: 1; color: #58647a; background: #edf0f5; border-color: #d5dbe6; }
    button.primary { border-color: var(--accent); color: #fff; background: var(--accent); }
    button.primary:hover:not(:disabled) { background: #4038c9; border-color: #4038c9; }
    button.primary:disabled { color: #535478; background: #e6e7f4; border-color: #c8cbe3; }
    button.quiet { border-color: transparent; background: transparent; }
    button.icon-button { display: inline-grid; place-items: center; width: 36px; padding: 4px; font-size: 18px; }
    button svg { width: 17px; height: 17px; flex: 0 0 auto; vertical-align: middle; }
    .top-actions button svg { width: 18px; height: 18px; }
    .canvas-toolbar button { display: inline-flex; align-items: center; justify-content: center; gap: 7px; margin: 0; }
    select { min-height: 36px; border: 1px solid var(--border); border-radius: 7px; padding: 5px 10px; background: var(--surface); color: var(--ink); }
    :focus-visible { outline: 3px solid #a5a0ff; outline-offset: 2px; }
    .sr-only { position: absolute !important; width: 1px !important; height: 1px !important; padding: 0 !important; margin: -1px !important; overflow: hidden !important; clip: rect(0,0,0,0) !important; white-space: nowrap !important; border: 0 !important; }
    .app-header { background: var(--surface); border-bottom: 1px solid var(--border); box-shadow: 0 2px 8px rgb(29 53 91 / 5%); z-index: 2; }
    .topbar { min-height: 38px; display: flex; align-items: center; gap: 12px; padding: 3px 16px; }
    .brand { flex: 0 0 auto; display: flex; align-items: center; gap: 6px; padding-right: 14px; border-right: 1px solid var(--border); }
    .brand > div { display: flex; align-items: baseline; gap: 8px; }
    .brand-mark { display: block; width: 26px; height: 26px; }
    .brand h1 { margin: 0; font-size: 17px; line-height: 1.1; }
    .brand h1 span { color: var(--muted); font-size: 13px; font-weight: 500; }
    .brand-product { display: block; color: var(--muted); font-size: 12px; line-height: 1.1; white-space: nowrap; }
    .document-meta { min-width: 0; flex: 1; display: flex; align-items: center; gap: 10px; }
    .document-icon { width: 20px; height: 20px; flex: 0 0 auto; color: #526483; }
    .project-path { flex: 0 0 auto; color: var(--muted); font-size: 13px; }
    #document-name { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 15px; }
    .file-state, .workflow-state { display: inline-flex; align-items: center; gap: 6px; border-radius: 999px; padding: 6px 12px; white-space: nowrap; font-weight: 650; }
    .file-state { padding: 3px 9px; color: var(--good); background: var(--good-soft); }
    .file-state[data-tone="warn"] { color: var(--warning); background: var(--warning-soft); }
    .file-state[data-tone="error"] { color: var(--bad); background: #fee4e2; }
    .top-actions { display: flex; align-items: center; gap: 8px; margin-left: auto; }
    .top-actions > button { min-height: 30px; padding-block: 3px; margin: 0; white-space: nowrap; }
    .top-actions > .icon-button { width: 30px; }
    .top-actions #save, .top-actions #check, .top-actions #build { min-width: 100px; }
    .workflow-row { min-height: 46px; display: flex; align-items: center; gap: 18px; padding: 4px 24px 8px; border-top: 1px solid #eff2f8; }
    .workflow-label { font-weight: 650; white-space: nowrap; }
    .workflow-steps { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
    .workflow-step { display: inline-flex; align-items: center; gap: 8px; min-height: 32px; padding: 5px 14px; border-radius: 999px; background: #f0f2f7; color: #5c6880; font-weight: 620; white-space: nowrap; }
    #workflow-check { border: 0; }
    #workflow-check:hover { text-decoration: underline; }
    .workflow-step::before { content: "○"; font-size: 15px; }
    .workflow-step[data-tone="ok"] { background: var(--good-soft); color: #126d37; }
    .workflow-step[data-tone="ok"]::before { content: "✓"; }
    .workflow-step[data-tone="warn"] { background: var(--warning-soft); color: #895000; }
    .workflow-step[data-tone="warn"]::before { content: "◉"; }
    .workflow-step[data-tone="error"] { background: #fee4e2; color: #9f1d16; }
    .workflow-step[data-tone="error"]::before { content: "!"; }
    .workflow-step[data-tone="busy"] { background: var(--accent-soft); color: #4239bd; }
    .workflow-arrow { color: #697791; font-size: 20px; }
    .workflow-review { margin-left: auto; color: #895000; background: var(--warning-soft); }
    main {
      --split: 8px; --rail-default: 252px; --rail-min: 144px; --rail-collapsed: 72px;
      --inspector-default: 352px; --inspector-min: 240px; --canvas-min-width: 360px;
      --side-space: calc(100% - var(--split) - var(--split) - var(--canvas-min-width));
      --rail-track: clamp(var(--rail-min), var(--rail-size, var(--rail-default)), calc(var(--side-space) - var(--inspector-min)));
      --inspector-track: clamp(var(--inspector-min), var(--inspector-size, var(--inspector-default)), calc(var(--side-space) - var(--rail-track)));
      min-width: 0; min-height: 0; display: grid; padding: 8px;
      grid-template-columns: var(--rail-track) var(--split) minmax(0,1fr) var(--split) var(--inspector-track);
    }
    .workspace-divider { display: grid; place-items: center; touch-action: none; user-select: none; -webkit-user-select: none; cursor: col-resize; outline-offset: -2px; }
    .workspace-divider::before { content: ""; width: 3px; height: 32px; border-radius: 3px; background: var(--muted); opacity: .55; }
    .workspace-divider[aria-orientation="horizontal"] { cursor: row-resize; background: var(--surface-soft); }
    .workspace-divider[aria-orientation="horizontal"]::before { width: 36px; height: 3px; }
    .workspace-divider:hover::before, .workspace-divider:focus-visible::before, .workspace-divider:active::before { background: var(--accent); opacity: 1; }
    body[data-resizing] { user-select: none; -webkit-user-select: none; }
    body[data-resizing] iframe { pointer-events: none; }
    body[data-resizing="width"] * { cursor: col-resize !important; }
    body[data-resizing="height"] * { cursor: row-resize !important; }
    .panel { min-height: 0; overflow: hidden; border: 1px solid var(--border); border-radius: 9px; background: var(--surface); }
    .sidebar { display: flex; flex-direction: column; }
    .rail-heading { min-height: 52px; display: flex; align-items: center; gap: 10px; padding: 0 15px; border-bottom: 1px solid var(--border); }
    .rail-heading h2 { margin: 0; font-size: 17px; }
    #slide-count { min-width: 24px; height: 23px; display: inline-grid; place-items: center; padding: 0 6px; border-radius: 999px; background: #edf1fa; color: #455573; font-size: 12px; font-weight: 700; }
    #rail-toggle { margin-left: auto; }
    #slide-rail { min-height: 0; flex: 1; display: flex; flex-direction: column; align-items: stretch; gap: 9px; overflow-y: auto; padding: 12px 10px; }
    .slide-thumbnail { min-width: 0; display: flex; flex: 0 0 auto; flex-direction: column; gap: 4px; }
    .slide-thumbnail button { width: 100%; height: auto; display: flex; flex-direction: column; align-items: stretch; gap: 4px; overflow: hidden; padding: 4px; margin: 0; border-radius: 7px; background: var(--surface-soft); text-align: left; }
    .slide-thumbnail button.current { border: 2px solid var(--accent); background: #f0f1ff; box-shadow: 0 0 0 2px rgb(79 70 229 / 12%); }
    .slide-thumbnail iframe { display: block; flex: none; width: 100%; height: auto; aspect-ratio: 16/9; border: 0; background: white; pointer-events: none; transform-origin: top left; }
    .slide-thumbnail .slide-label { overflow: hidden; padding: 1px 3px 2px; color: #25334e; font-size: 13px; font-weight: 600; line-height: 1.35; text-overflow: ellipsis; white-space: nowrap; }
    #preview-panel {
      --toolbar-height: 48px; --dock-default: 208px; --dock-min: 96px; --canvas-min-height: 150px;
      --dock-track: clamp(var(--dock-min), var(--dock-size, var(--dock-default)), calc(100% - var(--toolbar-height) - var(--split) - var(--canvas-min-height)));
      min-width: 0; display: grid; grid-template-rows: var(--toolbar-height) minmax(0,1fr) var(--split) var(--dock-track); padding: 0;
    }
    #preview-panel.dock-collapsed { grid-template-rows: var(--toolbar-height) minmax(0,1fr) 0 42px; }
    #preview-panel.dock-collapsed #dock-divider, body.rail-collapsed #rail-divider { visibility: hidden; }
    .canvas-toolbar { min-width: 0; display: flex; align-items: center; gap: 8px; padding: 6px 12px; border-bottom: 1px solid var(--border); overflow: auto hidden; }
    .toolbar-divider { width: 1px; height: 25px; margin: 0 3px; background: var(--border); }
    #slide-picker { max-width: 118px; }
    #selected-chip { max-width: 210px; overflow: hidden; border-radius: 6px; padding: 7px 10px; background: var(--accent-soft); color: #3730a3; text-overflow: ellipsis; white-space: nowrap; }
    #selected-chip:empty { display: none; }
    #text-format-tools { display: flex; gap: 4px; }
    #text-format-tools button[aria-pressed="true"] { color: #3730a3; background: var(--accent-soft); border-color: var(--accent); }
    .canvas-toolbar:has(#text-format-tools:not([hidden])) #canvas-tool-actions { display: none; }
    #canvas-tool-actions { display: flex; gap: 4px; }
    #canvas-tool-actions button { margin: 0; }
    #canvas-tools-spacer { flex: 1; }
    #canvas-zoom { width: 98px; }
    #canvas-viewport { min-width: 0; min-height: 0; display: grid; place-items: center; overflow: auto; padding: 14px; background: linear-gradient(145deg,#eef2f8,#e5ebf5); }
    #preview-shell { width: 100%; aspect-ratio: 16/9; background: white; box-shadow: var(--shadow); }
    #preview-frame { display: block; width: 100%; height: 100%; border: 0; background: white; }
    .dock { min-height: 0; display: flex; flex-direction: column; border-top: 1px solid var(--border); }
    .dock-header { min-height: 42px; display: flex; align-items: stretch; border-bottom: 1px solid var(--border); background: #fbfcff; }
    .dock-tabs { min-width: 0; flex: 1; min-height: 42px; display: flex; align-items: stretch; gap: 2px; padding: 0 10px; overflow: auto hidden; }
    .dock-tabs [role="tab"] { flex: none; white-space: nowrap; }
    #dock-toggle { align-self: center; width: 32px; height: 30px; min-height: 30px; margin: 0 8px; padding: 4px; }
    #dock-toggle svg { transition: transform .16s ease; }
    #preview-panel.dock-collapsed #dock-toggle svg { transform: rotate(180deg); }
    .dock-tabs button { min-height: 0; display: inline-flex; align-items: center; gap: 8px; padding: 6px 13px; margin: 0; border: 0; border-bottom: 2px solid transparent; border-radius: 0; background: transparent; color: #53617a; }
    .dock-tabs button[aria-selected="true"] { border-color: var(--accent); color: var(--accent); font-weight: 700; }
    .tab-count { min-width: 20px; height: 20px; display: inline-grid; place-items: center; border-radius: 999px; background: #edf1f8; color: #455573; font-size: 11px; }
    .dock-content { min-height: 0; flex: 1; overflow: auto; background: var(--surface); }
    #preview-panel.dock-collapsed .dock-content { display: none; }
    .dock-content > section { height: 100%; min-height: 0; overflow: auto; }
    .dock-content > section[hidden] { display: none; }
    #source-panel { display: flex; flex-direction: column; }
    #source-panel > .source-editor { min-height: 0; flex: 1; }
    .source-editor { position: relative; display: grid; grid-template-columns: 48px minmax(0,1fr); overflow: hidden; border-top: 1px solid var(--border); background: #fff; color: #21304c; font: 13px/1.55 ui-monospace, SFMono-Regular, Consolas, monospace; tab-size: 2; }
    #source-lines, #source-code { position: absolute; inset-block: 0; overflow: hidden; pointer-events: none; font: inherit; line-height: inherit; }
    #source-lines { left: 0; width: 48px; padding: 14px 8px 14px 0; border-right: 1px solid #e4e9f2; background: #f7f8fb; color: #7d89a1; text-align: right; }
    #source-code { left: 49px; right: 0; margin: 0; padding: 14px 16px; white-space: pre; }
    #source-code .code-tag { color: #b42318; }
    #source-code .code-attr { color: #1756a9; }
    #source-code .code-string { color: #208047; }
    #source-code .code-active { display: block; min-width: 100%; margin-right: -16px; margin-left: -16px; padding-right: 16px; padding-left: 16px; background: #dfe8ff; color: #21304c; }
    #editor { position: relative; z-index: 1; grid-column: 2; width: 100%; height: 100%; min-height: 100px; resize: none; margin: 0; padding: 14px 16px; overflow: auto; border: 0; border-radius: 0; outline: 0; background: transparent; color: transparent; caret-color: #16243d; font: inherit; line-height: inherit; white-space: pre; tab-size: 2; }
    #editor::selection { background: rgb(74 116 255 / 24%); }
    #source-diff { max-height: 100%; overflow: auto; margin: 0; padding: 8px 14px; color: #34435e; background: #fafbfe; font: 12px/1.5 ui-monospace, SFMono-Regular, Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
    #diagnostics, #build-records { padding: 8px 14px; }
    .build-record { display: grid; grid-template-columns: minmax(0,1fr) auto; align-items: baseline; gap: 3px 12px; padding: 7px 0; border-bottom: 1px solid var(--border); }
    .build-record strong, .build-record code { overflow-wrap: anywhere; }
    .build-record span, .build-record code { color: var(--muted); font-size: 12px; }
    .build-record code { grid-column: 1 / -1; user-select: all; }
    .build-record-actions { display: flex; grid-column: 1 / -1; gap: 8px; }
    .build-record-actions button { min-height: 30px; padding: 4px 9px; font-size: 12px; }
    .diagnostic { margin: 2px 0 8px; padding: 8px 12px; background: var(--surface-soft); border-inline-start: 4px solid var(--warning); border-radius: 5px; overflow-wrap: anywhere; }
    .diagnostic.blocking { border-inline-start-color: var(--bad); }
    .diagnostic header, .diagnostic nav { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; }
    .diagnostic h3 { margin: 0; font-size: 16px; line-height: 1.45; }
    .diagnostic-impact { color: var(--warning); font-size: 13px; font-weight: 700; }
    .diagnostic.blocking .diagnostic-impact { color: var(--bad); }
    .diagnostic nav { margin-inline-start: auto; }
    .diagnostic nav button, .diagnostic nav select { min-height: 30px; padding: 3px 9px; color: var(--ink); font-size: 13px; }
    .diagnostic p { margin: 5px 0; color: var(--ink); line-height: 1.6; }
    .diagnostic summary { width: fit-content; color: var(--muted); cursor: pointer; }
    .diagnostic pre { margin: 5px 0; color: var(--muted); font: 12px/1.5 monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
    .empty-state { padding: 18px; color: var(--muted); }
    #message, #preview-error, #selection-status { overflow: hidden; margin: 0; text-overflow: ellipsis; white-space: nowrap; }
    #preview-error { color: var(--bad); }
    .inspector-panel { display: flex; flex-direction: column; padding: 0; overflow: auto; }
    .inspector-heading { position: sticky; top: 0; z-index: 1; min-height: 52px; display: flex; align-items: center; gap: 8px; padding: 0 17px; border-bottom: 1px solid var(--border); background: var(--surface); }
    .inspector-heading h2 { margin: 0 auto 0 0; font-size: 17px; }
    #inspector-type { border-radius: 5px; padding: 4px 9px; background: var(--accent-soft); color: #3730a3; font-size: 12px; font-weight: 650; }
    #inspector { margin: 0; padding: 8px 12px 16px; border: 0; }
    #inspector-selection { color: #41506c; }
    #page-background-fields { min-width: 0; margin: 6px 0; padding: 8px 10px; border: 0; border-radius: 7px; background: var(--surface-soft); }
    #background-swatch { height: 32px; margin-top: 6px; border: 1px solid var(--border); border-radius: 5px; }
    #inspector-actions { color: #596985; line-height: 1.55; }
    #replace-picture { width: 100%; }
    #inspector-content, #inspector-appearance, #inspector-advanced { margin: 6px 0; border: 0; border-radius: 7px; background: var(--surface-soft); }
    #inspector-content > summary, #inspector-appearance > summary, #inspector-advanced > summary { padding: 9px 12px; cursor: pointer; font-weight: 700; }
    #inspector-text, #inspector input, #inspector select { width: 100%; min-height: 36px; padding: 7px 9px; border: 1px solid #cbd5e3; border-radius: 6px; background: var(--surface); color: var(--ink); }
    #inspector textarea { width: 100%; min-height: 65px; margin: 4px 0 7px; padding: 8px; border: 1px solid #cbd5e3; border-radius: 6px; background: var(--surface); color: var(--ink); }
    #inspector-content > :not(summary), #inspector-appearance > :not(summary) { margin-right: 10px; margin-left: 10px; }
    #inspector-appearance { padding-bottom: 6px; }
    #inspector-appearance #inspector-fields { margin: 0 10px; }
    .inspector-field { display: grid; grid-template-columns: minmax(80px,1fr) minmax(130px,1.4fr); gap: 3px 8px; align-items: center; padding: 5px 0; border-top: 1px solid var(--border); }
    .inspector-field > label { grid-column: 1; color: #374561; font-weight: 600; }
    .inspector-field > input, .inspector-field > select, .inspector-field > button, .inspector-field > textarea { grid-column: 2; width: 100%; margin: 0; }
    .inspector-field > .muted { grid-column: 1 / -1; color: var(--muted); font-size: 11px; }
    .inspector-field > .muted + .muted { margin-top: -2px; }
    .inspector-field > .muted + button { grid-column: 2; }
    .inspector-color-row, .inspector-number-row { grid-column: 2; min-width: 0; height: 36px; display: flex; align-items: center; overflow: hidden; border: 1px solid #cbd5e3; border-radius: 6px; background: var(--surface); }
    #inspector .inspector-color-row input[type="color"] { display: block; width: 34px; min-width: 34px; max-width: 34px; height: 25px; min-height: 25px; flex: 0 0 34px; margin: 0 0 0 7px; padding: 0; border: 0; border-radius: 4px; background: transparent; }
    .inspector-color-value { margin-left: auto; padding: 0 9px; color: var(--ink); font: 12px/1.2 ui-monospace, SFMono-Regular, Consolas, monospace; }
    #inspector .inspector-number-row input[type="number"] { display: block; width: auto; min-width: 0; height: 100%; min-height: 0; flex: 1; margin: 0; padding: 0 9px 0 6px; border: 0; border-radius: 0; outline: 0; background: transparent; text-align: right; }
    #inspector-appearance-count { min-width: 22px; height: 22px; display: inline-grid; place-items: center; margin-left: auto; border-radius: 999px; background: #e9eef8; color: #52627f; font-size: 11px; font-weight: 700; }
    .inspector-unit { padding: 0 9px 0 3px; color: var(--muted); }
    .inspector-field > .muted { font-size: 10px; line-height: 1.25; }
    #inspector-content-fields textarea { height: 48px; min-height: 48px; resize: none; }
    #inspector-hint { margin: 10px 0; padding: 10px; border-radius: 7px; background: #eef5ff; color: #405b7d; font-size: 12px; }
    #inspector-apply { position: sticky; bottom: 0; width: calc(100% - 24px); min-height: 40px; margin: auto 12px 12px; border-radius: 7px; box-shadow: 0 -5px 14px rgb(255 255 255 / 90%); }
    .inspector-help { padding: 0 14px 4px; color: var(--muted); text-align: center; font-size: 12px; }
    #inspector-content > summary:only-child ~ *, #inspector-appearance > summary:only-child ~ * { display: none; }
    #inspector-advanced { margin: 6px 12px 12px; }
    #inspector-advanced dl { padding: 0 12px 8px; }
    dl { margin: 12px 0; }
    dt { margin-top: 9px; color: var(--muted); font-size: 10px; font-weight: 650; letter-spacing: .04em; text-transform: uppercase; }
    dd { margin: 2px 0; overflow-wrap: anywhere; font-size: 12px; }
    #preview-status, #state, #author-status, #contract-status, #build-status { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; }
    #footer { height: 40px; min-height: 40px; display: flex; align-items: center; gap: 18px; padding: 0 18px; border-top: 1px solid var(--border); background: var(--surface); color: #53617a; font-size: 12px; }
    #footer > span { display: inline-flex; align-items: center; gap: 7px; white-space: nowrap; }
    #footer-preview[data-tone="ok"] { color: var(--good); }
    #footer-preview[data-tone="busy"] { color: var(--accent); }
    #footer-preview[data-tone="error"] { color: var(--bad); }
    #footer #refresh-preview { margin-left: auto; }
    #footer p { max-width: min(30vw,360px); max-height: 2.7em; overflow: auto; margin: 0; font-size: 11px; line-height: 1.3; white-space: normal; }
    #message:empty, #preview-error:empty { display: none; }
    #message:not(:empty) { color: var(--good); }
    #message[data-tone="error"]:not(:empty) { color: var(--bad); }
    #preview-error:not(:empty) { color: var(--bad); }
    body.rail-collapsed main { --rail-track: var(--rail-collapsed); }
    body.rail-collapsed .rail-heading { justify-content: center; padding: 0 4px; }
    body.rail-collapsed .rail-heading h2, body.rail-collapsed #slide-count, body.rail-collapsed .slide-thumbnail .slide-label { display: none; }
    body.rail-collapsed #slide-rail { padding-inline: 5px; }
    body.rail-collapsed .slide-thumbnail button { aspect-ratio: 1; }
    @media (max-width: 1200px) {
      main { --rail-default: 220px; --inspector-default: 290px; --canvas-min-width: 320px; }
      .topbar { flex-wrap: wrap; padding-inline: 14px; gap: 10px; }
      .document-meta { min-width: 160px; }
      .brand { padding-right: 14px; }
      .brand > div { display: block; }
      .workflow-row { padding-inline: 16px; }
    }
    @media (max-width: 900px) {
      body { min-height: 0; height: 100vh; overflow: hidden; }
      .top-actions { gap: 4px; }
      .top-actions #save, .top-actions #check, .top-actions #build { min-width: 40px; }
      main { --rail-min: 72px; --rail-default: 72px; --rail-collapsed: 56px; --inspector-default: 270px; --inspector-min: 216px; --canvas-min-width: 260px; padding: 5px; }
      #slide-rail { padding-inline: 4px; }
      .slide-thumbnail button { padding: 2px; }
      .slide-thumbnail .slide-label { font-size: 10px; }
      #preview-panel { --toolbar-height: 46px; --dock-default: 190px; }
      .canvas-toolbar { gap: 5px; padding-inline: 6px; }
      .canvas-toolbar button { padding-inline: 7px; }
      #selected-chip { display: none; }
      .inspector-panel { padding: 0; }
      #inspector { padding-inline: 8px; }
    }
    @media (min-width: 681px) and (max-width: 900px) {
      .rail-heading { padding-inline: 4px; gap: 0; justify-content: space-between; }
      .rail-heading h2 { font-size: 13px; white-space: nowrap; }
      .rail-heading #slide-count { display: none; }
      #rail-toggle { width: 28px; }
    }
    @media (max-width: 680px) {
      body { height: auto; min-height: 100vh; grid-template-columns: minmax(0,1fr); grid-template-rows: auto auto 40px; overflow: auto; }
      .topbar { gap: 4px; padding: 3px 9px; }
      .brand { border: 0; padding-right: 4px; }
      .brand h1 span, .document-icon { display: none; }
      #document-name { max-width: 145px; font-size: 12px; }
      .top-actions { width: 100%; flex-wrap: wrap; justify-content: flex-end; }
      .workflow-row { gap: 7px; padding: 4px 10px 8px; }
      .workflow-label { display: none; }
      .workflow-steps { gap: 4px; }
      .workflow-step { min-height: 27px; padding: 4px 8px; font-size: 11px; }
      .workflow-arrow { font-size: 15px; }
      .workflow-row { flex-wrap: wrap; }
      .workflow-review { margin-left: 0; }
      main { grid-template-columns: minmax(0,1fr); gap: 6px; padding: 6px; }
      main > .workspace-divider { display: none; }
      .sidebar { max-height: 150px; }
      .rail-heading { min-height: 37px; }
      #slide-rail { flex-direction: row; align-items: flex-start; }
      .slide-thumbnail { width: 130px; }
      #preview-panel { height: max(560px, 75vh); }
      .inspector-panel { min-height: 300px; }
      #footer { gap: 10px; padding-inline: 8px; font-size: 10px; }
    }
    @media (pointer: coarse) { main { --split: 14px; } }
    @media (prefers-color-scheme: dark) {
      :root { color-scheme: dark; --canvas:#121923; --surface:#192333; --surface-soft:#202c3e; --border:#35445c; --ink:#e8edf7; --muted:#a5b2c9; --accent:#a29bff; --accent-soft:#302d62; --good:#73d598; --good-soft:#1e4434; --warning:#ffd267; --warning-soft:#51401e; --bad:#ff938b; --shadow:0 8px 28px rgb(0 0 0 / 35%); }
      .workflow-step { background: #283449; color: #c4ccdc; }
      .workflow-step[data-tone="ok"] { color:#a7edbc; }
      .workflow-step[data-tone="warn"] { color:#ffe1a3; }
      .workflow-step[data-tone="error"] { color:#ffc3bd; }
      .workflow-step[data-tone="busy"] { color:#c2bdff; }
      .workflow-review { color:#ffe1a3; }
      .toolbar-divider, #inspector, .dock, .rail-heading { border-color:var(--border); }
      .dock-header, .dock-tabs { background:#1c293b; }
      .dock-tabs button { color:#bac5d8; }
      button:hover:not(:disabled) { background:#28364a; }
      button.primary { background:#5147c4; border-color:#9894ff; }
      button.primary:disabled { color:#d0d2e6; background:#373950; border-color:#61657f; }
      #footer { color:var(--muted); }
      .file-state[data-tone="error"], .workflow-step[data-tone="error"] { background:#562a30; color:#ffd3ce; }
      button.quiet { background:#26364f; border-color:#536987; color:#eef2ff; }
      button.quiet:hover:not(:disabled) { background:#344663; border-color:#8292ae; }
      button.quiet:disabled { background:#293641; border-color:#718096; color:#cbd5e1; }
      #canvas-viewport { background:linear-gradient(145deg,#172131,#1c293b); }
      #source-diff, .source-editor { background:#141d2b; color:#d9e3f7; }
      #source-lines { background:#182335; border-color:#35445c; color:#9eabc1; }
      #editor { caret-color:#fff; }
      .slide-thumbnail .slide-label, #inspector-selection, .inspector-field > label { color:#c8d2e4; }
      .slide-thumbnail button.current { background:#292b55; }
      #selected-chip, #inspector-type { color:#d5d2ff; }
      #inspector input, #inspector select, #inspector textarea { border-color:#465772; }
      #inspector .inspector-color-row, #inspector .inspector-number-row { border-color:#465772; }
      #inspector-appearance-count { background:#283449; color:#c8d2e4; }
      #inspector-hint { background:#1f344d; color:#c0d7f4; }
      #inspector-apply { box-shadow:0 -5px 14px rgb(25 35 51 / 90%); }
      #source-code .code-tag { color:#ff8d8d; }
      #source-code .code-attr { color:#77b7ff; }
      #source-code .code-string { color:#40b36b; }
      #source-code .code-active { background:#24395d; color:#f1f5ff; }
    }
    @media (forced-colors: active) {
      #source-code { visibility: hidden; }
      #editor { color: CanvasText; caret-color: CanvasText; }
    }
  </style>
</head>
<body>
  <header class="app-header">
    <div class="topbar">
      <div class="brand">
        <img class="brand-mark" src="__YEMU_ICON__" width="26" height="26" alt="">
        <div><h1>页幕 <span lang="en">Yemu</span></h1><span class="brand-product">HTML 幻灯片编辑器</span></div>
      </div>
      <div class="document-meta"><svg class="document-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7.5h7l2 2H21v9H3zM3 7.5V5h7l2 2h4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg><span class="project-path">本地项目&nbsp;/</span><span id="document-name">本地项目</span><span id="file-state" class="file-state" data-tone="idle">载入中</span></div>
      <span id="state" aria-label="草稿保存状态">Loading</span><span id="author-status" aria-label="文档类型"></span>
      <nav class="top-actions" aria-label="文档操作">
        <button id="undo" class="icon-button quiet" type="button" aria-label="撤销" title="撤销" disabled><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 14 4 9l5-5M4 9h10a6 6 0 0 1 0 12h-2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
        <button id="redo" class="icon-button quiet" type="button" aria-label="重做" title="重做" disabled><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 14 5-5-5-5m5 5H10a6 6 0 0 0 0 12h2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
        <button id="recover" type="button" hidden>恢复草稿</button>
        <button id="open-build" class="icon-button quiet" type="button" aria-label="打开最新 PPTX（Alt+Shift+O；macOS 为 Option+Shift+O）" aria-keyshortcuts="Alt+Shift+O" title="打开最新 PPTX · Alt+Shift+O（macOS Option+Shift+O）" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h6v6m0-6-9 9M18 13v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
        <button id="reveal-build" class="icon-button quiet" type="button" aria-label="在文件管理器中定位最新 PPTX（Alt+Shift+F；macOS 为 Option+Shift+F）" aria-keyshortcuts="Alt+Shift+F" title="定位最新 PPTX · Alt+Shift+F（macOS Option+Shift+F）" hidden><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7h7l2 2h9v10H3zM3 7V5h7l2 2" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg></button>
        <button id="save" type="button" title="将草稿保存到当前 HTML 文件"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h13l3 3v13H4zM8 4v6h8V4M8 20v-7h8v7" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg> 保存 HTML</button>
        <button id="check" type="button"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12 4 4L19 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg> 检查</button>
        <button id="build" class="primary" type="button" title="将已检查的 HTML 导出为新的 PPTX 文件" disabled><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 15V3m-5 5 5-5 5 5M4 14v6h16v-6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg> 导出 PPTX</button>
      </nav>
    </div>
    <div class="workflow-row" aria-label="工作流程">
      <span class="workflow-label">工作流程</span>
      <div class="workflow-steps">
        <span id="workflow-save" class="workflow-step" data-tone="idle">读取草稿</span>
        <span class="workflow-arrow" aria-hidden="true">→</span>
        <button id="workflow-check" type="button" class="workflow-step" data-tone="idle" aria-controls="diagnostics-panel" title="查看检查结果">等待检查</button>
        <span class="workflow-arrow" aria-hidden="true">→</span>
        <span id="workflow-build" class="workflow-step" data-tone="idle">待导出 PPTX</span>
      </div>
      <span id="workflow-review" class="workflow-state workflow-review" data-tone="warn" hidden>等待视觉复核</span>
      <span id="preview-status" data-status="IDLE" aria-label="预览状态">Preview IDLE</span>
      <span id="contract-status" aria-label="检查状态">UNKNOWN</span>
      <span id="build-status" aria-label="PPTX 导出状态">IDLE</span>
    </div>
  </header>
  <main id="workspace">
    <nav id="pages-panel" class="panel sidebar" aria-label="页面导航">
      <div class="rail-heading"><h2>页面</h2><span id="slide-count">0</span><button id="rail-toggle" class="icon-button quiet" type="button" aria-label="折叠页面栏" aria-controls="slide-rail" aria-expanded="true" title="折叠页面栏"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 15 6-6 6 6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button></div>
      <div id="slide-rail" aria-label="幻灯片列表"></div>
    </nav>
    <div id="rail-divider" class="workspace-divider" data-pane="rail" role="separator" tabindex="0" aria-orientation="vertical" aria-controls="pages-panel" aria-label="页面栏宽度" title="拖动调整页面栏宽度，双击恢复默认"></div>
    <section id="preview-panel" class="panel" aria-label="幻灯片画布">
      <div class="canvas-toolbar">
        <label class="sr-only" for="slide-picker">当前页面</label><select id="slide-picker" aria-label="当前页面"><option value="1">第 1 页</option></select>
        <span class="toolbar-divider" aria-hidden="true"></span><span id="selected-chip"></span>
        <span id="canvas-tool-actions"><button id="duplicate-object" type="button" aria-label="复制对象" title="复制对象" disabled><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="8" y="8" width="12" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3" fill="none" stroke="currentColor" stroke-width="1.8"/></svg></button><button id="delete-object" type="button" aria-label="删除对象" title="删除对象" disabled><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v5m4-5v5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button></span>
        <span id="text-format-tools" role="group" aria-label="选中文字的格式" hidden>
          <button type="button" data-format="bold" aria-label="加粗" aria-pressed="false" aria-keyshortcuts="Control+B Meta+B" title="加粗（Ctrl / ⌘ + B）"><b>B</b></button>
          <button type="button" data-format="italic" aria-label="斜体" aria-pressed="false" aria-keyshortcuts="Control+I Meta+I" title="斜体（Ctrl / ⌘ + I）"><i>I</i></button>
          <button type="button" data-format="apply" title="结束文字编辑（Enter）">完成</button>
        </span>
        <span id="canvas-tools-spacer"></span>
        <button id="edit-page-background" type="button" disabled>页面背景</button>
        <button id="go-source" type="button" title="定位源码" disabled><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-11-2 12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>定位源码</button>
        <label class="sr-only" for="canvas-zoom">画布缩放</label><select id="canvas-zoom" aria-label="画布缩放"><option value="fit">适应画布</option><option value="0.5">50%</option><option value="0.75">75%</option><option value="1">100%</option><option value="1.25">125%</option></select>
        <button id="fit-canvas" class="quiet icon-button" type="button" aria-label="适应画布" title="适应画布"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
      </div>
      <div id="canvas-viewport"><div id="preview-shell"><iframe id="preview-frame" title="实时幻灯片预览" sandbox="allow-scripts" referrerpolicy="no-referrer"></iframe></div></div>
      <div id="dock-divider" class="workspace-divider" data-pane="dock" role="separator" tabindex="0" aria-orientation="horizontal" aria-controls="bottom-panel" aria-label="底部标签面板高度" title="拖动调整底部标签面板高度，双击恢复默认"></div>
      <section id="bottom-panel" class="dock" aria-label="源代码与导出面板">
        <div class="dock-header">
        <nav class="dock-tabs" role="tablist" aria-label="下方面板">
          <button id="tab-source" type="button" role="tab" data-panel="source" aria-controls="source-panel" aria-selected="true"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-11-2 12" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg><span>源代码</span></button>
          <button id="tab-patch" type="button" role="tab" data-panel="patch" aria-controls="patch-panel" aria-selected="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h11a4 4 0 0 1 0 8h-2m-1-3-3 3 3 3M4 17h4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg><span>修改差异</span></button>
          <button id="tab-diagnostics" type="button" role="tab" data-panel="diagnostics" aria-controls="diagnostics-panel" aria-selected="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 10 18H2L12 3Zm0 6v5m0 3h.01" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg><span>检查结果</span> <span id="diagnostics-count" class="tab-count">0</span></button>
          <button id="tab-build" type="button" role="tab" data-panel="build" aria-controls="build-panel" aria-selected="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 3 8l9 5 9-5-9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg><span>导出记录</span> <span id="build-count" class="tab-count">0</span></button>
        </nav>
        <button id="dock-toggle" class="icon-button quiet" type="button" aria-label="收起下方面板" title="收起下方面板" aria-controls="dock-panels" aria-expanded="true"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 14 6-6 6 6" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
        </div>
        <div class="dock-content" id="dock-panels">
          <section id="source-panel" role="tabpanel" aria-labelledby="tab-source">
            <div class="source-editor"><div id="source-lines" aria-hidden="true"></div><pre id="source-code" aria-hidden="true"></pre><textarea id="editor" wrap="off" spellcheck="false" aria-label="源代码编辑器"></textarea></div>
          </section>
          <section id="patch-panel" role="tabpanel" aria-labelledby="tab-patch" hidden><pre id="source-diff" class="muted">尚无修改。</pre></section>
          <section id="diagnostics-panel" role="tabpanel" aria-labelledby="tab-diagnostics" hidden>
            <div id="diagnostics" aria-live="polite"></div>
            <template id="diagnostic-card"><article class="diagnostic">
              <header><span class="diagnostic-impact"></span><h3></h3><nav aria-label="问题位置"></nav></header>
              <p></p><details><summary>技术详情</summary><pre></pre></details>
            </article></template>
          </section>
          <section id="build-panel" role="tabpanel" aria-labelledby="tab-build" hidden aria-label="导出记录"><div id="build-records"><p class="empty-state">导出的 PPTX 会列在这里。</p></div></section>
        </div>
      </section>
    </section>
    <div id="inspector-divider" class="workspace-divider" data-pane="inspector" role="separator" tabindex="0" aria-orientation="vertical" aria-controls="inspector-panel" aria-label="对象属性栏宽度" title="拖动调整对象属性栏宽度，双击恢复默认"></div>
    <aside id="inspector-panel" class="panel inspector-panel" aria-label="对象属性">
      <div class="inspector-heading"><h2>对象属性</h2><span id="inspector-type">未选择对象</span></div>
      <section id="inspector" aria-label="已选对象属性">
        <p id="inspector-selection" class="muted">在画布中选择对象以查看属性。</p>
        <p id="inspector-actions" class="muted"></p>
        <button id="replace-picture" type="button" hidden disabled>替换图片</button>
        <fieldset id="page-background-fields" aria-label="编辑当前页背景" hidden>
          <div class="inspector-field"><label for="bg-mode">背景类型</label><select id="bg-mode"><option value="other" disabled>原稿中的复杂背景</option><option value="solid">纯色</option><option value="linear">双色线性渐变</option></select></div>
          <div class="inspector-field"><label for="bg-color">背景颜色</label><input id="bg-color" type="color"></div>
          <div class="inspector-field"><label for="bg-start">渐变起始色</label><input id="bg-start" type="color"></div>
          <div class="inspector-field"><label for="bg-end">渐变结束色</label><input id="bg-end" type="color"></div>
          <div class="inspector-field"><label for="bg-angle">渐变角度</label><input id="bg-angle" type="number" min="0" max="360" step="any" required title="0° 向上，90° 向右，180° 向下"></div>
          <div id="background-swatch" aria-hidden="true"></div>
        </fieldset>
        <details id="inspector-content" open><summary>内容</summary><div id="inspector-content-fields"></div></details>
        <details id="inspector-appearance" open><summary><span>形状与外观</span><span id="inspector-appearance-count"></span></summary><div id="inspector-fields"></div></details>
        <p id="inspector-hint" hidden></p>
        <details id="inspector-advanced"><summary>高级 / 来源信息</summary><dl>
          <dt>源文件</dt><dd id="source"></dd><dt>已保存 SHA-256</dt><dd id="source-sha"></dd>
          <dt>草稿 SHA-256</dt><dd id="draft-sha"></dd><dt>导出目录</dt><dd id="output-root"></dd><dt>恢复草稿</dt><dd id="recovery"></dd>
        </dl><div id="inspector-source-rows"></div></details>
        <label class="sr-only" for="inspector-text">文本内容</label><textarea id="inspector-text" hidden disabled></textarea>
        <div id="inspector-text-origin" class="sr-only"></div>
        <button id="apply-text" type="button" hidden disabled>Apply text</button>
      </section>
      <button id="inspector-cancel" type="button" hidden disabled>取消</button>
      <button id="inspector-apply" class="primary" type="button" disabled>应用到草稿</button>
      <p class="inspector-help">应用后请保存并重新检查。</p>
    </aside>
  </main>
  <footer id="footer" aria-label="状态栏">
    <span id="footer-page">▧ &nbsp;第 0 / 0 页</span><span id="footer-selection">◉ &nbsp;未选择对象</span><span id="footer-preview" data-tone="idle">◉ &nbsp;预览等待同步</span>
    <p id="message" role="status"></p><p id="preview-error" role="status"></p><p id="selection-status" class="sr-only" data-mapping=""></p>
    <button id="refresh-preview" class="icon-button quiet" type="button" aria-label="刷新预览" title="刷新预览"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 7v5h-5M4 17v-5h5m10-2a7 7 0 0 0-12-4L4 8m16 8-3 2a7 7 0 0 1-12-4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
  </footer>
  <script>
    (() => {
      const token = new URL(window.location.href).searchParams.get("token") || "";
      const editor = document.getElementById("editor");
      const state = document.getElementById("state");
      const message = document.getElementById("message");
      const save = document.getElementById("save");
      const undo = document.getElementById("undo");
      const redo = document.getElementById("redo");
      const check = document.getElementById("check");
      const build = document.getElementById("build");
      const recover = document.getElementById("recover");
      const diagnostics = document.getElementById("diagnostics");
      const refreshPreviewButton = document.getElementById("refresh-preview");
      const previewStatus = document.getElementById("preview-status");
      const previewFrame = document.getElementById("preview-frame");
      const slideRail = document.getElementById("slide-rail");
      const previewError = document.getElementById("preview-error");
      const selectionStatus = document.getElementById("selection-status");
      const inspectorSelection = document.getElementById("inspector-selection");
      const inspectorActions = document.getElementById("inspector-actions");
      const replacePicture = document.getElementById("replace-picture");
      const inspectorText = document.getElementById("inspector-text");
      const inspectorTextOrigin = document.getElementById("inspector-text-origin");
      const applyTextButton = document.getElementById("apply-text");
      const inspectorFields = document.getElementById("inspector-fields");
      const inspectorContent = document.getElementById("inspector-content");
      const inspectorAppearance = document.getElementById("inspector-appearance");
      const inspectorType = document.getElementById("inspector-type");
      const inspectorContentFields = document.getElementById("inspector-content-fields");
      const inspectorAppearanceCount = document.getElementById("inspector-appearance-count");
      const inspectorSourceRows = document.getElementById("inspector-source-rows");
      const inspectorApply = document.getElementById("inspector-apply");
      const inspectorCancel = document.getElementById("inspector-cancel");
      const inspectorHint = document.getElementById("inspector-hint");
      const selectedChip = document.getElementById("selected-chip");
      const footerSelection = document.getElementById("footer-selection");
      const duplicateObject = document.getElementById("duplicate-object");
      const deleteObject = document.getElementById("delete-object");
      const sourceDiff = document.getElementById("source-diff");
      let pictureInput = null;
      let picturePickIdentity = null;
      let pictureReadRequest = 0;
      let historyBusy = false;
      let snapshot = null;
      let sessionId = "";
      let previewTimer = null;
      let preview = null;
      let previewRequest = 0;
      let selectionRequest = 0;
      let selected = null;
      let currentInspectorData = null;
      let stagedInspector = null;
      let inspectorApplying = false;
      let canvasTextEdit = null;
      let editVersion = 0;
      let lastServerText = null;
      let mutationQueue = Promise.resolve();
      let requestedSlide = 1;
      let restoreMarker = null;
      let restoreHandle = null;
      const zoom = document.getElementById("canvas-zoom");
      const viewport = document.getElementById("canvas-viewport");
      const goSource = document.getElementById("go-source");
      let slideWidth = 1920, slideHeight = 1080;
      /* WORKSPACE_CONTROLS */
      function sizeCanvas() {
        const style = getComputedStyle(viewport);
        const width = viewport.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
        const height = viewport.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
        const scale = zoom.value === "fit"
          ? Math.max(0.01, Math.min(width / slideWidth, height / slideHeight)) : Number(zoom.value);
        const shell = document.getElementById("preview-shell");
        shell.style.width = Math.floor(slideWidth * scale) + "px";
        shell.style.height = Math.floor(slideHeight * scale) + "px";
      }
      new ResizeObserver(sizeCanvas).observe(viewport);
      zoom.addEventListener("change", sizeCanvas);
      goSource.addEventListener("click", () => {
        selectPanel("source");
        editor.focus({preventScroll: true});
        locateSourceLine(activeLine);
      });
      function tellCanvas(type, data = {}, frame = previewFrame) {
        frame.contentWindow?.postMessage({channel: "officecli-workbench-preview", type, ...data}, "*");
      }

      const textFormatTools = document.getElementById("text-format-tools");
      // Keep the caret and its range in the preview when clicking a formatting button.
      textFormatTools.addEventListener("pointerdown", event => event.preventDefault());
      textFormatTools.addEventListener("click", event => {
        const command = event.target.closest("[data-format]")?.dataset.format;
        if (command && selected) tellCanvas("format-text", {command, pick:selected.pick});
      });
      function canvasTextEditable(selection) {
        return selection.kind === "text" && !!(selection.rich_text_editable || selection.inspector?.text?.editable);
      }

      function normalizedText(value) { return String(value).replace(/\r\n?/g, "\n"); }
      function editorMatchesText(value, text) { return normalizedText(value) === normalizedText(text); }
      window.yemuHasUnsavedChanges = () => Boolean(snapshot && (stagedInspector || canvasTextEdit?.modified ||
        canvasTextEdit?.submitted || snapshot.draft_sha256 !== snapshot.source_sha256 ||
        !editorMatchesText(editor.value, snapshot.text) || snapshot.build?.status === "BUILDING"));
      window.addEventListener("beforeunload", event => {
        if (window.yemuHasUnsavedChanges()) {
          event.preventDefault();
          event.returnValue = "";
        }
      });
      function editorDraftText() {
        return snapshot && editorMatchesText(editor.value, snapshot.text) ? snapshot.text : editor.value;
      }

      function sameSelection(left, right) {
        return Boolean(left && right && left.marker === right.marker && left.pick === right.pick &&
          left.preview_revision === right.preview_revision && left.draft_revision === right.draft_revision &&
          left.draft_sha256 === right.draft_sha256);
      }

      function openPicturePicker(expected = selected) {
        if (!pictureInput || !expected?.pictureEditable || !sameSelection(expected, selected)) return;
        picturePickIdentity = Object.assign({}, expected);
        pictureInput.click();
      }

      async function api(path, options = {}) {
        const headers = Object.assign({"Accept": "application/json", "X-Workbench-Token": token}, options.headers || {});
        if (sessionId) headers["X-Workbench-Session"] = sessionId;
        if (options.body !== undefined) headers["Content-Type"] = "application/json; charset=utf-8";
        const response = await fetch(path, Object.assign({}, options, {headers}));
        const body = await response.json();
        if (!response.ok) {
          const error = new Error((body.error && body.error.message) || "Workbench request failed");
          error.body = body;
          throw error;
        }
        return body;
      }

      function enqueueMutation(action) {
        const result = mutationQueue.then(action);
        mutationQueue = result.catch(() => {});
        return result;
      }

      function draftPreconditions() {
        return {
          expected_draft_revision: snapshot.draft_revision,
          expected_draft_sha256: snapshot.draft_sha256,
        };
      }

      function updatePreview(body) {
        if (!body.preview) return;
        if (canvasTextEdit) {
          canvasTextEdit.resolve?.(false);
          canvasTextEdit = null;
        }
        preview = body.preview;
        if (body.preview.status === "CURRENT" && body.preview.html) {
          previewFrame.srcdoc = body.preview.html;
          renderRail();
        }
        paintPreviewState(body.preview);
      }

      function updateMovedPreview(body, chosen) {
        const next = body.preview, styles = body.source_patch?.move_styles;
        if (!styles || next?.status !== "CURRENT" || preview?.revision !== chosen.preview_revision ||
            next.source_map[chosen.marker]?.status !== "mapped") return false;
        const change = {fromRevision: preview.revision, revision: next.revision, marker: chosen.marker, styles};
        preview = next;
        tellCanvas("move-applied", change);
        for (const thumbnail of slideRail.querySelectorAll("iframe")) {
          const apply = () => tellCanvas("move-applied", change, thumbnail);
          if (thumbnail.dataset.loaded) apply();
          else thumbnail.addEventListener("load", apply, {once:true});
        }
        return true;
      }

      const inspectorLabels = {
        text: "文本",
        shape: "形状",
        picture: "图片",
        table: "表格单元格",
        "table-cell": "表格单元格",
        chart: "图表",
        "localized-fallback": "局部视觉回退",
        "background-color": "填充色",
        "border-color": "描边色",
        "border-width": "描边宽度",
        "font-family": "字体",
        "font-size": "字号",
        "font-weight": "字重",
        "font-style": "字体样式",
        "text-align": "对齐方式",
        "object-fit": "适应方式",
        geometry: "形状",
        opacity: "不透明度",
        src: "图片来源",
        title: "图表标题",
        legend: "图例位置",
        labels: "数据标签",
        category_axis_title: "分类轴标题",
        value_axis_title: "数值轴标题",
        series_name: "系列名称",
        series_value: "系列数值",
        series_color: "系列颜色",
        category: "类别",
      };

      function inspectorFieldLabel(name) {
        if (name === "data-pptx-shape-geometry") return "形状";
        if (/^category\[\d+\]$/.test(name)) return `类别 ${name.match(/\d+/)[0]}`;
        const series = name.match(/^series\[(\d+)\]\.(name|color|value)\[(\d+)\]$/);
        if (series) return `系列 ${series[1]} · ${inspectorLabels[`series_${series[2]}`] || "数值"} ${series[3]}`;
        const seriesName = name.match(/^series\[(\d+)\]\.name$/);
        const seriesColor = name.match(/^series\[(\d+)\]\.color$/);
        if (seriesName) return `系列 ${seriesName[1]} 名称`;
        if (seriesColor) return `系列 ${seriesColor[1]} 颜色`;
        const seriesValue = name.match(/^series\[(\d+)\]\.value\[(\d+)\]$/);
        if (seriesValue) return `系列 ${seriesValue[1]} · 数值 ${seriesValue[2]}`;
        return inspectorLabels[name] || name;
      }

      function colorPickerValue(value) {
        const text = String(value || "");
        const hex = text.match(/^#([0-9a-f]{6})$/i);
        if (hex) return `#${hex[1]}`;
        const rgb = text.match(/^rgba?\(\s*(\d+)\D+(\d+)\D+(\d+)(?:\D+([\d.]+))?\s*\)$/i);
        if (!rgb || (rgb[4] !== undefined && Number(rgb[4]) === 0)) return null;
        return `#${rgb.slice(1, 4).map((part) => Number(part).toString(16).padStart(2, "0")).join("")}`;
      }

      function addInspectorSource(label, computed, source, reason = "") {
        if (!inspectorSourceRows) return;
        const row = document.createElement("div");
        row.className = "inspector-source-row";
        row.dataset.sourceLabel = label;
        const title = document.createElement("strong");
        title.textContent = label;
        const details = document.createElement("span");
        details.textContent = [
          computed != null ? `计算值：${computed}` : "",
          source ? `来源：${source}` : "",
          reason ? `只读原因：${reason}` : "",
        ].filter(Boolean).join(" · ") || "暂无来源信息。";
        row.append(title, details);
        inspectorSourceRows.appendChild(row);
      }

      function setInspectorEditState() {
        if (!inspectorApply) return;
        ui("page-background-fields").disabled = inspectorApplying;
        inspectorApply.disabled = !stagedInspector || inspectorApplying ||
          (stagedInspector.intent.kind === "page-background" && stagedInspector.intent.mode === "linear" && !ui("bg-angle").validity.valid);
        if (inspectorCancel) inspectorCancel.hidden = !stagedInspector;
        if (inspectorCancel) inspectorCancel.disabled = !stagedInspector || inspectorApplying;
        inspectorFields.querySelectorAll(".inspector-edit-control").forEach((control) => {
          control.disabled = inspectorApplying || control.dataset.editable !== "true" ||
            (Boolean(stagedInspector) && control !== stagedInspector.control);
        });
        if (inspectorContentFields) {
          inspectorContentFields.querySelectorAll(".inspector-edit-control").forEach((control) => {
            control.disabled = inspectorApplying || control.dataset.editable !== "true" ||
              (Boolean(stagedInspector) && control !== stagedInspector.control);
          });
        }
        if (replacePicture) replacePicture.disabled = inspectorApplying || Boolean(stagedInspector) || !selected?.pictureEditable;
        if (duplicateObject) duplicateObject.disabled = inspectorApplying || Boolean(stagedInspector) || !selected?.structure?.duplicate?.editable;
        if (deleteObject) deleteObject.disabled = inspectorApplying || Boolean(stagedInspector) || !selected?.structure?.delete?.editable;
        if (selected) {
          const move = selected.move || {};
          tellCanvas("selection-result", {
            pick: selected.pick,
            movable: !inspectorApplying && !stagedInspector && !!move.editable,
            resizable: !inspectorApplying && !stagedInspector && !!move.resize,
            rotatable: !inspectorApplying && !stagedInspector && !!move.rotate,
            angle: Number(move.angle) || 0,
            textEditable: !inspectorApplying && !stagedInspector && selected.textEditable,
            pictureEditable: !inspectorApplying && !stagedInspector && selected.pictureEditable,
          });
        }
      }

      function requireAppliedInspector(action) {
        if (inspectorApplying) {
          inspectorHint && (inspectorHint.textContent = "正在应用属性修改，请稍候。");
          return false;
        }
        if (!stagedInspector) return true;
        inspectorHint && (inspectorHint.textContent = `请先点击「${inspectorApply.textContent}」或取消修改，再${action}。`);
        return false;
      }

      function stageInspectorEdit(control, fieldKey, intent) {
        if (!selected || !control || control.disabled) return;
        stagedInspector = {
          marker: selected.marker,
          fieldKey,
          intent,
          selection: Object.assign({}, selected),
          control,
          value: control.value,
        };
        if (inspectorHint) inspectorHint.hidden = false;
        if (inspectorHint) {
          inspectorHint.hidden = false;
          inspectorHint.textContent = fieldKey === "page-background" ? "点击「应用背景」即可查看这一页的效果。" : `已修改“${inspectorFieldLabel(fieldKey)}”，应用到草稿后才能切换字段或对象。`;
        }
        setInspectorEditState();
      }

      inspectorApply?.addEventListener("click", () => {
        if (!stagedInspector) return;
        applyInspector(stagedInspector.intent, stagedInspector.selection, true);
      });
      inspectorCancel?.addEventListener("click", discardStagedInspector);
      duplicateObject?.addEventListener("click", () => applyInspector({kind: "duplicate"}));
      deleteObject?.addEventListener("click", () => applyInspector({kind: "delete"}));

      function discardStagedInspector() {
        stagedInspector = null;
        if (!currentInspectorData) return;
        renderInspector(currentInspectorData.selection, currentInspectorData.identity, "已取消未应用修改，可以选择其他字段或对象。");
      }

      function clearInspector(messageText = "选择画布对象以查看可编辑属性。") {
        showPageBackground(null);
        textFormatTools.hidden = true;
        const dropped = Boolean(stagedInspector);
        stagedInspector = null;
        selected = null;
        currentInspectorData = null;
        pictureInput = null;
        picturePickIdentity = null;
        pictureReadRequest += 1;
        goSource.disabled = true;
        selectionRequest += 1;
        inspectorSelection.textContent = messageText;
        inspectorActions.textContent = "";
        inspectorActions.hidden = true;
        inspectorText.value = "";
        inspectorText.disabled = true;
        inspectorTextOrigin.textContent = "";
        applyTextButton.disabled = true;
        inspectorFields.replaceChildren();
        inspectorContentFields?.replaceChildren();
        inspectorSourceRows?.replaceChildren();
        if (inspectorContent) inspectorContent.open = false;
        if (inspectorAppearance) inspectorAppearance.open = false;
        if (inspectorType) inspectorType.textContent = "尚未选择对象";
        if (inspectorAppearanceCount) inspectorAppearanceCount.textContent = "0";
        if (selectedChip) selectedChip.textContent = "未选择";
        if (footerSelection) footerSelection.textContent = "未选择对象";
        if (inspectorHint) {
          inspectorHint.textContent = dropped ? "预览已刷新，未应用的字段修改已取消。" : messageText;
          inspectorHint.hidden = !inspectorHint.textContent;
        }
        locateSourceLine?.(0);
        if (duplicateObject) duplicateObject.disabled = true;
        if (deleteObject) deleteObject.disabled = true;
        if (inspectorApply) inspectorApply.disabled = true;
        if (inspectorCancel) { inspectorCancel.hidden = true; inspectorCancel.disabled = true; }
        replacePicture.hidden = true;
        replacePicture.disabled = true;
      }

      function paintFooterSelection(editing = false) {
        if (!selected || !footerSelection) return;
        const hints = [`已选中：${inspectorSelection.textContent}`];
        if (selected.kind === "text") {
          if (editing) hints.push(selected.move.editable ? "正在编辑文字，点「完成」后可拖动" : "正在编辑文字");
          else {
            hints.push(selected.move.editable ? "拖动可移动" : "此布局暂不支持拖动");
            if (selected.textEditable) hints.push("双击编辑文字");
          }
        }
        footerSelection.textContent = hints.join(" · ");
      }

      function renderInspector(selection, identity, hintText = "") {
        const sameObject = selected?.marker === selection.marker && selected.pick === identity.pick;
        const inspector = selection.inspector || {};
        const pending = stagedInspector?.marker === selection.marker ? stagedInspector : null;
        showPageBackground(inspector.background ? pending?.intent || inspector.background : null);
        pictureInput = null;
        picturePickIdentity = null;
        pictureReadRequest += 1;
        selected = Object.assign({
          marker: selection.marker,
          kind: selection.kind,
          textEditable: canvasTextEditable(selection),
          pictureEditable: !!inspector.fields?.src?.editable,
          structure: selection.structure || null,
          move: selection.move || {},
        }, identity);
        currentInspectorData = {selection, identity};
        if (pending) pending.selection = Object.assign({}, selected);
        goSource.disabled = selection.editor_start == null;
        const text = inspector.text || {};
        const geometry = inspector.fields?.["data-pptx-shape-geometry"]?.computed;
        const geometryNames = {
          rect: "矩形", roundRect: "圆角矩形", ellipse: "椭圆", triangle: "三角形",
          diamond: "菱形", parallelogram: "平行四边形", chevron: "燕尾箭头",
          hexagon: "六边形", leftArrow: "左箭头", rightArrow: "右箭头",
          upArrow: "上箭头", downArrow: "下箭头", star5: "五角星",
        };
        const geometryLabel = geometryNames[geometry] || geometry || "原生形状";
        const kindLabels = {
          text: "文本框", picture: "图片", table: "表格单元格", "table-cell": "表格单元格",
          chart: "原生图表", "localized-fallback": "局部视觉回退", shape: "原生形状", "slide-background": "页面背景",
        };
        const label = selection.kind === "shape" ? geometryLabel : (kindLabels[selection.kind] || inspectorFieldLabel(selection.kind || "object"));
        const objectName = text.computed || text.source;
        const objectLabel = selection.kind === "shape" && objectName
          ? `${geometryLabel} · ${String(objectName).replace(/\s+/g, " ").slice(0, 34)}`
          : label;
        inspectorSelection.textContent = inspector.background ? `第 ${selection.slide} 页背景` : objectLabel;
        if (inspectorType) inspectorType.textContent = kindLabels[selection.kind] || label;
        if (selectedChip) selectedChip.textContent = objectLabel;
        paintFooterSelection();
        const hasLocalOverride = Object.values(inspector.fields || {}).some((field) => field.local_override && field.editable);
        if (inspectorHint) {
          inspectorHint.textContent = hintText || (inspector.background ? "只修改当前页。应用后可撤销，保存 HTML 后即可导出。" : hasLocalOverride
            ? "仅修改当前对象，不影响共享样式。"
            : "修改属性后应用到草稿。");
          inspectorHint.hidden = false;
        }
        if (duplicateObject) {
          duplicateObject.disabled = !selection.structure?.duplicate?.editable;
          duplicateObject.title = selection.structure?.duplicate?.reason || "";
        }
        if (deleteObject) {
          deleteObject.disabled = !selection.structure?.delete?.editable;
          deleteObject.title = selection.structure?.delete?.reason || "";
        }
        inspectorText.value = text.source || "";
        inspectorText.disabled = !text.editable;
        inspectorTextOrigin.textContent = [
          text.computed != null ? `Computed: ${text.computed}` : "Computed: unavailable",
          text.origin ? `Source/origin: ${text.origin}` : "",
          text.reason || inspector.read_only_reason || "",
        ].filter(Boolean).join(" · ");
        applyTextButton.disabled = !text.editable;
        inspectorFields.replaceChildren();
        inspectorContentFields?.replaceChildren();
        inspectorSourceRows?.replaceChildren();
        if (inspectorSourceRows) {
          addInspectorSource("对象来源", `第 ${selection.line || "?"} 行，列 ${selection.column || "?"}`,
            `HTML ${selection.tag ? `<${selection.tag}>` : "对象"}${selection.attributes?.id ? ` · #${selection.attributes.id}` : ""}`);
        }
        if (selection.status !== "mapped") addInspectorSource("只读状态", null, "", selection.reason || "无法映射到可靠的 HTML 来源。");
        const shownFields = Object.entries(inspector.fields || {});
        if (!sameObject) {
          if (inspectorContent) inspectorContent.open = Boolean(text.source || text.computed || text.reason);
          if (inspectorAppearance) inspectorAppearance.open = shownFields.length > 0;
        }
        if (inspectorAppearanceCount) inspectorAppearanceCount.textContent = String(shownFields.length);
        if (shownFields.some(([, field]) => field.local_override && field.editable)) {
          inspectorHint && (inspectorHint.textContent = "仅修改当前对象，不影响共享样式。");
        }
        const hasPending = pending && pending.fieldKey === "text";
        if (text.source || text.computed || text.reason) {
          const row = document.createElement("div");
          row.className = "inspector-field";
          const labelNode = document.createElement("label");
          labelNode.textContent = "文本内容";
          const control = document.createElement("textarea");
          control.id = "inspector-content-text";
          control.className = "inspector-edit-control";
          control.dataset.fieldName = "text";
          control.dataset.editable = String(Boolean(text.editable));
          control.setAttribute("aria-label", "text value");
          labelNode.htmlFor = control.id;
          control.value = hasPending ? pending.value : text.source || "";
          control.disabled = !text.editable || Boolean(pending && !hasPending);
          control.addEventListener("input", () => stageInspectorEdit(control, "text", {kind: "text", value: control.value}));
          row.append(labelNode, control);
          if (text.reason) {
            const readOnly = document.createElement("div");
            readOnly.className = "muted";
            readOnly.textContent = selection.rich_text_editable ? "双击画布中的段落，选中文字即可加粗或设为斜体。" : "只读";
            row.title = readOnly.textContent;
            row.appendChild(readOnly);
          }
          inspectorContentFields?.appendChild(row);
          addInspectorSource("文本内容", text.computed, text.origin || "Author HTML text node", text.reason || "");
        }
        shownFields.forEach(([name, field], index) => {
          const row = document.createElement("div");
          row.className = "inspector-field";
          const labelNode = document.createElement("label");
          labelNode.textContent = inspectorFieldLabel(name);
          const fieldId = `inspector-field-${index}`;
          labelNode.htmlFor = fieldId;
          row.appendChild(labelNode);
          addInspectorSource(inspectorFieldLabel(name), field.computed, field.source || field.origin || "未标明", field.reason || "");
          if (field.preview_note) addInspectorSource(`${inspectorFieldLabel(name)} 预览`, null, field.preview_note);
          if (field.reason) row.title = field.reason;
          if (field.local_override && field.editable) {
            row.dataset.localOverride = "true";
          }
          if (field.control === "select") {
            const select = document.createElement("select");
            select.id = fieldId;
            select.className = "inspector-edit-control";
            select.dataset.fieldName = name;
            select.dataset.editable = String(Boolean(field.editable));
            select.disabled = !field.editable;
            select.setAttribute("aria-label", `${name} value`);
            (field.options || []).forEach((optionValue) => {
              const option = document.createElement("option");
              option.value = String(optionValue);
              option.textContent = ({
                rect: "矩形", roundRect: "圆角矩形", ellipse: "椭圆",
                triangle: "三角形", diamond: "菱形", parallelogram: "平行四边形",
                chevron: "燕尾箭头", hexagon: "六边形", star5: "五角星",
                rightArrow: "右箭头", leftArrow: "左箭头", upArrow: "上箭头", downArrow: "下箭头",
              })[optionValue] || String(optionValue);
              select.appendChild(option);
            });
            if (pending && pending.fieldKey === name) select.value = String(pending.value);
            else if (field.edit_value != null) select.value = String(field.edit_value);
            select.addEventListener("change", () => {
              stageInspectorEdit(select, name, Object.assign(
                {}, field.intent || {kind: "property", name}, {value: select.value}
              ));
            });
            row.appendChild(select);
            inspectorFields.appendChild(row);
            return;
          }
          if (field.control === "image-file") {
            const fileInput = document.createElement("input");
            fileInput.id = fieldId;
            fileInput.type = "file";
            fileInput.className = "inspector-edit-control";
            fileInput.dataset.fieldName = name;
            fileInput.dataset.editable = String(Boolean(field.editable));
            fileInput.accept = "image/png,image/jpeg,image/gif,image/webp,image/bmp,image/svg+xml";
            fileInput.disabled = !field.editable;
            fileInput.setAttribute("aria-label", "Replacement image file, up to 10 MiB");
            pictureInput = fileInput;
            picturePickIdentity = selected?.pictureEditable ? Object.assign({}, selected) : null;
            fileInput.addEventListener("change", () => {
              const file = fileInput.files && fileInput.files[0];
              const chosen = picturePickIdentity;
              picturePickIdentity = null;
              if (!file || !chosen || !sameSelection(chosen, selected)) return;
              if (file.size > 10 * 1024 * 1024) {
                showError(new Error("Replacement image exceeds the 10 MiB decoded import limit."));
                fileInput.value = "";
                return;
              }
              const requestId = ++pictureReadRequest;
              const reader = new FileReader();
              reader.onerror = () => {
                if (requestId === pictureReadRequest && sameSelection(chosen, selected)) {
                  showError(new Error("Could not read the selected image file."));
                }
              };
              reader.onload = () => {
                if (requestId !== pictureReadRequest || !sameSelection(chosen, selected)) return;
                if (typeof reader.result !== "string") {
                  showError(new Error("The selected image did not produce a data URI."));
                  return;
                }
                stageInspectorEdit(fileInput, name, {kind: "property", name, value: reader.result});
              };
              reader.readAsDataURL(file);
            });
            const hint = document.createElement("div");
            hint.className = "muted";
            hint.textContent = "图片类型与解码后大小会在写入草稿前检查。";
            row.append(labelNode, fileInput, hint);
            inspectorFields.appendChild(row);
            return;
          }
          const input = document.createElement("input");
          input.id = fieldId;
          const opacityInput = name === "opacity";
          const isColorField = ["background-color", "border-color", "color", "series_color"].includes(name) ||
            field.input_type === "color";
          const pickerValue = isColorField
            ? colorPickerValue(field.computed ?? field.edit_value)
            : null;
          input.type = pickerValue || opacityInput ? (opacityInput ? "number" : "color") : field.input_type || "text";
          input.className = `inspector-edit-control${pickerValue ? " inspector-color" : ""}`;
          input.dataset.fieldName = name;
          input.dataset.editable = String(Boolean(field.editable));
          const stagedForField = pending && pending.fieldKey === name;
          input.value = stagedForField ? pending.value
            : opacityInput ? String(Math.round((Number(field.computed) || 0) * 100))
              : pickerValue || (field.edit_value != null ? String(field.edit_value) : (field.computed == null ? "" : String(field.computed)));
          if (opacityInput) { input.min = "0"; input.max = "100"; input.step = "1"; }
          input.disabled = !field.editable || Boolean(pending && !stagedForField);
          input.setAttribute("aria-label", `${name} value`);
          const updateField = () => stageInspectorEdit(input, name, Object.assign(
            {}, field.intent || {kind: "property", name}, {value: opacityInput ? String(Number(input.value) / 100) : input.value}
          ));
          input.addEventListener("input", updateField);
          if (pickerValue) {
            const wrap = document.createElement("div");
            wrap.className = "inspector-color-row";
            const hex = document.createElement("span");
            hex.className = "inspector-color-value";
            hex.textContent = input.value.toUpperCase();
            input.addEventListener("input", () => { hex.textContent = input.value.toUpperCase(); });
            wrap.append(input, hex);
            row.appendChild(wrap);
          } else if (opacityInput) {
            const wrap = document.createElement("div");
            wrap.className = "inspector-number-row";
            const unit = document.createElement("span");
            unit.className = "inspector-unit";
            unit.textContent = "%";
            wrap.append(input, unit);
            row.appendChild(wrap);
          } else {
            row.appendChild(input);
          }
          inspectorFields.appendChild(row);
        });
        stagedInspector = pending;
        setInspectorEditState();
        selectionStatus.dataset.mapping = selection.status || "mapped";
        const move = selection.move || {};
        inspectorActions.hidden = true;
        const structure = selection.structure;
        replacePicture.hidden = selection.kind !== "picture";
        replacePicture.disabled = !selected.pictureEditable;
        if (structure?.duplicate?.reason) addInspectorSource("复制限制", null, "", structure.duplicate.reason);
        if (structure?.delete?.reason) addInspectorSource("删除限制", null, "", structure.delete.reason);
        if (structure && ["text", "shape", "picture"].includes(selection.kind)) {
          if (duplicateObject) duplicateObject.title = structure.duplicate?.reason || "";
          if (deleteObject) deleteObject.title = structure.delete?.reason || "";
        }
        const available = [];
        if (inspector.background) available.push("可编辑页面背景");
        if (selected.textEditable) available.push("可编辑文字");
        if (selected.pictureEditable) available.push("可替换图片");
        if (move.editable) available.push("可移动");
        if (move.resize) available.push("可缩放");
        if (move.rotate) available.push("可旋转");
        if (move.reason) addInspectorSource("几何编辑限制", null, "", move.reason);
        if (!move.resize && move.resize_reason && move.resize_reason !== move.reason) {
          addInspectorSource("缩放限制", null, "", move.resize_reason);
        }
        if (!move.rotate && move.rotate_reason && move.rotate_reason !== move.reason && move.rotate_reason !== move.resize_reason) {
          addInspectorSource("旋转限制", null, "", move.rotate_reason);
        }
        if (inspectorHint) inspectorHint.title = selection.reason || "";
        selectionStatus.textContent = `第 ${selection.slide || "?"} 页 · HTML 第 ${selection.line || "?"} 行${available.length ? ` · ${available.join(" · ")}` : " · 属性只读"}`;
        setInspectorEditState();
      }

      function paintPreviewState(value) {
        const status = value.status || "IDLE";
        previewStatus.dataset.status = status;
        previewStatus.textContent = `Preview ${status}`;
        badge("footer-preview", ({CURRENT:"预览已同步", STALE:"预览待同步", ERROR:"预览失败", IDLE:"等待预览"})[status] || status,
          status === "CURRENT" ? "ok" : status === "ERROR" ? "error" : "idle");
        if (status === "ERROR") previewError.textContent = (value.error && value.error.message) || "Preview failed";
        else previewError.textContent = "";
      }

      function paint(body, editorVersion = null) {
        if (body.session_id) sessionId = body.session_id;
        snapshot = body.document;
        snapshot.history = body.history || {};
        const editorWasInSync = lastServerText === null || editorMatchesText(editor.value, lastServerText);
        if ((editorVersion === null && editorWasInSync) || editorVersion === editVersion) {
          editor.value = snapshot.text;
        }
        lastServerText = snapshot.text;
        const editorMatchesDraft = editorMatchesText(editor.value, snapshot.text);
        fileState(editorMatchesDraft ? snapshot.state : "DIRTY");
        ui("document-name").textContent = baseName(snapshot.source_path);
        ui("document-name").title = snapshot.source_path;
        paintWorkflow(snapshot, editorMatchesDraft);
        paintBuildRecords(snapshot.build_records || []);
        queueSourcePaint();
        document.getElementById("source").textContent = snapshot.source_path;
        document.getElementById("source-sha").textContent = snapshot.source_sha256;
        document.getElementById("draft-sha").textContent = snapshot.draft_sha256;
        document.getElementById("author-status").textContent = snapshot.author_status || "CANDIDATE";
        document.getElementById("contract-status").textContent = snapshot.contract_status || "UNKNOWN";
        document.getElementById("build-status").textContent = (snapshot.build && snapshot.build.status) || "IDLE";
        document.getElementById("output-root").textContent = body.output_root || snapshot.output_root || "";
        const available = Boolean(body.recovery && body.recovery.available);
        document.getElementById("recovery").textContent = available ? "Available (not applied)" : "None";
        recover.hidden = !available;
        paintDiagnostics(snapshot, editorMatchesDraft, body.build);
        build.disabled = !(
          editorMatchesDraft &&
          snapshot.author_status === "AUTHOR" &&
          snapshot.contract_status === "PASS" &&
          snapshot.state !== "DIRTY" &&
          snapshot.state !== "CONFLICT" &&
          snapshot.build && snapshot.build.status !== "BUILDING"
        );
        if (snapshot.state !== "ERROR") {
          message.textContent = "";
          delete message.dataset.tone;
        }
        if (body.preview) paintPreviewState(body.preview);
        updateHistoryButtons();
      }

      function updateHistoryButtons() {
        const history = snapshot && snapshot.history || {};
        const editorMatchesDraft = snapshot && editorMatchesText(editor.value, snapshot.text);
        undo.disabled = historyBusy || !history.can_undo || !editorMatchesDraft;
        redo.disabled = historyBusy || !history.can_redo || !editorMatchesDraft;
      }

      async function applyHistory(action) {
        if (!requireAppliedInspector("撤销或重做") || !await finishCanvasText()) return;
        if (historyBusy || !snapshot || !editorMatchesText(editor.value, snapshot.text)) return;
        const history = snapshot.history || {};
        if (!history[`can_${action}`]) return;
        const version = editVersion;
        const revision = snapshot.draft_revision;
        const sha256 = snapshot.draft_sha256;
        historyBusy = true;
        clearInspector("草稿已变更，请重新选择对象。");
        updateHistoryButtons();
        if (previewTimer) clearTimeout(previewTimer);
        previewTimer = null;
        try {
          await enqueueMutation(async () => {
            if (version !== editVersion || snapshot.draft_revision !== revision ||
                snapshot.draft_sha256 !== sha256 || !editorMatchesText(editor.value, snapshot.text)) {
              throw new Error("草稿已有新修改，请重新选择撤销或重做。");
            }
            const body = await api(`/api/history/${action}`, {
              method: "POST",
              body: JSON.stringify({draft_revision: revision, draft_sha256: sha256}),
            });
            if (version !== editVersion) return;
            paint(body, version);
            if (body.source_patch) {
              sourceDiff.textContent = body.source_patch.diff;
              selectPanel("patch");
            }
            updatePreview(body);
            message.textContent = action === "undo" ? "已撤销修改。" : "已重做修改。";
          });
        } catch (error) {
          showError(error);
        } finally {
          historyBusy = false;
          updateHistoryButtons();
        }
      }

      undo.addEventListener("click", () => applyHistory("undo"));
      redo.addEventListener("click", () => applyHistory("redo"));
      replacePicture.addEventListener("click", () => openPicturePicker());
      document.addEventListener("keydown", (event) => {
        if (event.defaultPrevented || event.altKey || !(event.ctrlKey || event.metaKey)) return;
        if (event.target.closest?.("input, textarea, select, [contenteditable='true'], [role='textbox']")) return;
        const key = event.key.toLowerCase();
        const action = key === "z" ? (event.shiftKey ? "redo" : "undo") : key === "y" ? "redo" : null;
        if (!action) return;
        const history = snapshot && snapshot.history || {};
        if (!history[`can_${action}`] || historyBusy) return;
        event.preventDefault();
        applyHistory(action);
      });

      function showError(error) {
        const body = error.body;
        if (body && body.document) paint(body);
        message.dataset.tone = "error";
        message.textContent = error.message;
      }

      function selectSlide(index, notifyFrame = true) {
        if (!preview || !preview.slide_count) return;
        const selected = Math.max(1, Math.min(Number(index) || 1, preview.slide_count || 1));
        if (stagedInspector && requestedSlide !== selected) {
          inspectorHint && (inspectorHint.textContent = "请先应用当前字段修改，或点击取消后切换页面。");
          ui("slide-picker").value = String(requestedSlide);
          return;
        }
        if (requestedSlide !== selected) {
          restoreMarker = null;
          restoreHandle = null;
          clearInspector();
          selectionStatus.textContent = "可在画布中选择对象。";
        }
        requestedSlide = selected;
        ui("edit-page-background").disabled = !preview.source_map?.[`wb-slide-${selected}`] || preview.status !== "CURRENT";
        ui("slide-picker").value = String(selected);
        ui("footer-page").textContent = `第 ${selected} / ${preview.slide_count} 页`;
        const payload = {channel: "officecli-workbench-preview", type: "show-slide", index: selected - 1};
        if (notifyFrame && previewFrame.contentWindow) previewFrame.contentWindow.postMessage(payload, "*");
        slideRail.querySelectorAll("[data-slide-index]").forEach((button) => {
          button.classList.toggle("current", Number(button.dataset.slideIndex) === selected);
          if (Number(button.dataset.slideIndex) === selected) button.setAttribute("aria-current", "page");
          else button.removeAttribute("aria-current");
        });
      }

      function renderRail() {
        slideRail.replaceChildren();
        const picker = ui("slide-picker");
        picker.replaceChildren();
        ui("slide-count").textContent = String(preview?.slide_count || 0);
        ui("footer-page").textContent = "暂无页面";
        if (!preview) return;
        const titles = new Map();
        for (const entry of Object.values(preview.source_map || {})) {
          if (entry.text_value?.trim() && !titles.has(entry.slide) &&
              (/^h[1-3]$/.test(entry.tag) || /(?:^|\s)(?:slide-title|title)(?:\s|$)/.test(entry.attributes?.class || ""))) {
            titles.set(entry.slide, entry.text_value.trim());
          }
        }
        preview.slides.forEach((slide) => {
          const wrapper = document.createElement("div");
          wrapper.className = "slide-thumbnail";
          const button = document.createElement("button");
          button.type = "button";
          button.dataset.slideIndex = String(slide.index);
          const pageName = `第 ${slide.index} 页`;
          const labelText = titles.get(slide.index);
          button.setAttribute("aria-label", pageName + (labelText ? "：" + labelText : ""));
          picker.add(new Option(pageName, String(slide.index)));
          const thumbnail = document.createElement("iframe");
          thumbnail.title = pageName + "缩略图";
          thumbnail.setAttribute("sandbox", "allow-scripts");
          thumbnail.setAttribute("referrerpolicy", "no-referrer");
          thumbnail.tabIndex = -1;
          thumbnail.inert = true;
          thumbnail.srcdoc = preview.html;
          thumbnail.addEventListener("load", () => {
            thumbnail.dataset.loaded = "true";
            tellCanvas("show-slide", {index: slide.index - 1}, thumbnail);
          });
          button.appendChild(thumbnail);
          button.addEventListener("click", () => selectSlide(slide.index));
          const label = document.createElement("span");
          label.className = "slide-label";
          label.textContent = labelText ? `${slide.index}. ${labelText}` : pageName;
          label.title = label.textContent;
          button.appendChild(label);
          wrapper.appendChild(button);
          slideRail.appendChild(wrapper);
        });
        selectSlide(requestedSlide);
      }

      async function refreshPreview() {
        if (!requireAppliedInspector("刷新预览") || !await finishCanvasText()) return;
        const requestId = ++previewRequest;
        paintPreviewState({status: "STALE"});
        try {
          const result = await enqueueMutation(async () => {
            const version = editVersion;
            const body = await api("/api/preview", {
              method: "POST",
              body: JSON.stringify(Object.assign({text: editorDraftText()}, draftPreconditions())),
            });
            paint(body, version);
            if (requestId !== previewRequest) paintPreviewState({status: "STALE"});
            return {body, version};
          });
          if (requestId !== previewRequest) return;
          const body = result.body;
          updatePreview(body);
          clearInspector();
          if (!body.ok) previewError.textContent = (body.preview.error && body.preview.error.message) || "Preview failed";
        } catch (error) {
          if (requestId !== previewRequest) return;
          showError(error);
          paintPreviewState({status: "ERROR", error: {message: error.message}});
        }
      }

      function schedulePreview() {
        if (previewTimer) clearTimeout(previewTimer);
        previewTimer = setTimeout(refreshPreview, 300);
      }

      function postInspectorEdit(marker, previewRevision, revision, intent) {
        return api("/api/inspector/apply", {method: "POST", body: JSON.stringify({
          marker, preview_revision: previewRevision, draft_revision: revision.draft_revision,
          draft_sha256: revision.draft_sha256, intent,
        })});
      }

      function finishCanvasText() {
        const edit = canvasTextEdit;
        if (!edit) return true;
        if (!edit.done) edit.done = new Promise(resolve => { edit.resolve = resolve; });
        if (!edit.ending) tellCanvas("finish-text-edit", {pick:edit.owner.pick});
        return edit.done;
      }

      function submitCanvasText(edit, intent) {
        edit.submitted = true;
        edit.pending++;
        editor.readOnly = true;
        return enqueueMutation(async () => {
          try {
            if (canvasTextEdit !== edit) return;
            const latest = edit.latest;
            if (edit.version !== editVersion || !editorMatchesText(editor.value, snapshot.text) ||
                latest.draft_revision !== snapshot.draft_revision || latest.draft_sha256 !== snapshot.draft_sha256)
              throw new Error("草稿已变化，请重新选择文本。");
            intent.editing_from = edit.owner.preview_revision;
            const body = await postInspectorEdit(edit.owner.marker, latest.revision, latest, intent);
            edit.latest = body.preview;
            paint(body, edit.version);
            sourceDiff.textContent = body.source_patch.diff;
            edit.failed = false;
          } catch (error) {
            edit.failed = true;
            showError(error);
          } finally {
            edit.pending -= 1;
            if (edit.pending === 0) editor.readOnly = inspectorApplying;
          }
        });
      }

      function endCanvasText(edit, nextMarker, showDiff) {
        if (edit.ending) return;
        edit.ending = true;
        edit.nextMarker = nextMarker;
        enqueueMutation(() => {
          if (canvasTextEdit !== edit) return;
          canvasTextEdit = null;
          if (edit.submitted && edit.version === editVersion) {
            // Formatting inserts inline elements, so later objects can have different marker numbers.
            const next = preview.source_map[edit.nextMarker], owner = preview.source_map[edit.owner.marker];
            restoreMarker = null;
            if (next?.slide === requestedSlide && owner && next.editor_start != null) {
              const offset = next.editor_start + (next.editor_start > owner.editor_start ? editor.value.length - edit.sourceLength : 0);
              restoreMarker = Object.values(edit.latest.source_map).find(
                item => item.editor_start === offset && item.tag === next.tag && item.slide === next.slide)?.marker;
            }
            restoreHandle = null;
            updatePreview({preview:edit.latest});
            clearInspector();
            if (showDiff && !edit.failed) selectPanel("patch");
          }
          edit.resolve?.(!edit.failed);
        });
      }

      async function applyInspector(intent, selection = selected, fromStaged = false) {
        if (!selection || !snapshot) return;
        if (inspectorApplying) return;
        if (canvasTextEdit && !await finishCanvasText()) return;
        if (stagedInspector && !fromStaged) {
          requireAppliedInspector("编辑其他对象");
          return;
        }
        if (fromStaged && (!stagedInspector || stagedInspector.selection.marker !== selection.marker)) return;
        if (!editorMatchesText(editor.value, snapshot.text)) {
          showError(new Error("源码修改尚未同步，请等待预览刷新后重新选择对象。"));
          return;
        }
        if (previewTimer) clearTimeout(previewTimer);
        previewTimer = null;
        const chosen = Object.assign({}, selection);
        const version = editVersion;
        const previousEditorReadOnly = editor.readOnly;
        if (fromStaged) {
          inspectorApplying = true;
          editor.readOnly = true;
          setInspectorEditState();
          if (inspectorHint) inspectorHint.textContent = "正在应用属性修改，请稍候。";
        }
        try {
          const body = await enqueueMutation(async () => {
            if (
              !selected || selected.marker !== chosen.marker || selected.preview_revision !== chosen.preview_revision ||
              editVersion !== version || !editorMatchesText(editor.value, snapshot.text) ||
              snapshot.draft_revision !== chosen.draft_revision ||
              snapshot.draft_sha256 !== chosen.draft_sha256 ||
              !preview || preview.revision !== chosen.preview_revision || preview.status !== "CURRENT"
            ) throw new Error("当前选择已过期，请刷新预览并重新选择对象。");
            const response = await postInspectorEdit(chosen.marker, chosen.preview_revision, chosen, intent);
            paint(response, version);
            return response;
          });
          if (version !== editVersion) {
            paintPreviewState({status: "STALE"});
            return;
          }
          if (fromStaged) stagedInspector = null;
          const moved = intent.kind === "move" && updateMovedPreview(body, chosen);
          if (body.source_patch) {
            sourceDiff.textContent = body.source_patch.diff;
            if (intent.kind !== "move" && intent.kind !== "page-background") selectPanel("patch");
          }
          if (!moved) {
            restoreMarker = body.source_patch && intent.kind !== "delete" ? chosen.marker : null;
            restoreHandle = intent.kind === "resize" ? intent.handle : intent.kind === "rotate" ? "rotate" : null;
            updatePreview(body);
            clearInspector("修改已应用到草稿。");
          }
          message.textContent = body.source_patch && body.source_patch.local_override
            ? "已将样式应用到当前对象。"
            : "修改已应用到草稿。";
          return moved;
        } catch (error) { showError(error); }
        finally {
          if (fromStaged) {
            inspectorApplying = false;
            editor.readOnly = previousEditorReadOnly;
            setInspectorEditState();
          }
        }
      }

      window.addEventListener("message", async (event) => {
        if (!event.data || event.source !== previewFrame.contentWindow || event.data.channel !== "officecli-workbench-preview") return;
        if (!preview || event.data.renderRevision !== preview.revision) return;
        if (event.data.type === "artifact-action-shortcut") {
          if (event.data.action === "open" || event.data.action === "reveal") performArtifactAction(event.data.action);
          return;
        }
        if (event.data.type === "ready") {
          selectSlide(requestedSlide);
          if (restoreMarker) {
            tellCanvas("reselect", {marker: restoreMarker, handle: restoreHandle});
            restoreMarker = null;
            restoreHandle = null;
          }
          return;
        }
        if (event.data.type === "slide") {
          const reported = Number(event.data.index) || 1;
          if (reported === requestedSlide) {
            const legacy = event.data.width === 960 && event.data.height === 540;
            slideWidth = legacy ? 960 : 1920;
            slideHeight = legacy ? 540 : 1080;
            sizeCanvas();
            selectSlide(reported, false);
          }
          return;
        }
        if (event.data.type === "move") {
          const {marker, pick, dx, dy, renderRevision} = event.data;
          const applied = selected && selected.marker === marker && selected.pick === pick &&
            await applyInspector({kind: "move", dx, dy});
          if (!applied) tellCanvas("move-rejected", {fromRevision: renderRevision, pick});
          return;
        }
        if (event.data.type === "resize" || event.data.type === "rotate") {
          if (selected && event.data.marker === selected.marker && event.data.pick === selected.pick) {
            const intent = event.data.type === "resize"
              ? {kind: "resize", handle: event.data.handle, dx: event.data.dx, dy: event.data.dy}
              : {kind: "rotate", angle: event.data.angle};
            await applyInspector(intent);
          }
          return;
        }
        if (event.data.type === "text-format-state") {
          const edit = canvasTextEdit;
          if (!event.data.editing && edit?.owner.marker === event.data.marker && edit.owner.pick === event.data.pick) {
            textFormatTools.hidden = true;
            paintFooterSelection();
            endCanvasText(edit, event.data.nextMarker, event.data.showDiff);
          } else if (event.data.editing && selected?.marker === event.data.marker && selected.pick === event.data.pick) {
            if (!edit) {
              if (!requireAppliedInspector("编辑画布文字")) { tellCanvas("cancel-text-edit"); return; }
              paintFooterSelection(true);
              canvasTextEdit = {owner:selected, latest:preview, sourceLength:editor.value.length, version:editVersion, pending:0};
            }
            canvasTextEdit.modified = event.data.modified;
            textFormatTools.hidden = false;
            for (const button of textFormatTools.querySelectorAll("[aria-pressed]"))
              button.setAttribute("aria-pressed", String(!!event.data[button.dataset.format]));
          }
          return;
        }
        if (event.data.type === "text-finish-blocked") {
          const edit = canvasTextEdit;
          if (edit?.owner.marker === event.data.marker && edit.owner.pick === event.data.pick) {
            edit.resolve?.(false);
            edit.done = null;
          }
          return;
        }
        if (event.data.type === "direct-text") {
          const edit = canvasTextEdit;
          if (!edit?.ending && edit?.owner.textEditable && event.data.marker === edit.owner.marker && event.data.pick === edit.owner.pick) {
            if (Array.isArray(event.data.content)) submitCanvasText(edit, {kind:"rich-text", content:event.data.content});
            else if (typeof event.data.value === "string") submitCanvasText(edit, {kind:"text", value:event.data.value});
          }
          return;
        }
        if (event.data.type === "history") {
          if (event.data.action === "undo" || event.data.action === "redo") await applyHistory(event.data.action);
          return;
        }
        if (event.data.type === "picture-replace-request") {
          if (selected?.pictureEditable && event.data.marker === selected.marker &&
              event.data.pick === selected.pick && pictureInput && !pictureInput.disabled) {
            openPicturePicker(selected);
            replacePicture.focus();
          }
          return;
        }
        if (event.data.type === "duplicate" || event.data.type === "delete") {
          if (selected?.structure?.[event.data.type]?.editable &&
              event.data.marker === selected.marker && event.data.pick === selected.pick) {
            await applyInspector({kind: event.data.type});
          }
          return;
        }
        if (event.data.type === "gesture-invalid") {
          message.textContent = event.data.message || "此几何修改无法应用。";
          return;
        }
        if (canvasTextEdit?.ending && canvasTextEdit.submitted && ["clear", "selection"].includes(event.data.type)) {
          canvasTextEdit.nextMarker = event.data.marker || null;
          return;
        }
        if (event.data.type === "clear") {
          if (stagedInspector && selected) {
            inspectorHint && (inspectorHint.textContent = "请先应用当前字段修改，或点击取消后清除所选对象。");
            tellCanvas("reselect", {marker: selected.marker});
            return;
          }
          clearInspector();
          selectionStatus.textContent = event.data.unmapped
            ? "此元素没有可验证的源码位置，只能查看。"
            : "在画布中选择对象。";
          return;
        }
        if (event.data.type !== "selection" || !event.data.marker) return;
        if (stagedInspector && selected && event.data.marker !== selected.marker) {
          inspectorHint && (inspectorHint.textContent = "请先应用当前字段修改，或点击取消后选择其他对象。");
          tellCanvas("reselect", {marker: selected.marker});
          return;
        }
        if (!stagedInspector && (selected?.marker !== event.data.marker || selected.pick !== event.data.pick)) {
          clearInspector("正在核对所选对象…");
        }
        if (preview.status !== "CURRENT") {
          tellCanvas("selection-result", {pick: event.data.pick, movable: false, resizable: false, rotatable: false, angle: 0});
          return;
        }
        const requestId = ++selectionRequest;
        const selectedPreview = preview;
        const identity = {
          preview_revision: selectedPreview.revision,
          draft_revision: selectedPreview.draft_revision,
          draft_sha256: selectedPreview.draft_sha256,
        };
        try {
          const body = await api("/api/preview/select", {
            method: "POST",
            body: JSON.stringify(Object.assign({
              marker: event.data.marker,
              computed: {text: event.data.text, styles: event.data.styles, inline_text_children: event.data.inline_text_children},
              matched_styles: event.data.matched_styles,
            }, identity)),
          });
          if (requestId !== selectionRequest || preview !== selectedPreview) return;
          const selected = body.selection || {};
          selectionStatus.dataset.mapping = selected.status || "unmapped";
          if (selected.status === "mapped") {
            if (selected.editor_start != null && selected.editor_end != null) {
              editor.setSelectionRange(selected.editor_start, selected.editor_end);
              locateSourceLine(selected.line);
            }
            renderInspector(selected, Object.assign({marker: event.data.marker, pick: event.data.pick}, identity));
            tellCanvas("selection-result", {
              pick: event.data.pick,
              movable: !!selected.move?.editable,
              resizable: !!selected.move?.resize,
              rotatable: !!selected.move?.rotate,
              angle: Number(selected.move?.angle) || 0,
              textEditable: canvasTextEditable(selected),
              pictureEditable: !!selected.inspector?.fields?.src?.editable,
            });
          } else {
            selectionStatus.textContent = `Source selection ${selected.status || "unmapped"}: ${selected.reason || "No verified source range."}`;
            clearInspector(selectionStatus.textContent);
            tellCanvas("selection-result", {pick: event.data.pick, movable: false, resizable: false, rotatable: false, angle: 0});
          }
        } catch (error) {
          if (requestId !== selectionRequest) return;
          selectionStatus.dataset.mapping = "unmapped";
          selectionStatus.textContent = error.message;
          clearInspector(error.message);
          tellCanvas("selection-result", {pick: event.data.pick, movable: false, resizable: false, rotatable: false, angle: 0});
        }
      });

      async function load() {
        try {
          const session = await api("/api/session");
          paint(session);
          enableWorkspaceResizing(session.workspace_layout || {});
          await refreshPreview();
        } catch (error) { showError(error); fileState("ERROR"); }
      }

      editor.addEventListener("input", () => {
        editVersion += 1;
        fileState("DIRTY");
        activeLine = 0;
        queueSourcePaint();
        if (snapshot) {
          paintWorkflow(snapshot, false);
          paintDiagnostics(snapshot, false);
        }
        build.disabled = true;
        paintPreviewState({status: "STALE"});
        clearInspector("源代码已修改，预览刷新后可重新选择对象。");
        tellCanvas("cancel-text-edit");
        updateHistoryButtons();
        schedulePreview();
      });

      applyTextButton.addEventListener("click", () => applyInspector({kind: "text", value: inspectorText.value}));

      check.addEventListener("click", async () => {
        if (!requireAppliedInspector("检查草稿") || !await finishCanvasText()) return;
        check.disabled = true;
        badge("workflow-check", "检查中", "busy");
        if (previewTimer) clearTimeout(previewTimer);
        previewTimer = null;
        try {
          await enqueueMutation(async () => {
            const version = editVersion;
            const body = await api("/api/check", {
              method: "POST",
              body: JSON.stringify(Object.assign({text: editorDraftText()}, draftPreconditions())),
            });
            paint(body, version);
            if (body.document.contract_status === "BLOCK" || body.document.contract_status === "ERROR") selectPanel("diagnostics");
            if (version !== editVersion) paintPreviewState({status: "STALE"});
            if (body.preview && body.preview.status === "STALE") schedulePreview();
          });
        }
        catch (error) { showError(error); }
        finally { check.disabled = false; }
      });

      build.addEventListener("click", async () => {
        if (!requireAppliedInspector("导出 PPTX") || !await finishCanvasText()) return;
        build.disabled = true;
        badge("workflow-build", "正在导出 PPTX", "busy");
        try {
          await enqueueMutation(async () => {
            const accepted = await api("/api/build", {method: "POST", body: JSON.stringify({background: true})});
            const target = accepted.build.target_pptx;
            let progress = accepted.build;
            while (progress.status === "BUILDING" && progress.target_pptx === target) {
              await new Promise(resolve => setTimeout(resolve, 1000));
              progress = (await api("/api/build")).build;
            }
            const body = await api("/api/session");
            paint(body);
            const exported = body.document.build_records.some(record => record.target_pptx === target && record.artifact_pair_complete);
            selectPanel(exported ? "build" : "diagnostics");
          });
        } catch (error) {
          showError(error);
          badge("workflow-build", "导出失败", "error");
        }
      });
      refreshPreviewButton.addEventListener("click", refreshPreview);

      async function saveDocument() {
        if (!requireAppliedInspector("保存草稿") || !await finishCanvasText() || !snapshot) return false;
        fileState("SAVING");
        save.disabled = true;
        if (previewTimer) clearTimeout(previewTimer);
        previewTimer = null;
        try {
          return await enqueueMutation(async () => {
            const version = editVersion;
            const body = await api("/api/save", {
              method: "POST",
              body: JSON.stringify(Object.assign({expected_sha256: snapshot.source_sha256, text: editorDraftText()}, draftPreconditions())),
            });
            paint(body, version);
            if (version !== editVersion) paintPreviewState({status: "STALE"});
            if (body.preview && body.preview.status === "STALE") schedulePreview();
            return version === editVersion && body.document.state === "SAVED";
          });
        }
        catch (error) { showError(error); return false; }
        finally { save.disabled = false; }
      }
      save.addEventListener("click", saveDocument);
      window.yemuSaveDocument = saveDocument;

      recover.addEventListener("click", async () => {
        if (!requireAppliedInspector("恢复草稿") || !await finishCanvasText()) return;
        if (previewTimer) clearTimeout(previewTimer);
        previewTimer = null;
        try {
          await enqueueMutation(async () => {
            const body = await api("/api/recovery/restore", {
              method: "POST",
              body: JSON.stringify(draftPreconditions()),
            });
            paint(body);
            schedulePreview();
          });
        }
        catch (error) { showError(error); }
      });

      selectPanel("source");
      load();
    })();
  </script>
</body>
</html>
"""


_icon = files(__package__).joinpath("assets", "yemu-html-64.png").read_bytes()
INDEX_HTML = INDEX_HTML.replace("__YEMU_ICON__", "data:image/png;base64," + b64encode(_icon).decode("ascii"))
INDEX_HTML = INDEX_HTML.replace("/* WORKSPACE_CONTROLS */", files(__package__).joinpath("workbench_workspace.js").read_text(encoding="utf-8"))

__all__ = ["INDEX_HTML"]
