"""Windows language, public releases and connection diagnostics."""
import os
import tempfile
from pathlib import Path
import ctypes
import sys
import locale
import json
import re
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import paramiko


def russian():
    if sys.platform == "darwin":
        return (locale.getlocale()[0] or "").lower().startswith("ru")
    try:
        return (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff) == 0x19
    except (AttributeError, OSError):
        return False


RU = russian()
DEFAULT_SSH_PORT = 22


def tr(en, ru):
    return ru if RU else en


def parse_ssh_port(text):
    value = text.strip().lstrip("0")
    if not re.fullmatch(r"[0-9]{1,5}", value) or int(value) > 65535:
        raise ValueError("SSH port must be in 1..65535")
    return int(value)


def port_choice(text):
    return None if text.strip().lower() in ("auto", "авто") else parse_ssh_port(text)


def detect_ssh(host, report=lambda *_: None):
    # Reuse the socket so the server banner is consumed by Paramiko.
    waiting = None
    try:
        for port in (22, 31):
            started = time.monotonic()
            try:
                sock = socket.create_connection((host, port), timeout=3)
            except OSError as error:
                report(port, "tcp", started, type(error).__name__)
                if isinstance(error, socket.gaierror):
                    raise
                continue
            report(port, "tcp", started, "ok")
            started = time.monotonic()
            try:
                banner = sock.recv(4, socket.MSG_PEEK)
            except TimeoutError:
                report(port, "banner", started, "probe_timeout")
                if waiting is None:
                    waiting = port, sock
                    continue
            except OSError as error:
                report(port, "banner", started, type(error).__name__)
            else:
                if banner and b"SSH-".startswith(banner):
                    report(port, "banner", started, "ok")
                    return port, sock
                report(port, "banner", started, "not_ssh")
            sock.close()
        if waiting is not None:
            result, waiting = waiting, None
            return result
        raise ConnectionRefusedError("22/31")
    finally:
        if waiting is not None:
            waiting[1].close()


def app_data():
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "NBTxDrive"
    return Path(os.environ["LOCALAPPDATA"]) / "NBTxDrive"


def endpoint_file():
    return app_data() / "connection.json"


def valid_host(host):
    return isinstance(host, str) and bool(re.fullmatch(r"[\w.:%-]{1,253}", host))


def last_endpoint():
    try:
        data = json.loads(endpoint_file().read_text(encoding="utf8"))
        if valid_host(data["host"]):
            port = parse_ssh_port(str(data["port"]))
            # Older versions recorded only the resolved port.
            auto = data.get("auto", port in (22, 31))
            return data["host"], None if auto else port
    except (OSError, KeyError, TypeError, ValueError):
        pass
    return "169.254.199.99", None


def remember_endpoint(host, port, auto=False):
    if not valid_host(host):
        return False
    try:
        path = endpoint_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
            json.dump({"host": host, "auto": auto, "port": parse_ssh_port(str(port))}, f)
        try:
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)
        return True
    except (OSError, KeyError, ValueError):
        return False


def plugin_problem(text):
    messages = {
        "PLUGINS_UNAVAILABLE": ("Plugins folder missing. Wait for iDrive to start and check HMI plugins.",
                                "Каталог Plugins не найден. Дождитесь запуска iDrive и проверьте плагины HMI."),
        "PLUGINS_INVALID": ("Plugins is not a directory.", "Путь Plugins не является каталогом."),
        "PLUGINS_DENIED": ("Cannot access the HMI plugins directory.", "Нет доступа к каталогу плагинов HMI."),
        "PLUGINS_READONLY": ("Plugins directory is not writable.", "Нет прав на запись в каталог Plugins."),
    }
    return tr(*messages[text]) if text in messages else ""


def version_key(tag):
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(-beta(?:\.(\d+))?)?", tag, re.ASCII)
    if not match:
        raise ValueError("version")
    return (*map(int, match.group(1, 2, 3)), not match[4], int(match[5] or 0))


def latest_release():
    url = "https://api.github.com/repos/SFGtoha/NBTxDrive/releases?per_page=100"
    request = Request(url, headers={"User-Agent": "NBTxDrive-Installer", "Accept": "application/vnd.github+json"})
    with urlopen(request, timeout=8) as response:
        releases = json.load(response)
    if not isinstance(releases, list):
        raise ValueError("releases")
    tags = []
    for item in releases:
        if not isinstance(item, dict) or item.get("draft"):
            continue
        tag = item.get("tag_name")
        if not isinstance(tag, str):
            continue
        try:
            version_key(tag)
        except ValueError:
            continue
        if any(isinstance(asset, dict) and str(asset.get("name", "")).lower().endswith((".zip", ".exe"))
               for asset in item.get("assets", [])):
            tags.append(tag)
    return max(tags, key=version_key, default=None)


