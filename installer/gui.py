from contextlib import ExitStack
from support import detect_ssh, last_endpoint, remember_endpoint, port_choice, plugin_problem
import hashlib
import os
import io
import queue
import re
import webbrowser
from urllib.parse import urlencode
import shlex
import sys
import tarfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from zipfile import ZipFile

import paramiko

from support import (DEFAULT_SSH_PORT, HostChanged, HostStoreError, diagnosis, display_reply,
                     installed_version, latest_release, tr, update_error, version_key)

ROOT = Path(__file__).resolve().parent


VERSION = (ROOT / "version.txt").read_text(encoding="ascii").strip()


def report_url(output):
    fields = {"template": "compatibility.yml", "installer_version": VERSION}
    for ecu in ("DSC", "LMV", "EGS"):
        matches = re.findall(rf"^XDRIVE {ecu} ([0-9A-Fa-f]{{6}})$", output, re.MULTILINE)
        fields[ecu.lower()] = matches[0].upper() if len(matches) == 1 else "Unknown"
    return "https://github.com/SFGtoha/NBTxDrive/issues/new?" + urlencode(fields)


def request_compatibility():
    if not webbrowser.open_new_tab(report_link.get()):
        messagebox.showerror(tr("Request compatibility", "Запрос совместимости"), tr("Could not open the browser.", "Не удалось открыть браузер."), parent=window)


def payload():
    buf = io.BytesIO()
    with ZipFile(ROOT / "payload.zip") as source, tarfile.open(fileobj=buf, mode="w") as archive:
        for name in source.namelist():
            data = source.read(name)
            item = tarfile.TarInfo(name)
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))
        helper = (ROOT / "nbt_compare").read_bytes()
        item = tarfile.TarInfo("nbt_compare")
        item.size = len(helper)
        archive.addfile(item, io.BytesIO(helper))
    return buf.getvalue()


class TrustHost(paramiko.MissingHostKeyPolicy):
    """Trust on first use, pinned per Windows user and NBT address."""
    def __init__(self, directory=None):
        self.directory = directory or Path(os.environ["LOCALAPPDATA"]) / "NBTxDrive" / "hosts"

    def missing_host_key(self, client, hostname, key):
        digest = hashlib.sha256(key.asbytes()).hexdigest()
        path = self.directory / hashlib.sha256(hostname.lower().encode()).hexdigest()
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            try:
                with path.open("x", encoding="ascii") as output:
                    output.write(digest)
            except FileExistsError:
                if path.read_bytes() != digest.encode("ascii"):
                    raise HostChanged()
        except OSError as error:
            raise HostStoreError() from error


def log_header(plugin):
    from datetime import datetime, timezone
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return f"NBTxDrive installer={VERSION} plugin_on_disk={plugin} exported_utc={stamp}\n"


def remote(client, action, expected=""):
    script = (ROOT / "remote.sh").read_text(encoding="ascii")
    with client.get_transport().open_session(timeout=15) as channel:
        channel.settimeout(90 if action == "logs" else 45)
        channel.set_combine_stderr(True)
        command = f"sh -c {shlex.quote(script)} nbt-xdrive {action}"
        if action in ("update", "update-confirmed"):
            command += " " + shlex.quote(expected)
        channel.exec_command(command)
        if action in ("check", "verify", "install", "install-confirmed", "update", "update-confirmed"):
            channel.sendall(payload())
        elif action == "logs":
            with ZipFile(ROOT / "payload.zip") as source:
                channel.sendall(source.read("NbtXDrive/nbt_xdrive_check"))
        elif action == "reboot":
            channel.sendall((ROOT / "reboot" / "nbt_reset").read_bytes())
        channel.shutdown_write()
        with channel.makefile("rb") as stream:
            text = stream.read().decode("utf-8", "replace")
        return channel.recv_exit_status(), text


def ask(kind, text):
    event, answer = threading.Event(), []
    events.put((kind, text, event, answer))
    event.wait()
    return answer[0]


def fetch_update():
    try:
        events.put(("update", latest_release(), None))
    except Exception as error:
        events.put(("update", None, update_error(error)))


def check_update():
    update_button.configure(state="disabled")
    release_button.pack_forget()
    release_tag.set("")
    latest.set(tr("Checking GitHub…", "Проверка GitHub…"))
    threading.Thread(target=fetch_update, daemon=True).start()


