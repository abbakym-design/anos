import Cocoa

final class CheckWindow: NSObject, NSApplicationDelegate, NSTextFieldDelegate, NSWindowDelegate {
    var window: NSWindow!
    let keyField = NSSecureTextField()
    let count = NSTextField(labelWithString: "Ключ не введён")
    let status = NSTextField(wrappingLabelWithString: "Вставьте ключ OpenCode Console. Он будет показан точками.")
    let run = NSButton(title: "Запустить проверку", target: nil, action: nil)
    let spinner = NSProgressIndicator()
    var process: Process?
    var running = false
    var received = false
    var passed = false
    var failure: String?
    var toolsRead = 0
    var toolsSelected = 0
    var toolErrors = 0
    let root = URL(fileURLWithPath: CommandLine.arguments[1])
    let acer = CommandLine.arguments.contains("--acer")
    var deviceName: String { acer ? "Acer" : "Debian" }

    func record(_ phase: String, _ message: String) {
        let value: [String: Any] = ["phase": phase, "message": message, "target": deviceName, "keyReceived": received, "passed": passed, "catalogCalls": toolsRead, "selectCalls": toolsSelected, "toolErrors": toolErrors, "time": ISO8601DateFormatter().string(from: Date())]
        if let data = try? JSONSerialization.data(withJSONObject: value, options: [.sortedKeys]) {
            try? data.write(to: root.appendingPathComponent(acer ? "reports/stage-0/acer-paid-check-status.json" : "lab/vm/installer/paid-check-status.json"), options: .atomic)
        }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.regular)
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 620, height: 390), styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        window.title = acer ? "ANOS — проверка Acer" : "ANOS — платная проверка"
        window.delegate = self
        let stack = NSStackView()
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 16
        stack.translatesAutoresizingMaskIntoConstraints = false
        let title = NSTextField(labelWithString: "Ключ OpenCode Console")
        title.font = .boldSystemFont(ofSize: 22)
        let hint = NSTextField(wrappingLabelWithString: (acer ? "Acer · 4 ГБ · видео H.264 + DeepSeek V4.1 Flash\n" : "DeepSeek V4.1 Flash · один новый платный прогон\n") + "Общий согласованный предел — $3. Стоимость этого прогона заранее не измерена.")
        keyField.placeholderString = "Вставьте ключ сюда"
        keyField.delegate = self
        keyField.font = .monospacedSystemFont(ofSize: 15, weight: .regular)
        keyField.widthAnchor.constraint(equalToConstant: 556).isActive = true
        run.target = self
        run.action = #selector(start)
        run.isEnabled = false
        run.bezelStyle = .rounded
        spinner.style = .spinning
        spinner.isDisplayedWhenStopped = false
        let actions = NSStackView(views: [run, spinner])
        actions.spacing = 12
        for view in [title, hint, keyField, count, actions, status] { stack.addArrangedSubview(view) }
        window.contentView!.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: window.contentView!.leadingAnchor, constant: 32),
            stack.trailingAnchor.constraint(equalTo: window.contentView!.trailingAnchor, constant: -32),
            stack.topAnchor.constraint(equalTo: window.contentView!.topAnchor, constant: 28)
        ])
        window.center()
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(keyField)
        NSApp.activate(ignoringOtherApps: true)
    }

    func controlTextDidChange(_ notification: Notification) {
        let n = keyField.stringValue.count
        count.stringValue = n == 0 ? "Ключ не введён" : "Введено символов: \(n). Нажмите «Запустить проверку»."
        run.isEnabled = n > 0 && !running
    }

    @objc func start() {
        guard !running else { return }
        let value = keyField.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty, value.utf8.count <= 512, value.utf8.allSatisfy({ $0 >= 33 && $0 <= 126 }) else {
            status.stringValue = "Ключ должен содержать от 1 до 512 символов без пробелов. Исправьте ввод."
            return
        }
        running = true; received = false; passed = false; failure = nil
        toolsRead = 0; toolsSelected = 0; toolErrors = 0
        run.isEnabled = false; keyField.isEnabled = false
        status.stringValue = "Передаю ключ в \(deviceName)…"
        record("sending", status.stringValue)
        spinner.startAnimation(nil)
        let child = Process()
        child.executableURL = URL(fileURLWithPath: "/usr/bin/ssh")
        child.currentDirectoryURL = root
        child.arguments = ["-T", "-i", "lab/vm/installer/lab-ssh-ed25519", "-p", "2222", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=yes", "-o", "UserKnownHostsFile=lab/vm/installer/lab-known-hosts", "anos@127.0.0.1",
            "export PATH=\"$HOME/.local/node-v22.12.0/bin:$PATH\"; cd \"$HOME/anos-stage0\"; ANOS_PYTHON=\"$PWD/.venv/bin/python\" ANOS_OPENCODE=\"$HOME/anos-tools/node_modules/.bin/opencode\" xvfb-run -a apps/ai-shell/node_modules/.bin/electron apps/ai-shell --agent-smoke --opencode-key-stdin"]
        if acer {
            child.executableURL = URL(fileURLWithPath: "/bin/bash")
            child.arguments = [root.appendingPathComponent("lab/Run-Acer-paid-check.command").path]
        }
        let input = Pipe(), output = Pipe()
        child.standardInput = input; child.standardOutput = output; child.standardError = output
        process = child
        do {
            try child.run()
            input.fileHandleForWriting.write(Data((value + "\n").utf8))
            try? input.fileHandleForWriting.close()
            keyField.stringValue = ""
            count.stringValue = "Поле очищено после передачи. Ожидаю подтверждение \(deviceName)."
        } catch {
            finish(message: "Не удалось запустить SSH. Ключ не передан; повторите запуск окна.")
            return
        }
        DispatchQueue.global().async {
            // Read only fixed status markers. Raw CLI output and the key are never displayed or saved.
            var pending = Data()
            while true {
                let chunk = output.fileHandleForReading.availableData
                if chunk.isEmpty { break }
                pending.append(chunk)
                while let newline = pending.firstIndex(of: 10) {
                    let line = String(decoding: pending[..<newline], as: UTF8.self)
                    pending.removeSubrange(...newline)
                    DispatchQueue.main.async { self.accept(line) }
                }
                if pending.count > 16384 { pending.removeAll() }
            }
            child.waitUntilExit()
            DispatchQueue.main.async {
                if self.passed && child.terminationStatus == 0 {
                    self.finish(message: "Успех: модель выбрала Луну в настоящей вкладке. ANOS_AGENT_SMOKE_OK")
                } else {
                    self.finish(message: self.failure ?? (self.received ? "Ключ получен \(self.deviceName), но проверка не прошла. Повторно ключ пока не вводите." : "\(self.deviceName) не подтвердил получение ключа. Требуется проверка SSH."))
                }
            }
        }
    }

    func accept(_ line: String) {
        if line == "ANOS_KEY_RECEIVED" {
            received = true
            count.stringValue = "Ключ получен \(deviceName) ✓"
            status.stringValue = "Подключаю MCP. Платный запрос ещё не запущен…"
            record("key-received", status.stringValue)
        } else if line == "ANOS_MCP_READY" {
            status.stringValue = "MCP подключён. Выполняется платная проверка выбора Луны…"
            record("model-running", status.stringValue)
        } else if line.hasPrefix("ANOS_AGENT_SMOKE_OK") {
            passed = true
        } else if line.hasPrefix("ANOS_AGENT_TRACE "), let data = String(line.dropFirst("ANOS_AGENT_TRACE ".count)).data(using: .utf8), let trace = try? JSONSerialization.jsonObject(with: data) as? [String: Int] {
            toolsRead = trace["anos_browser_catalog"] ?? 0
            toolsSelected = trace["anos_browser_select"] ?? 0
            toolErrors = trace["failed"] ?? 0
            count.stringValue = "Ключ получен ✓ · Чтений каталога: \(toolsRead) · Выборов: \(toolsSelected) · Ошибок: \(toolErrors)"
        } else if acer && line.hasPrefix("ANOS_LOAD_RESULT "), let data = String(line.dropFirst("ANOS_LOAD_RESULT ".count)).data(using: .utf8), let report = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            if let saved = try? JSONSerialization.data(withJSONObject: report, options: [.sortedKeys, .prettyPrinted]) {
                try? saved.write(to: root.appendingPathComponent("reports/stage-0/acer-paid-load-result.json"), options: .atomic)
            }
        } else {
            let errors = ["Нагрузочный прогон не прошёл", "OpenCode не выбрал Луну", "OpenCode не ответил за 90 секунд", "OpenCode отклонил ключ", "OpenCode просит переподключить Console", "OpenCode сообщил о проблеме с балансом", "OpenCode сообщил об ограничении квоты", "OpenCode завершился без ответа", "OpenCode недоступен", "OpenCode потерял связь с сервером", "Ключ OpenCode отсутствует"]
            if let error = errors.first(where: { line.contains($0) }) {
                failure = "Проверка не прошла: \(error). Повторно ключ пока не вводите."
            }
        }
    }

    func finish(message: String) {
        running = false; process = nil
        spinner.stopAnimation(nil)
        status.stringValue = message
        record("finished", message)
        keyField.stringValue = ""
        keyField.isEnabled = false
        run.title = "Проверка завершена"
        run.isEnabled = false
    }

    func windowWillClose(_ notification: Notification) {
        if running { record("cancelled", "Проверка остановлена закрытием окна.") }
        process?.terminate()
        NSApp.terminate(nil)
    }
}

let application = NSApplication.shared
let delegate = CheckWindow()
application.delegate = delegate
application.run()
