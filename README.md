# 页幕 Yemu

编辑 HTML 幻灯片，导出可编辑的 PPTX。

`officecli-html-to-pptx` 0.6.3 builds a new editable PowerPoint deck from
Contract-checked Author HTML and provides a source-authoritative local
Workbench with a Visual Inspector for editing that HTML. Chromium supplies final layout measurements
and OfficeCLI creates the native PowerPoint objects. The supported public path
is task-oriented and produces a matching PPTX/Evidence Pair:

```text
capabilities -> doctor -> check -> fresh build -> independent readback
  -> validate/issues -> Gate 3 visual review -> finalize
```

The product does not edit an existing presentation and does not replace a
slide with a screenshot. Supported visible objects are native text-bearing
shapes, rectangles, pictures, merged tables, the Contract 1.3 text and
geometry surface, explicitly authored native `column`, `bar`, `line`, `pie`,
and `doughnut` charts, and explicitly opted-in localized visual fallback.
Localized fallback is visual-only: one `data-pptx-rasterize="localized"`
region becomes one non-editable native picture, while unannotated unsupported
content remains blocking.

## Install

To install from a source checkout, run these commands from the repository root
and install its Playwright-managed Chromium:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m playwright install chromium
```

See [`DEPLOYMENT.zh-CN.md`](DEPLOYMENT.zh-CN.md) for the complete deployment,
Codex Plugin, six-command workflow, Workbench lifecycle, evidence, and
troubleshooting guide. It
covers the Windows path and the Linux host requirements.
Once the wheel has been published to an approved Python package index, install
it with:

```bash
pip install officecli-html-to-pptx
python -m playwright install chromium
```

OfficeCLI and Node.js are external prerequisites. The product never installs,
downloads, upgrades, or rewrites runtime configuration. Formal builds use
Windows or Linux, OfficeCLI `1.0.151` or newer, Playwright `1.62.0`, and its
accepted Chromium revision. `capabilities --json` reports both the platform the
command is running on and the platforms the build supports. Check the local
state without mutation:

```bash
officecli-html-to-pptx doctor --json
```

## Offline desktop distribution

Yemu opens a local HTML slide deck in a dedicated desktop window and exports editable PowerPoint files.
The Ubuntu Desktop 26.04 AMD64 archive uses GTK/WebKit and includes Chinese fonts. Extract the archive
and double-click `Yemu` to add it to the applications menu.

The Apple Silicon pilot uses AppKit and the system WebKit on macOS 15 and later. Open the DMG, copy
`Yemu.app` into Applications and copy the sample folder to a writable location. Both pilots include
Python, OfficeCLI, Node and Chromium for offline editing and export. Linux ARM64 and Windows x64 are
the next desktop targets. The [packaging guide](DEPLOYMENT.zh-CN.md#浏览器工作台的离线桌面分发) covers installation and acceptance.

The [Qt/C++ canvas prototype](desktop/README.md) is archived as an engineering exploration.
[ADR 0041](docs/adr/0041-distribute-the-existing-browser-workbench.md) records the decision.

## Public command

All commands share one versioned JSON envelope. With `--json`, stdout contains
exactly one UTF-8 JSON document; human diagnostics go to stderr.

```bash
officecli-html-to-pptx capabilities --json
officecli-html-to-pptx doctor --json
officecli-html-to-pptx check deck.html --json
officecli-html-to-pptx build deck.html deck.pptx --json
officecli-html-to-pptx finalize deck.evidence --json
officecli-html-to-pptx workbench deck.html --no-browser --json
```

`workbench` starts a loopback-only editor for one real UTF-8 HTML source. The
editor, isolated 16:9 Preview, slide rail, diagnostics, Save, Check, and Build
Revision actions are served from the installed wheel; no CDN or runtime npm
installation is used. Preview and editor state are derived and ephemeral. The
saved Author HTML SHA-256 is the only compiler input. Save uses an atomic
expected-SHA replacement and may persist a Contract-invalid Candidate; Build
Revision requires a clean saved SHA, no external conflict, and Contract PASS
for that exact SHA. Build then reuses the normal compiler, Artifact Pair,
Evidence, independent readback, validation/issues, Gate 3, and finalize path.
The Inspector adds source-patched text leaf/run, Shape, Picture, merged Table
anchor-cell, and ChartSpec editing. It shows computed values beside source and
origin, marks class-derived inline edits as local overrides, and keeps unsafe
or ambiguous selections read-only. Text editing is limited to one simple
leaf/run; charts retain their family/category/series structure, and their
Preview is a semantic projection of the single inert ChartSpec rather than a
PowerPoint pixel simulation. Column, bar, and line charts also support editing
both axis titles. Clear an axis title and choose **应用到草稿** (Apply to draft)
to remove it. Use the tabs below the canvas to navigate the source, inspect
the latest edit, read diagnostics or find a revision built in this session.
See `capabilities --json` for exact support and
exclusions. The command's JSON mode emits one startup envelope and keeps the
long-running session alive until browser/API shutdown or Ctrl+C.

Exit classes are stable: `0` means the defined operation completed, `2` means
an actionable block or revision decision, `3` means invalid invocation or
input, and `4` means an unexpected runtime or external-tool failure. A
successful build returns `VISUAL_REVIEW_REQUIRED` with exit `0`; finalization
derives `PASS`, `PASS_WITH_FINDINGS`, or `REVISION_REQUIRED`.

The public Python API mirrors those operations:

```python
import asyncio

