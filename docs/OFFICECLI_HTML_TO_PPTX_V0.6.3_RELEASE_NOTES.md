# officecli-html-to-pptx 0.6.3

Product 0.6.3 integrates fixed-coordinate canvas editing with the installed
source-authoritative Workbench. It retains Author Contract 1.3, OfficeCLI
`>=1.0.151`, the six public commands, and the normal compiler and
Artifact Pair workflow.

## Canvas and content editing

- Move, Resize, and Rotate support verified, absolute-pixel text, Shape, and
  Picture source ranges. Dragging uses the existing Preview selection and
  writes a focused HTML source patch.
- Double-click edits a verified text element in place, including paragraphs
  with inline formatting. Select characters and use **B** or **I** to toggle
  bold or italic. Enter applies the edit to the Draft, Shift+Enter inserts a
  line break, and Escape or leaving the field cancels the edit.
- Picture Replace uses the existing MIME and image validation, fit handling,
  and 10 MiB decoded-image limit.
- Duplicate and Delete are available for complete, self-contained objects
  whose placement, CSS selector effects, IDs, and references can be verified.
  The Inspector gives a source-based reason for read-only cases.
- Undo and Redo apply accepted source changes to the current session's HTML
  Draft using revision and SHA-256 checks. Save remains explicit. A new edit
  after Undo clears the Redo branch.
- Existing Text, Shape, Picture, Table-cell, and Chart Inspector operations
  remain available. Chart Preview is a semantic projection of ChartSpec, not
  a pixel-identical rendering of PowerPoint.

## Installed acceptance assets

The wheel carries the deterministic public acceptance Author HTML and the PNG
used to exercise Picture Replace. Read them from the installed package with
`importlib.resources`, copy them to a writable directory, and follow the
[installed acceptance guide](OFFICECLI_HTML_TO_PPTX_V0.6.3_ACCEPTANCE.zh-CN.md). That workflow ends
with explicit Save, exact-saved-SHA Check, Build Revision, independent native
readback, per-slide Gate 3 review, and Finalization.
The corpus-specific edit steps and recorded acceptance evidence are in
`tests/fixtures/v06_03_public_corpus.acceptance.md`.

The supported platform and runtime requirements remain those reported by
`capabilities --json` and `doctor --json`. Product 0.6.3 continues to create
new editable PPTX files. Existing-PPTX editing, shared class-rule editing, and
Table or Chart structure editing are outside its
published scope.
