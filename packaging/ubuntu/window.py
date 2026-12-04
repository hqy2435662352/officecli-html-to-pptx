"""Single-document Ubuntu desktop window for the local Workbench."""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, GdkX11, GLib, Gtk, WebKit2

ROOT = Path(__file__).resolve().parent
# The original desktop ID also identifies existing menu favourites.
APP_ID = "io.github.hqy2435662352.OfficeCLISlides"
NAME = "页幕"
ICON = ROOT / "yemu.png"
LAST_DOCUMENT = Path(GLib.get_user_state_dir()) / "officecli-slides" / "last-document"


class DocumentOpenError(RuntimeError):
    """Choosing another file can resolve this startup error."""


def bundle_version(directory):
    try:
        name = (directory / ".officecli-desktop-ubuntu-amd64").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return ()
    match = re.fullmatch(r"(?:Yemu|OfficeCLI-Slides)-(\d+)\.(\d+)\.(\d+)-pilot\.(\d+)-ubuntu26\.04-amd64", name)
    return tuple(map(int, match.groups())) if match else ()


def register_menu(*, explicit=False):
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    directory = data_home / "applications"
    directory.mkdir(parents=True, exist_ok=True)
    current = data_home / "officecli-slides" / "current"
    current.parent.mkdir(parents=True, exist_ok=True)
    program = str(current / "Yemu")
    if any(ord(char) < 32 for char in program + str(ROOT)):
        raise ValueError("安装目录名含有控制字符，请移动到普通目录后重试。")
    # GNOME may retain the old Exec and Icon after a desktop entry changes.
    with (current.parent / "menu.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if current.exists() and not current.is_symlink():
            raise ValueError(f"无法更新启动入口，{current} 已被其他文件占用。")
        active = current.resolve()
        if active != ROOT and (explicit or not (active / "Yemu").is_file() or bundle_version(ROOT) >= bundle_version(active)):
            with tempfile.TemporaryDirectory(dir=current.parent) as stage:
                link = Path(stage) / "current"
                link.symlink_to(ROOT, target_is_directory=True)
                link.replace(current)
            active = ROOT
    # Exec has both key-file escaping and argument quoting.
    quoted = "".join("\\" + c if c in '\\"$`' else c for c in program).replace("%", "%%")
    entry = GLib.KeyFile()
    group = "Desktop Entry"
    for key, value in {"Type": "Application", "Name": f"{NAME} · HTML → PPTX", "GenericName": "HTML 幻灯片编辑器",
                       "Comment": "编辑 HTML 幻灯片，导出可编辑的 PPTX",
                       "Exec": f'"{quoted}" %f', "Icon": str(current / "yemu.png"), "Categories": "Office;Presentation;",
                       "StartupWMClass": APP_ID}.items():
        entry.set_string(group, key, value)
    entry.set_string_list(group, "Keywords", ["Yemu", "HTML", "PPT", "PPTX", "幻灯片", "编辑", "转换", "导出", "OfficeCLI"])
    entry.set_string_list(group, "Actions", ["Open"])
    entry.set_string("Desktop Action Open", "Name", "打开其他 HTML…")
    entry.set_string("Desktop Action Open", "Exec", f'"{quoted}" --open')
    desktop = directory / (APP_ID + ".desktop")
    data = entry.to_data()[0]
    if desktop.is_file() and desktop.read_text(encoding="utf-8") == data:
        return active
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        tmp.write(data.encode())
    os.replace(tmp.name, desktop)
    return active


def choose_document():
    chooser = Gtk.FileChooserNative.new("页幕 · 打开 HTML 幻灯片", None, Gtk.FileChooserAction.OPEN, "打开", "取消")
    files = Gtk.FileFilter()
    files.set_name("HTML 幻灯片")
    files.add_mime_type("text/html")
    files.add_pattern("*.[hH][tT][mM][lL]")
    files.add_pattern("*.[hH][tT][mM]")
    chooser.add_filter(files)
    try:
        if chooser.run() == Gtk.ResponseType.ACCEPT:
            return Path(chooser.get_filename())
    finally:
        chooser.destroy()


def last_document():
    try:
        if LAST_DOCUMENT.exists():
            path = Path(os.fsdecode(LAST_DOCUMENT.read_bytes()))
        else:
            # Earlier pilots only recorded picker selections in GTK's per-application recent history.
            items = Gtk.RecentManager.get_default().get_items()
            recent = max((item for item in items if item.is_local() and item.has_application(NAME)),
                         key=lambda item: item.get_application_info(NAME)[-1], default=None)
            if recent is None:
                return None
            path = Path(GLib.filename_from_uri(recent.get_uri())[0])
        if path.is_absolute() and path.is_file():
            return path
    except (OSError, ValueError, GLib.Error):
        pass
    return None


def engine_environment():
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join(map(str, (ROOT / "bin", ROOT / "python/bin", os.defpath, env.get("PATH", ""))))
    env["FONTCONFIG_FILE"] = str(ROOT / "fonts.conf")
    env["PYTHONNOUSERSITE"] = "1"
    for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PLAYWRIGHT_BROWSERS_PATH", "PLAYWRIGHT_NODEJS_PATH"):
        env.pop(key, None)
    return env


def connect_close_confirmation(window, view, filename):
    close_time = Gdk.CURRENT_TIME
    closing = False
    prompt = None

    def present_prompt():
        if not isinstance(window.get_window(), GdkX11.X11Window) and not (window.is_active() or prompt.is_active()):
            # Wayland has no unminimize request. Remap the same editor so its transient can take focus.
            prompt.hide()
            window.hide()
            window.show()
        window.deiconify()
        window.present_with_time(close_time)
        prompt.deiconify()
        prompt.present_with_time(close_time)

    def request_close(_window, event):
        nonlocal close_time, closing
        close_time = event.get_time()
        surface = window.get_window()
        if not close_time and isinstance(surface, GdkX11.X11Window):
            close_time = GdkX11.x11_get_server_time(surface)
        if prompt is not None:
            present_prompt()
        elif not closing:
            closing = True
            view.try_close()
        return True

    def saved(_view, task, _data):
        nonlocal closing
        try:
            if view.call_async_javascript_function_finish(task).to_boolean():
                view.try_close()  # Recheck for edits made during the write.
                return
        except GLib.Error as exc:
            print(f"未能完成关闭前的保存：{exc}", file=sys.stderr)
        closing = False
        window.present_with_time(close_time)

    def confirm(_view, request):
        nonlocal prompt
        if not closing or request.get_dialog_type() != WebKit2.ScriptDialogType.BEFORE_UNLOAD_CONFIRM:
            return False
        decision = request.ref()
        # Keep the editor inert while allowing the Dock to send another close to its window.
        view.set_sensitive(False)
        prompt = Gtk.MessageDialog(transient_for=window, destroy_with_parent=True,
                                   message_type=Gtk.MessageType.QUESTION, text=f"关闭「{filename}」？")
        prompt.format_secondary_text("选择“保存并关闭”会将修改写入原 HTML 文件。")
        prompt.add_buttons("不保存并关闭", Gtk.ResponseType.REJECT, "继续编辑", Gtk.ResponseType.CANCEL,
                           "保存并关闭", Gtk.ResponseType.ACCEPT)
        prompt.set_default_response(Gtk.ResponseType.CANCEL)

        def respond(dialog, response):
            nonlocal prompt, closing
            prompt = None
            dialog.destroy()
            view.set_sensitive(True)
            leave = response == Gtk.ResponseType.REJECT
            save = response == Gtk.ResponseType.ACCEPT
            closing = leave or save
            decision.confirm_set_confirmed(leave)
            decision.close()
            if save:
                view.call_async_javascript_function("return await window.yemuSaveDocument()", -1,
                                                    None, None, None, None, saved, None)

        prompt.connect("response", respond)
        present_prompt()
        return True

    window.connect("delete-event", request_close)
    view.connect("script-dialog", confirm)
    view.connect("close", lambda *_: window.destroy())


def open_window(source):
    source = source.resolve()
    engine = subprocess.Popen(
        [ROOT / "python/bin/python3", "-I", ROOT / "engine.py", source],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=engine_environment(),
    )
    try:
        line = engine.stdout.readline()
        if not line:
            raise RuntimeError("导出引擎启动失败，请检查试用包是否完整。")
        ready = json.loads(line)
        if "error" in ready:
            if ready.get("code") in ("already_open", "invalid_input", "invalid_output"):
                raise DocumentOpenError(ready["error"])
            raise RuntimeError(ready["error"])
        url = ready["url"]
        context = WebKit2.WebContext.new_ephemeral()
        context.set_sandbox_enabled(True)
        view = WebKit2.WebView.new_with_context(context)
        window = Gtk.Window(title=f"{source.name} · {NAME}")
        window.set_default_size(1250, 820)
        window.add(view)

        def open_other(*_):
            GLib.spawn_async([str(ROOT / "Yemu"), "--open"])
            return True

        shortcuts = Gtk.AccelGroup()
        shortcuts.connect(Gdk.KEY_o, Gdk.ModifierType.CONTROL_MASK, Gtk.AccelFlags.VISIBLE, open_other)
        window.add_accel_group(shortcuts)
        connect_close_confirmation(window, view, source.name)
        # A local preview can use srcdoc/about:blank. Only the session serves HTTP.
        def navigation(_view, decision, kind):
            if kind in (WebKit2.PolicyDecisionType.NAVIGATION_ACTION, WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION):
                dest = urlsplit(decision.get_navigation_action().get_request().get_uri())
                if kind == WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION or (
                    dest.scheme != "about" and (dest.scheme, dest.netloc) != ("http", urlsplit(url).netloc)
                ):
                    decision.ignore()
                    return True
            return False
        view.connect("decide-policy", navigation)
        window.connect("destroy", lambda *_: Gtk.main_quit())
        window.show_all()
        view.load_uri(url)
        try:
            GLib.file_set_contents_full(str(LAST_DOCUMENT), os.fsencode(source),
                                       GLib.FileSetContentsFlags.CONSISTENT, 0o600)
        except GLib.Error as exc:
            print(f"无法记住上次打开的文件：{exc}", file=sys.stderr)
        return window, view, engine
    except BaseException:
        engine.stdin.close()
        engine.wait()
        raise


def start_window(argument=None):
    if argument is None:
        previous = last_document()
        if previous is not None:
            try:
                return open_window(previous)
            except DocumentOpenError:
                pass
    source = choose_document() if argument in (None, "--open") else Path(argument)
    if source is not None:
        return open_window(source)


def main():
    GLib.set_prgname(APP_ID)
    Gdk.set_program_class(APP_ID)
    GLib.set_application_name(NAME)
    try:
        registration_only = sys.argv[1:] == ["--register"]
        active = register_menu(explicit=registration_only)
        if registration_only:
            return 0
        if active != ROOT:
            os.execv(active / "Yemu", [str(active / "Yemu"), *sys.argv[1:]])
        Gtk.Window.set_default_icon_from_file(str(ICON))
        if len(sys.argv) > 2:
            raise ValueError("每个窗口可打开一份 HTML。")
        session = start_window(sys.argv[1] if len(sys.argv) == 2 else None)
        if session:
            window, view, engine = session
            try:
                Gtk.main()
            finally:
                engine.stdin.close()
                engine.wait()
    except (OSError, ValueError, RuntimeError) as exc:
        dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE, text=NAME)
        dialog.format_secondary_text(str(exc))
        dialog.run()
        dialog.destroy()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
