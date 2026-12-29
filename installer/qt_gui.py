"""PySide6 front end for the existing installer worker and SSH session."""
import queue
import re
import sys
import threading
import webbrowser
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QIcon, QPalette
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QInputDialog,
    QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

import gui as worker
from support import last_endpoint, port_choice, remember_endpoint, tr, valid_host, version_key
import ssh_access
import updater

STYLE = """
QWidget { font-family: "Segoe UI"; font-size: 13px; color: #1b2940; }
QWidget#shell, QWidget#pages { background: #f3f6fa; }
QDialog { background: #ffffff; }
QFrame#sidebar { background: #121e32; }
QLabel#brand { font-size: 24px; font-weight: 700; color: #ffffff; }
QLabel#sidebarNote { font-size: 12px; color: #a4b4cd; }
QPushButton { background: #ffffff; border: 1px solid #d5deeb;
              border-radius: 8px; padding: 9px 14px; font-weight: 600; }
QPushButton:hover { background: #eaf1ff; border-color: #9fb9ef; }
QPushButton:focus, QLineEdit:focus { border: 2px solid #245dd4; }
QPushButton:disabled { background: #e4eaf3; color: #4b5c77; border-color: #e4eaf3; }
QPushButton#nav { color: #c3d0e4; background: transparent; border: 1px solid transparent;
                  text-align: left; padding: 11px 13px; }
QPushButton#nav:hover { color: white; background: #202f49; }
QPushButton#nav:checked { color: #f3f7ff; background: #283d60; }
QPushButton#nav:focus { border-color: #92b3ff; }
QPushButton#primary { background: #245dd4; border-color: #245dd4; color: white; padding: 11px 21px; }
QPushButton#primary:hover { background: #1c4cb5; }
QPushButton#primary:focus { background: #1c4cb5; border-color: #133781; }
QPushButton#primary:disabled { background: #dce5f7; border-color: #dce5f7; color: #405678; }
QFrame#card { background: #ffffff; border: 1px solid #dce4ef; border-radius: 12px; }
QLabel#title { font-size: 32px; font-weight: 700; }
QLabel#section { font-size: 19px; font-weight: 700; }
QLabel#value { font-size: 19px; font-weight: 650; }
QLabel#muted { color: #52647e; }
QLabel#badge { border-radius: 7px; padding: 5px 9px; font-size: 12px; font-weight: 650; }
QLabel#badge { background: #e8edf5; color: #465974; }
QLabel#badge[tone="active"] { background: #dce9ff; color: #214e9d; }
QLabel#badge[tone="ok"] { background: #dff3ea; color: #17684d; }
QProgressBar { background: #e7edf7; border: none; border-radius: 3px; }
QProgressBar::chunk { background: #245dd4; border-radius: 3px; }
QPlainTextEdit, QLineEdit {
    background: #f8faff; border: 1px solid #d5deeb; border-radius: 8px; padding: 7px 10px;
}
QPlainTextEdit { font-family: "Consolas"; }
"""


def label(text="", name="", wrap=False):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def card(parent_layout):
    frame = QFrame(objectName="card")
    parent_layout.addWidget(frame)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(17, 14, 17, 14)
    layout.setSpacing(7)
    return layout


