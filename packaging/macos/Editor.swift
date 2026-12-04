import AppKit
import WebKit

final class Editor: NSObject, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate {
    let source: URL
    let window: NSWindow
    let web: WKWebView
    private let engine = Process()
    private let input = Pipe()
    private let origin: URL
    private var asking = false
    var didClose: (() -> Void)?

    init(source: URL, resources: URL) throws {
        self.source = source.standardizedFileURL.resolvingSymlinksInPath()
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        web = WKWebView(frame: .zero, configuration: config)
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1250, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        let output = Pipe()
        engine.executableURL = resources.appendingPathComponent("python/bin/python3")
        engine.arguments = ["-I", "-B", resources.appendingPathComponent("engine.py").path, self.source.path]
        var env = ProcessInfo.processInfo.environment
        for key in ["PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "PLAYWRIGHT_BROWSERS_PATH", "PLAYWRIGHT_NODEJS_PATH"] {
            env.removeValue(forKey: key)
        }
        env["PATH"] = resources.appendingPathComponent("bin").path + ":/usr/bin:/bin:/usr/sbin:/sbin"
        if env["XDG_STATE_HOME"] == nil {
            env["XDG_STATE_HOME"] = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].path
        }
        engine.environment = env
        engine.standardInput = input
        engine.standardOutput = output
        try engine.run()
        do {
            let data = output.fileHandleForReading.availableData
            let reply = try JSONSerialization.jsonObject(with: data) as? [String: String]
            guard let address = reply?["url"], let url = URL(string: address),
                  url.scheme == "http", url.host == "127.0.0.1", url.port != nil else {
                throw NSError(domain: "Yemu", code: 1, userInfo: [NSLocalizedDescriptionKey: reply?["error"] ?? "编辑引擎启动失败。"])
            }
            origin = url
        } catch {
            try? input.fileHandleForWriting.close()
            throw error
        }
        super.init()
        window.isReleasedWhenClosed = false
        window.title = self.source.lastPathComponent + " · 页幕"
        window.representedURL = self.source
        window.setFrameAutosaveName("YemuEditor")
        window.contentView = web
        window.delegate = self
        web.navigationDelegate = self
        web.uiDelegate = self
        web.load(URLRequest(url: origin))
        present()
    }

    func present() {
        NSApp.activate(ignoringOtherApps: true)
        if window.isMiniaturized { window.deminiaturize(nil) }
        window.makeKeyAndOrderFront(nil)
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url, action.targetFrame != nil else { decisionHandler(.cancel); return }
        let local = url.scheme == origin.scheme && url.host == origin.host && url.port == origin.port
        decisionHandler(local || url.absoluteString == "about:blank" || url.absoluteString == "about:srcdoc" ? .allow : .cancel)
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        alert.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.beginSheetModal(for: window) { response in completionHandler(response == .OK ? panel.urls : nil) }
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        requestClose { _ in }
        return false
    }

    func requestClose(_ done: @escaping (Bool) -> Void) {
        guard !asking else { present(); done(false); return }
        asking = true
        web.evaluateJavaScript("window.yemuHasUnsavedChanges?.() ?? false") { value, error in
            if error == nil && (value as? Bool) == false {
                self.window.close()
                done(true)
                return
            }
            self.present()
            let alert = NSAlert()
            alert.messageText = "关闭「\(self.source.lastPathComponent)」？"
            alert.informativeText = "选择“保存并关闭”会将修改写入原 HTML 文件。"
            alert.addButton(withTitle: "继续编辑").keyEquivalent = "\u{1b}"
            alert.addButton(withTitle: "保存并关闭")
            alert.addButton(withTitle: "不保存并关闭")
            alert.beginSheetModal(for: self.window) { response in
                switch response {
                case .alertSecondButtonReturn:
                    self.web.callAsyncJavaScript("return await window.yemuSaveDocument()", arguments: [:], in: nil, in: .page) { result in
                        self.asking = false
                        if (try? result.get()) as? Bool == true { self.requestClose(done) }
                        else { done(false) }
                    }
                case .alertThirdButtonReturn:
                    self.window.close()
                    done(true)
                default:
                    self.asking = false
                    done(false)
                }
            }
        }
    }

    func windowWillClose(_ notification: Notification) {
        try? input.fileHandleForWriting.close()
        didClose?()
    }
}
