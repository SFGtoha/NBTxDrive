from contextlib import ExitStack, contextmanager
from support import detect_ssh, last_endpoint, remember_endpoint, port_choice, plugin_problem
import hashlib
from collections import deque
import time
import socket
from datetime import datetime, timezone
from support import app_data, drive_state, gearbox_label, connection_detail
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
import updater
import ssh_access

from support import (DEFAULT_SSH_PORT, HostChanged, HostStoreError, auth_timed_out, banner_failed, diagnosis, display_reply,
                     installed_version, tr, update_error, version_key)

ROOT = Path(__file__).resolve().parent


VERSION = (ROOT / "version.txt").read_text(encoding="ascii").strip()
SSH_LOGIN_TIMEOUT = 30
SSH_RECOVERY_TIMEOUT = 150


def time_limit(seconds, deadline):
    if deadline is None:
        return seconds
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("SSH recovery deadline exceeded")
    return min(seconds, remaining)


def open_peer(peer, timeout):
    family, address = peer
    with ExitStack() as stack:
        sock = socket.socket(family, socket.SOCK_STREAM)
        stack.callback(sock.close)
        sock.settimeout(timeout)
        sock.connect(address)
        stack.pop_all()
        return sock


class LoginTransport(paramiko.Transport):
    def __init__(self, sock, deadline, phase, **kwargs):
        super().__init__(sock, **kwargs)
        self.deadline = deadline
        self.phase = phase

    def start_client(self, event=None, timeout=None):
        # SSHClient otherwise uses the TCP timeout for negotiation as well.
        self.phase("handshake")
        wait = time_limit(self.banner_timeout, self.deadline)
        self.banner_timeout = self.handshake_timeout = wait
        return super().start_client(event=event, timeout=wait)

    def auth_password(self, username, password, event=None, fallback=True):
        self.phase("auth")
        self.auth_timeout = time_limit(self.auth_timeout, self.deadline)
        self.auth_deadline = time.monotonic() + self.auth_timeout
        return super().auth_password(username, password, event=event, fallback=fallback)

    def auth_interactive(self, username, handler, submethods=""):
        self.auth_timeout = time_limit(self.auth_timeout, self.auth_deadline)
        return super().auth_interactive(username, handler, submethods=submethods)


def report_url(output):
    fields = {"template": "compatibility.yml", "installer_version": VERSION}
    for ecu in ("DSC", "LMV", "EGS"):
        matches = re.findall(rf"^XDRIVE {ecu} ([0-9A-Fa-f]{{6}})$", output, re.MULTILINE)
        fields[ecu.lower()] = matches[0].upper() if len(matches) == 1 else "Unknown"
    return "https://github.com/SFGtoha/NBTxDrive/issues/new?" + urlencode(fields)


def compatibility_result(text):
    match = re.search(r"^XDRIVE STATUS (Verified|Manual|Manual candidate|Diagnostic only|Identification failed)$",
                      text, re.MULTILINE)
    if not match:
        return ""
    result = match[1]
    return tr(result, {"Verified": "Совместимость подтверждена",
                       "Manual": "МКПП (по документации)",
                       "Manual candidate": "МКПП: требуется подтверждение CDS",
                       "Diagnostic only": "Только диагностика",
                       "Identification failed": "Блоки не определены"}[result])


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
        self.directory = directory or app_data() / "hosts"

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
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return f"NBTxDrive installer={VERSION} plugin_on_disk={plugin} exported_utc={stamp}\n"


def log_filename(now=None):
    return (now or datetime.now()).strftime("NBTxDrive_%Y-%m-%d_%H-%M-%S.log")


STEPS = {
    "start": (5, tr("Connecting", "Подключение")),
    "send": (20, tr("Uploading files", "Передача файлов")),
    "identify": (40, tr("Checking compatibility", "Проверка совместимости")),
    "inspect": (55, tr("Checking installation", "Проверка установки")),
    "stage": (65, tr("Preparing files", "Подготовка файлов")),
    "verify": (80, tr("Verifying files", "Проверка файлов")),
    "commit": (90, tr("Installing and verifying", "Установка и итоговая проверка")),
    "cancel": (0, tr("Cancelled", "Отменено")),
    "complete": (100, tr("Files verified", "Файлы проверены")),
    "unchanged": (100, tr("Already installed. Files match.", "Уже установлено. Файлы совпадают.")),
}


def installation_output(stream):
    lines = []
    for line in stream:
        key = line.decode("utf8", "replace").strip().split()
        if len(key) == 2 and key[0] == "STEP" and key[1] in STEPS:
            events.put(("progress", key[1]))
        else:
            lines.append(line)
    return b"".join(lines)


def remote(client, action, expected=""):
    script = (ROOT / "remote.sh").read_text(encoding="ascii")
    with client.get_transport().open_session(timeout=15) as channel:
        channel.settimeout(90 if action == "logs" else 45)
        channel.set_combine_stderr(True)
        command = f"sh -c {shlex.quote(script)} nbt-xdrive {action}"
        if action in ("update", "update-confirmed"):
            command += " " + shlex.quote(expected)
        installing = action.startswith(("install", "update"))
        if installing:
            events.put(("progress", "send"))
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
            text = (installation_output(stream) if installing else stream.read()).decode("utf-8", "replace")
        return channel.recv_exit_status(), text


def ask(kind, text):
    event, answer = threading.Event(), []
    events.put((kind, text, event, answer))
    event.wait()
    return answer[0]


def fetch_update():
    try:
        events.put(("update", updater.latest_update(VERSION), None))
    except Exception as error:
        events.put(("update", None, update_error(error)))


def check_update():
    global checking_update, update_candidate
    if checking_update or busy:
        return
    checking_update = True
    update_candidate = None
    update_button.configure(state="disabled")
    release_button.pack_forget()
    release_tag.set("")
    latest.set(tr("Checking for updates…", "Проверяем обновления…"))
    threading.Thread(target=fetch_update, daemon=True).start()


