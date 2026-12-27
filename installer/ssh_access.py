"""Orchestration for a separately licensed, verified SSH companion executable."""
from dataclasses import dataclass
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile

from support import tr

PROVIDER_REV = "fcfe56a31e7bd2a624508b0e6756096f0be67c6a"
PROVIDER_URL = f"https://github.com/mmsa-tech/nbt-tool/tree/{PROVIDER_REV}/app"
PROVIDER_FILES = {
    "nbt_ssh_open.py": "6458d0ff71e7adee35540a3a7028bbb3cddcdf93cdeea2d7e932fb0b998eeee6",
    "vpn_link.py": "256259f088b3c886fa400c228d2c6d35d74b9662b1b8e77f4009599ed72e25d0",
}
MAX_SOURCE = 256 * 1024
MAX_REPLY = 64 * 1024
MAX_BINARY = 80 * 1024 * 1024
ROOT = Path(__file__).resolve().parent


class AccessError(RuntimeError):
    """Fixed messages; never include provider stdout, VIN, keys or credentials."""


_ACCESS_RU = {
    "SSH companion missing or integrity check failed. Extract the complete installer package.": "Компонент SSH отсутствует или повреждён. Распакуйте полный архив установщика.",
    "Only an explicit ENET link-local IPv4 is supported.": "Поддерживается только явный локальный IPv4-адрес ENET.",
    "No matching ENET route.": "Не найден маршрут ENET. Проверьте кабель и сетевой адаптер.",
    "Select the pinned NBT Tool nbt_ssh_open.py source.": "Выберите проверенный файл nbt_ssh_open.py из NBT Tool.",
    "Both pinned provider files are required.": "В одной папке должны быть оба файла провайдера.",
    "Cannot read the selected provider.": "Не удалось прочитать выбранный провайдер.",
    "Provider revision does not match the reviewed files.": "Версия провайдера не совпадает с проверенной. Открытие заблокировано.",
    "Python 3.12 must already be installed for this optional provider.": "Для этого провайдера требуется установленный Python 3.12.",
    "ENET addresses must identify separate devices.": "Адреса ENET должны принадлежать разным устройствам.",
    "Exactly one ENET gateway must be detected. No diagnostic opening requested.": "Нужно обнаружить ровно один шлюз ENET. Открытие SSH не выполнялось.",
    "Original NBT identity/address not confirmed. No opening requested.": "Оригинальная NBT или её адрес не подтверждены. Открытие не выполнялось.",
    "SSH was not explicitly closed; check ENET and power. No opening requested.": "Не подтверждено, что SSH закрыт. Проверьте ENET и питание. Открытие не выполнялось.",
    "Provider timed out. Check NBT state before any new attempt.": "Истекло время работы провайдера. Проверьте состояние NBT перед новой попыткой.",
    "SSH opening was not confirmed. Do not repeat automatically.": "Открытие SSH не подтверждено. Не повторяйте автоматически.",
    "Provider did not complete successfully.": "Провайдер завершился с ошибкой.",
}


def display_error(error):
    message = str(error)
    return tr(message, _ACCESS_RU.get(message, message))


def link_local(value):
    try:
        ip = ipaddress.IPv4Address(value)
    except ValueError as error:
        raise AccessError("Only an explicit ENET link-local IPv4 is supported.") from error
    if not ip.is_link_local or ip.packed[2] in (0, 255):
        raise AccessError("Only an explicit ENET link-local IPv4 is supported.")
    return str(ip)


def default_local_ip(host):
    host = link_local(host)
    # UDP connect chooses a local route; no datagram is sent.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect((host, 22))
            return link_local(sock.getsockname()[0])
        except OSError as error:
            raise AccessError("No matching ENET route.") from error


def provider_sources(path):
    selected = Path(path)
    if selected.name != "nbt_ssh_open.py" or selected.is_symlink() or not selected.is_file():
        raise AccessError("Select the pinned NBT Tool nbt_ssh_open.py source.")
    sources = {}
    for name, digest in PROVIDER_FILES.items():
        p = selected.parent / name
        if p.is_symlink() or not p.is_file():
            raise AccessError("Both pinned provider files are required.")
        try:
            with p.open("rb") as f:
                data = f.read(MAX_SOURCE + 1)
        except OSError as error:
            raise AccessError("Cannot read the selected provider.") from error
        if len(data) > MAX_SOURCE or hashlib.sha256(data).hexdigest() != digest:
            raise AccessError("Provider revision does not match the reviewed files.")
        sources[name] = data
    return sources


def companion_paths():
    name = "nbt-ssh-access.exe" if sys.platform == "win32" else "nbt-ssh-access"
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable).resolve()
        base = executable.parents[3] if sys.platform == "darwin" else executable.parent
        return base / "Docs" / "SSH" / name, ROOT / "ssh-provider.sha256"
    build = ROOT / "build" / "ssh-provider"
    return build / name, build / "ssh-provider.sha256"