def update_error(error):
    if isinstance(error, HTTPError):
        if error.code in (403, 429):
            return tr("GitHub limited access. Try again later.", "GitHub ограничил доступ. Повторите позже.")
        return tr("GitHub returned HTTP ", "Ответ GitHub, HTTP ") + str(error.code)
    if isinstance(error, (URLError, OSError)):
        return tr("Cannot reach GitHub. Check internet access and the system clock.",
                  "Нет связи с GitHub. Проверьте интернет и системное время.")
    return tr("Unexpected GitHub response.", "Не удалось разобрать ответ GitHub.")


def installed_version(text):
    if text.strip() == "ABSENT":
        return tr("not installed", "не установлен")
    match = re.search(r'\bNBTxDrive (v[0-9.]+(?:-beta(?:\.[0-9]+)?)?)"', text)
    if match:
        try:
            version_key(match[1])
            return match[1]
        except ValueError:
            pass
    return tr("unknown", "неизвестно")


class HostChanged(Exception):
    pass


class HostStoreError(Exception):
    pass


def auth_timed_out(error):
    return isinstance(error, paramiko.AuthenticationException) and "timeout" in str(error).lower()


def banner_failed(error):
    return isinstance(error, paramiko.SSHException) and str(error).startswith("Error reading SSH protocol banner")


def diagnosis(error, stage, port=DEFAULT_SSH_PORT):
    if isinstance(error, (HostChanged, paramiko.BadHostKeyException)):
        return tr("NBT key changed. Connection blocked. Verify the car and address. See README before resetting trust.",
                  "Ключ NBT изменился. Подключение заблокировано. Проверьте автомобиль и адрес. См. инструкцию в README.")
    if isinstance(error, HostStoreError):
        return tr("Cannot access saved NBT keys. Check application folder permissions.",
                  "Нет доступа к ключам NBT. Проверьте права на папку приложения.")
    if stage == "remote":
        return tr("NBT command failed or the session ended. Check iDrive and reconnect before retrying.",
                  "Ошибка команды NBT или сеанс прерван. Проверьте iDrive и повторно подключитесь.")
    if isinstance(error, paramiko.AuthenticationException):
        if auth_timed_out(error):
            return tr("SSH authentication timed out. Retry when NBT is ready.",
                      "Истекло время авторизации SSH. Дождитесь загрузки NBT.")
        return tr("SSH login failed. Check the root password, keyboard layout and password login.",
                  "Вход по SSH отклонён. Проверьте пароль root, раскладку и доступ по паролю.")
    if isinstance(error, socket.gaierror):
        return tr("Host not found. Check the NBT address.", "Адрес не найден. Проверьте адрес NBT.")
    if isinstance(error, paramiko.ssh_exception.NoValidConnectionsError):
        error = next(iter(error.errors.values()), error)
    number = getattr(error, "winerror", None) or getattr(error, "errno", None)
    if port == "22/31" and isinstance(error, ConnectionRefusedError):
        return tr("No SSH banner on ports 22 or 31. Check the address or enter the port manually.",
                  "Нет приветствия SSH на портах 22 и 31. Проверьте адрес или введите порт вручную.")
    if isinstance(error, ConnectionRefusedError) or number == 10061:
        return tr(f"Port {port} refused the connection. Check the NBT address and enable SSH.",
                  f"Порт {port} отклонил подключение. Проверьте адрес NBT и включён ли SSH.")
    if banner_failed(error):
        return tr(f"No valid SSH banner on port {port}. Wait for iDrive or check the port.",
                  f"Нет корректного приветствия SSH на порту {port}. Дождитесь загрузки iDrive или проверьте порт.")
    if isinstance(error, (paramiko.SSHException, EOFError, ConnectionResetError)):
        return tr(f"SSH handshake failed. Check that port {port} serves SSH and iDrive has finished starting.",
                  f"Не удалось согласовать SSH. Проверьте службу SSH на порту {port} и дождитесь запуска iDrive.")
    if isinstance(error, TimeoutError) or number == 10060:
        return tr("NBT did not respond in time. Check ENET, NBT power, IP address and firewall.",
                  "NBT не ответил вовремя. Проверьте кабель ENET, питание NBT, IP-адрес и брандмауэр.")
    if number in (10049, 10050, 10051, 10065, 101, 113):
        return tr("Network unreachable. Check ENET, Ethernet adapter and IPv4 settings.",
                  "Сеть недоступна. Проверьте ENET, адаптер Ethernet и настройки IPv4.")
    return tr("Connection failed. Check the NBT address and network.", "Ошибка подключения. Проверьте адрес NBT и сеть.")