def show_update(candidate, error):
    global checking_update, update_candidate
    checking_update = False
    update_candidate = None
    stamp = datetime.now().astimezone().strftime("%d.%m.%Y %H:%M")
    suffix = tr(" · Checked ", " · Проверено ") + stamp
    if error or candidate is None:
        latest.set(tr("Could not check updates", "Не удалось проверить обновления") + suffix)
        log(error or tr("No eligible releases found.", "Подходящие релизы не найдены."))
    else:
        release_tag.set(candidate.tag)
        if version_key(candidate.tag) > version_key(VERSION):
            if candidate.usable:
                update_candidate = candidate
                latest.set(tr("Update available: ", "Доступно обновление: ") + candidate.tag + suffix)
                release_button.pack(side="right", padx=6)
            else:
                latest.set(tr("New release without a verified package for this platform: ",
                              "Новый релиз без проверенного пакета для этой платформы: ") + candidate.tag + suffix)
        elif candidate.tag == VERSION:
            latest.set(tr("Installer is up to date", "Установщик актуален") + suffix)
        else:
            latest.set(tr("Installer is newer than the published release", "Установщик новее опубликованного релиза") + suffix)
        compare_plugin()
    refresh_controls()


def compare_plugin():
    tag = release_tag.get()
    current = installed.get()
    if current.startswith("v") and tag:
        if version_key(current) < version_key(tag):
            log(tr("A newer plugin is available: ", "Доступно обновление плагина: ") + tag)


def download_update(candidate):
    try:
        path = updater.prepare_update(candidate, VERSION)
        events.put(("update-ready", path, None))
    except Exception as error:
        # Do not log paths, URLs, credentials or arbitrary remote responses.
        events.put(("update-ready", None, tr("Update could not be downloaded or verified. The current installer is unchanged.",
                                             "Не удалось скачать или проверить обновление. Текущий установщик не изменён.")))


def start_installer_update():
    global busy
    if busy or checking_update or update_candidate is None:
        return
    candidate = update_candidate
    question = tr(f"Download and launch {candidate.tag}? The current installer will close after the new copy is ready. The old copy is preserved.",
                  f"Скачать и запустить {candidate.tag}? Текущий установщик закроется после подготовки нового. Старая копия сохранится.")
    if not messagebox.askyesno(tr("Update installer", "Обновление установщика"), question, default="no", parent=window):
        return
    busy = True
    for widget in (host, password, ssh_port):
        widget.configure(state="disabled")
    latest.set(tr("Downloading and verifying…", "Скачиваем и проверяем…"))
    refresh_controls()
    threading.Thread(target=download_update, args=(candidate,), daemon=True).start()


def finish_installer_update(path, error):
    global busy
    if not error:
        try:
            # Close the car session if and only if a verified update is ready.
            session.close()
            updater.launch_update(path)
            window.destroy()
            return True
        except Exception:
            error = tr("New installer could not start. The old copy is preserved.",
                       "Не удалось запустить новый установщик. Старая копия сохранена.")
    busy = False
    for widget in (host, password, ssh_port):
        widget.configure(state="normal")
    latest.set(tr("Update failed. Retry when ready.", "Обновление не удалось. Повторите попытку."))
    log(error)
    refresh_controls()
    return False


class SSHSession:
    def __init__(self, username="root"):
        self.username = username
        self.resources = ExitStack()
        self.history = deque(maxlen=400)
        self.destination = None
        self.client = None
        self.key = None
        self.peer = None

    def record(self, message):
        # Only structured events. Never store credentials, raw SSH errors or console output.
        stamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        self.history.append(f"{stamp} {message}")

    def export(self, plugin, snapshot):
        return (log_header(plugin) + "\n=== installer session ===\n" +
                "\n".join(self.history) + "\n\n" + snapshot)

    def call(self, client, operation, expected=""):
        started = time.monotonic()
        self.record(f"request={operation}")
        try:
            code, text = remote(client, operation, expected)
        except Exception as error:
            self.record(f"{operation} error={type(error).__name__} ms={elapsed(started)}")
            raise
        self.record(f"{operation} rc={code} ms={elapsed(started)}")
        if operation == "version" and not code and installed_version(text).startswith("v"):
            self.record("plugin=" + installed_version(text))
        if operation != "logs":
            for line in text.splitlines():
                line = line.strip()
                if re.fullmatch(
                    r"(?:Installation verified\. Restart iDrive\.|Plugin removed\. Restart iDrive\."
                    r"|Already installed\. All seven files match\.|All seven files match this installer\."
                    r"|(?:MISSING|DIFF|PERMISSIONS): [\w.-]{1,80}|PLUGINS_[A-Z_]+|ABSENT|UNKNOWN"
                    r"|XDRIVE STATUS (?:Verified|Manual|Manual candidate|Diagnostic only|Identification failed)"
                    r"|ETCH_(?:CLEAR 214|SELECTED (?:214|6[0-9]{2})|UNKNOWN|CONFLICT (?:214|6[0-9]{2}) [A-Za-z0-9._-]{1,80})"
                    r"|XDRIVE GEARBOX (?:Automatic|Manual|Manual candidate|Unknown)"
                    r"|XDRIVE MOST (?:ready|no_attach|link_invalid|no_tunnel|open_failed) attached=[01] tunnel=[0-9A-F]{4}"
                    r"|XDRIVE MOST_REQUESTED 4[.][34]"
                    r"|XDRIVE ECU_CHECK (?:DSC|LMV|EGS|EME|DDE) (?:ok|invalid_response|timeout|link_lost|send_failed|wait_error|ecu_negative|tunnel_negative|unknown) nrc=[0-9A-F]{2}"
                    r"|TRACE transport (?:attempt=4[.][34]|requested=4[.][34] rc=[0-9]{1,3}|fallback=4[.]3 reason=no_attach|result=(?:watchdog_timeout|interrupted|invalid_override)(?: outcome_unknown=1)?)"
                    r"|(?:->|<-) \(\d+\):(?: [0-9A-F]{2}){1,16}|reset accepted \(51 01\), rebooting"
                    r"|reset refused: 7F 11 [0-9A-F]{2}|no reset sent \(-n\)|unexpected answer, \d+ bytes)", line):
                    self.record(line)
                elif line.startswith("no answer:"):
                    self.record("reset=no_answer")
                elif line.startswith("Installer busy."):
                    self.record("installer=busy")
        return code, text

    def close(self, *_):
        self.client = self.key = None
        self.peer = None
        self.resources.close()

    def connected_port(self):
        client = self.client
        transport = client.get_transport() if client else None
        if transport and transport.is_active() and transport.is_authenticated():
            return self.port
        return None

    def acquire(self, host, password, choice, fixed_port=None, deadline=None, peer=None):
        if self.client is not None and self.key == (host, choice):
            transport = self.client.get_transport()
            if transport and transport.is_active() and transport.is_authenticated():
                events.put(("log", tr(f"Using SSH session on port {self.port}.",
                                      f"Используется SSH-сессия на порту {self.port}.")))
                return self.client
        self.close()
        with ExitStack() as stack:
            sock, port = None, fixed_port or choice
            connected_peer = None

            def report(port, step, started, result):
                self.record(f"ssh stage={step} port={port} ms={elapsed(started)} result={result}")

            if port is None:
                port, sock = detect_ssh(host, report)
                stack.callback(sock.close)
            client = stack.enter_context(paramiko.SSHClient())
            client.set_missing_host_key_policy(TrustHost())
            step, started = ("connect" if sock is not None else "tcp"), time.monotonic()

            def phase(next_step):
                nonlocal step, started
                report(port, step, started, "ok")
                step, started = next_step, time.monotonic()

            def transport(raw_socket, **kwargs):
                nonlocal connected_peer
                phase("transport")
                connected_peer = (raw_socket.family, raw_socket.getpeername())
                return LoginTransport(raw_socket, deadline, phase, **kwargs)

            try:
                # Reuse the resolved address after reboot, while retaining the original host-key name.
                if peer is not None:
                    sock = open_peer(peer, time_limit(4, deadline))
                    stack.callback(sock.close)
                client.connect(host, port=port, sock=sock, username=self.username, password=password, look_for_keys=False,
                               allow_agent=False, timeout=time_limit(4 if fixed_port else 10, deadline),
                               banner_timeout=SSH_LOGIN_TIMEOUT, auth_timeout=SSH_LOGIN_TIMEOUT,
                               transport_factory=transport)
                time_limit(SSH_LOGIN_TIMEOUT, deadline)
            except Exception as error:
                if isinstance(error, paramiko.AuthenticationException):
                    step = "auth"
                elif banner_failed(error):
                    step = "banner"
                report(port, step, started, type(error).__name__)
                raise
            report(port, step, started, "ok")
            client.get_transport().set_keepalive(15)
            self.port, self.peer = port, connected_peer
            self.client, self.key = client, (host, choice)
            self.resources = stack.pop_all()
        events.put(("endpoint", host, port, choice is None))
        events.put(("log", tr(f"SSH port {port}. Login successful.", f"SSH, порт {port}. Вход выполнен.")))
        return client

    @contextmanager
    def use(self, host, password, choice, disconnect):
        try:
            yield self.acquire(host, password, choice)
        except Exception:
            self.close()
            raise
        finally:
            if disconnect:
                self.close()


