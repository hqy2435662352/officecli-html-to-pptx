# Archived Qt/C++ canvas exploration

The exploration ended on 2026-12-03. The current desktop distribution uses the existing browser editor. [Decision and rationale](../docs/adr/0041-distribute-the-existing-browser-workbench.md)

On Ubuntu Desktop 26.04.1 AMD64 with Qt 6.10.2, the native window opened the [two-title fixture](../examples/desktop-titles.html). At 50% and 100% zoom the same scene displacement moved the first title from (160, 180) to (280, 248) CSS pixels and left the second at (160, 440). Independent PowerPoint readback found editable text at (140, 124) and (80, 220) points for both exports. The installed development build also exported on a machine with only the loopback network interface and preinstalled dependencies.

On the [three-slide corpus](../tests/fixtures/v06_03_public_corpus.html), the Qt projection showed 4, 2 and 2 fixed-position text objects, respectively, and omitted 6, 3 and 2 direct slide children. These results describe the scope of this prototype. The [browser Workbench acceptance record](../tests/fixtures/v06_03_public_corpus.acceptance.md) covers edits to shapes, pictures, tables and charts and the exported PPTX.

## Reproduce the experiment

Use an editable checkout with its existing export runtime, CMake, a C++17 compiler, Qt 6.4+ Widgets and Qt Test. Run from the repository root. The prototype loads its private worker from the source checkout. The installed menu entry is labeled **OfficeCLI Slides (Qt Prototype)** / **OfficeCLI 幻灯片（Qt 探索原型）**.

```bash
cmake -S desktop -B build/desktop -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build/desktop
ctest --test-dir build/desktop --output-on-failure
.venv/bin/python -m pytest -q desktop/tests/test_desktop_worker.py
build/desktop/officecli-slides examples/desktop-titles.html
.venv/bin/python desktop/tests/verify_export.py build/desktop/test_desktop
```

The [manual workflow](../.github/workflows/native-desktop.yml) reproduces the native build and editing tests. The public product wheel excludes the prototype worker.