def display_reply(text):
    if not RU:
        return text
    translations = {
        "ETCH_CLEAR 214": "ID плагина 214: конфликтов не найдено.",
        "ETCH_UNKNOWN": "ID плагина: результат проверки неизвестен.",
        "Plugin ID check failed. Installation stopped.": "Проверка ID плагина не пройдена. Установка остановлена.",
        "Plugin ID changed. Installation stopped.": "ID плагина изменился. Установка остановлена.",
        "Installer busy. If interrupted, restart iDrive and retry.": "Установщик занят. Если работа прервалась, перезапустите iDrive и повторите.",
        "Plugin removed. Restart iDrive.": "Плагин удалён. Перезапустите iDrive.",
        "Switching is blocked. Installation is for diagnostics only.": "Переключение заблокировано. Установка только для диагностики.",
        "Identification incomplete. Installation blocked.": "Блоки не определены. Установка заблокирована.",
        "NbtXDrive is already installed. Uninstall it before installing another release.": "NBTxDrive уже установлен. Сначала удалите предыдущую версию.",
        "Installation verified. Restart iDrive.": "Установка проверена. Перезапустите iDrive.",
        "All seven files match this installer.": "Все семь файлов совпадают с пакетом установщика.",
        "Already installed. All seven files match.": "Плагин уже установлен. Все семь файлов совпадают.",
        "Files differ from this installer. Check the versions.": "Есть отличия от пакета. Сверьте версии.",
        "Previous installation restored. Check the version and retry.": "Прежняя установка восстановлена. Проверьте версию и повторите.",
        "Update failed. Previous installation restored.": "Ошибка обновления. Прежняя установка восстановлена.",
        "Installation failed. No plugin installed.": "Ошибка установки. Плагин не установлен.",
        "NBT Plugins folder unavailable. Installation did not start. Check the HMI plugin directory.": "Нет доступа к каталогу Plugins на NBT. Установка не началась. Проверьте каталог плагинов HMI.",
        "Plugin directory unavailable.": "Папка плагина недоступна.",
        "Installation changed. Check again.": "Установка изменилась. Повторите проверку.",
        "Unexpected files in plugin directory. Update stopped.": "В папке плагина есть посторонние файлы. Обновление остановлено.",
        "Unsafe plugin path. No replacement performed.": "Небезопасный путь к плагину. Замена отменена.",
        "Unfinished update. Previous files retained. Do not uninstall.": "Обновление прервано. Прежние файлы сохранены. Не удаляйте плагин.",
    }
    for prefix, label in (("MISSING", "Отсутствует"), ("DIFF", "Отличается"), ("PERMISSIONS", "Нет прав на запуск")):
        text = text.replace(prefix + ": ", label + ": ")
    return "\n".join(translations.get(line, line) for line in text.splitlines())