def elapsed(started):
    return round((time.monotonic() - started) * 1000)


def restart_status(pool, key, en, ru):
    pool.record("reboot=" + key)
    events.put(("phase", tr(en, ru)))
    events.put(("log", tr(en, ru)))


def restart(pool, client, host, password, choice):
    port = pool.port
    peer = pool.peer
    restart_status(pool, "requested", "Requesting NBT restart…", "Запрос перезапуска NBT…")
    try:
        code, reply = pool.call(client, "reboot")
    except (EOFError, OSError, paramiko.SSHException):
        # A reset can interrupt the channel before the helper returns.
        code, reply = -1, ""
    if reply:
        events.put(("log", display_reply(reply)))
    if "reset refused:" in reply or code not in (-1, 0, 3):
        restart_status(pool, "failed", "Restart failed. See log.", "Ошибка перезапуска. См. журнал.")
        pool.close()
        return
    accepted = "reset accepted (51 01)" in reply
    if not accepted and code == 0:
        restart_status(pool, "unknown_reply", "Unexpected restart reply.", "Неожиданный ответ на перезапуск.")
        pool.close()
        return
    restart_status(pool, "accepted" if accepted else "unconfirmed",
                   "Restart accepted. Waiting for disconnect…" if accepted else "No confirmation. Checking SSH…",
                   "Перезапуск принят. Ждём отключения…" if accepted else "Нет подтверждения. Проверяем SSH…")
    started = time.monotonic()
    # Do not mistake the original SSH listener for a completed reboot.
    while pool.connected_port():
        if time.monotonic() - started >= 30:
            restart_status(pool, "no_disconnect", "No disconnect observed. Check NBT.",
                           "Отключение не замечено. Проверьте NBT.")
            return
        time.sleep(2)
        try:
            with (open_peer(peer, 2) if peer else socket.create_connection((host, port), timeout=2)):
                pass
        except OSError:
            break
    pool.close()
    pool.record(f"disconnect_ms={elapsed(started)}")
    restart_status(pool, "waiting", "Waiting for SSH…", "Ожидание SSH…")
    deadline = started + SSH_RECOVERY_TIMEOUT
    while time.monotonic() < deadline:
        seconds = elapsed(started) // 1000
        events.put(("phase", tr(f"Waiting for SSH · {seconds} s", f"Ожидание SSH · {seconds} с")))
        time.sleep(min(3, max(0, deadline - time.monotonic())))
        if time.monotonic() >= deadline:
            break
        try:
            pool.acquire(host, password, choice, fixed_port=port, deadline=deadline, peer=peer)
        except (HostChanged, HostStoreError, paramiko.BadHostKeyException):
            raise
        except (OSError, EOFError, paramiko.SSHException) as error:
            if isinstance(error, paramiko.AuthenticationException) and not auth_timed_out(error):
                raise
            pool.record(f"reconnect error={type(error).__name__} elapsed_ms={elapsed(started)}")
            continue
        pool.record(f"reconnect port={port} elapsed_ms={elapsed(started)}")
        restart_status(pool, "connected", "SSH connection restored.", "Связь по SSH восстановлена.")
        code, text = pool.call(pool.client, "version")
        if not code and not plugin_problem(text.strip()):
            events.put(("installed", installed_version(text)))
        else:
            events.put(("log", tr("Check the installation when NBT is ready.",
                                  "Проверьте установку после загрузки NBT.")))
        return
    restart_status(pool, "timeout", "SSH timeout. Reconnect.",
                   "SSH не отвечает. Подключитесь снова.")