def companion_bytes(binary, digest_file):
    failure = "SSH companion missing or integrity check failed. Extract the complete installer package."
    try:
        if binary.is_symlink() or digest_file.is_symlink():
            raise AccessError(failure)
        with digest_file.open("rb") as stream:
            digest = stream.read(80).decode("ascii").strip()
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise AccessError(failure)
        with binary.open("rb") as stream:
            data = stream.read(MAX_BINARY + 1)
        if not data or len(data) > MAX_BINARY or hashlib.sha256(data).hexdigest() != digest:
            raise AccessError(failure)
        return data
    except (OSError, UnicodeError) as error:
        raise AccessError(failure) from error


def bundled_provider(host, local):
    binary, digest = companion_paths()
    companion_bytes(binary, digest)
    return Provider(binary, host, local, digest_file=digest)


@dataclass(frozen=True)
class AccessResult:
    gateway: str
    host: str
    btld: str
    already_open: bool


class Provider:
    def __init__(self, path, host, local, gateway=None, digest_file=None):
        self.path = Path(path)
        self.digest_file = Path(digest_file) if digest_file else companion_paths()[1]
        self.host = link_local(host)
        self.local = link_local(local)
        self.gateway = link_local(gateway) if gateway else None
        if self.host == self.local or self.gateway in (self.host, self.local):
            raise AccessError("ENET addresses must identify separate devices.")
        self.checked = None

    def _invoke(self, action, gateway=None, btld=None):
        if action not in ("discover", "check", "open"):
            raise AccessError("Unsupported access operation.")
        # Verify again; execute a private copy of exactly the checked bytes.
        binary = companion_bytes(self.path, self.digest_file)
        with tempfile.TemporaryDirectory(prefix="nbtxdrive-access-") as tmp:
            root = Path(tmp)
            executable = root / self.path.name
            executable.write_bytes(binary)
            executable.chmod(0o700)
            destination = root / "reply.json"
            args = [str(executable),
                "--" + action, "--local-ip", self.local, "--vpn", "off",
                "--timeout", "8", "--pending-timeout", "20", "--wait", "20",
                "--json", str(destination)]
            if gateway:
                args += ["--gateway", gateway]
            if action == "open":
                args += ["--hu-ip", self.host, "--expect-btld", btld]
                # Deliberately never use --checked: provider rechecks BTLD and
                # reported address immediately before attempting opening.
            try:
                opts = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
                env = os.environ.copy()
                env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
                completed = subprocess.run(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=85, **opts)
                if destination.is_symlink() or not destination.is_file():
                    raise AccessError("Provider returned no structured result. Do not retry opening automatically.")
                with destination.open("rb") as f:
                    data = f.read(MAX_REPLY + 1)
                if len(data) > MAX_REPLY:
                    raise AccessError("Provider result too large.")
                result = json.loads(data)
            except subprocess.TimeoutExpired as error:
                raise AccessError("Provider timed out. Check NBT state before any new attempt.") from error
            except (OSError, ValueError) as error:
                raise AccessError("Provider did not complete successfully.") from error
            if not isinstance(result, dict):
                raise AccessError("Invalid provider result.")
            return completed.returncode, result

    def check(self):
        self.checked = None
        gateway = self.gateway
        if gateway is None:
            code, data = self._invoke("discover")
            values = data.get("gateways")
            if code or not isinstance(values, list) or len(values) != 1:
                raise AccessError("Exactly one ENET gateway must be detected. No diagnostic opening requested.")
            gateway = link_local(values[0])
            if gateway in (self.host, self.local):
                raise AccessError("Gateway address conflicts with selected ENET addresses.")
        code, data = self._invoke("check", gateway)
        # With --check, do not pass an explicit --hu-ip: require the provider
        # to read the head-unit address from the diagnosed NBT.
        btld = data.get("btld_full")
        if (code not in (0, 3) or data.get("gateway") != gateway or data.get("hu_ip") != self.host or
            data.get("supported_nbt") is not True or data.get("btld_number") != "00001275" or
            not isinstance(btld, str) or not re.fullmatch(r"BTLD_00001275_\d{3}_\d{3}_\d{3}", btld) or
            data.get("open_sequence_started") is not False):
            raise AccessError("Original NBT identity/address not confirmed. No opening requested.")
        already_open = (code == 0 and data.get("ssh_banner_verified") is True
                        and data.get("ssh_port") == "open")
        if not already_open and not (code == 3 and data.get("ssh_port") == "closed"):
            raise AccessError("SSH was not explicitly closed; check ENET and power. No opening requested.")
        self.checked = AccessResult(gateway, self.host, btld, already_open)
        return self.checked

    def open(self, checked, confirmed):
        if checked is None or checked != self.checked or not confirmed:
            raise AccessError("Opening was not explicitly authorized for the checked NBT.")
        self.checked = None  # one attempt only, even after a failure
        if checked.already_open:
            return checked
        code, data = self._invoke("open", checked.gateway, checked.btld)
        if (code or data.get("success") is not True or data.get("ssh_banner_verified") is not True or
                data.get("ssh_port") != "open" or data.get("supported_nbt") is not True or
                data.get("btld_full") != checked.btld or data.get("gateway") != checked.gateway or
                data.get("hu_ip") != checked.host):
            raise AccessError("SSH opening was not confirmed. Do not repeat automatically.")
        return AccessResult(checked.gateway, checked.host, checked.btld, True)