def show_update(tag, error):
    update_button.configure(state="normal")
    if error or not tag:
        latest.set(tr("GitHub unavailable", "Нет данных GitHub"))
        log(error or tr("No Windows releases found.", "Релизы для Windows не найдены."))
        return
    release_tag.set(tag)
    latest.set(f"GitHub  {tag}")
    if version_key(tag) > version_key(VERSION):
        log(tr("New installer available: ", "Доступен новый установщик: ") + tag)
    elif tag == VERSION:
        log(tr("The installer is up to date.", "У вас последняя версия установщика."))
    else:
        log(tr("This installer is newer than the published release.", "Этот установщик новее опубликованного релиза."))
    release_button.configure(command=lambda: webbrowser.open_new_tab(
        "https://github.com/SFGtoha/NBTxDrive/releases/tag/" + tag))
    release_button.pack(side="right", padx=6)
    compare_plugin()


def compare_plugin():
    tag = release_tag.get()
    if installed.get().startswith("v") and tag:
        if version_key(installed.get()) < version_key(tag):
            log(tr("A newer plugin is available: ", "Доступно обновление плагина: ") + tag)


def work(action, host, password, port=DEFAULT_SSH_PORT):
    stage = "connect"
    try:
        with ExitStack() as stack, paramiko.SSHClient() as client:
            client.set_missing_host_key_policy(TrustHost())
            sock = None
            if port is None:
                port, sock = detect_ssh(host)
                stack.callback(sock.close)
            client.connect(host, port=port, sock=sock, username="root", password=password, look_for_keys=False,
                           allow_agent=False, timeout=10, banner_timeout=15, auth_timeout=15)
            stage = "remote"
            events.put(("endpoint", host, port))
            events.put(("log", tr(f"SSH port {port}. Login successful.", f"SSH, порт {port}. Вход выполнен.")))
            operation, expected = action, ""
            if action == "logs":
                version_rc, version_text = remote(client, "version")
                plugin = installed_version(version_text) if not version_rc else "unknown"
            if action in ("connection", "check", "verify", "install"):
                code, text = remote(client, "version")
                if code:
                    raise RuntimeError(f"version: {code}")
                current = installed_version(text)
                events.put(("installed", current))
                problem = plugin_problem(text.strip())
                if problem:
                    events.put(("log", problem))
                    if action == "install":
                        events.put(("log", tr("Installation did not start.", "Установка не началась.")))
                        return
                elif action == "connection":
                    events.put(("log", tr("Plugins directory accessible.", "Каталог Plugins доступен.")))
                if action == "install" and text.strip() != "ABSENT":
                    if current.startswith("v") and version_key(current) > version_key(VERSION):
                        events.put(("log", tr("A newer version is installed. Downgrade blocked.",
                                               "Установлена более новая версия. Понижение заблокировано.")))
                        return
                    question = tr("Restore xDrive ON and verify the status first. Replace the installed files if they differ?",
                                  "Сначала верните xDrive ON и проверьте статус. Заменить установленные файлы, если они отличаются?")
                    if not ask("replace", f"{current} → {VERSION}\n\n{question}"):
                        events.put(("log", tr("Update cancelled.", "Обновление отменено.")))
                        return
                    operation = "update"
                    expected = current if current.startswith("v") else ""
                if action == "connection":
                    return
            code, text = remote(client, operation, expected)
            if action == "logs":
                text = log_header(plugin) + text
            if action in ("install", "check"):
                events.put(("identification", text))
            if action == "install" and code == 3:
                events.put(("log", display_reply(text)))
                if not ask("confirm", tr("Diagnostic only. Switching is blocked. Type I CONFIRM to install for diagnostics, or cancel.",
                                         "Только диагностика. Переключение заблокировано. Для установки введите I CONFIRM или отмените действие.")):
                    events.put(("log", tr("Installation cancelled.", "Установка отменена.")))
                    return
                code, text = remote(client, operation + "-confirmed", expected)
                events.put(("identification", text))
            if text:
                events.put(("log", text if action == "logs" else display_reply(text)))
            if code or not text:
                events.put(("log", tr("NBT exit code: ", "Код завершения NBT: ") + str(code)))
            if code == 0 and action in ("install", "uninstall"):
                events.put(("installed", VERSION if action == "install" else installed_version("ABSENT")))
            if action == "logs" and code == 0:
                events.put(("save", text))
    except Exception as error:
        events.put(("log", diagnosis(error, stage, port or "22/31")))
        if not isinstance(error, (HostChanged, HostStoreError)):
            detail = str(error)
            if password:
                detail = detail.replace(password, "***")
            events.put(("log", f"{type(error).__name__}: {detail}"))
    finally:
        events.put(("done",))


def log(text):
    output.configure(state="normal")
    output.insert("end", text.rstrip() + "\n")
    output.see("end")
    output.configure(state="disabled")


def clear_result(*_):
    report_link.set("")
    installed.set("—")
    status.set(tr("Run Check compatibility first.", "Проверьте совместимость."))
    report_button.configure(state="disabled")