def offer_restart(pool, operation):
    messages = {
        "install": tr("Installation complete.", "Установка завершена."),
        "update": tr("Update complete.", "Обновление завершено."),
        "uninstall": tr("Plugin removed.", "Плагин удалён."),
    }
    question = tr("Restart NBT now to apply the changes? SSH will disconnect temporarily.",
                  "Перезапустить NBT сейчас для применения изменений? Связь по SSH временно прервётся.")
    now = ask("restart", messages[operation] + "\n\n" + question)
    pool.record("restart_choice=" + ("now" if now else "later"))
    if not now:
        events.put(("phase", tr("Restart NBT later.", "Перезапустите NBT позже.")))
    return now


def work(action, host, password, port=DEFAULT_SSH_PORT, session=None):
    stage = "connect"
    pool = session or SSHSession()
    started = time.monotonic()
    if pool.destination != (host, port):
        pool.history.clear()
        pool.destination = (host, port)
    pool.record(f"action={action} port={port or 'auto'}")
    try:
        with pool.use(host, password, port, session is None) as client:
            pool.record(f"ssh port={pool.port} ms={elapsed(started)}")
            if action == "reboot":
                stage = "reconnect"
                restart(pool, client, host, password, port)
                return
            stage = "remote"
            operation, expected = action, ""
            if action == "logs":
                version_rc, version_text = pool.call(client, "version")
                plugin = installed_version(version_text) if not version_rc else "unknown"
            if action in ("connection", "connect", "check", "verify", "install"):
                code, text = pool.call(client, "version")
                if code:
                    raise RuntimeError(f"version: {code}")
                current = installed_version(text)
                events.put(("installed", current))
                version_reply = text.strip()
                first_install = version_reply in ("ABSENT", "PLUGINS_UNAVAILABLE")
                problem = plugin_problem(version_reply)
                if problem:
                    if action == "install" and first_install:
                        events.put(("log", tr("Plugins folder missing. Checking whether it can be created.",
                                              "Каталог Plugins отсутствует. Проверяем, можно ли его создать.")))
                    else:
                        events.put(("log", problem))
                    if action == "install" and not first_install:
                        events.put(("log", tr("Installation did not start.", "Установка не началась.")))
                        return
                elif action in ("connection", "connect"):
                    events.put(("log", tr("Plugins directory accessible.", "Каталог Plugins доступен.")))
                if action == "install" and not first_install:
                    if current.startswith("v") and version_key(current) > version_key(VERSION):
                        events.put(("log", tr("A newer version is installed. Downgrade blocked.",
                                               "Установлена более новая версия. Понижение заблокировано.")))
                        return
                    question = tr("Restore xDrive ON and verify the status first. Replace the installed files if they differ?",
                                  "Сначала верните xDrive ON и проверьте статус. Заменить установленные файлы, если они отличаются?")
                    if not ask("replace", f"{current} → {VERSION}\n\n{question}"):
                        pool.record("update=cancelled")
                        events.put(("progress", "cancel"))
                        events.put(("log", tr("Update cancelled.", "Обновление отменено.")))
                        return
                    operation = "update"
                    expected = current if current.startswith("v") else ""
                if action == "connection":
                    return  # legacy/API read-only connection check
                if action == "connect":
                    # SSH is already authenticated. Discover ECU compatibility on the same
                    # connection; remote check stages only a temporary read-only worker.
                    operation = "check"
            code, text = pool.call(client, operation, expected)
            if action == "logs":
                text = pool.export(plugin, text)
            if action in ("install", "check", "connect"):
                events.put(("identification", text))
            if action == "install" and code == 3:
                events.put(("log", display_reply(text)))
                if not ask("confirm", tr("Diagnostic only. Switching is blocked. Type I CONFIRM to install for diagnostics, or cancel.",
                                         "Только диагностика. Переключение заблокировано. Для установки введите I CONFIRM или отмените действие.")):
                    events.put(("progress", "cancel"))
                    pool.record("installation=cancelled")
                    events.put(("log", tr("Installation cancelled.", "Установка отменена.")))
                    return
                code, text = pool.call(client, operation + "-confirmed", expected)
                events.put(("identification", text))
            if text:
                events.put(("log", text if action == "logs" else display_reply(text)))
            if code or not text:
                events.put(("log", tr("NBT exit code: ", "Код завершения NBT: ") + str(code)))
            if code == 0 and action == "install":
                unchanged = "Already installed. All seven files match." in text.splitlines()
                events.put(("progress", "unchanged" if unchanged else "complete"))
            if code == 0 and action in ("install", "uninstall"):
                events.put(("installed", VERSION if action == "install" else installed_version("ABSENT")))
                changed = ("Installation verified. Restart iDrive." if action == "install"
                           else "Plugin removed. Restart iDrive.")
                if changed in text.splitlines() and offer_restart(pool, operation):
                    stage = "reconnect"
                    restart(pool, client, host, password, port)
            if action == "logs":
                events.put(("save", text))

    except Exception as error:
        pool.record(f"stage={stage} error={type(error).__name__} errno={getattr(error, 'errno', None)}")
        if stage == "reconnect":
            events.put(("phase", tr("SSH recovery failed.", "Связь не восстановлена.")))
        explanation=diagnosis(error,stage,port or "22/31")
        events.put(("log",explanation))
        if action in ("connect","check","install"):
            events.put(("connection-detail",explanation))
        if action == "connect" and stage == "connect" and ssh_port_not_found(error):
            events.put(("ssh-assist",))
        if action == "logs":
            events.put(("log", tr("NBT unavailable. Saving installer history only.",
                                  "NBT недоступна. Сохраняется только журнал установщика.")))
            events.put(("save", pool.export("unknown", "(snapshot unavailable)")))
        if not isinstance(error, (HostChanged, HostStoreError)):
            detail = str(error)
            if password:
                detail = detail.replace(password, "***")
            events.put(("log", f"{type(error).__name__}: {detail}"))
    finally:
        pool.record(f"end={action} ms={elapsed(started)}")
        events.put(("done",))


