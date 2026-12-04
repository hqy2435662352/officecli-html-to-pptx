import AppKit
import UniformTypeIdentifiers

final class Yemu: NSObject, NSApplicationDelegate {
    var editors: [Editor] = []
    var quitting = false

    func applicationWillFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        func section(_ title: String) -> NSMenu {
            let item = NSMenuItem()
            menu.addItem(item)
            let submenu = NSMenu(title: title)
            item.submenu = submenu
            return submenu
        }
        let appMenu = section("页幕")
        appMenu.addItem(withTitle: "退出页幕", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let file = section("文件")
        file.addItem(withTitle: "打开 HTML…", action: #selector(pick), keyEquivalent: "o").target = self
        file.addItem(withTitle: "关闭窗口", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        let edit = section("编辑")
        for (title, action, key) in [("剪切", "cut:", "x"), ("复制", "copy:", "c"), ("粘贴", "paste:", "v"), ("全选", "selectAll:", "a")] {
            edit.addItem(withTitle: title, action: Selector(action), keyEquivalent: key)
        }
        NSApp.mainMenu = menu
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.activate(ignoringOtherApps: true)
        if !editors.isEmpty { return }
        if let path = CommandLine.arguments.dropFirst().first, !path.hasPrefix("-") {
            openDocument(URL(fileURLWithPath: path))
        } else if let url = UserDefaults.standard.url(forKey: "lastDocument"), FileManager.default.isReadableFile(atPath: url.path) {
            openDocument(url)
        }
        if editors.isEmpty { pick() }
    }

    @objc func pick() {
        let panel = NSOpenPanel()
        panel.title = "打开 HTML 幻灯片"
        panel.allowedContentTypes = [.html]
        if panel.runModal() == .OK, let url = panel.url { openDocument(url) }
        else if editors.isEmpty { NSApp.terminate(nil) }
    }

    func application(_ application: NSApplication, open urls: [URL]) {
        for url in urls { openDocument(url) }
    }

    func openDocument(_ url: URL) {
        let source = url.standardizedFileURL.resolvingSymlinksInPath()
        if let open = editors.first(where: { $0.source == source }) { open.present(); return }
        do {
            let editor = try Editor(source: source, resources: Bundle.main.resourceURL!)
            editors.append(editor)
            editor.didClose = { [weak self, weak editor] in self?.editors.removeAll { $0 === editor } }
            UserDefaults.standard.set(source, forKey: "lastDocument")
            NSDocumentController.shared.noteNewRecentDocumentURL(source)
        } catch {
            let alert = NSAlert(error: error)
            alert.runModal()
        }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if let editor = editors.last { editor.present() } else { pick() }
        return false
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { !quitting }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard !editors.isEmpty else { return .terminateNow }
        guard !quitting else { return .terminateLater }
        quitting = true
        func closeNext() {
            guard let editor = editors.last else { sender.reply(toApplicationShouldTerminate: true); return }
            editor.requestClose { closed in
                if closed { closeNext() }
                else { self.quitting = false; sender.reply(toApplicationShouldTerminate: false) }
            }
        }
        DispatchQueue.main.async { closeNext() }
        return .terminateLater
    }
}

let application = NSApplication.shared
let delegate = Yemu()
application.setActivationPolicy(.regular)
application.delegate = delegate
application.run()