class Installer(QWidget):
    def __init__(self, *, auto_update=True):
        super().__init__(objectName="shell")
        self.setWindowTitle("NBTxDrive " + worker.VERSION)
        self.resize(990, 720)
        self.setMinimumSize(820, 560)
        worker.events = queue.Queue()
        self.session = worker.SSHSession()
        self.busy = False
        self.checking_update = False
        self.candidate = None
        self.report = ""
        self.restart_pending = False
        self.actions = {}

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        sidebar = QFrame(objectName="sidebar")
        sidebar.setFixedWidth(205)
        root.addWidget(sidebar)
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(17, 24, 17, 18)
        nav.setSpacing(6)
        brand = QHBoxLayout()
        brand.setSpacing(8)
        emblem = self.windowIcon().pixmap(32, 32)
        if not emblem.isNull():
            mark = QLabel()
            mark.setPixmap(emblem)
            brand.addWidget(mark)
        brand.addWidget(label("NBTxDrive", "brand"))
        nav.addLayout(brand)
        nav.addWidget(label(tr("Installer ", "Установщик ") + worker.VERSION, "sidebarNote"))
        nav.addSpacing(23)
        self.nav = QButtonGroup(self)
        self.pages = QStackedWidget(objectName="pages")
        for index, name in enumerate((tr("Installation", "Установка"), tr("Diagnostics", "Диагностика"),
                                      tr("Settings", "Настройки"))):
            button = QPushButton(name, checkable=True, objectName="nav")
            button.setChecked(index == 0)
            self.nav.addButton(button, index)
            nav.addWidget(button)
        self.nav.idClicked.connect(self.pages.setCurrentIndex)
        nav.addStretch()
        root.addWidget(self.pages, 1)
        self.make_install_page()
        self.make_diagnostics_page()
        self.make_settings_page()
        self.clear_result()
        self.sync()

        self.timer = QTimer(self, interval=80)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        self.online = False
        if auto_update:
            QTimer.singleShot(250, self.check_updates)

    def page(self, title):
        scroll = QScrollArea(widgetResizable=True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        page = QWidget(objectName="pages")
        scroll.setWidget(page)
        self.pages.addWidget(scroll)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(label(title, "title"))
        top.addStretch()
        layout.addLayout(top)
        return layout, top

    def button(self, row, text, callback, *, key=None, primary=False):
        button = QPushButton(text)
        if primary:
            button.setObjectName("primary")
        button.clicked.connect(callback)
        row.addWidget(button)
        if key:
            self.actions[key] = button
        return button

    def field(self, layout, title, value="", placeholder="", secret=False):
        title_label = label(title)
        field = QLineEdit(value)
        field.setPlaceholderText(placeholder)
        if secret:
            field.setEchoMode(QLineEdit.EchoMode.Password)
        title_label.setBuddy(field)
        layout.addWidget(title_label)
        layout.addWidget(field)
        return field

    def make_install_page(self):
        layout, top = self.page(tr("Installation", "Установка"))
        self.update_shortcut = self.button(top, tr("Update installer", "Обновить установщик"), self.start_update)
        overview = card(layout)
        row = QHBoxLayout()
        row.addWidget(label(tr("Head unit", "Головное устройство"), "section"))
        row.addStretch()
        self.badge = label("", "badge")
        row.addWidget(self.badge)
        overview.addLayout(row)
        self.endpoint = label("", "muted", wrap=True)
        overview.addWidget(self.endpoint)
        self.password = self.field(overview, tr("SSH password", "Пароль SSH"), secret=True)
        self.password.returnPressed.connect(self.connect_action)
        row = QHBoxLayout()
        row.addStretch()
        self.button(row, tr("Open SSH…", "Открыть SSH…"), self.start_ssh_access, key="ssh-access")
        self.button(row, tr("Connect", "Подключиться"), self.connect_action, key="connect", primary=True)
        overview.addLayout(row)

        grid = QHBoxLayout()
        grid.setSpacing(10)
        layout.addLayout(grid)
        for key, title in (
            ("compatibility", tr("Compatibility", "Совместимость")),
            ("installed", tr("Version on NBT", "Версия на NBT")),
            ("drive", tr("xDrive status", "Состояние xDrive")),
        ):
            column = card(grid)
            column.addWidget(label(title, "muted"))
            value = label("—", "value", wrap=True)
            column.addWidget(value)
            setattr(self, key, value)

        work = card(layout)
        self.phase = label("", "section", wrap=True)
        self.detail = label("", "muted", wrap=True)
        self.etch = label("", "muted", wrap=True)
        work.addWidget(self.phase)
        work.addWidget(self.detail)
        work.addWidget(self.etch)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName(tr("Installation progress", "Прогресс установки"))
        self.progress.hide()
        work.addWidget(self.progress)
        row = QHBoxLayout()
        self.button(row, tr("Uninstall", "Удалить"), lambda: self.start("uninstall"), key="uninstall")
        row.addStretch()
        self.button(row, tr("Restart NBT", "Перезапустить NBT"), lambda: self.start("reboot"), key="reboot")
        self.button(row, tr("Install / Update", "Установить / обновить"), lambda: self.start("install"),
                    key="install", primary=True)
        work.addLayout(row)
        layout.addStretch()

    def make_diagnostics_page(self):
        layout, _ = self.page(tr("Diagnostics", "Диагностика"))
        diagnostics = card(layout)
        diagnostics.addWidget(label(tr("Vehicle data", "Данные автомобиля"), "section"))
        self.ecus = label("—", "muted", wrap=True)
        diagnostics.addWidget(self.ecus)
        self.connection_detail = label("", "muted", wrap=True)
        diagnostics.addWidget(self.connection_detail)
        row = QHBoxLayout()
        self.button(row, tr("Save NBT logs", "Сохранить логи с NBT"), lambda: self.start("logs"),
                    key="logs", primary=True)
        self.button(row, tr("Check again", "Проверить ещё раз"), lambda: self.start("check"), key="check")
        self.button(row, tr("Verify files", "Проверить файлы"), lambda: self.start("verify"), key="verify")
        diagnostics.addLayout(row)
        self.button(diagnostics, tr("Request compatibility", "Запросить совместимость"),
                    lambda: webbrowser.open_new_tab(self.report) if self.report else None, key="report")

        journal = card(layout)
        journal.addWidget(label(tr("Installer journal", "Журнал установщика"), "section"))
        self.journal = QPlainTextEdit(readOnly=True)
        self.journal.setAccessibleName(tr("Installer journal", "Журнал установщика"))
        self.journal.setMinimumHeight(155)
        journal.addWidget(self.journal)
        row = QHBoxLayout()
        row.addStretch()
        self.button(row, tr("Copy", "Скопировать"), lambda: QApplication.clipboard().setText(self.journal.toPlainText()))
        self.button(row, tr("Save installer journal", "Сохранить журнал установщика"),
                    lambda: self.save_log(self.session.export("unknown", "(offline installer history)")), key="installer-log")
        journal.addLayout(row)

    def make_settings_page(self):
        layout, _ = self.page(tr("Settings", "Настройки"))
        settings = card(layout)
        remembered_host, remembered_port = last_endpoint()
        self.host = self.field(settings, tr("NBT address", "Адрес NBT"), remembered_host)
        self.username = self.field(settings, tr("SSH username", "Имя пользователя SSH"), "root", "root")
        self.port = self.field(settings, tr("SSH port", "Порт SSH"),
                               str(remembered_port) if remembered_port else "", tr("Auto", "Авто"))
        settings.addWidget(label(tr("Leave empty to try ports 22 and 31 automatically.",
                                    "Оставьте поле пустым для автоматической проверки портов 22 и 31."), "muted", True))
        for field in (self.host, self.username, self.password, self.port):
            field.textChanged.connect(self.endpoint_changed)
        settings = card(layout)
        settings.addWidget(label(tr("Installer updates", "Обновления установщика"), "section"))
        self.update_status = label(tr("Version ", "Версия ") + worker.VERSION, "muted", True)
        settings.addWidget(self.update_status)
        row = QHBoxLayout()
        row.addStretch()
        self.check_update_button = self.button(row, tr("Check for updates", "Проверить обновления"), self.check_updates)
        self.update_button = self.button(row, tr("Update installer", "Обновить установщик"), self.start_update)
        settings.addLayout(row)
        layout.addStretch()

    def clear_result(self):
        for widget in (self.compatibility, self.installed, self.drive, self.ecus):
            widget.setText("—")
        self.report = ""
        self.progress.hide()
        self.etch.clear()
        self.detail.clear()
        self.connection_detail.clear()
        self.phase.setText(tr("Connect to NBT", "Подключитесь к NBT"))

    def endpoint_changed(self):
        self.session.close()
        self.restart_pending = False
        self.clear_result()
        self.sync()

    def sync(self):
        port = self.session.connected_port()
        connected = port is not None
        states = worker.controls_state(connected, self.busy, bool(self.session.history), bool(self.report))
        # A vehicle snapshot and a local installer journal are separate actions.
        states["logs"] = connected and not self.busy
        for key, button in self.actions.items():
            button.setEnabled(states[key])
        self.actions["reboot"].setText(tr("Restart NBT to apply", "Перезапустить NBT для применения")
                                       if self.restart_pending else tr("Restart NBT", "Перезапустить NBT"))
        self.actions["connect"].setText(tr("Disconnect", "Отключиться") if connected else tr("Connect", "Подключиться"))
        self.actions["install"].setText(tr("Install / Update", "Установить / обновить"))
        if self.installed.text().startswith("v") and version_key(self.installed.text()) < version_key(worker.VERSION):
            self.actions["install"].setText(tr("Update to ", "Обновить до ") + worker.VERSION)
        endpoint_port = str(port or self.port.text().strip() or tr("Auto", "Авто"))
        self.endpoint.setText(f"{self.host.text()}  ·  SSH {endpoint_port}")
        status = tr("Connected", "Подключено") if connected else tr("Disconnected", "Нет подключения")
        if self.busy:
            status = tr("Working", "Выполняется")
        self.badge.setText(status)
        tone = "active" if self.busy else "ok" if connected else "idle"
        if self.badge.property("tone") != tone:
            self.badge.setProperty("tone", tone)
            self.badge.style().unpolish(self.badge)
            self.badge.style().polish(self.badge)
        for field in (self.host, self.username, self.port, self.password):
            field.setEnabled(not self.busy)
        can_update = self.candidate is not None
        self.update_shortcut.setVisible(can_update)
        self.update_button.setVisible(can_update)
        self.update_shortcut.setEnabled(can_update and not self.busy and not self.checking_update)
        self.update_button.setEnabled(self.update_shortcut.isEnabled())
        self.check_update_button.setEnabled(not self.busy and not self.checking_update)

    def connect_action(self):
        if self.session.connected_port():
            if not self.busy:
                self.session.close()
                self.restart_pending = False
                self.clear_result()
                self.sync()
        else:
            self.start("connect")

    def confirm(self, title, message):
        return QMessageBox.question(self, title, message,
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                    QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def typed_confirm(self, title, message, phrase):
        value, ok = QInputDialog.getText(self, title, message)
        return ok and value == phrase

    def offer_restart(self, text):
        title, _, question = text.partition("\n\n")
        dialog = QMessageBox(QMessageBox.Icon.Information, "NBTxDrive", title, parent=self)
        dialog.setInformativeText(question)
        now = dialog.addButton(tr("Restart NBT", "Перезапустить NBT"), QMessageBox.ButtonRole.AcceptRole)
        later = dialog.addButton(tr("Later", "Позже"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(later)
        dialog.setEscapeButton(later)
        dialog.exec()
        return dialog.clickedButton() is now

    def start(self, action):
        if self.busy or (action != "connect" and not self.session.connected_port()):
            return
        host = self.host.text().strip()
        if not valid_host(host):
            QMessageBox.warning(self, "NBTxDrive", tr("Enter a valid NBT address.", "Укажите корректный адрес NBT."))
            return
        try:
            choice = port_choice(self.port.text() or "Auto")
        except ValueError:
            QMessageBox.warning(self, "SSH", tr("Enter a port from 1 to 65535.", "Укажите порт от 1 до 65535."))
            return
        password = self.password.text()
        if not password:
            self.password.setFocus()
            QMessageBox.warning(self, "SSH", tr("Enter the SSH password.", "Введите пароль SSH."))
            return
        if action == "uninstall" and not self.typed_confirm(
            tr("Uninstall", "Удаление"),
            tr("Restore xDrive ON first. Type UNINSTALL to continue.", "Сначала верните xDrive ON. Для удаления введите UNINSTALL."),
            "UNINSTALL",
        ):
            return
        if action == "reboot" and not self.confirm(
            tr("Restart NBT", "Перезапуск NBT"),
            tr("Restart iDrive now? The SSH connection will close.", "Перезапустить iDrive? Соединение SSH прервётся."),
        ):
            return
        if action == "connect":
            self.clear_result()
            username = self.username.text().strip() or "root"
            if self.session.username != username:
                self.session.close()
                self.session = worker.SSHSession(username)
        self.progress.setVisible(action == "install")
        self.progress.setValue(0)
        self.phase.setText(tr("Working…", "Выполняется…"))
        self.launch_job(worker.work, action, host, password, choice, self.session)

    def launch_job(self, target, *args):
        self.busy = True
        self.sync()
        threading.Thread(target=target, args=args, daemon=True).start()

    def start_ssh_access(self):
        if self.busy or self.session.connected_port():
            return
        try:
            host = ssh_access.link_local(self.host.text().strip())
            provider = ssh_access.bundled_provider(host, ssh_access.default_local_ip(host))
        except ssh_access.AccessError as error:
            QMessageBox.warning(self, "SSH", ssh_access.display_error(error))
            return
        self.phase.setText(tr("Checking SSH access…", "Проверяем доступ SSH…"))
        self.launch_job(worker.access_work, provider)

    def check_updates(self):
        if self.busy or self.checking_update:
            return
        self.checking_update = True
        self.candidate = None
        self.update_status.setText(tr("Checking for updates…", "Проверяем обновления…"))
        self.sync()
        threading.Thread(target=worker.fetch_update, daemon=True).start()

    def start_update(self):
        candidate = self.candidate
        if self.busy or self.checking_update or candidate is None:
            return
        if self.confirm(tr("Update installer", "Обновление установщика"),
                        tr(f"Download and launch {candidate.tag}? This copy will be kept.",
                           f"Скачать и запустить {candidate.tag}? Текущая копия сохранится.")):
            self.update_status.setText(tr("Downloading and verifying…", "Скачиваем и проверяем…"))
            self.launch_job(worker.download_update, candidate)

    def save_log(self, text):
        path, _ = QFileDialog.getSaveFileName(self, tr("Save log", "Сохранить лог"), worker.log_filename(), "Log (*.log)")
        if not path:
            return
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as error:
            QMessageBox.warning(self, "NBTxDrive", str(error))
        else:
            self.journal.appendPlainText(tr("Log saved.", "Лог сохранён."))

    def identify(self, text):
        result = worker.compatibility_result(text)
        self.compatibility.setText(result or tr("Check failed", "Ошибка проверки"))
        self.drive.setText(worker.drive_state(text))
        self.connection_detail.setText(worker.connection_detail(text))
        self.report = worker.report_url(text) if result else ""
        ids = re.findall(r"^XDRIVE (DSC|LMV|EGS|EME|DDE) ([0-9A-Fa-f]{6})$", text, re.MULTILINE)
        self.ecus.setText("   ·   ".join(f"{ecu} {value}" for ecu, value in ids) or "—")
        etch = re.findall(r"^ETCH_SELECTED (214|6[0-9]{2})$", text, re.MULTILINE)
        if "ETCH_UNKNOWN" in text.splitlines():
            self.etch.setText(tr("Plugin ID check incomplete", "Проверка ID плагина не завершена"))
        elif etch:
            self.etch.setText(tr("Plugin ID ", "ID плагина ") + etch[-1])
        else:
            self.etch.clear()

    def poll(self):
        self.timer.stop()
        try:
            while True:
                kind, *args = worker.events.get_nowait()
                self.handle(kind, *args)
        except queue.Empty:
            pass
        finally:
            if self.isVisible():
                connected = self.session.connected_port() is not None
                if self.online and not connected and not self.busy:
                    self.clear_result()
                if connected or not self.busy:
                    self.online = connected
                self.sync()
                self.timer.start()

    def handle(self, kind, *args):
        if kind == "log":
            self.journal.appendPlainText(args[0].rstrip())
        elif kind == "phase":
            self.phase.setText(args[0])
            if args[0] == tr("SSH connection restored.", "Связь по SSH восстановлена."):
                self.restart_pending = False
        elif kind == "progress":
            value, title = worker.STEPS.get(args[0], (0, ""))
            self.progress.setValue(value)
            if args[0] in ("cancel", "complete", "unchanged"):
                self.progress.hide()
            self.phase.setText(title)
            if args[0] == "unchanged":
                self.detail.setText(tr("The installed files are already up to date.",
                                       "Установленные файлы уже актуальны."))
        elif kind == "endpoint":
            if not remember_endpoint(*args):
                self.journal.appendPlainText(tr("Could not save address and port.", "Не удалось сохранить адрес и порт."))
        elif kind == "installed":
            self.installed.setText(args[0])
        elif kind == "identification":
            self.identify(args[0])
        elif kind == "connection-detail":
            self.connection_detail.setText(args[0])
            self.detail.setText(args[0])
        elif kind == "save":
            self.save_log(args[0])
        elif kind in ("confirm", "replace", "restart", "ssh-enable"):
            text, event, answer = args
            try:
                if kind == "confirm":
                    choice = self.typed_confirm(tr("Diagnostic only", "Только диагностика"), text, "I CONFIRM")
                elif kind == "restart":
                    self.restart_pending = True
                    choice = self.offer_restart(text)
                else:
                    choice = self.confirm("NBTxDrive", text)
                answer.append(choice)
            finally:
                if not answer:
                    answer.append(False)
                event.set()
        elif kind == "ssh-access-result":
            success, message = args
            self.busy = False
            self.phase.setText(message)
            self.journal.appendPlainText(message)
            if success:
                self.port.clear()
                if self.password.text():
                    self.start("connect")
                else:
                    self.password.setFocus()
        elif kind == "update":
            candidate, error = args
            self.checking_update = False
            if error or candidate is None:
                self.update_status.setText(tr("Could not check updates", "Не удалось проверить обновления"))
                if error:
                    self.journal.appendPlainText(error)
            elif version_key(candidate.tag) > version_key(worker.VERSION):
                self.candidate = candidate if candidate.usable else None
                self.update_status.setText(tr("Latest release ", "Последний релиз ") + candidate.tag)
                if not candidate.usable:
                    self.update_status.setText(tr("No verified package for this platform.",
                                                  "Для этой платформы нет проверенного пакета."))
            else:
                self.update_status.setText(tr("No newer installer available.", "Более новой версии установщика нет."))
        elif kind == "update-ready":
            path, error = args
            self.busy = False
            if not error:
                try:
                    self.session.close()
                    updater.launch_update(path)
                except Exception:
                    error = tr("Could not open the new copy.", "Не удалось запустить новую копию.")
                else:
                    self.close()
                    return
            self.update_status.setText(error)
            self.journal.appendPlainText(error)
        elif kind == "done":
            self.busy = False
            if not self.progress.isHidden() and self.progress.value() < 100:
                self.progress.hide()
                self.phase.setText(tr("Installation incomplete. See journal.", "Установка не завершена. См. журнал."))
            elif self.phase.text() == tr("Working…", "Выполняется…"):
                self.phase.setText(tr("Ready", "Готово") if self.session.connected_port() else
                                   tr("Connect to NBT", "Подключитесь к NBT"))
            if not self.session.connected_port():
                self.installed.setText("—")
                self.report = ""

    def closeEvent(self, event):
        if self.busy:
            QMessageBox.information(self, "NBTxDrive",
                                    tr("Wait for the current operation to finish.", "Дождитесь завершения операции."))
            event.ignore()
            return
        self.timer.stop()
        self.session.close()
        super().closeEvent(event)


def configure_appearance(app):
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyle("Fusion")
    palette = app.style().standardPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#1b2940"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#f8faff"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1b2940"))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(worker.ROOT / "nbtxdrive.ico")))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    configure_appearance(app)
    self_test = "--self-test" in sys.argv
    installer = Installer(auto_update=not self_test and "--no-auto-update" not in sys.argv)
    if self_test:
        worker.installer_self_test()
        assert installer.pages.count() == 3 and not installer.actions["logs"].isEnabled()
        assert not app.windowIcon().pixmap(16, 16).isNull()
        sys.exit(0)
    installer.show()
    sys.exit(app.exec())