def setup_copy(widget):
    def select_all():
        widget.tag_add("sel", "1.0", "end-1c")
        return "break"

    def copy(full=False):
        if full or widget.tag_ranges("sel"):
            text = widget.get("1.0", "end-1c") if full else widget.get("sel.first", "sel.last")
            widget.clipboard_clear()
            widget.clipboard_append(text)
        return "break"

    def control(event):
        # Windows virtual keys stay the same with a Russian keyboard layout.
        if event.keycode == 67:
            return copy()
        if event.keycode == 65:
            return select_all()

    menu = tk.Menu(widget, tearoff=False)
    menu.add_command(label=tr("Copy", "Копировать"), accelerator="Cmd+C" if sys.platform == "darwin" else "Ctrl+C", command=copy)
    menu.add_command(label=tr("Copy all", "Копировать всё"), command=lambda: copy(True))
    menu.add_command(label=tr("Select all", "Выделить всё"), accelerator="Cmd+A" if sys.platform == "darwin" else "Ctrl+A", command=select_all)

    def popup(event):
        menu.entryconfigure(0, state="normal" if widget.tag_ranges("sel") else "disabled")
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    widget.bind("<Button-1>", lambda e: widget.focus_set(), add=True)
    if sys.platform != "darwin":
        widget.bind("<Control-KeyPress>", control)
    widget.bind("<<Copy>>", lambda e: copy())
    widget.bind("<Control-Insert>", lambda e: copy())
    widget.bind("<Button-3>", popup)
    if sys.platform == "darwin":
        widget.bind("<Command-c>", lambda e: copy())
        widget.bind("<Command-a>", lambda e: select_all())
        widget.bind("<Button-2>", popup)
        widget.bind("<Control-Button-1>", popup)
    return menu


def log(text):
    output.configure(state="normal")
    output.insert("end", text.rstrip() + "\n")
    output.see("end")
    output.configure(state="disabled")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines:
        activity_line.set(lines[-1][:240])


def ssh_port_not_found(error):
    if isinstance(error, ConnectionRefusedError):
        return True
    if isinstance(error, paramiko.ssh_exception.NoValidConnectionsError):
        return bool(error.errors) and all(isinstance(err, ConnectionRefusedError) for err in error.errors.values())
    return False


def access_work(provider):
    try:
        checked = provider.check()
        if not checked.already_open:
            text = tr(f"Original NBT confirmed ({checked.btld}, {checked.host}). Open SSH once on this vehicle? The provider changes diagnostic SSH access until the NBT restarts. Confirm you own or are authorized to service this vehicle, it is safely parked, and other diagnostic tools are closed.",
                      f"Подтверждена оригинальная NBT ({checked.btld}, {checked.host}). Открыть SSH один раз? Провайдер изменит диагностический SSH-доступ до перезапуска NBT. Подтвердите, что автомобиль ваш или разрешён к обслуживанию, он стоит на месте, другие диагностические программы закрыты.")
            if not ask("ssh-enable", text):
                events.put(("ssh-access-result", False, tr("SSH opening cancelled.", "Открытие SSH отменено.")))
                return
            provider.open(checked, True)
        events.put(("ssh-access-result", True, tr("SSH banner verified. Root login still needs authentication.", "SSH отвечает. Необходимо войти с паролем root.")))
    except ssh_access.AccessError as error:
        events.put(("ssh-access-result", False, "SSH: " + ssh_access.display_error(error)))
    except Exception:
        events.put(("ssh-access-result", False, tr("Access provider failed. Do not retry opening automatically.", "Ошибка провайдера доступа. Не повторяйте открытие автоматически.")))


def start_ssh_access():
    global busy
    if busy or session.connected_port():
        return
    try:
        hu = ssh_access.link_local(host.get().strip())
        local = ssh_access.default_local_ip(hu)
    except ssh_access.AccessError as error:
        messagebox.showerror(tr("SSH access", "Доступ SSH"), ssh_access.display_error(error), parent=window)
        return
    try:
        provider = ssh_access.bundled_provider(hu, local)
    except ssh_access.AccessError as error:
        messagebox.showerror(tr("SSH access", "Доступ SSH"), ssh_access.display_error(error), parent=window)
        return
    busy = True
    for widget in (host, password, ssh_port):
        widget.configure(state="disabled")
    phase.set(tr("Checking SSH access…", "Проверка SSH…"))
    refresh_controls()
    threading.Thread(target=access_work, args=(provider,), daemon=True).start()


def finish_ssh_access(success, message):
    global busy
    busy = False
    for widget in (host, password, ssh_port):
        widget.configure(state="normal")
    phase.set("")
    log(message)
    if success:
        ssh_unlock_button.grid_remove()
        port_var.set(tr("Auto", "Авто"))
        # Only the normal pinned-host SSH authentication establishes a session.
        if password.get():
            start("connect")
        else:
            password.focus_set()
    refresh_controls()


def controls_state(connected, working, has_history, has_report):
    """UI state is independent of the remote safety checks."""
    return {
        "connect": not working,
        "ssh-access": not connected and not working,
        "install": connected and not working,
        "uninstall": connected and not working,
        "reboot": connected and not working,
        "logs": (connected or has_history) and not working,
        "check": connected and not working,
        "verify": connected and not working,
        "installer-log": has_history and not working,
        "report": connected and has_report and not working,
    }


def refresh_controls():
    port = session.connected_port()
    states = controls_state(bool(port), busy, bool(session.history), bool(report_link.get()))
    for key, widget in action_buttons.items():
        state = "normal" if states[key] else "disabled"
        if str(widget.cget("state")) != state:
            widget.configure(state=state)
    connection.configure(text=tr("Disconnect", "Отключиться") if port else tr("Connect", "Подключиться"))
    update_button.configure(state="normal" if not busy and not checking_update else "disabled")
    release_button.configure(state="normal" if not busy and update_candidate is not None else "disabled")
    ssh_unlock_button.configure(state="normal" if states["ssh-access"] else "disabled")
    if port:
        ssh_unlock_button.grid_remove()


