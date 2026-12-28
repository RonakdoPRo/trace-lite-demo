"""Native application life cycle and local file panels for TRACE Lite."""

import json
from pathlib import Path
from threading import Thread

import AppKit as A
import objc
import WebKit as W
from Foundation import NSData
from PyObjCTools import AppHelper

from trace_lite import ui
from trace_lite.analysis import analyze
from trace_lite.data import DEMO, InvalidCSV
from trace_lite.export import account_csv, results_csv
from trace_lite.formats import STYLES, MappingNeeded
from trace_lite.graph import neighborhood
from trace_lite.plots import network_plot


def html():
    # Only static assets are injected into HTML. CSV contents cross as JSON
    # after the trusted page has loaded. All networking is disabled.
    js = ui.scripts().replace("export default function render(", "function render(")
    host = ui.host_styles()
    return (
        """<!doctype html><html lang="ru"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data: blob:; script-src 'unsafe-inline'; font-src data:; connect-src 'none'">
    <title>TRACE Lite</title><style>"""
        + host
        + """
    html,body{margin:0;min-height:100%;font:15px -apple-system,sans-serif}
    #status{position:fixed;z-index:999;inset:0;display:grid;place-content:center;color:white;background:#10151d}
    #status:empty{display:none}
    </style></head><body class="stApp"><div id="studio"></div>
    <div id="status" role="status">Запускаем TRACE Lite…</div>
    <script>const styles="""
        + json.dumps(ui.sheets())
        + ";\n"
        + js.replace("</script", r"<\/script")
        + "\n"
        + ui.read("desktop.js")
        + "</script></body></html>"
    )


def compute(path, revision, mapping=None, experimental=False):
    if path.stat().st_size > 5 * 1024 * 1024:
        raise InvalidCSV("Файл больше 5 МБ. Выберите журнал меньшего размера.")
    raw = path.read_bytes()
    demo = raw == DEMO.read_bytes()
    result = analyze(raw, mapping=mapping, experimental=experimental)
    view = dict(
        ui.display_data(result, demo), source=path.name, demo=demo, revision=revision
    )
    return result, view


def graph_data(result, account, hops, selected):
    graph = neighborhood(result.graph, account, hops)
    fig = network_plot(result, graph, account, [selected] if selected else [])
    fig.update_layout(height=395, autosize=True)
    return dict(
        figure=json.loads(fig.to_json()),
        account=account,
        hops=hops,
        count=len(graph),
        ids=[tid for _, _, tid in graph.edges(keys=True)],
    )


