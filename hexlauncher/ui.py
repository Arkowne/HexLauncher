"""The main window."""
import threading
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import requests
from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QProgressBar,
    QPushButton, QSpinBox, QVBoxLayout, QWidget)

from . import accounts, game, logs, packs
from .config import SETTINGS, load_settings, write_json


class Signals(QObject):
    """Bridges worker threads to the window: Qt widgets may only be used in the main thread."""
    progress = Signal(str, int, int)
    finished = Signal(object, object)  # callback, result
    failed = Signal(str)
    game_ended = Signal(int)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("HexLauncher")
        self.resize(720, 560)
        self.settings = load_settings()
        self.latest = {}  # pack id -> result of packs.latest
        self.busy = False
        self.process = None

        self.signals = Signals()
        self.signals.progress.connect(self.show_progress)
        self.signals.finished.connect(self.task_finished)
        self.signals.failed.connect(self.task_failed)
        self.signals.game_ended.connect(self.game_ended)

        self.account_box = QComboBox()
        self.account_box.setPlaceholderText("Add an account to play")
        self.offline_button = QPushButton("+ Offline", clicked=self.add_offline)
        self.microsoft_button = QPushButton("+ Microsoft", clicked=self.add_microsoft)
        self.remove_button = QPushButton("Remove", clicked=self.remove_account)

        self.pack_list = QListWidget()
        self.pack_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.pack_list.setSpacing(3)
        self.pack_list.itemSelectionChanged.connect(self.refresh_buttons)

        self.install_button = QPushButton("Install / Update", clicked=self.install_selected)
        self.folder_button = QPushButton("Open folder", clicked=self.open_folder)
        self.refresh_button = QPushButton("Refresh", clicked=self.reload)
        self.settings_button = QPushButton("Settings", clicked=self.edit_settings)
        self.console_check = QCheckBox("Show console", checked=self.settings["show_console"])
        self.console_check.toggled.connect(self.toggle_console)
        self.logs_button = QPushButton("Logs")
        logs_menu = QMenu(self.logs_button)
        logs_menu.addAction("Share latest.log (mclo.gs)", lambda: self.share_log("latest"))
        logs_menu.addAction("Share crash report (mclo.gs)", lambda: self.share_log("crash"))
        self.logs_button.setMenu(logs_menu)
        self.play_button = QPushButton("Play", clicked=self.play_or_stop)

        self.console = QPlainTextEdit(readOnly=True, maximumBlockCount=5000)
        self.console.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.console.setVisible(self.settings["show_console"])
        # The game can log faster than Qt can draw: lines wait here and are shown in batches.
        self.output = deque(maxlen=self.console.maximumBlockCount())
        self.output_timer = QTimer(self, interval=100, timeout=self.flush_output)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.bar = QProgressBar(textVisible=False)
        self.bar.hide()

        layout = QVBoxLayout(self)
        layout.addLayout(row(QLabel("Account"), (self.account_box, 1), self.offline_button, self.microsoft_button,
                             self.remove_button))
        layout.addWidget(self.pack_list, 1)
        layout.addLayout(row(self.install_button, self.folder_button, self.refresh_button, self.settings_button,
                             None, self.logs_button, self.console_check, self.play_button))
        layout.addWidget(self.console, 1)
        layout.addWidget(self.status)
        layout.addWidget(self.bar)

        self.load_accounts()
        self.account_box.currentIndexChanged.connect(self.account_changed)
        self.reload()

    # --- Background tasks: one at a time ----------------------------------------

    def run(self, task, on_done):
        """Run task(report) in a thread, then on_done(result) in the main thread."""
        self.busy = True
        self.refresh_buttons()

        def work():
            try:
                result = task(lambda text, value=0, maximum=0: self.signals.progress.emit(text, value, maximum))
            except Exception as e:
                traceback.print_exc()
                self.signals.failed.emit(str(e) or type(e).__name__)
            else:
                self.signals.finished.emit(on_done, result)

        threading.Thread(target=work, daemon=True).start()

    def show_progress(self, text, value, maximum):
        self.status.setText(text)
        self.bar.show()
        self.bar.setRange(0, maximum)  # 0..0 shows a "busy" animation
        self.bar.setValue(value)

    def end_task(self):
        self.busy = False
        self.bar.hide()
        self.status.clear()
        self.refresh_packs()

    def task_finished(self, on_done, result):
        self.end_task()
        on_done(result)

    def task_failed(self, message):
        self.end_task()
        self.error(message)

    def error(self, message):
        QMessageBox.warning(self, "HexLauncher", message)

    # --- Accounts ---------------------------------------------------------------

    def load_accounts(self):
        self.account_box.blockSignals(True)
        self.account_box.clear()
        for a in accounts.load():
            self.account_box.addItem(f"{a['name']} ({a['type']})", a["id"])
        index = self.account_box.findData(self.settings["account"])
        self.account_box.setCurrentIndex(index if index >= 0 else min(0, self.account_box.count() - 1))
        self.account_box.blockSignals(False)
        self.refresh_buttons()

    def account_changed(self):
        self.save_settings(account=self.account_box.currentData() or "")

    def account_added(self, account):
        accounts.add(account)
        self.save_settings(account=account["id"])
        self.load_accounts()

    def add_offline(self):
        name, ok = QInputDialog.getText(self, "Offline account", "Player name:")
        if ok:
            try:
                self.account_added(accounts.offline(name.strip()))
            except accounts.LoginError as e:
                self.error(str(e))

    def add_microsoft(self):
        client_id = self.settings["client_id"]
        if not client_id:
            self.error("Microsoft login needs an Azure client ID: set it in Settings (the README explains how).\n\n"
                       "Offline accounts work without it.")
            return

        def ask_user(flow):
            cancelled = threading.Event()
            box = QMessageBox(QMessageBox.Icon.Information, "Microsoft login",
                              f"Open {flow['verification_uri']} and enter this code:\n\n{flow['user_code']}",
                              QMessageBox.StandardButton.Cancel, self)
            box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            box.rejected.connect(cancelled.set)
            box.open()
            QDesktopServices.openUrl(QUrl(flow["verification_uri"]))

            def wait(report):
                report("Waiting for the Microsoft login")
                try:
                    return accounts.finish_login(client_id, flow, cancelled)
                finally:
                    self.signals.finished.emit(lambda _: box.close(), None)

            self.run(wait, lambda account: account and self.account_added(account))

        self.run(lambda report: accounts.start_login(client_id), ask_user)

    def remove_account(self):
        accounts.remove(self.account_box.currentData())
        self.load_accounts()
        self.account_changed()

    # --- Packs --------------------------------------------------------------------

    def reload(self):
        """Load the catalog and look for updates."""
        def task(report):
            report("Checking for updates")
            problems = []
            try:
                catalog = packs.load_catalog()
            except Exception as e:
                catalog = []
                problems.append(f"Catalog: {e}")
            known = {p["id"] for p in catalog}
            catalog += [p for p in packs.installed_packs() if p["id"] not in known]

            def check(pack):
                try:
                    return packs.latest(pack)
                except Exception as e:
                    problems.append(f"{pack['name']}: {e}")

            with ThreadPoolExecutor(8) as pool:
                found = dict(zip((p["id"] for p in catalog), pool.map(check, catalog)))
            return catalog, {k: v for k, v in found.items() if v}, problems

        def done(result):
            catalog, self.latest, problems = result
            self.pack_list.clear()
            for pack in catalog:
                item = QListWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, pack)
                self.pack_list.addItem(item)
            if self.pack_list.count():
                self.pack_list.setCurrentRow(0)
            self.refresh_packs()
            self.status.setText("Could not check: " + "; ".join(problems) if problems else "")
            self.status.setToolTip("\n".join(problems))

        self.run(task, done)

    def refresh_packs(self):
        for i in range(self.pack_list.count()):
            item = self.pack_list.item(i)
            pack = item.data(Qt.ItemDataRole.UserRole)
            state, new = packs.installed(pack["id"]), self.latest.get(pack["id"])
            if not state:
                status = "not installed"
            elif new and new["version"] != state["version"]:
                status = f"{state['label']}, update available {new['label']}".strip()
            else:
                status = f"{state['label']}, installed"
            item.setText(f"{pack['name']}  [{status}]\n{pack.get('description', '')}")
        self.refresh_buttons()

    def selected(self) -> list[dict]:
        return [i.data(Qt.ItemDataRole.UserRole) for i in self.pack_list.selectedItems()]

    def refresh_buttons(self):
        idle = not self.busy and not self.process
        count = len(self.pack_list.selectedItems())
        has_account = self.account_box.currentIndex() >= 0
        for button in (self.offline_button, self.microsoft_button, self.refresh_button, self.settings_button):
            button.setEnabled(idle)
        self.account_box.setEnabled(idle)
        self.remove_button.setEnabled(idle and has_account)
        self.install_button.setEnabled(idle and count > 0)
        self.folder_button.setEnabled(count == 1 and packs.instance_dir(self.selected()[0]["id"]).is_dir())
        self.logs_button.setEnabled(idle and count == 1 and packs.installed(self.selected()[0]["id"]) is not None)
        self.play_button.setText("Stop" if self.process else "Play")
        self.play_button.setEnabled(bool(self.process) or (idle and count == 1 and has_account))

    def install_selected(self):
        selection = self.selected()

        def task(report):
            for pack in selection:
                new = self.latest[pack["id"]] = packs.latest(pack)
                state = packs.installed(pack["id"])
                if not state or state["version"] != new["version"]:
                    packs.install(pack, new, report)

        self.run(task, lambda _: self.status.setText("Everything is up to date"))

    def open_folder(self):
        folder = packs.instance_dir(self.selected()[0]["id"])
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def share_log(self, kind):
        pack = self.selected()[0]
        folder = packs.instance_dir(pack["id"])
        if kind == "crash":
            path = logs.latest_crash_report(folder)
            if not path:
                self.error(f"No crash report found for {pack['name']}.")
                return
        else:
            path = logs.latest_log(folder)
            if not path.is_file():
                self.error(f"No latest.log found for {pack['name']}. Play it once first.")
                return
        name = path.name

        def task(report):
            report(f"Sharing {name} on mclo.gs")
            return logs.upload(path.read_text("utf-8", errors="replace"))

        def done(url):
            QApplication.clipboard().setText(url)
            box = QMessageBox(QMessageBox.Icon.Information, "mclo.gs",
                              f"{name} shared, link copied to clipboard:\n\n{url}", parent=self)
            box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            box.open()

        self.run(task, done)

    # --- Playing --------------------------------------------------------------------

    def play_or_stop(self):
        if self.process:
            self.process.terminate()
            return
        pack = self.selected()[0]
        account = next(a for a in accounts.load() if a["id"] == self.account_box.currentData())
        settings = dict(self.settings)

        def task(report):
            report("Preparing")
            state = packs.installed(pack["id"])
            if not state or settings["auto_update"]:
                try:
                    new = self.latest[pack["id"]] = packs.latest(pack)
                    if not state or state["version"] != new["version"]:
                        packs.install(pack, new, report)
                except requests.RequestException:
                    if not state:
                        raise
                    # No internet: play the installed version.
            return game.start(pack["id"], accounts.ready(account, settings["client_id"]), settings["memory_gb"])

        self.run(task, self.game_started)

    def game_started(self, process):
        self.process = process
        self.console.clear()
        self.output.clear()
        self.output_timer.start()
        self.status.setText("Minecraft is running")
        self.refresh_buttons()

        def read():
            for line in game.read_output(process.stdout):
                self.output.append(line)
            self.signals.game_ended.emit(process.wait())

        threading.Thread(target=read, daemon=True).start()

    def flush_output(self):
        lines = [self.output.popleft() for _ in range(len(self.output))]
        if lines:
            self.console.appendPlainText("\n".join(lines))

    def game_ended(self, code):
        self.process = None
        self.output_timer.stop()
        self.flush_output()
        self.status.setText("Minecraft closed" if code == 0 else
                            f"Minecraft stopped with code {code}. Tick \"Show console\" to see why.")
        self.refresh_buttons()

    def toggle_console(self, visible):
        self.console.setVisible(visible)
        self.save_settings(show_console=visible)

    # --- Settings -----------------------------------------------------------------------

    def save_settings(self, **changes):
        self.settings.update(changes)
        write_json(SETTINGS, self.settings)

    def edit_settings(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Settings")
        dialog.setMinimumWidth(520)
        memory = QSpinBox(minimum=1, maximum=64, value=self.settings["memory_gb"], suffix=" GB")
        auto_update = QCheckBox("Update packs before playing", checked=self.settings["auto_update"])
        client_id = QLineEdit(self.settings["client_id"], placeholderText="Only for Microsoft accounts")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form = QFormLayout(dialog)
        form.addRow("Memory", memory)
        form.addRow("Updates", auto_update)
        form.addRow("Azure client ID", client_id)
        form.addRow(buttons)
        if dialog.exec():
            self.save_settings(memory_gb=memory.value(), auto_update=auto_update.isChecked(),
                               client_id=client_id.text().strip())
            self.reload()


def row(*widgets) -> QHBoxLayout:
    """A horizontal layout. None is a stretch, (widget, n) sets a stretch factor."""
    layout = QHBoxLayout()
    for w in widgets:
        if w is None:
            layout.addStretch()
        elif isinstance(w, tuple):
            layout.addWidget(*w)
        else:
            layout.addWidget(w)
    return layout