def toggle_advanced():
    if advanced_panel.winfo_manager():
        advanced_panel.pack_forget()
    else:
        advanced_panel.pack(after=actions, anchor="e", pady=(6, 0))


def run_advanced(action):
    advanced.focus_set()
    advanced_panel.pack_forget()
    if action == "report":
        request_compatibility()
    elif action == "ssh-access":
        start_ssh_access()
    else:
        start(action)


def refresh_link():
    global previously_connected
    port = session.connected_port()
    color = "#168345" if port else "#cb8628" if busy else "#a5aeb9"
    dot.itemconfigure(lamp, fill=color)
    link.set((tr("Connected", "Подключено") + f" · SSH {port}") if port else
             tr("Working…", "Выполняется…") if busy else tr("Disconnected", "Нет связи"))
    if previously_connected and not port and not busy:
        clear_result()
    previously_connected = bool(port)
    refresh_controls()
    window.after(400, refresh_link)


def set_stage(key):
    value, label = STEPS.get(key, (0, ""))
    progress.configure(value=value)
    phase.set(label)


def clear_result(*_):
    snapshot.set("xDrive · —")
    etch.set(tr("Plugin ID · not checked", "ID плагина · не проверен"))
    diagnostic_detail.set("")
    report_link.set("")
    installed.set("—")
    status.set(tr("Connect to check compatibility automatically.", "Подключитесь для автоматической проверки совместимости."))


def toggle_connection():
    if busy:
        return
    if session.connected_port():
        session.close()
        clear_result()
        refresh_controls()
        log(tr("Disconnected.", "Отключено."))
    else:
        start("connect")


def toggle_journal():
    if journal.winfo_manager():
        journal.pack_forget()
        journal_toggle.configure(text=tr("Show journal", "Показать журнал"))
    else:
        journal.pack(fill="both", expand=True, pady=(8, 0))
        journal_toggle.configure(text=tr("Hide journal", "Скрыть журнал"))


def start(action):
    global busy
    if action == "installer-log":
        events.put(("save", session.export("unknown", "(offline installer history)")))
        return
    if busy:
        return
    if action == "logs" and not session.connected_port() and session.history:
        events.put(("save", session.export("unknown", "(offline installer history)")))
        return
    if action not in ("connect", "connection") and not session.connected_port():
        messagebox.showinfo(tr("Connect first", "Сначала подключитесь"),
                            tr("Connect to NBT before using this action.", "Подключитесь к NBT перед выполнением действия."), parent=window)
        return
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
        if action in ("connect", "connection"):
            ssh_unlock_button.grid()
        messagebox.showerror(tr("Root password", "Пароль root"),
                             tr("Enter the NBT root password.", "Введите пароль root от NBT."), parent=window)
        password.focus_set()
        return
    if action in ("connection", "connect", "check", "install", "uninstall"):
        clear_result()
    if action in ("connect", "check", "install"):
        status.set(tr("Checking…", "Проверка…"))
    set_stage("start" if action == "install" else "")
    if action == "connect":
        phase.set(tr("Connecting and checking…", "Подключение и проверка…"))
    busy = True
    password.configure(state="disabled")
    host.configure(state="disabled")
    ssh_port.configure(state="disabled")
    refresh_controls()
    label = port or "Auto (22/31)"
    endpoint = f"[{address}]:{label}" if ":" in address else f"{address}:{label}"
    log("NBT " + endpoint + "…")
    threading.Thread(target=work, args=(action, address, password.get(), port, session), daemon=True).start()


class RestartDialog(simpledialog.Dialog):
    def __init__(self, parent, question):
        self.question = question
        super().__init__(parent, tr("Restart NBT", "Перезапуск NBT"))

    def body(self, frame):
        ttk.Label(frame, text=self.question, wraplength=410, padding=12).pack()

    def buttonbox(self):
        row = ttk.Frame(self, padding=8)
        row.pack()
        ttk.Button(row, text=tr("Yes", "Да"), command=self.ok).pack(side="left", padx=5)
        later = ttk.Button(row, text=tr("Later", "Позже"), command=self.cancel)
        later.pack(side="left", padx=5)
        self.initial_focus = later
        self.bind("<Escape>", self.cancel)

    def apply(self):
        self.result = True


