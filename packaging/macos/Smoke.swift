import AppKit
import WebKit

struct CheckFailure: LocalizedError {
    let reason: String
    var errorDescription: String? { reason }
}

func require(_ condition: Bool, _ reason: String) throws {
    if !condition { throw CheckFailure(reason: reason) }
}

func wait(_ label: String, seconds: TimeInterval = 15, until: () throws -> Bool) throws {
    let end = Date().addingTimeInterval(seconds)
    while try !until() {
        if Date() >= end { throw CheckFailure(reason: "Timed out: " + label) }
        RunLoop.current.run(until: Date().addingTimeInterval(0.08))
    }
}

func js(_ editor: Editor, _ script: String) throws -> Any? {
    var finished = false
    var result: Any?
    var failure: Error?
    editor.web.evaluateJavaScript(script) { value, error in result = value; failure = error; finished = true }
    try wait("WKWebView JavaScript") { finished }
    if let failure = failure { throw failure }
    return result
}

func waitFor(_ editor: Editor, _ condition: String, seconds: TimeInterval = 40) throws {
    do {
        try wait(condition, seconds: seconds) { try js(editor, "Boolean(" + condition + ")") as? Bool == true }
    } catch {
        let details = try? js(editor, "document.querySelector('#message')?.textContent + ' / ' + document.querySelector('#state')?.textContent")
        throw CheckFailure(reason: "\(error.localizedDescription), editor: \(details ?? "")")
    }
}