class TraceApplication(A.NSObject, protocols=[W.WKScriptMessageHandler]):
    def applicationDidFinishLaunching_(self, _):
        self.pending = None
        self.busy = False
        self.revision = 0
        self.result = None
        self.source = None
        self.plot_ready = False
        self.make_menu()
        space = A.NSScreen.mainScreen().visibleFrame()
        rect = A.NSMakeRect(
            0, 0, min(1420, space.size.width - 32), min(990, space.size.height - 62)
        )
        style = (
            A.NSWindowStyleMaskTitled
            | A.NSWindowStyleMaskClosable
            | A.NSWindowStyleMaskMiniaturizable
            | A.NSWindowStyleMaskResizable
        )
        self.window = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            rect, style, A.NSBackingStoreBuffered, False
        )
        self.window.setReleasedWhenClosed_(False)
        self.window.setMinSize_((780, 580))
        self.window.setTitle_("TRACE Lite")
        self.window.setFrameAutosaveName_("TraceLiteWorkspace")
        self.window.setTitlebarAppearsTransparent_(True)
        self.window.setBackgroundColor_(
            A.NSColor.colorWithSRGBRed_green_blue_alpha_(0.063, 0.082, 0.114, 1)
        )
        self.window.setAppearance_(
            A.NSAppearance.appearanceNamed_(A.NSAppearanceNameDarkAqua)
        )
        config = W.WKWebViewConfiguration.new()
        config.setWebsiteDataStore_(W.WKWebsiteDataStore.nonPersistentDataStore())
        config.userContentController().addScriptMessageHandler_name_(self, "trace")
        self.web = W.WKWebView.alloc().initWithFrame_configuration_(
            self.window.contentView().bounds(), config
        )
        self.web.setAutoresizingMask_(A.NSViewWidthSizable | A.NSViewHeightSizable)
        self.window.setContentView_(self.web)
        self.window.center()
        self.window.makeKeyAndOrderFront_(None)
        A.NSApp.activateIgnoringOtherApps_(True)
        self.web.loadHTMLString_baseURL_(html(), None)

    def applicationShouldTerminateAfterLastWindowClosed_(self, _):
        return True

    @objc.python_method
    def make_menu(self):
        bar = A.NSMenu.new()
        for name, actions in [
            (
                "TRACE Lite",
                [
                    ("Скрыть TRACE Lite", "hide:", "h"),
                    ("Завершить TRACE Lite", "terminate:", "q"),
                ],
            ),
            (
                "Файл",
                [
                    ("Открыть CSV…", "openFile:", "o"),
                    ("Конкурсный пример", "example:", "d"),
                    ("Сохранить оценки…", "exportData:", "s"),
                    ("Закрыть окно", "performClose:", "w"),
                ],
            ),
            (
                "Правка",
                [
                    ("Отменить", "undo:", "z"),
                    ("Вырезать", "cut:", "x"),
                    ("Копировать", "copy:", "c"),
                    ("Вставить", "paste:", "v"),
                    ("Выбрать всё", "selectAll:", "a"),
                ],
            ),
            (
                "Окно",
                [
                    ("Свернуть", "performMiniaturize:", "m"),
                    ("Увеличить", "performZoom:", ""),
                ],
            ),
        ]:
            item = A.NSMenuItem.new()
            bar.addItem_(item)
            menu = A.NSMenu.alloc().initWithTitle_(name)
            item.setSubmenu_(menu)
            for title, action, key in actions:
                target = menu.addItemWithTitle_action_keyEquivalent_(title, action, key)
                if action in ("openFile:", "example:", "exportData:"):
                    target.setTarget_(self)
        A.NSApp.setMainMenu_(bar)

    @objc.python_method
    def js(self, script):
        self.web.evaluateJavaScript_completionHandler_(script, None)

    @objc.python_method
    def emit(self, kind, data):
        self.js(
            "window.receiveTrace("
            + json.dumps(kind)
            + ","
            + json.dumps(data, allow_nan=False)
            + ");void 0"
        )

    @objc.python_method
    def load(self, path, mapping=None, experimental=False):
        if self.busy:
            return
        self.busy = True
        if mapping is None:
            self.pending = None
        self.emit("loading", path.name)

        def finish(result, view, msg):
            self.busy = False
            if isinstance(msg, dict):
                self.pending = (path, msg, experimental)
                self.emit("columns", msg)
                return
            if msg:
                if mapping is not None and self.pending:
                    self.emit(
                        "columns", dict(self.pending[1], message=msg, auto=mapping)
                    )
                    return
                self.emit("error", msg)
                return
            self.pending = None
            self.source = path
            self.result = result
            self.revision += 1
            self.window.setTitle_("TRACE Lite  —  " + path.name)
            self.emit("data", view)

        def run():
            try:
                result, view = compute(path, self.revision + 1, mapping, experimental)
            except MappingNeeded as e:
                AppHelper.callAfter(
                    finish, None, None, dict(e.options, filename=path.name)
                )
            except (InvalidCSV, OSError) as e:
                AppHelper.callAfter(finish, None, None, str(e))
            except Exception:
                AppHelper.callAfter(
                    finish,
                    None,
                    None,
                    "Не удалось разобрать журнал. Проверьте формат файла.",
                )
            else:
                AppHelper.callAfter(finish, result, view, "")

        Thread(target=run, daemon=True).start()

    def example_(self, _):
        self.load(DEMO)

    def openFile_(self, _):
        self.pick(False)

    @objc.python_method
    def pick(self, experimental):
        if self.busy:
            return
        panel = A.NSOpenPanel.openPanel()
        panel.setCanChooseDirectories_(False)
        panel.setAllowsMultipleSelection_(False)
        panel.setAllowedFileTypes_(["csv"])
        panel.setMessage_("Выберите синтетический журнал переводов в CSV")
        toggle = A.NSButton.checkboxWithTitle_target_action_(
            "Экспериментальная нейросеть", None, None
        )
        toggle.setState_(int(experimental))
        toggle.sizeToFit()
        panel.setAccessoryView_(toggle)
        panel.setAccessoryViewDisclosed_(True)
        panel.setPrompt_("Открыть")

        def done(reply):
            if reply == A.NSModalResponseOK:
                self.load(Path(panel.URL().path()), experimental=bool(toggle.state()))

        panel.beginSheetModalForWindow_completionHandler_(self.window, done)

    def exportData_(self, _):
        if self.result is not None:
            self.save(
                "pilot-results.csv"
                if "pilot_score" in self.result.transactions
                else "results.csv",
                results_csv(self.result),
            )

    @objc.python_method
    def save(self, name, payload):
        panel = A.NSSavePanel.savePanel()
        panel.setNameFieldStringValue_(name)
        panel.setAllowedFileTypes_([Path(name).suffix[1:]])
        panel.setPrompt_("Сохранить")

        def done(reply):
            if reply != A.NSModalResponseOK:
                return
            target = Path(panel.URL().path())
            if self.source is not None and target.resolve() == self.source.resolve():
                self.emit(
                    "error", "Выберите другое имя, чтобы сохранить исходный журнал."
                )
                return
            buf = NSData.dataWithBytes_length_(payload, len(payload))
            if buf.writeToFile_atomically_(str(target), True):
                self.emit("saved", target.name)
            else:
                self.emit(
                    "error", "Не удалось сохранить файл. Проверьте доступ к папке."
                )

        panel.beginSheetModalForWindow_completionHandler_(self.window, done)

    def userContentController_didReceiveScriptMessage_(self, controller, message):
        if not message.frameInfo().isMainFrame():
            return
        cmd = json.loads(str(message.body()))
        kind = cmd.get("type")
        experimental = bool(cmd.get("experimental"))
        if kind in ("ready", "reset") and not self.busy:
            self.revision += 1
            self.pending = self.source = self.result = None
            self.window.setTitle_("TRACE Lite")
            self.emit("data", ui.empty_data(self.revision))
        elif kind == "audit" and self.result is not None:
            self.save(
                "review-log.json",
                json.dumps(cmd["log"], ensure_ascii=False, indent=2).encode(),
            )
        elif kind == "example":
            self.load(DEMO, experimental=experimental)
        elif kind == "open":
            self.pick(experimental)
        elif (
            kind == "mapColumns"
            and self.pending
            and isinstance(cmd.get("fields"), dict)
        ):
            self.load(self.pending[0], cmd["fields"], self.pending[2])
        elif kind == "export":
            self.exportData_(None)
        elif kind == "theme":
            name = A.NSAppearanceNameDarkAqua if cmd["dark"] else A.NSAppearanceNameAqua
            self.window.setAppearance_(A.NSAppearance.appearanceNamed_(name))
            self.window.setBackgroundColor_(
                A.NSColor.colorWithSRGBRed_green_blue_alpha_(
                    *(
                        (0.063, 0.082, 0.114, 1)
                        if cmd["dark"]
                        else (0.96, 0.965, 0.973, 1)
                    )
                )
            )
        elif kind == "sample" and cmd.get("id") in ("everyday", "mixed", "shift"):
            self.load(
                DEMO.parent / "validation" / (cmd["id"] + ".csv"),
                experimental=experimental,
            )
        elif kind in ("templateOpen", "templateSave") and cmd.get("id") in STYLES:
            path = DEMO.parent / "templates" / (cmd["id"] + ".csv")
            if kind == "templateOpen":
                self.load(path, experimental=experimental)
            else:
                self.save(path.name, path.read_bytes())
        elif kind == "exampleFile":
            self.save("transactions.csv", DEMO.read_bytes())
        elif (
            self.result is not None and cmd.get("account") in self.result.accounts.index
        ):
            account = cmd["account"]
            if kind == "report":
                self.save("account-report.csv", account_csv(self.result, account))
            elif kind == "network":
                try:
                    if not self.plot_ready:
                        from plotly.offline import get_plotlyjs

                        self.js(get_plotlyjs() + "\n;void 0")
                        self.plot_ready = True
                    graph = graph_data(
                        self.result,
                        account,
                        2 if cmd.get("hops") == 2 else 1,
                        cmd.get("selected"),
                    )
                    self.emit("network", graph)
                except Exception as e:
                    self.emit("error", f"Не удалось открыть граф. {e}")


def main():
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyRegular)
    delegate = TraceApplication.new()
    app.setDelegate_(delegate)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