def poll():
    global busy
    try:
        while True:
            kind, *args = events.get_nowait()
            if kind == "log":
                log(args[0])
            elif kind == "phase":
                phase.set(args[0])
            elif kind == "progress":
                set_stage(args[0])
            elif kind == "endpoint":
                if not remember_endpoint(*args):
                    log(tr("Could not save address and port.", "Не удалось сохранить адрес и порт."))
            elif kind == "update":
                show_update(*args)
            elif kind == "update-ready":
                if finish_installer_update(*args):
                    return
            elif kind == "ssh-assist":
                ssh_unlock_button.grid()
            elif kind == "ssh-access-result":
                finish_ssh_access(*args)
            elif kind == "installed":
                installed.set(args[0])
                compare_plugin()
            elif kind == "save":
                path = filedialog.asksaveasfilename(parent=window, initialfile=log_filename(), defaultextension=".log")
                if path:
                    try:
                        Path(path).write_text(args[0], encoding="utf-8")
                        log(tr("Saved: ", "Сохранено: ") + path)
                    except OSError as error:
                        log(tr("Cannot save log: ", "Ошибка сохранения: ") + str(error))
            elif kind in ("confirm", "replace", "restart", "ssh-enable"):
                text, event, answer = args
                if kind == "ssh-enable":
                    answer.append(messagebox.askyesno(tr("Open authorized SSH", "Открыть разрешённый SSH"), text, default="no", parent=window))
                elif kind == "restart":
                    answer.append(bool(RestartDialog(window, text).result))
                elif kind == "replace":
                    answer.append(messagebox.askyesno(tr("Update or repair", "Обновление или восстановление"), text, default="no", parent=window))
                else:
                    answer.append(simpledialog.askstring(tr("Untested configuration", "Непроверенная конфигурация"), text, parent=window) == "I CONFIRM")
                event.set()
            elif kind == "connection-detail":
                diagnostic_detail.set(args[0])
            elif kind == "identification":
                text = args[0]
                diagnostic_detail.set(connection_detail(text))
                chosen = re.findall(r"^ETCH_SELECTED (214|6[0-9]{2})$", text, re.MULTILINE)
                conflicts = re.findall(r"^ETCH_CONFLICT (?:214|6[0-9]{2}) ([A-Za-z0-9._-]{1,80})$", text, re.MULTILINE)
                if "ETCH_UNKNOWN" in text.splitlines():
                    etch.set(tr("Plugin ID · check incomplete", "ID плагина · проверка не завершена"))
                elif chosen:
                    suffix = (tr(" · conflicts: ", " · занятые: ") + ", ".join(dict.fromkeys(conflicts))) if conflicts else ""
                    etch.set(tr("Plugin ID selected: ", "Выбран ID плагина: ") + chosen[-1] + suffix)
                elif conflicts:
                    etch.set(tr("Plugin ID occupied: ", "ID плагина занят: ") + ", ".join(dict.fromkeys(conflicts)))
                elif "ETCH_CLEAR 214" in text.splitlines():
                    etch.set(tr("Plugin ID 214 · no conflict found", "ID плагина 214 · конфликтов не найдено"))
                result = compatibility_result(text)
                if result:
                    status.set(result + " · " + gearbox_label(text))
                    snapshot.set(drive_state(text) + datetime.now().strftime(" · %H:%M:%S"))
                    report_link.set(report_url(text))
                else:
                    clear_result()
                    status.set(tr("Check failed. See log.", "Ошибка проверки. См. журнал."))
            elif kind == "done":
                if 0 < float(progress["value"]) < 100:
                    set_stage("")
                    phase.set(tr("Installation incomplete. See log.", "Установка не завершена. См. журнал."))
                if status.get() == tr("Checking…", "Проверка…"):
                    status.set(tr("Check failed. See journal.", "Ошибка проверки. См. журнал."))
                if phase.get() == tr("Connecting and checking…", "Подключение и проверка…"):
                    phase.set("")
                password.configure(state="normal")
                host.configure(state="normal")
                ssh_port.configure(state="normal")
                busy = False
                if not session.connected_port():
                    snapshot.set("xDrive · —")
                    report_link.set("")
                    installed.set("—")
                refresh_controls()
    except queue.Empty:
        pass
    window.after(60, poll)