def start(action):
    if action == "reboot" and not messagebox.askyesno(
            tr("Reboot head unit", "Перезапуск NBT"), tr("Restart iDrive now? The SSH connection will close.", "Перезапустить iDrive? Соединение SSH прервётся."), parent=window):
        return
    if action == "uninstall":
        value = simpledialog.askstring(tr("Uninstall", "Удаление"), tr("Restore xDrive ON first. Type UNINSTALL to continue.", "Сначала верните xDrive ON. Для удаления введите UNINSTALL."), parent=window)
        if value != "UNINSTALL":
            return
    address = host.get().strip()
    if not address:
        messagebox.showerror(tr("NBT address", "Адрес NBT"), tr("Enter the NBT address.", "Укажите адрес NBT."), parent=window)
        return
    try:
        port = port_choice(ssh_port.get())
    except ValueError:
        messagebox.showerror(tr("SSH port", "Порт SSH"),
                             tr("Enter a port from 1 to 65535.", "Укажите порт от 1 до 65535."), parent=window)
        ssh_port.focus_set()
        return
    if not password.get():
        messagebox.showerror(tr("Root password", "Пароль root"),
                             tr("Enter the NBT root password.", "Введите пароль root от NBT."), parent=window)
        password.focus_set()
        return
    if action in ("connection", "check", "verify", "install", "uninstall"):
        clear_result()
    if action in ("check", "install"):
        status.set(tr("Checking…", "Проверка…"))
    password.configure(state="disabled")
    host.configure(state="disabled")
    ssh_port.configure(state="disabled")
    report_button.configure(state="disabled")
    for button in buttons:
        button.configure(state="disabled")
    label = port or "Auto (22/31)"
    endpoint = f"[{address}]:{label}" if ":" in address else f"{address}:{label}"
    log(tr("Connecting to ", "Подключение к ") + endpoint + "…")
    threading.Thread(target=work, args=(action, address, password.get(), port), daemon=True).start()


