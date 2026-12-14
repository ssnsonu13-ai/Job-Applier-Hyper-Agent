import UIKit
import SwiftUI
import WebKit

@main
struct HyperAgent: App {
    @Environment(\.scenePhase) var phase

    var body: some Scene {
        WindowGroup {
            WorkspaceHost()
                .overlay {
                    if phase != .active {
                        Color(uiColor: .systemBackground).ignoresSafeArea()
                        Text("Hyper Agent").font(.title.bold())
                    }
                }
        }
    }
}

private struct WorkspaceHost: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> UINavigationController {
        UINavigationController(rootViewController: WorkspaceController())
    }
    func updateUIViewController(_ view: UINavigationController, context: Context) {}
}

final class WorkspaceController: UIViewController, WKNavigationDelegate, WKDownloadDelegate,
                                 UIDocumentPickerDelegate, WKUIDelegate {
    private let blue = UIColor(red: 35/255, green: 84/255, blue: 218/255, alpha: 1)
    private var server: URL?
    private var page: WKWebView?
    private var exporting: WKDownload?
    private var exportFile: URL?
    private let temp = FileManager.default.temporaryDirectory.appendingPathComponent("HyperAgentExport")

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        navigationController?.navigationBar.tintColor = blue
        clearExport()
        if let saved = UserDefaults.standard.string(forKey: "server"), let url = Self.address(saved) {
            connect(url)
        } else { setup() }
    }

    private static func address(_ raw: String) -> URL? {
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard text.range(of: #"^https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?/?$"#, options: .regularExpression) != nil,
              let url = URL(string: text), let host = url.host, !host.isEmpty,
              (1...65535).contains(url.port ?? 443) else { return nil }
        return url
    }

    private func trusted(_ url: URL?) -> Bool {
        guard let url, let server else { return false }
        return url.scheme == "https" && url.host?.lowercased() == server.host?.lowercased()
            && (url.port ?? 443) == (server.port ?? 443) && url.user == nil && url.password == nil
    }

    private func fill(_ child: UIView) {
        view.subviews.forEach { $0.removeFromSuperview() }
        view.addSubview(child)
        child.translatesAutoresizingMaskIntoConstraints = false
        let safe = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            child.topAnchor.constraint(equalTo: safe.topAnchor),
            child.bottomAnchor.constraint(equalTo: safe.bottomAnchor),
            child.leadingAnchor.constraint(equalTo: safe.leadingAnchor),
            child.trailingAnchor.constraint(equalTo: safe.trailingAnchor)
        ])
    }

    private func setup() {
        title = nil
        navigationItem.leftBarButtonItem = nil
        navigationItem.rightBarButtonItem = nil
        let scroll = UIScrollView()
        fill(scroll)
        let stack = UIStackView()
        stack.axis = .vertical
        stack.spacing = 20
        stack.translatesAutoresizingMaskIntoConstraints = false
        scroll.addSubview(stack)
        let bounds = scroll.contentLayoutGuide
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: bounds.topAnchor, constant: 40),
            stack.leadingAnchor.constraint(equalTo: bounds.leadingAnchor, constant: 24),
            stack.trailingAnchor.constraint(equalTo: bounds.trailingAnchor, constant: -24),
            stack.bottomAnchor.constraint(equalTo: bounds.bottomAnchor, constant: -32),
            stack.widthAnchor.constraint(equalTo: scroll.frameLayoutGuide.widthAnchor, constant: -48)
        ])
        let mark = UIImageView(image: UIImage(systemName: "bolt.square.fill"))
        mark.contentMode = .scaleAspectFit
        mark.tintColor = blue
        mark.heightAnchor.constraint(equalToConstant: 64).isActive = true
        let name = UILabel()
        name.font = .preferredFont(forTextStyle: .largeTitle)
        name.text = "Hyper Agent"
        let hint = UILabel()
        hint.numberOfLines = 0
        hint.text = "Connect to your private job workspace. Only use a server you trust."
        let field = UITextField()
        field.borderStyle = .roundedRect
        field.keyboardType = .URL
        field.autocapitalizationType = .none
        field.autocorrectionType = .no
        field.placeholder = "https://jobs.example.com"
        field.accessibilityLabel = "Private workspace address"
        field.heightAnchor.constraint(equalToConstant: 52).isActive = true
        var config = UIButton.Configuration.filled()
        config.title = "Open workspace"
        config.baseBackgroundColor = blue
        config.buttonSize = .large
        let go = UIButton(configuration: config, primaryAction: UIAction(title: "Open workspace") { [weak self, weak field] _ in
            guard let url = Self.address(field?.text ?? "") else {
                self?.notice("Use an HTTPS server address without a path or sign-in details.")
                return
            }
            UserDefaults.standard.set(url.absoluteString, forKey: "server")
            self?.connect(url)
        })
        let note = UILabel()
        note.numberOfLines = 0
        note.font = .preferredFont(forTextStyle: .footnote)
        note.textColor = .secondaryLabel
        note.text = "This device remembers the server address. Sign in on the next screen."
        let rows: [UIView] = [mark, name, hint, field, go, note]
        rows.forEach { stack.addArrangedSubview($0) }
    }

    private func connect(_ url: URL) {
        server = url
        title = String(url.absoluteString.dropFirst(8))
        navigationItem.leftBarButtonItem = UIBarButtonItem(title: "Back", style: .plain,
            target: self, action: #selector(back))
        navigationItem.rightBarButtonItem = UIBarButtonItem(title: "Menu", style: .plain,
            target: self, action: #selector(settings))
        let web = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsBackForwardNavigationGestures = true
        page = web
        fill(web)
        home()
    }

    private func home() { if let server { page?.load(URLRequest(url: server)) } }
    @objc private func back() {
        if page?.canGoBack == true { page?.goBack() } else { home() }
    }
    @objc private func settings() {
        let actions = UIAlertController(title: server?.absoluteString, message: nil, preferredStyle: .alert)
        actions.addAction(UIAlertAction(title: "Reload workspace", style: .default) { _ in self.home() })
        actions.addAction(UIAlertAction(title: "Forget server and clear sign-in", style: .destructive) { _ in
            self.page?.stopLoading()
            self.page?.navigationDelegate = nil
            self.page?.uiDelegate = nil
            self.page?.removeFromSuperview()
            self.page = nil
            self.server = nil
            self.exporting?.cancel { _ in }
            self.clearExport()
            UserDefaults.standard.removeObject(forKey: "server")
            WKWebsiteDataStore.default().removeData(ofTypes: WKWebsiteDataStore.allWebsiteDataTypes(),
                modifiedSince: .distantPast) { self.setup() }
        })
        actions.addAction(UIAlertAction(title: "Cancel", style: .cancel))
        present(actions, animated: true)
    }

    private func notice(_ text: String) {
        guard presentedViewController == nil else { return }
        let alert = UIAlertController(title: "Hyper Agent", message: text, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK", style: .default))
        present(alert, animated: true)
    }

    func webView(_ web: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard web == page, let url = action.request.url, action.targetFrame?.isMainFrame != false
            else { decisionHandler(.cancel); return }
        if trusted(url) {
            if action.shouldPerformDownload { decisionHandler(.download) }
            else if action.targetFrame == nil { decisionHandler(.cancel); web.load(action.request) }
            else { decisionHandler(.allow) }
            return
        }
        decisionHandler(.cancel)
        guard url.scheme == "mailto" || (url.scheme == "https" && url.host != nil &&
              url.user == nil && url.password == nil), presentedViewController == nil else { return }
        let alert = UIAlertController(title: "Open outside Hyper Agent?",
            message: url.host ?? "Check the recipient before sending.", preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel", style: .cancel))
        alert.addAction(UIAlertAction(title: "Open", style: .default) { _ in UIApplication.shared.open(url) })
        present(alert, animated: true)
    }

    func webView(_ web: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        guard web == page, trusted(response.response.url) else { decisionHandler(.cancel); return }
        let disposition = (response.response as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Disposition")
        decisionHandler(disposition?.lowercased().hasPrefix("attachment") == true ? .download : .allow)
    }

    func webView(_ web: WKWebView, didFailProvisionalNavigation nav: WKNavigation!, withError err: Error) {
        if web == page && (err as NSError).code != NSURLErrorCancelled && (err as NSError).domain == NSURLErrorDomain {
            notice("Could not reach the workspace. Check your connection and certificate, then use Menu to reload or change the address.")
        }
    }

    func webView(_ web: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        handle(download, in: web)
    }
    func webView(_ web: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        handle(download, in: web)
    }

    private func handle(_ download: WKDownload, in web: WKWebView) {
        if page != web || exporting != nil { download.cancel { _ in }; return }
        exporting = download
        download.delegate = self
    }
    func download(_ download: WKDownload, willPerformHTTPRedirection response: HTTPURLResponse,
                  newRequest request: URLRequest, decisionHandler: @escaping (WKDownload.RedirectPolicy) -> Void) {
        decisionHandler(.cancel)
        clearExport()
        notice("Download redirected. Check your sign-in.")
    }
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let name = suggestedFilename.replacingOccurrences(of: "[^a-zA-Z0-9._ -]", with: "_", options: .regularExpression)
        guard download === exporting, trusted(response.url), let http = response as? HTTPURLResponse,
              http.statusCode == 200, response.expectedContentLength <= 20 * 1024 * 1024,
              http.value(forHTTPHeaderField: "Content-Disposition")?.lowercased().hasPrefix("attachment") == true,
              !["", ".", ".."].contains(name) else {
            completionHandler(nil)
            if download === exporting { clearExport(); notice("File unavailable. Check size and sign-in.") }
            return
        }
        do {
            try FileManager.default.createDirectory(at: temp, withIntermediateDirectories: true)
            exportFile = temp.appendingPathComponent(name)
            completionHandler(exportFile)
        } catch {
            completionHandler(nil)
            clearExport()
            notice("Could not create a temporary file.")
        }
    }
    func downloadDidFinish(_ download: WKDownload) {
        guard download === exporting, let file = exportFile else { return }
        guard presentedViewController == nil else { clearExport(); return }
        let picker = UIDocumentPickerViewController(forExporting: [file], asCopy: true)
        picker.delegate = self
        present(picker, animated: true)
    }
    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if download === exporting { clearExport(); notice("Could not save this file. Please try again.") }
    }
    func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) { clearExport() }
    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) { clearExport() }
    private func clearExport() {
        exporting = nil
        exportFile = nil
        try? FileManager.default.removeItem(at: temp)
    }

    // WKWebView supplies its own system file chooser for HTML file inputs.
    func webView(_ web: WKWebView, runJavaScriptConfirmPanelWithMessage text: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        guard trusted(frame.request.url), presentedViewController == nil else { completionHandler(false); return }
        let alert = UIAlertController(title: "Hyper Agent", message: text, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "Cancel", style: .cancel) { _ in completionHandler(false) })
        alert.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler(true) })
        present(alert, animated: true)
    }
    func webView(_ web: WKWebView, runJavaScriptAlertPanelWithMessage text: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        guard trusted(frame.request.url), presentedViewController == nil else { completionHandler(); return }
        let alert = UIAlertController(title: "Hyper Agent", message: text, preferredStyle: .alert)
        alert.addAction(UIAlertAction(title: "OK", style: .default) { _ in completionHandler() })
        present(alert, animated: true)
    }
}