def installer_self_test():
    with tarfile.open(fileobj=io.BytesIO(payload())) as archive:
        assert len(archive.getnames()) == 8
        assert archive.extractfile("nbt_compare").read(4) == b"\x7fELF"
    assert (ROOT / "reboot" / "nbt_reset").read_bytes().startswith(b"\x7fELF")
    assert "install-confirmed" in (ROOT / "remote.sh").read_text(encoding="ascii")
    assert version_key(VERSION) > version_key("v0.0.0-beta")
    assert installed_version(ZipFile(ROOT / "payload.zip").read("NbtXDrive/NbtXDrive.xml").decode()) == VERSION


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        installer_self_test()
        sys.exit(0)

    events = queue.Queue()
    window = tk.Tk()
    window.title(tr("NBTxDrive Installer ", "Установщик NBTxDrive ") + VERSION)
    busy = False
    checking_update = False
    update_candidate = None
    previously_connected = False
    style = ttk.Style(window)
    style.theme_use("clam")
    bg, card, ink, muted = "#f1f4f8", "#ffffff", "#182437", "#53657b"
    window.configure(background=bg)
    style.configure("TFrame", background=bg)
    style.configure("TLabel", background=bg, foreground=ink)
    style.configure("TButton", padding=(10, 7))
    style.configure("Card.TFrame", background=card, relief="solid", borderwidth=1)
    style.configure("Card.TLabel", background=card, foreground=ink)
    style.configure("Muted.TLabel", background=card, foreground=muted)
    style.configure("Primary.TButton", background="#2369c8", foreground="white", borderwidth=0)
    style.map("Primary.TButton", background=[("disabled", "#c2cbd8"), ("active", "#1957aa")],
              foreground=[("disabled", "#64748b"), ("!disabled", "white")])
    style.configure("Horizontal.TProgressbar", background="#2369c8", troughcolor="#dae2eb")
    installed = tk.StringVar(value="—")
    release_tag = tk.StringVar()
    latest = tk.StringVar(value=tr("Updates not checked", "Обновления не проверены"))
    frame = ttk.Frame(window, padding=18)
    frame.pack(fill="both", expand=True)
    header = ttk.Frame(frame)
    header.pack(fill="x")
    ttk.Label(header, text="NBTxDrive", font=("TkDefaultFont", 23, "bold")).pack(side="left")
    ttk.Label(header, text=VERSION, foreground=muted).pack(side="left", padx=8)
    link = tk.StringVar()
    ttk.Label(header, textvariable=link).pack(side="right")
    dot = tk.Canvas(header, width=16, height=16, highlightthickness=0, borderwidth=0, background=bg)
    lamp = dot.create_oval(3, 3, 13, 13, outline="")
    dot.pack(side="right", padx=5)

    versions = ttk.Frame(frame, style="Card.TFrame", padding=12)
    versions.pack(fill="x", pady=(12, 0))
    ttk.Label(versions, textvariable=latest, style="Card.TLabel", wraplength=400).pack(side="left", fill="x", expand=True)
    update_button = ttk.Button(versions, text="↻", width=3, command=check_update)
    update_button.pack(side="right")
    release_button = ttk.Button(versions, style="Primary.TButton", text=tr("Update", "Обновить"), command=start_installer_update)

    fields = ttk.Frame(frame, style="Card.TFrame", padding=14)
    fields.pack(fill="x", pady=(12, 0))
    fields.columnconfigure(1, weight=1)
    ttk.Label(fields, text=tr("1. Connect your NBT", "1. Подключение NBT"), style="Card.TLabel", font=("TkDefaultFont", 12, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 10))
    ttk.Label(fields, text=tr("NBT address", "Адрес NBT"), style="Card.TLabel").grid(row=1, column=0, sticky="w")
    ttk.Label(fields, text=tr("Root password", "Пароль root"), style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=6)
    ttk.Label(fields, text=tr("SSH port", "Порт SSH"), style="Card.TLabel").grid(row=3, column=0, sticky="w")
    saved_host, saved_port = last_endpoint()
    address_var = tk.StringVar(value=saved_host)
    host = ttk.Entry(fields, textvariable=address_var)
    session = SSHSession()
    password_var = tk.StringVar()
    password = ttk.Entry(fields, show="•", textvariable=password_var)
    port_var = tk.StringVar(value=tr("Auto", "Авто") if saved_port is None else str(saved_port))
    ssh_port = ttk.Combobox(fields, textvariable=port_var, values=(tr("Auto", "Авто"), "22", "31"), width=10)
    host.grid(row=1, column=1, sticky="ew", padx=(12, 10))
    password.grid(row=2, column=1, sticky="ew", padx=(12, 10))
    ssh_port.grid(row=3, column=1, sticky="w", padx=(12, 10))
    connection = ttk.Button(fields, style="Primary.TButton", text=tr("Connect", "Подключиться"), command=toggle_connection)
    connection.grid(row=1, column=2, rowspan=3, sticky="nsew")
    ssh_unlock_button = ttk.Button(fields, text=tr("Open SSH…", "Открыть SSH…"), command=start_ssh_access)
    ssh_unlock_button.grid(row=4, column=1, columnspan=2, sticky="e", pady=(8, 0))
    ssh_unlock_button.grid_remove()

    results = ttk.Frame(frame, style="Card.TFrame", padding=14)
    results.pack(fill="x", pady=(12, 0))
    ttk.Label(results, text=tr("2. Plugin", "2. Плагин"), style="Card.TLabel", font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
    status = tk.StringVar()
    diagnostic_detail=tk.StringVar()
    report_link = tk.StringVar()
    ttk.Label(results, textvariable=status, style="Card.TLabel", font=("TkDefaultFont", 11, "bold"), wraplength=620).pack(anchor="w", pady=(8, 1))
    ttk.Label(results,textvariable=diagnostic_detail,style="Muted.TLabel",wraplength=620).pack(anchor="w",pady=(0,4))
    info = ttk.Frame(results, style="Card.TFrame", relief="flat", borderwidth=0)
    info.pack(fill="x", pady=(0, 10))
    ttk.Label(info, text=tr("Installed: ", "Установлено: "), style="Muted.TLabel").pack(side="left")
    ttk.Label(info, textvariable=installed, style="Card.TLabel").pack(side="left")
    etch = tk.StringVar()
    ttk.Label(results, textvariable=etch, style="Muted.TLabel", wraplength=620).pack(anchor="w")
    snapshot = tk.StringVar()
    ttk.Label(info, textvariable=snapshot, style="Muted.TLabel").pack(side="right")
    actions = ttk.Frame(results, style="Card.TFrame", relief="flat", borderwidth=0)
    actions.pack(fill="x")
    action_buttons = {"connect": connection}
    for action, label in (("install", tr("Install / Update", "Установить / обновить")),
                          ("logs", tr("Save logs", "Сохранить логи")),
                          ("reboot", tr("Restart NBT", "Перезапустить NBT")),
                          ("uninstall", tr("Uninstall", "Удалить"))):
        button = ttk.Button(actions, text=label, command=lambda action=action: start(action),
                            style="Primary.TButton" if action == "install" else "TButton")
        button.pack(side="left", padx=(0, 6), fill="x", expand=action == "install")
        action_buttons[action] = button
    advanced = ttk.Button(actions, text=tr("More", "Ещё"), command=toggle_advanced)
    advanced.pack(side="right")
    advanced_panel = ttk.Frame(results, style="Card.TFrame", padding=4)
    for action, label in (("check", tr("Check compatibility again", "Повторная проверка совместимости")),
                          ("verify", tr("Verify files", "Проверить файлы")),
                          ("installer-log", tr("Save installer log", "Сохранить журнал установщика")),
                          ("ssh-access", tr("SSH access…", "Доступ SSH…")),
                          ("report", tr("Request compatibility", "Запрос совместимости"))):
        button = ttk.Button(advanced_panel, text=label, command=lambda action=action: run_advanced(action))
        button.pack(fill="x")
        action_buttons[action] = button

    strip = ttk.Frame(frame)
    strip.pack(fill="x", pady=(12, 0))
    phase = tk.StringVar()
    progress = ttk.Progressbar(strip, length=135, maximum=100, mode="determinate")
    progress.pack(side="right")
    ttk.Label(strip, textvariable=phase).pack(side="right", padx=8)
    journal_toggle = ttk.Button(strip, text=tr("Show journal", "Показать журнал"), command=toggle_journal)
    journal_toggle.pack(side="left")
    activity_line = tk.StringVar()
    ttk.Label(frame, textvariable=activity_line, foreground=muted, wraplength=650).pack(anchor="w", pady=(6, 0))
    journal = ttk.Frame(frame)
    scrollbar = ttk.Scrollbar(journal, orient="vertical")
    output = tk.Text(journal, height=9, wrap="word", state="disabled", relief="flat", background=card,
                     font=("Consolas", 10), yscrollcommand=scrollbar.set)
    setup_copy(output)
    scrollbar.configure(command=output.yview)
    scrollbar.pack(side="right", fill="y")
    output.pack(side="left", fill="both", expand=True)
    for variable in (address_var, port_var, password_var):
        variable.trace_add("write", session.close)
        variable.trace_add("write", clear_result)
    clear_result()
    log(tr("Connect ENET and enter the root password. If SSH is closed, open it in the installer.",
           "Подключите ENET и введите пароль root. Если SSH закрыт, откройте его через установщик."))
    window.update_idletasks()
    window.minsize(max(window.winfo_reqwidth(), 700), window.winfo_reqheight())
    refresh_link()
    window.after(60, poll)
    window.after(250, check_update)
    def close_window():
        if busy:
            messagebox.showinfo(tr("Operation in progress", "Операция выполняется"),
                                tr("Wait for the current operation to finish.", "Дождитесь завершения текущей операции."), parent=window)
        else:
            window.destroy()
    window.protocol("WM_DELETE_WINDOW", close_window)
    try:
        window.mainloop()
    finally:
        session.close()