def poll():
    try:
        while True:
            kind, *args = events.get_nowait()
            if kind == "log":
                log(args[0])
            elif kind == "endpoint":
                if not remember_endpoint(*args):
                    log(tr("Could not save address and port.", "Не удалось сохранить адрес и порт."))
            elif kind == "update":
                show_update(*args)
            elif kind == "installed":
                installed.set(args[0])
                compare_plugin()
            elif kind == "save":
                path = filedialog.asksaveasfilename(parent=window, initialfile="NBTxDrive.log", defaultextension=".log")
                if path:
                    try:
                        Path(path).write_text(args[0], encoding="utf-8")
                        log(tr("Saved: ", "Сохранено: ") + path)
                    except OSError as error:
                        log(tr("Cannot save log: ", "Ошибка сохранения: ") + str(error))
            elif kind in ("confirm", "replace"):
                text, event, answer = args
                if kind == "replace":
                    answer.append(messagebox.askyesno(tr("Update or repair", "Обновление или восстановление"), text, default="no", parent=window))
                else:
                    answer.append(simpledialog.askstring(tr("Untested configuration", "Непроверенная конфигурация"), text, parent=window) == "I CONFIRM")
                event.set()
            elif kind == "identification":
                text = args[0]
                match = re.search(r"^XDRIVE STATUS (Verified|Diagnostic only|Identification failed)$",
                                  text, re.MULTILINE)
                if match:
                    status.set(tr(match[1], {"Verified": "Совместимость подтверждена",
                                             "Diagnostic only": "Только диагностика",
                                             "Identification failed": "Блоки не определены"}[match[1]]))
                    report_link.set(report_url(text))
                else:
                    clear_result()
                    status.set(tr("Check failed. See log.", "Ошибка проверки. См. журнал."))
            elif kind == "done":
                if status.get() == tr("Checking…", "Проверка…"):
                    status.set(tr("Check failed. See log.", "Ошибка проверки. См. журнал."))
                password.configure(state="normal")
                host.configure(state="normal")
                ssh_port.configure(state="normal")
                if report_link.get():
                    report_button.configure(state="normal")
                for button in buttons:
                    button.configure(state="normal")
    except queue.Empty:
        pass
    window.after(60, poll)


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        with tarfile.open(fileobj=io.BytesIO(payload())) as archive:
            assert len(archive.getnames()) == 8
            assert archive.extractfile("nbt_compare").read(4) == b"\x7fELF"
        assert (ROOT / "reboot" / "nbt_reset").read_bytes().startswith(b"\x7fELF")
        assert "install-confirmed" in (ROOT / "remote.sh").read_text(encoding="ascii")
        assert version_key(VERSION) > version_key("v0.0.0-beta")
        assert installed_version(ZipFile(ROOT / "payload.zip").read("NbtXDrive/NbtXDrive.xml").decode()) == VERSION
        sys.exit(0)

    events = queue.Queue()
    window = tk.Tk()
    window.title(tr("NBTxDrive Installer ", "Установщик NBTxDrive ") + VERSION)
    installed = tk.StringVar(value="—")
    release_tag = tk.StringVar()
    latest = tk.StringVar(value="GitHub  —")
    frame = ttk.Frame(window, padding=18)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="NBTxDrive", font=("Segoe UI", 22, "bold")).pack(anchor="w")
    versions = ttk.Frame(frame)
    versions.pack(fill="x", pady=(6, 0))
    ttk.Label(versions, text=tr("Installer  ", "Установщик  ") + VERSION).pack(side="left")
    ttk.Label(versions, text="NBT  ").pack(side="left", padx=(18, 0))
    ttk.Label(versions, textvariable=installed).pack(side="left")
    ttk.Label(versions, textvariable=latest).pack(side="left", padx=18)
    update_button = ttk.Button(versions, text=tr("Check for updates", "Проверить обновления"), command=check_update)
    update_button.pack(side="right")
    release_button = ttk.Button(versions, text=tr("Open release", "Открыть релиз"))
    fields = ttk.Frame(frame, padding=(0, 15))
    fields.pack(fill="x")
    fields.columnconfigure(1, weight=1)
    ttk.Label(fields, text=tr("NBT address", "Адрес NBT")).grid(row=0, column=0, sticky="w")
    ttk.Label(fields, text=tr("Root password", "Пароль root")).grid(row=1, column=0, sticky="w", pady=6)
    ttk.Label(fields, text=tr("SSH port", "Порт SSH")).grid(row=2, column=0, sticky="w")
    host = ttk.Entry(fields)
    saved_host, saved_port = last_endpoint()
    host.insert(0, saved_host)
    password = ttk.Entry(fields, show="•")
    port_var = tk.StringVar(value=str(saved_port))
    ssh_port = ttk.Combobox(fields, textvariable=port_var, values=("22", "31", tr("Auto", "Авто")), width=8)
    host.grid(row=0, column=1, sticky="ew", padx=(12, 0))
    password.grid(row=1, column=1, sticky="ew", padx=(12, 0))
    ssh_port.grid(row=2, column=1, sticky="w", padx=(12, 0))
    actions = ttk.Frame(frame)
    actions.pack(fill="x")
    buttons = []
    connection = ttk.Button(fields, text=tr("Test connection", "Проверить связь"), command=lambda: start("connection"))
    connection.grid(row=0, column=2, sticky="ew", padx=(10, 0))
    integrity = ttk.Button(fields, text=tr("Verify files", "Проверить файлы"), command=lambda: start("verify"))
    integrity.grid(row=1, column=2, sticky="ew", padx=(10, 0))
    buttons.extend((connection, integrity))
    for action, label in (("check", tr("Check compatibility", "Проверить совместимость")),
                          ("install", tr("Install / Update", "Установить / обновить")), ("uninstall", tr("Uninstall", "Удалить")),
                          ("logs", tr("Save logs", "Сохранить логи")), ("reboot", tr("Reboot HU", "Перезапустить NBT"))):
        button = ttk.Button(actions, text=label, command=lambda action=action: start(action))
        button.pack(side="left", padx=(0, 6))
        buttons.append(button)
    results = ttk.Frame(frame, padding=(0, 10, 0, 0))
    results.pack(fill="x")
    status = tk.StringVar()
    report_link = tk.StringVar()
    ttk.Label(results, textvariable=status, font=("Segoe UI", 10, "bold")).pack(side="left")
    report_button = ttk.Button(results, text=tr("Request compatibility", "Запросить совместимость"), command=request_compatibility)
    report_button.pack(side="right")
    address_var = tk.StringVar(value=host.get())
    host.configure(textvariable=address_var)
    address_var.trace_add("write", clear_result)
    port_var.trace_add("write", clear_result)
    clear_result()
    journal = ttk.Frame(frame)
    journal.pack(fill="both", expand=True, pady=(14, 0))
    scrollbar = ttk.Scrollbar(journal, orient="vertical")
    output = tk.Text(journal, height=10, wrap="word", state="disabled",
                     font=("Consolas", 10), yscrollcommand=scrollbar.set)
    scrollbar.configure(command=output.yview)
    scrollbar.pack(side="right", fill="y")
    output.pack(side="left", fill="both", expand=True)
    log(tr("Connect via ENET and enter the NBT root password. SSH must be enabled.",
           "Подключите ENET и введите пароль root от NBT. На NBT должен быть включён SSH."))
    window.update_idletasks()
    window.minsize(max(window.winfo_reqwidth(), int(window.winfo_fpixels("8.5i"))), window.winfo_reqheight())
    window.after(60, poll)
    window.mainloop()