from officecli_html_to_pptx import (
    build_author_html,
    check_author_html,
    diagnose_environment,
    finalize_build,
    get_capabilities,
)

print(get_capabilities().as_dict())
print(check_author_html("deck.html").as_dict())
build_result = asyncio.run(build_author_html("deck.html", "deck.pptx"))
print(build_result.as_dict())
# An agent records its completed visual review, then:
print(finalize_build("deck.evidence").as_dict())
```

### Local development: canvas geometry (#52 and #53)

Open a copy of `tests/fixtures/v06_03_move.html` with `officecli-html-to-pptx workbench`.
Select the title and drag, or focus it with Tab and nudge with an arrow key.
Escape or leaving the canvas cancels a drag. Fit and the fixed zoom levels edit in
slide CSS pixels. Drag a text box by its text or selection border. Flow, flex
and grid text keeps its place in the layout while a local offset moves the
chosen box. Positioned text with verifiable pixel offsets, fixed native Shapes
and data-image Pictures also support dragging. Double-click text to edit it. A move edits the Draft. Review the focused diff, then Save, Check and
Build Revision. The example at 50% zoom moves 80 × 40 slide pixels for a
40 × 20 screen-pixel drag. Its native title moves from (60, 40) to (100, 60) pt.
Run `pytest -q tests/test_workbench_move.py` in the active development environment
to verify this path with OfficeCLI.

To try Resize and Rotate, open a copy of `tests/fixtures/v06_03_geometry.html`.
Click the title, badge, or package picture. Drag a corner to change both dimensions,
an edge to change one, or the round handle above the selection to rotate about its
center. The opposite edge or corner stays in place during resize. You can also
focus a handle and use the arrow keys. Escape cancels the current drag.
The Inspector explains which operations are available for each object.
Save, Check, then Build Revision to export the edits. The resulting evidence
directory records each native object's `bounds_pt` and `properties.rotation`
in `readback.json`. Run `pytest -q tests/test_workbench_geometry_canvas.py` to
exercise the canvas and verify the saved presentation.

### Local development: direct edits and Undo/Redo (#54)

Open a copy of `tests/fixtures/v06_03_history.html` in the Workbench. Double-click
the slide title to edit it. Enter applies the text to the Draft, Shift+Enter
inserts a newline in the source text, and Escape or leaving the field cancels
the edit. The element's CSS controls how the newline is displayed. In a
paragraph with inline formatting, select characters and click **B** or **I** in the
canvas toolbar, or use Ctrl+B and Ctrl+I (⌘ on macOS). Select the package picture
and choose **Replace picture** to import a local image. The existing MIME and 10 MiB
decoded-size checks apply.

Select the rectangular status badge and choose **Duplicate**. The copy starts
24 slide pixels to the right and below the original. **Delete** removes the
selected object. The Inspector explains why an object with ambiguous ownership,
styles, or references is read-only.

**Undo** and **Redo** apply to the current session's Author HTML Draft. You can
save, undo an edit, inspect the restored Draft, and save again when ready.
A new edit after Undo clears Redo. The session keeps up to 32 changes.
Large replacements can shorten that history. The latest change can still be
undone. Run
`pytest -q tests/test_workbench_content_canvas.py` to verify the sequence in
the browser and read the resulting text, shape positions, and embedded image
from a real PPTX.

### Installed Visual Slide Editing acceptance (#55)

Use the 0.6.3 wheel to copy its public acceptance Author HTML and local replacement
image into a writable directory. The acceptance corpus covers fixed-coordinate
text, Shapes and Pictures, class-based local overrides, complex text, safe and
referenced Duplicate/Delete, merged Table selection, a native ChartSpec and a
localized visual fallback. The Chart Preview summarizes categories, series,
values and supported chart settings. Its authored SVG is a visual reference
for review alongside the generated Office chart.

Start with the [Product 0.6.3 acceptance guide](docs/OFFICECLI_HTML_TO_PPTX_V0.6.3_ACCEPTANCE.zh-CN.md)
for the installed-resource copy command and complete Save, Check, Build, readback
and visual-review workflow. See the [0.6.3 release notes](docs/OFFICECLI_HTML_TO_PPTX_V0.6.3_RELEASE_NOTES.md)
for capabilities and runtime prerequisites.

## Author HTML

Author HTML contains fixed widescreen slide sections. The Contract check is
the promotion gate, so run it before build:

```html
<!doctype html>
<html>
  <head>
    <style>
      * { box-sizing: border-box; }
      body { margin: 0; overflow: hidden; }
      .slide {
        width: 1920px;
        height: 1080px;
        display: none;
        font-family: sans-serif;
      }
      .slide.active { display: flex; }
    </style>
  </head>
  <body>
    <section class="slide active" style="background:#172033">
      <h1 style="color:#fff;font-size:64px">Hello World</h1>
    </section>
  </body>
