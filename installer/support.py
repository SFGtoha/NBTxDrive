"""Windows language, public releases and connection diagnostics."""
import ctypes
import json
import re
import socket
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import paramiko


def russian():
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


def diagnosis(error, stage, port=DEFAULT_SSH_PORT):
    if isinstance(error, (HostChanged, paramiko.BadHostKeyException)):
        return tr("NBT key changed. Connection blocked. Verify the car and address. See README before resetting trust.",
                  "Ключ NBT изменился. Подключение заблокировано. Проверьте автомобиль и адрес. См. инструкцию в README.")
    if isinstance(error, HostStoreError):
        return tr("Cannot access saved NBT keys. Check permissions in LocalAppData.",
                  "Нет доступа к ключам NBT. Проверьте права в LocalAppData.")
    if stage == "remote":
        return tr("NBT command failed or the session ended. Check iDrive and reconnect before retrying.",
                  "Ошибка команды NBT или сеанс прерван. Проверьте iDrive и повторно подключитесь.")
    if isinstance(error, paramiko.AuthenticationException):
        if "timeout" in str(error).lower():
            return tr("SSH authentication timed out. Retry when NBT is ready.",
                      "Истекло время авторизации SSH. Дождитесь загрузки NBT.")
        return tr("SSH login failed. Check the root password, keyboard layout and password login.",
                  "Вход по SSH отклонён. Проверьте пароль root, раскладку и доступ по паролю.")
    if isinstance(error, socket.gaierror):
        return tr("Host not found. Check the NBT address.", "Адрес не найден. Проверьте адрес NBT.")
    if isinstance(error, paramiko.ssh_exception.NoValidConnectionsError):
        error = next(iter(error.errors.values()), error)
    number = getattr(error, "winerror", None) or getattr(error, "errno", None)
    if isinstance(error, ConnectionRefusedError) or number == 10061:
        return tr(f"Port {port} refused the connection. Check the NBT address and enable SSH.",
                  f"Порт {port} отклонил подключение. Проверьте адрес NBT и включён ли SSH.")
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
        "Plugin directory unavailable.": "Папка плагина недоступна.",
        "Installation changed. Check again.": "Установка изменилась. Повторите проверку.",
        "Unexpected files in plugin directory. Update stopped.": "В папке плагина есть посторонние файлы. Обновление остановлено.",
        "Unsafe plugin path. No replacement performed.": "Небезопасный путь к плагину. Замена отменена.",
        "Unfinished update. Previous files retained. Do not uninstall.": "Обновление прервано. Прежние файлы сохранены. Не удаляйте плагин.",
    }
    for prefix, label in (("MISSING", "Отсутствует"), ("DIFF", "Отличается"), ("PERMISSIONS", "Нет прав на запуск")):
        text = text.replace(prefix + ": ", label + ": ")
    return "\n".join(translations.get(line, line) for line in text.splitlines())