@main
struct Smoke {
    static func main() {
        do { try run() }
        catch { FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8)); exit(1) }
    }

    static func launchViaFinder(app: URL, source: URL, lock: String) throws {
        func held() -> Bool {
            let fd = Darwin.open(lock, O_RDONLY)
            guard fd >= 0 else { return false }
            defer { Darwin.close(fd) }
            return flock(fd, LOCK_EX | LOCK_NB) != 0 && errno == EWOULDBLOCK
        }
        for reopen in [false, true] {
            let config = NSWorkspace.OpenConfiguration()
            config.createsNewApplicationInstance = true
            config.environment = ProcessInfo.processInfo.environment
            var running: NSRunningApplication?
            var failure: Error?
            let ready: (NSRunningApplication?, Error?) -> Void = { app, error in running = app; failure = error }
            if reopen { NSWorkspace.shared.openApplication(at: app, configuration: config, completionHandler: ready) }
            else { NSWorkspace.shared.open([source], withApplicationAt: app, configuration: config, completionHandler: ready) }
            try wait("Launch Services", seconds: 30) { running != nil || failure != nil }
            if let failure = failure { throw failure }
            try require(running?.bundleURL?.standardizedFileURL == app.standardizedFileURL, "Launch Services selected another app")
            try wait("document lock after Finder launch", seconds: 30) { held() }
            try require(running?.terminate() == true, "Could not request a clean quit")
            try wait("editor and engine stopped", seconds: 30) { running?.isTerminated == true && !held() }
        }
        print("Finder opened the installed app and reopened its last document")
    }

    static func run() throws {
        let app = URL(fileURLWithPath: CommandLine.arguments[1])
        let source = URL(fileURLWithPath: CommandLine.arguments[2])
        let application = NSApplication.shared
        application.setActivationPolicy(.regular)
        application.finishLaunching()
        if CommandLine.arguments.count > 3 {
            try launchViaFinder(app: app, source: source, lock: CommandLine.arguments[3])
            return
        }
        let editor = try Editor(source: source, resources: app.appendingPathComponent("Contents/Resources"))
        defer { editor.window.close() }
        // The slide canvas is a sandboxed iframe. Deliver the test click inside that frame.
        let clickChart = WKUserScript(source: """
            addEventListener("message", event => {
                if (window !== top && event.source === parent && event.data === "qa-select-chart")
                    document.querySelector("#semantic-chart")?.click();
            });
            """, injectionTime: .atDocumentEnd, forMainFrameOnly: false)
        editor.web.configuration.userContentController.addUserScript(clickChart)
        try waitFor(editor, "document.querySelector('#slide-count')?.textContent === '3'")
        editor.web.reload()
        try waitFor(editor, "document.querySelector('#preview-status')?.dataset.status === 'CURRENT'")
        try require(editor.window.isVisible && editor.web.window === editor.window, "Editor window is not visible")
        func export(_ revision: Int) throws {
            _ = try js(editor, "document.querySelector('#check').click()")
            try waitFor(editor, "!document.querySelector('#build').disabled")
            _ = try js(editor, "document.querySelector('#build').click()")
            let name = source.deletingPathExtension().lastPathComponent + String(format: "-r%02d", revision)
            let result = source.deletingLastPathComponent().appendingPathComponent(".officecli-workbench/" + name + ".evidence/result.json")
            do {
                try wait("PPTX and evidence revision \(revision)", seconds: 200) {
                    if FileManager.default.fileExists(atPath: result.path) { return true }
                    let failed = try js(editor, "document.querySelector('#workflow-build').dataset.tone === 'error'")
                    if failed as? Bool == true { throw CheckFailure(reason: "Workbench reported an export failure") }
                    return false
                }
            } catch {
                _ = try? js(editor, """
                    fetch('/api/session', {headers:{'X-Workbench-Token': new URL(location.href).searchParams.get('token')}})
                        .then(r=>r.json()).then(s=>{window.testBuildLog=JSON.stringify(s.document?.build?.diagnostics || s.error || {});});
                    void 0
                    """)
                try? wait("build diagnostics", seconds: 4) { try js(editor, "typeof window.testBuildLog === 'string'") as? Bool == true }
                let detail = try? js(editor, "[window.testBuildLog, document.querySelector('#diagnostics').innerText, document.querySelector('#message').innerText].join(' ')")
                throw CheckFailure(reason: "\(error.localizedDescription) — \(detail ?? "")")
            }
            try waitFor(editor, "document.querySelector('#build-count').textContent === '\(revision)' && !document.querySelector('#reveal-build').hidden")
            print("Workbench export \(revision) completed")
        }
        try export(1)
        let original = try String(contentsOf: source, encoding: .utf8)
        _ = try js(editor, """
            const picker = document.querySelector('#slide-picker');
            picker.value = '2'; picker.dispatchEvent(new Event('change'));
            void 0
            """)
        let axisField = #"document.querySelector('[aria-label="value_axis_title value"]')"#
        try waitFor(editor, "(\(axisField)?.value === '数量' || (document.querySelector('#preview-frame').contentWindow.postMessage('qa-select-chart','*'), false))")
        _ = try js(editor, """
            const field = \(axisField); field.value = '抽检数量（件）';
            field.dispatchEvent(new Event('input', {bubbles:true}));
            document.querySelector('#inspector-apply').click();
            """)
        try waitFor(editor, "document.querySelector('#state').textContent === 'DIRTY' && window.yemuHasUnsavedChanges()")
        try require(try String(contentsOf: source, encoding: .utf8) == original, "Editing changed disk before Save")
        _ = try js(editor, "document.querySelector('#save').click()")
        try waitFor(editor, "document.querySelector('#state').textContent === 'SAVED' && !window.yemuHasUnsavedChanges()")
        try require(try String(contentsOf: source, encoding: .utf8).contains("抽检数量（件）"), "Save did not persist to source")
        try export(2)
        _ = try js(editor, "document.querySelector('#reveal-build').click()")
        try waitFor(editor, "/已请求.*(目录|文件管理器)/.test(document.querySelector('#message').textContent)")

        _ = try js(editor, """
            (() => { const field = document.querySelector('#editor'); field.value += '<!-- close test -->';
                field.dispatchEvent(new Event('input', {bubbles:true})); })()
            """)
        try waitFor(editor, "window.yemuHasUnsavedChanges()")
        var closed: Bool?
        editor.window.miniaturize(nil)
        editor.requestClose { closed = $0 }
        try wait("unsaved close sheet") { editor.window.attachedSheet != nil && !editor.window.isMiniaturized }
        guard let sheet = editor.window.attachedSheet else { throw CheckFailure(reason: "Missing confirmation") }
        editor.window.endSheet(sheet, returnCode: .alertFirstButtonReturn)
        try wait("cancel closed sheet") { closed != nil }
        try require(closed == false && editor.window.isVisible, "Cancel lost the editor")
        closed = nil
        editor.requestClose { closed = $0 }
        try wait("second confirmation") { editor.window.attachedSheet != nil }
        if let sheet = editor.window.attachedSheet { editor.window.endSheet(sheet, returnCode: .alertSecondButtonReturn) }
        try wait("save and close") { closed != nil }
        try require(closed == true && !editor.window.isVisible, "Save and close left the editor open")
        try require(try String(contentsOf: source, encoding: .utf8).hasSuffix("<!-- close test -->"), "Closing lost final edit")
        print("Native WKWebView edit, save, two exports and unsaved-close choices passed")
    }
}