</html>
```

Use `capabilities --json` as the executable support authority for supported
HTML and object kinds. It also answers the platform question, in two parts:
`platform` is where the command is running and `supported_platforms` is what
this build supports, with `validated_platform_scope` recording the environment
each key was accepted in and whether that was verified (it is not — the gate
matches an operating-system family only). `doctor --json` decides for the
machine in front of you. External resources and unsupported visible content are
rejected explicitly. Pictures must be deterministic `data:image/...` sources.
Contract 1.3 accepts legal rectangular `rowspan`/`colspan` regions with
normalized merge-topology readback and exposes the closed
`data-pptx-shape-geometry` allowlist. It also accepts one atomic
`data-pptx-chart` container with exactly one inert JSON
`data-pptx-chart-spec` script. The closed chart surface preserves ordered
categories and series, supports the five native chart types, and exposes only
semantic presentation tokens. The outer chart container supplies geometry;
every preview descendant is excluded from generic lowering. Unknown fields,
unsupported combinations, and chart fallback fail closed. An explicitly
annotated localized region is captured in isolation at a fixed 2 pixels per
point from its CSS border box; its descendants are atomic and its PNG is
audited for nonblank paint, density, overflow, and contamination before the
existing native picture path embeds it. The public fallback dispositions are
only `native`, `rasterized`, `unsupported`, and `unresolved`; `rasterized`
objects are never counted as native or claimed editable.

## Evidence Bundle

For `deck.pptx`, build derives the non-overwriting companion
`deck.evidence/`. The pair is staged and published together only after
structural and visual evidence is complete:

```text
deck.pptx
deck.evidence/
  contract.json
  capabilities.json
  runtime.json
  manifest.json
  readback.json
  native-evidence.json
  validate.json
  issues.json
  result.json
  visual-review.json
  comparisons/
    slide-001.png
    ...
```

Only combined per-slide Comparison Images are retained; source and output
screenshots are temporary build inputs. `readback.json` is an independent
OfficeCLI object read, while `native-evidence.json` records the frozen text
matrix and authored structure, normalized merge topology, native geometry,
native chart count and normalized chart structures, compiled/readback counts,
actual OfficeCLI runtime, diagnostics/material delta, localized fallback audit,
and Gate 3 state. The localized fallback audit records source identity/path,
picture bounds, capture hash and dimensions, density, paint/isolation facts,
excluded descendants, and independent picture readback.
`visual-review.json` is seeded with a complete image inventory and immutable
hashes. An independent reviewer marks every slide and records only `major` or
`minor` findings. A major finding requires an actionable revision instruction.
`finalize` verifies the exact build identity, HTML/PPTX hashes, comparison paths
and hashes, native evidence, and slide coverage before deriving its outcome. It
does not rebuild or rerender.

If either requested target already exists, build stops without overwriting it.
Choose a new output path or an agent-managed revision suffix.

## Development

```bash
uv sync --extra dev
uv run pytest -q
uv run python -m compileall -q src
git diff --check
```

The maintained product surface is Author HTML plus the six commands above.
The tracked four-slide Author corpus at
`tests/fixtures/v05_03_public_corpus.html` is the V0.5.3 public acceptance
corpus for contained CSS effects, inline SVG, multiple local regions, and an
integrated native text/table/shape/chart page with one rasterized region. The
V0.5.2 chart corpus and V0.5.1 native corpus remain focused regression
fixtures. V0.4 projection experiments remain a separate internal regression
corpus and do not contribute to public gates or capability counts. The MIT
license and upstream history are preserved. The #49 Inspector integration
corpus is tracked at `tests/fixtures/v06_02_inspector_corpus.html`; it covers
text and local overrides, Shape and Picture, merged Table ownership, all five
Chart families and allowed series counts, and explicit localized fallback.
The Product 0.6.3 installed acceptance corpus and its deterministic picture
replacement are tracked at `tests/fixtures/v06_03_public_corpus.html` and
`tests/fixtures/v06_03_package-inspected.png`.
The #44 Product 0.6.1 corpus and its conflict/recovery/security scenarios stay
as regression assets. Product 0.5.3 remains a regression acceptance path
rather than a second current version authority.
