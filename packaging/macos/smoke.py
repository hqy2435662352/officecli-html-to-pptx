"""Mount the distribution DMG and test an installed copy in a path containing spaces."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from desktop_export import read_export, sha


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def main(dmg, output):
    assert (platform.system(), platform.machine()) == ("Darwin", "arm64")
    output.mkdir(parents=True, exist_ok=False)
    mount = output / "mounted"
    mount.mkdir()
    assert sha(dmg) == dmg.with_suffix(".sha256").read_text().split()[0]
    run("hdiutil", "verify", dmg, stdout=subprocess.DEVNULL)
    run("hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, dmg)
    app = output / "安装 路径/Yemu.app"
    app.parent.mkdir()
    try:
        run("ditto", mount / "Yemu.app", app)
        shutil.copytree(mount / "样稿", output / "试用 稿件")
    finally:
        run("hdiutil", "detach", mount)
    resources = app / "Contents/Resources"
    run("codesign", "--verify", "--strict", app)
    assert len((resources / "notices/Chromium-credits.txt").read_bytes()) > 100000
    python = resources / "python/bin/python3"
    source = output / "试用 稿件/三页样稿.html"
    original = sha(source)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "PLAYWRIGHT_BROWSERS_PATH", "PLAYWRIGHT_NODEJS_PATH")}
    state = output / "个人状态"
    env.update(PATH=f"{resources}/bin:/usr/bin:/bin:/usr/sbin:/sbin", XDG_STATE_HOME=str(state))
    sandbox = ["/usr/bin/sandbox-exec", "-f", str(HERE / "offline.sb")]
    probe = "import socket,errno; s=socket.socket(); s.settimeout(3); assert s.connect_ex(('192.0.2.1',443)) in (errno.EPERM,errno.EACCES)"
    run(*sandbox, python, "-I", "-B", "-c", probe, env=env)
    diagnosis = run(*sandbox, python, "-I", "-B", "-c",
                    "from officecli_html_to_pptx.runtime import diagnose_environment; import json; "
                    "d=diagnose_environment(); print(json.dumps(d.snapshot)); assert d.compatible,d.diagnostics",
                    env=env, stdout=subprocess.PIPE, text=True)
    runtime = json.loads(diagnosis.stdout)
    assert runtime["formal_pair"]["profile"] == "macos-arm64-desktop-pilot"
    for component in ("chromium", "officecli", "node"):
        assert Path(runtime[component]["executable"]).resolve().is_relative_to(resources) and runtime[component]["compatible"]
    renderer = """from playwright.sync_api import sync_playwright
from officecli_html_to_pptx.runtime import chromium_launch_options
with sync_playwright() as p:
    browser = p.chromium.launch(timeout=20000, **chromium_launch_options())
    page = browser.new_page()
    page.set_content('<h1>离线渲染</h1>')
    assert page.locator('h1').text_content() == '离线渲染' and page.screenshot().startswith(b'\\x89PNG')
    browser.close()
"""
    run(*sandbox, python, "-I", "-B", "-c", renderer, env=env, timeout=40)
    print("Bundled Chromium rendered a page with external networking denied", flush=True)
    tester = output / "editor-smoke"
    run("xcrun", "swiftc", "-swift-version", "5", "-target", "arm64-apple-macos15.0",
        HERE / "Editor.swift", HERE / "Smoke.swift", "-o", tester)
    lock = state / "officecli-slides" / (hashlib.sha256(os.fsencode(source.resolve())).hexdigest() + ".lock")
    run(tester, app, source, lock, env=env, timeout=140)
    assert sha(source) == original
    run(*sandbox, tester, app, source, env=env, timeout=540)
    products = source.parent / ".officecli-workbench"
    exports = [read_export(products / f"{source.stem}-r{index:02d}.pptx", title)
               for index, title in enumerate(("数量", "抽检数量（件）"), 1)]
    run("codesign", "--verify", "--strict", app)
    report = {"macOS": platform.mac_ver()[0], "architecture": platform.machine(), "package": dmg.name,
              "sha256": sha(dmg), "signature": "ad-hoc", "finder_open_and_reopen": True,
              "external_network_denied_for_editor_and_export": True, "canvas_chart_inspector_edit": True,
              "finder_reveal_export": True, "save_before_close": True,
              "runtime": runtime["formal_pair"], "exports": exports}
    (output / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main(*(Path(p).resolve() for p in sys.argv[1:]))
