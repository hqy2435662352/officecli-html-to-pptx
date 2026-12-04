"""Exercise the installed GTK/WebKit editor, then independently read the PPTX and its evidence."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop_export import read_export, sha


def check_menu_upgrade(desktop, output):
    from gi.repository import Gio, GLib

    data = output / "菜单 升级验证"
    old, new = data / "原安装", data / "新安装"
    for bundle, pilot in ((old, 9), (new, 10)):
        bundle.mkdir(parents=True)
        (bundle / ".officecli-desktop-ubuntu-amd64").write_text(f"Yemu-0.6.3-pilot.{pilot}-ubuntu26.04-amd64\n")
        (bundle / "Yemu").touch(mode=0o755)
        (bundle / "yemu.png").touch()
    entry = data / "applications" / (desktop.APP_ID + ".desktop")
    with patch.dict(os.environ, XDG_DATA_HOME=str(data)):
        with patch.object(desktop, "ROOT", old):
            desktop.register_menu()
        cached = Gio.DesktopAppInfo.new_from_filename(str(entry))
        launcher = Path(GLib.shell_parse_argv(cached.get_commandline())[1][0])
        assert launcher.samefile(old / "Yemu")
        with patch.object(desktop, "ROOT", new):
            desktop.register_menu()
        assert launcher.samefile(new / "Yemu"), "GNOME's cached command still opens the old package"
        with patch.object(desktop, "ROOT", old):
            assert desktop.register_menu() == new
        assert launcher.samefile(new / "Yemu")
        assert Path(cached.get_string("Icon")).samefile(new / "yemu.png")
        assert Gio.DesktopAppInfo.new_from_filename(str(entry)).get_commandline() == cached.get_commandline()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("output", type=Path, help="a new, writable directory")
    parser.add_argument("--offline-desktop", action="store_true",
                        help="also require an offline, non-root desktop and exercise its file manager")
    args = parser.parse_args()
    interfaces = sorted(i.name for i in Path("/sys/class/net").iterdir())
    if args.offline_desktop:
        assert os.getuid() != 0 and interfaces == ["lo"]
    app, output = args.app.resolve(), args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    os.environ["XDG_STATE_HOME"] = str(output / "state")
    os.environ["XDG_DATA_HOME"] = str(output / "data")
    source = output / "三页试用稿.html"
    shutil.copyfile(app / "examples/三页样稿.html", source)
    shutil.copyfile(app / "examples/package-inspected.png", output / "package-inspected.png")
    spec = importlib.util.spec_from_file_location("desktop", app / "window.py")
    desktop = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(desktop)
    check_menu_upgrade(desktop, output)
    gtk, webkit = desktop.Gtk, desktop.WebKit2
    with patch.object(desktop, "choose_document", return_value=None) as picker:
        assert desktop.start_window() is None
        picker.assert_called_once_with()
    window, view, engine = desktop.start_window(str(source))
    assert desktop.last_document() == source
    manager = view.get_user_content_manager()
    # The real preview is a sandboxed iframe. Inject only into this QA-owned view.
    manager.add_script(webkit.UserScript.new("""
      window.addEventListener("message", event => {
        if (window !== top && event.source === parent && event.data === "qa-select-chart")
          document.querySelector("#semantic-chart")?.click();
      });
    """, webkit.UserContentInjectedFrames.ALL_FRAMES, webkit.UserScriptInjectionTime.END, None, None))
    view.reload()

    def tick():
        while gtk.events_pending():
            gtk.main_iteration_do(False)
        time.sleep(.04)

    def evaluate(script):
        result = []
        def callback(v, task, _):
            try:
                value = v.evaluate_javascript_finish(task)
                result.append((True, value.to_string()))
            except Exception as exc:
                result.append((False, str(exc)))
        view.evaluate_javascript(script, -1, None, None, None, callback, None)
        deadline = time.monotonic() + 15
        while not result:
            tick()
            if time.monotonic() > deadline:
                raise TimeoutError(script)
        ok, value = result[0]
        if not ok:
            raise RuntimeError(value)
        return value

    def wait_for(expression, timeout=45):
        deadline = time.monotonic() + timeout
        while evaluate("Boolean(" + expression + ")") != "true":
            if time.monotonic() > deadline:
                detail = evaluate("document.body?.innerText || location.pathname")
                raise TimeoutError(expression + "\n" + detail[-3000:])
            tick()

    def click(element):
        evaluate(f'document.querySelector("{element}").click()')

    def build(revision, title):
        click("#check")
        wait_for('!document.querySelector("#build").disabled')
        click("#build")
        path = output / ".officecli-workbench" / f"{source.stem}-r{revision:02d}.pptx"
        deadline = time.monotonic() + 240
        while not (path.with_suffix(".evidence") / "result.json").is_file():
            tick()
            if time.monotonic() > deadline:
                raise TimeoutError("build: " + evaluate("document.body.innerText").replace(source.read_text(), "")[-4500:])
        wait_for('!document.querySelector("#reveal-build").hidden')
        return path, read_export(path, title)

    try:
        wait_for('document.querySelector("#slide-count")?.textContent === "3"')
        assert window.get_title() == f"{source.name} · 页幕"
        assert evaluate("document.title") == "页幕 Yemu · HTML 幻灯片编辑与 PPTX 导出"
        assert evaluate("document.querySelector('.brand h1').textContent") == "页幕 Yemu"
        assert evaluate("document.querySelector('.brand-product').innerText") == "HTML 幻灯片编辑器"
        assert evaluate("document.querySelector('#build').innerText.trim()") == "导出 PPTX"
        wait_for("document.querySelector('.brand-mark').naturalWidth === 64")
        assert evaluate("document.querySelector('.brand-mark').src === document.querySelector('link[rel=icon]').href") == "true"
        assert view.get_context().get_sandbox_enabled()
        topbar_height = int(evaluate("document.querySelector('.topbar').offsetHeight"))
        assert topbar_height <= 40
        layout = {}
        for pane, key in (("rail", "ArrowRight"), ("inspector", "ArrowLeft"), ("dock", "ArrowUp")):
            handle = f"document.querySelector('#{pane}-divider')"
            wait_for(f"{handle}.hasAttribute('aria-valuenow')")
            layout[pane] = int(evaluate(f"{handle}.getAttribute('aria-valuenow')")) + 16
            evaluate(f"{handle}.dispatchEvent(new KeyboardEvent('keydown', {{key:'{key}', bubbles:true}}))")
            wait_for(f"Number({handle}.getAttribute('aria-valuenow')) === {layout[pane]}")
        first, one = build(1, "数量")
        print("First editable export verified", flush=True)
        evaluate('let pick=document.querySelector("#slide-picker"); pick.value="2"; pick.dispatchEvent(new Event("change"))')
        field = """document.querySelector('[aria-label="value_axis_title value"]')"""
        wait_for(f"""({field}?.value==="数量" ||
            (document.querySelector("#preview-frame").contentWindow.postMessage("qa-select-chart","*"), false))""")
        evaluate(f"""let field={field}; field.value="抽检数量（件）"; field.dispatchEvent(new Event("input", {{bubbles:true}}))""")
        click("#inspector-apply")
        wait_for('document.querySelector("#state").textContent === "DIRTY"')
        click("#save")
        wait_for('document.querySelector("#state").textContent === "SAVED"')
        assert "抽检数量（件）" in source.read_text()
        second, two = build(2, "抽检数量（件）")
        assert first != second and one["sha256"] == sha(first)
        if args.offline_desktop:
            click("#reveal-build")
            wait_for('document.querySelector("#message").textContent.match(/已请求.*(目录|文件管理器)/)')
        try:
            desktop.open_window(source)
        except RuntimeError as exc:
            assert "另一个窗口" in str(exc)
        else:
            raise AssertionError("Two editors opened the same source")
        with patch.object(desktop, "choose_document", return_value=None) as picker:
            assert desktop.start_window() is None
            picker.assert_called_once_with()
        try:
            desktop.start_window(str(output / "缺失的稿件.html"))
        except desktop.DocumentOpenError:
            assert desktop.last_document() == source
        else:
            raise AssertionError("Opening a missing explicit file succeeded")
        saved = source.read_bytes()
        evaluate("""let area=document.querySelector("#editor"); area.value += "<!-- recovery probe -->";
                    area.dispatchEvent(new Event("input", {bubbles:true}))""")
        wait_for('document.querySelector("#draft-sha").textContent !== document.querySelector("#source-sha").textContent')
        assert source.read_bytes() == saved
        engine.stdin.close()
        engine.wait(timeout=30)
        window.hide()
        moved = source.rename(source.with_suffix(".moved"))
        try:
            with patch.object(desktop, "choose_document", return_value=None) as picker:
                assert desktop.start_window() is None
                picker.assert_called_once_with()
        finally:
            moved.rename(source)
        with patch.object(desktop, "choose_document", return_value=None) as picker:
            assert desktop.start_window("--open") is None
            picker.assert_called_once_with()
        window, view, engine = desktop.start_window()
        assert window.get_title() == f"{source.name} · 页幕"
        wait_for('document.querySelector("#recover") && !document.querySelector("#recover").hidden')
        for pane, size in layout.items():
            wait_for(f"document.querySelector('#{pane}-divider').getAttribute('aria-valuenow') === '{size}'")
        click("#recover")
        wait_for('document.querySelector("#editor")?.value.includes("<!-- recovery probe -->")')
        assert source.read_bytes() == saved
        # WebKit requires a user gesture before it will deliver a beforeunload confirmation.
        view.grab_focus()
        key = desktop.Gdk.Event.new(desktop.Gdk.EventType.KEY_PRESS)
        key.window = view.get_window()
        key.keyval = desktop.Gdk.KEY_Right
        key.set_device(key.window.get_display().get_default_seat().get_keyboard())
        view.event(key)
        wait_for("navigator.userActivation.hasBeenActive")
        for response in (gtk.ResponseType.CANCEL, gtk.ResponseType.ACCEPT):
            window.hide()
            window.close()
            deadline = time.monotonic() + 8
            while True:
                tick()
                prompts = [w for w in gtk.Window.list_toplevels() if isinstance(w, gtk.MessageDialog)
                           and w.get_transient_for() == window and w.get_mapped()]
                if prompts:
                    break
                if time.monotonic() > deadline:
                    raise AssertionError("关闭隐藏窗口时没有显示退出确认")
            prompt, = prompts
            assert window.get_mapped() and source.read_bytes() == saved
            if response == gtk.ResponseType.CANCEL:
                prompt.response(response)
                wait_for('document.querySelector("#editor").value.includes("<!-- recovery probe -->")')
            else:
                timeout = desktop.GLib.timeout_add_seconds(8, gtk.main_quit)
                prompt.response(response)
                gtk.main()
                assert not window.get_realized(), "保存完成后窗口仍然打开"
                desktop.GLib.source_remove(timeout)
        assert source.read_bytes() == saved + b"<!-- recovery probe -->"
        report = {"uid": os.getuid(), "interfaces": interfaces, "recovered_unsaved_draft": True, "duplicate_open_blocked": True,
                  "background_close_cancel_and_save": True,
                  "reopened_last_document": source.name, "revealed_in_file_manager": args.offline_desktop,
                  "webkit_version": ".".join(str(f()) for f in (webkit.get_major_version, webkit.get_minor_version, webkit.get_micro_version)),
                  "webkit_sandbox": True, "topbar_height": topbar_height, "restored_layout": layout,
                  "exports": [one, two]}
        (output / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print("Second revision, original and draft recovery verified", flush=True)
    finally:
        engine.stdin.close()
        engine.wait(timeout=300)
        window.hide()


if __name__ == "__main__":
    main()