def connection_detail(text):
    """Explain only bounded, structured information from the diagnostic worker."""
    lines=text.replace("\r", "").splitlines()
    most=[m.groups() for row in lines if (m:=re.fullmatch(r"XDRIVE MOST (ready|no_attach|link_invalid|no_tunnel|open_failed) attached=([01]) tunnel=[0-9A-Fa-f]{4}",row))]
    minors=[m[1] for row in lines if (m:=re.fullmatch(r"XDRIVE MOST_REQUESTED (4[.][34])",row))]
    status=[m[1] for row in lines if (m:=re.fullmatch(r"XDRIVE STATUS (Verified|Manual|Manual candidate|Diagnostic only|Identification failed)",row))]
    results={name:(kind,nrc) for row in lines if (m:=re.fullmatch(r"XDRIVE ECU_CHECK (DSC|LMV|EGS|EME|DDE) (ok|invalid_response|timeout|link_lost|send_failed|wait_error|ecu_negative|tunnel_negative|unknown) nrc=([0-9A-Fa-f]{2})",row)) for name,kind,nrc in [m.groups()]}
    ssh=tr("SSH connected", "SSH подключён")
    if any(row.startswith("TRACE transport result=watchdog_timeout") for row in lines):
        return ssh+" · "+tr("Diagnostic time limit exceeded. Wait for iDrive; recheck and save logs.","Время диагностики истекло. Дождитесь загрузки iDrive, повторите проверку и сохраните логи.")
    if most and most[-1][0]!="ready":
        reason={"no_attach":tr("MOST service did not attach. Check original NBT and firmware.","Служба MOST не подключилась. Проверьте тип NBT и прошивку."),
                "link_invalid":tr("MOST link or registry changed. Wait; do not retry an uncertain operation.","Связь или реестр MOST изменились. Дождитесь загрузки, не повторяйте неясную операцию."),
                "no_tunnel":tr("MOST diagnostic tunnel not found. Wait for iDrive and ignition.","Диагностический туннель MOST не найден. Проверьте зажигание и загрузку iDrive."),
                "open_failed":tr("MOST service could not open. Check NBT compatibility and firmware.","Не удалось открыть службу MOST. Проверьте совместимость NBT и прошивку.")}[most[-1][0]]
        return ssh+" · "+reason
    route=("MOST "+minors[-1]+tr(" (requested)"," (запрошен)")) if minors else ("MOST" if most else tr("Diagnostic check", "Диагностика"))
    if status and status[-1]=="Verified":
        return ssh+" · "+route+" · "+tr("ECU profile matched", "Профиль ECU совпал")
    if status and status[-1] in ("Manual","Manual candidate"):
        return ssh+" · "+route+" · "+tr("Manual gearbox: CDS and neutral required in iDrive", "МКПП: подтверждение CDS и нейтрали в iDrive")
    if status and status[-1]=="Diagnostic only":
        return ssh+" · "+route+" · "+tr("Unknown ECU combination; diagnostics only. Save logs.", "Комбинация ECU не подтверждена; только диагностика. Сохраните логи.")
    labels={"timeout":tr("no reply","нет ответа"),"invalid_response":tr("invalid ID","некорректный ID"),
            "link_lost":tr("link lost","связь потеряна"),"send_failed":tr("request failed","запрос не отправлен"),
            "wait_error":tr("wait error","ошибка ожидания"),"ecu_negative":tr("ECU refusal","отказ блока"),
            "tunnel_negative":tr("tunnel refusal","отказ туннеля"),"unknown":tr("unknown","неизвестно")}
    problems=[]
    for name in ("DSC","LMV","EGS","EME","DDE"):
        if name in results and results[name][0]!="ok":
            kind,nrc=results[name]
            detail=labels[kind]+(f" ({nrc.upper()})" if kind in ("ecu_negative","tunnel_negative") else "")
            problems.append(f"{name}: {detail}")
    if problems:
        return ssh+" · "+route+" · "+"; ".join(problems)+". "+tr("Check ignition; save logs.","Проверьте зажигание; сохраните логи.")
    return ssh+" · "+route+" · "+tr("Identification incomplete. Save logs.","Идентификация не завершена. Сохраните логи.")


def gearbox_label(text):
    values=re.findall(r"^XDRIVE GEARBOX (Automatic|Manual|Manual candidate|Unknown)$", text.replace("\r", ""), re.MULTILINE)
    if len(values)!=1 or values[0]=="Unknown":
        return tr("Gearbox unknown", "КПП неизвестна")
    if values[0]=="Automatic":
        return tr("Automatic gearbox", "АКПП")
    if values[0]=="Manual":
        return tr("Manual gearbox (CDS)", "МКПП (CDS)")
    return tr("Manual gearbox candidate (diagnostic only)", "МКПП предположительно (только диагностика)")


def drive_state(text):
    """Last readout from the same check, never infer state from Verified alone."""
    def byte(name):
        values = re.findall(r"^XDRIVE " + name + r" ([0-9A-Fa-f]{2})$", text, re.M)
        return values[0].upper() if len(values) == 1 else "--"

    text = text.replace("\r", "")
    function, qualifier = byte("DSC_LMV_FUNCTION"), byte("QUALIFIER")
    state = tr("Unknown", "Статус не определён")
    if "XDRIVE STATUS Verified" in text.splitlines() or "XDRIVE STATUS Manual" in text.splitlines():
        if function == "01" and qualifier == "20":
            state = "ON"
        elif function == "00" and qualifier in ("28", "70", "E8"):
            state = "OFF"
        elif function == "00" and qualifier == "E0":
            state = tr("Standby", "Ожидание")
        elif qualifier == "60" and function != "--":
            state = tr("Fallback", "Резервный режим")
    return f"xDrive · {state}  (DSC/LMV {function}/{qualifier})"
