---
status: superseded by ADR-0041
---

# Build the offline Desktop Workbench and slide canvas with Qt and C++

The Qt/C++ exploration closed on 2026-12-03. [ADR 0041](0041-distribute-the-existing-browser-workbench.md) records the current direction. The [prototype record](../../desktop/README.md) covers the tested behavior and how to reproduce it. The paragraphs below record the original decision.

Authors need to carry the application to a clean computer and produce their first editable presentation without internet access. The first target is a standard Ubuntu Desktop 26.04 LTS installation on AMD64, used from an ordinary account.

The [Desktop Workbench](../../GLOSSARY.md) will use Qt and C++ for its single-document window, file picker, inspector and slide canvas. Qt will draw the slide objects and handle selection, text editing and geometry changes. The team chose native drawing so the desktop editor can own object interactions, even though this requires implementing and checking slide layout and text fidelity. The existing browser Workbench supplies examples of the expected editing behavior.

Saved Author HTML is the interchange between editing and export. The desktop editor must preserve unrelated source content, detect external edits and protect unsaved drafts, following [ADR 0038](0038-source-authoritative-author-html-workbench.md). For the first release, the existing Python engine will check the saved HTML, measure layout through Playwright and generate editable PPTX and evidence through the existing OfficeCLI pipeline. A C++ port of the exporter is a separate future decision.

Each Offline Desktop Bundle will provide the runtime its target desktop needs from installation through the first export. The target user can start from the application menu, inspect comparison images, locate the output and open the presentation with an associated viewer when one is installed. Formal Visual Review and Finalization continue through the established workflow.

The offline package must include the Qt runtime and platform plugins as well as the Python exporter and its dependencies. The exporter's browser still needs distribution and clean-install verification. A change to its [rendering compatibility pair](0017-pin-the-rendering-compatibility-pair.md) requires new output evidence. Each subsequent OS and architecture will have its own installed-package acceptance before public distribution.
