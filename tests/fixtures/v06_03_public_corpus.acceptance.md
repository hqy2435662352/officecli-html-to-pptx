# Product 0.6.3 installed Workbench acceptance

The public corpus has three slides. Slide 1 exercises editable text, a native
Shape, a Picture and an ID referenced by another object. Slide 2 contains a
merged Table and a native Chart. Slide 3 contains one localized raster
fallback. The wheel includes the UTF-8 Author HTML and the replacement PNG.
The [walkthrough](../../docs/OFFICECLI_HTML_TO_PPTX_V0.6.3_ACCEPTANCE.zh-CN.md)
describes how to copy the installed assets, edit the Draft and inspect the
resulting PPTX and Evidence Bundle.

## Installed result, 2026-12-02

A fresh Python 3.12.16 environment on native Linux installed the local wheel.
Installed `doctor` and `capabilities` returned `PASS` with Product 0.6.3,
Contract 1.3, OfficeCLI 1.0.151, Node 20.20.2, Playwright 1.62.0 and Chromium
revision 1234. The installed HTML and PNG matched the tracked fixtures
byte-for-byte. Six corpus and installed Workbench checks passed. Chromium
ran at 1280×720 and 1920×1080 in light mode, and at 1920×1080 CSS pixels
in dark mode with device scale 1.25 (2400×1350 physical pixels). The checks
covered toolbar contrast, focus, zoom, the slide rail, collapsible panels and
chart selection. Device-scale emulation supplied the 125% check.

The browser edited one Author document, reviewed the changes in the focused
diff, cancelled a mixed-text run edit, applied a color override, and exercised
Duplicate, Undo, Redo and Delete. Save persisted the Draft. Contract Check
passed for those exact bytes before two Build Revision operations created
separate Artifact Pairs. The first PPTX retained its original hash after the
second build.

Direct inspection of the slide XML yielded the following geometry. Coordinates
and sizes are in PowerPoint points and use the object's unrotated frame.

| Native object | Original (x, y, w, h) | Edited (x, y, w, h) | Edited rotation |
| --- | --- | --- | --- |
| Title textbox | 50, 32, 860, 38 | 70.34, 44.20, 860, 38 | 0° |
| Rectangle | 515, 116, 180, 110 | 478.38, 109.90, 204.41, 126.27 | 15.00° |
| Package picture | 580, 280, 220, 147 | 604.41, 271.86, 220, 147 | 0° |

The title read back as `包装线复核 <A&B> · "二线"`. Decoding the picture
relationship returned exactly the pixels of the replacement PNG fitted into
the Author box with `object-fit: contain`. Slide 2 retained a 2×2 merged
anchor and a native chart with categories 纸箱, 标签 and 托盘. Its two series
read back as [24, 24, 18] and [0, 0, 6]. The 19 emitted objects comprised 13
native textboxes, two native Shapes, one native Picture, one Table, one Chart
and one localized fallback. Validation and issues passed. Unsupported,
unresolved and material-delta counts were all zero.

| Gate 3 slide | Visual review outcome |
| --- | --- |
| 1 — Editing | The title retains the punctuation and Chinese characters. The rotated rectangle clears the referenced shape and the replacement package picture. |
| 2 — Table and chart | The cell spans, values, series and categories agree. One minor finding records the taller native plot and the reduced clearance between the horizontal axis title and its middle category label. |
| 3 — Localized fallback | The border, background, text wrapping and placement agree. The surrounding title and notes remain separate editable objects. |

Finalization of revision 2 returned **PASS_WITH_FINDINGS**, with three
reviewed slides, zero major findings and one minor finding.

| Artifact | SHA-256 for the reviewed run |
| --- | --- |
| 0.6.3 wheel | `c0a160716b5926531cc50a90fd4eb97f70aa7f9e8e7d989f0e2118765f12c1ef` |
| Installed public Author | `e6db1b7cca9799b1f220c131dca36ecbe5d3faac85247f413236114cd887b085` |
| Saved edited Author | `5c75b9795fbd1100ab46a4d8284d9c2853287f102b15d231d3b398e64ef1ad30` |
| Revision 1 PPTX | `70ac77665978925ce697a7674d01eee7a21b9e0c71f505f179f8a0ffef72a737` |
| Reviewed revision 2 PPTX | `1fef891edf3c7ca37e3cef5b088c56acbf170c4f727bb6cf2ae02981c8599db0` |
| Revision 2 finalization record | `03e21f6360a1a5c488ff51db9f8f37bb869b94246b20f75f6270093c6b2431d9` |

## Regression references

The accepted Windows 0.6.2 integration run at `b6e2b39` recorded 21 failures,
782 passes, 5 skips and 39 setup errors. Its failure and error identities
matched the [frozen baseline](v06_01_full_suite_baseline.json). Subsequent
focused checks covered the chart preview and button contrast. The [0.6.2
acceptance record](v06_02_inspector_corpus.acceptance.md) documents the
integration run.

Before the canvas work, this native Linux checkout at `b9b6558` recorded
15 failures, 785 passes, 8 skips and 39 setup errors with OfficeCLI 1.0.151.
Two failures specific to that run were reproduced on a fresh export of the
same commit for this comparison. The keycap screenshot test measured the blue
glyph bounds at (1482, 688, 1612, 717) against (1482, 691, 1611, 717).
The duplicate-group proxy test requested the Windows PowerPoint native
renderer. The Linux release comparison uses these two individual results in
addition to the frozen Windows identities.

Before the full run, 218 focused Workbench, runtime, Contract and application
tests passed. A separate six-test run against the installed wheel covered
the packaged assets, viewport checks and author-to-PPTX workflow described
above.

## Final full-suite result

The installed 0.6.3 wheel ran the full repository suite once on 2026-12-02
from 10:07 to 10:38 UTC+08:00. Pytest collected 944 tests and exited with
status 1 after 30 minutes 14 seconds.

| Native Linux run | Passed | Failed | Skipped | Setup errors |
| --- | ---: | ---: | ---: | ---: |
| 0.6.2 before canvas editing | 785 | 15 | 8 | 39 |
| 0.6.3 installed | 882 | 15 | 8 | 39 |

All 15 failure IDs, all 39 error IDs and their reported causes matched the
earlier Linux run. All 39 setup errors reported `range end 93 out of bounds
(scope text has 92 chars)`. The installed run added 97 passes, including all
six public corpus and installed Workbench checks. Python compilation and the
Git diff whitespace check also passed.

Against the frozen Windows run, 13 failures and 39 setup errors were shared.
The two Linux-specific failure IDs were reproduced on pristine 0.6.2 as
described above. Of the eight failures seen only in the Windows reference,
the six OfficeCLI chart property probes and the hook installation test passed
on this machine. The Algeria full-deck case skipped because its private
source was unavailable. Windows PowerPoint native rendering was not exercised
in the 0.6.3 run.

The local evidence directory `_smoke/release-063-erVEEd/` contains the
following records.

| Record | SHA-256 |
| --- | --- |
| `full-suite.log` | `db798df849546566f8f245d56e978363c6c6f4e03ef406ad0927fe212a488077` |
| `full-suite.xml` | `8784ed4b0cbf715671b4fab49428d9ae6ed826d2356eae0a56c1038ebf5248d7` |
| `baseline-comparison.json` | `c14429ad62f8d3e0bac5453953c363b41c5ec1da09971f26ccfed8cabe0807eb` |
