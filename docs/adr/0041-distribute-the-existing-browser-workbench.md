---
status: accepted
date: 2026-12-03
---

# Distribute the existing browser Workbench as an offline desktop application

Authors want a reliable local HTML editor and editable PPTX export as early as possible. The [Desktop Workbench](../../GLOSSARY.md) will reuse the existing HTML/CSS/JavaScript editor and the Python/OfficeCLI export path. The saved Author HTML remains the compiler input under [ADR 0038](0038-source-authoritative-author-html-workbench.md). The desktop launcher owns document selection and session lifetime. The Ubuntu pilot uses the sandboxed system WebKitGTK for its window. The stock Ubuntu AppArmor policy blocked the standalone Chromium GUI from a user-owned installation. A pinned unbranded Chromium handles layout measurement and export screenshots.

The [Qt/C++ exploration](../../desktop/README.md) verified native dragging, source preservation and PowerPoint coordinate readback. On the three-slide public corpus its native canvas drew eight text objects and omitted eleven direct slide children. The existing browser Workbench already supports the merged table and chart on that corpus. Continuing the native canvas would duplicate slide layout and editing work. This supersedes [ADR 0040](0040-deliver-the-workbench-as-an-offline-desktop-application.md).

Build and accept an [Offline Desktop Bundle](../../GLOSSARY.md) for each target. Start with Ubuntu Desktop 26.04 AMD64, then macOS Apple Silicon, Linux ARM64 and Windows x64. Trial bundles go to a limited audience before public releases. The [packaging plan](../../DEPLOYMENT.zh-CN.md#浏览器工作台的离线桌面分发) distinguishes proposed installation formats from verified platform support.
