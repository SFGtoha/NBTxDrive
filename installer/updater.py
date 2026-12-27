"""Authenticated-origin release checks and side-by-side desktop updates.

No app is ever installed on NBT by this module. The current desktop executable
is preserved, and a verified new copy is launched only on explicit UI action.
"""
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile

from support import app_data, version_key

REPO_API = "https://api.github.com/repos/SFGtoha/NBTxDrive/releases?per_page=100"
REPO_DOWNLOAD = "https://github.com/SFGtoha/NBTxDrive/releases/download"
MAX_ARCHIVE = 100 * 1024 * 1024
MAX_EXTRACTED = 350 * 1024 * 1024
MAX_FILES = 4000
HOSTS = {"api.github.com", "github.com", "release-assets.githubusercontent.com",
         "objects.githubusercontent.com", "github-releases.githubusercontent.com"}
EXE = "NBTxDrive-Installer-GUI.exe"
APP = "NBTxDrive.app"


class UpdateError(ValueError):
    """Fixed diagnostic codes only; don't expose signed URLs or local paths."""


def checked_url(url):
    p = urlparse(url)
    if p.scheme != "https" or p.hostname not in HOSTS or p.username or p.password or p.port not in (None, 443):
        raise UpdateError("untrusted download destination")
    return url


class ReleaseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        checked_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url, timeout=15):
    opener = build_opener(ReleaseRedirect())
    return opener.open(Request(checked_url(url), headers={
        "User-Agent": "NBTxDrive-Installer", "Accept": "application/vnd.github+json" if url == REPO_API else "*/*"
    }), timeout=timeout)


def target_for(system=None, machine=None):
    system = system or sys.platform
    machine = (machine or platform.machine()).lower()
    if system == "win32" and machine in ("amd64", "x86_64"):
        return "windows"
    if system == "darwin" and machine in ("arm64", "x86_64"):
        return "macos-" + machine
    return None


@dataclass(frozen=True)
class Release:
    tag: str
    target: str
    name: str
    size: int
    digest: str | None
    usable: bool

    @property
    def url(self):
        return f"{REPO_DOWNLOAD}/{self.tag}/{self.name}"

    @property
    def checksum_url(self):
        return self.url + ".sha256"


def select_release(data, current, target):
    if not isinstance(data, list):
        raise UpdateError("invalid release list")
    allow_beta = "-beta" in current
    candidates = []
    for item in data:
        if not isinstance(item, dict) or item.get("draft"):
            continue
        tag = item.get("tag_name")
        if not isinstance(tag, str):
            continue
        try:
            order = version_key(tag)
        except ValueError:
            continue
        if not allow_beta and ("-beta" in tag or item.get("prerelease")):
            continue
        candidates.append((order, item))
    if not candidates:
        return None
    item = max(candidates, key=lambda x: x[0])[1]
    tag = item["tag_name"]
    name = f"NBTxDrive-{tag}-{target}.zip"
    assets = item.get("assets")
    if not isinstance(assets, list):
        assets = []
    matches = [a for a in assets if isinstance(a, dict) and a.get("name") == name]
    checksums = [a for a in assets if isinstance(a, dict) and a.get("name") == name + ".sha256"]
    asset = matches[0] if len(matches) == 1 else {}
    checksum = checksums[0] if len(checksums) == 1 else {}
    size = asset.get("size", 0)
    digest = asset.get("digest")
    valid_digest = digest is None or (isinstance(digest, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", digest))
    expected = f"{REPO_DOWNLOAD}/{tag}/{name}"
    usable = bool(target and type(size) is int and 0 < size <= MAX_ARCHIVE and valid_digest
                  and asset.get("browser_download_url") == expected
                  and checksum.get("browser_download_url") == expected + ".sha256")
    return Release(tag, target or "", name, size if type(size) is int else 0,
                   digest[7:] if isinstance(digest, str) and valid_digest else None, usable)


def latest_update(current, target=None):
    target = target if target is not None else target_for()
    with request(REPO_API, timeout=8) as response:
        raw = response.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise UpdateError("release metadata too large")
    return select_release(json.loads(raw), current, target)


def decode_checksum(raw, name):
    if len(raw) > 1024:
        raise UpdateError("invalid checksum")
    try:
        text = raw.decode("ascii").strip()
    except UnicodeError as error:
        raise UpdateError("invalid checksum") from error
    m = re.fullmatch(r"([0-9A-Fa-f]{64})[ \t]+\*?" + re.escape(name), text)
    if not m:
        raise UpdateError("checksum filename mismatch")
    return m[1].lower()


def download_verified(release, path):
    with request(release.checksum_url) as response:
        expected = decode_checksum(response.read(1025), release.name)
    if release.digest and release.digest != expected:
        raise UpdateError("release checksum disagreement")
    digest = hashlib.sha256()
    size = 0
    deadline = time.monotonic() + 180
    with request(release.url) as response, path.open("xb") as output:
        while True:
            if time.monotonic() >= deadline:
                raise UpdateError("download deadline exceeded")
            block = response.read(65536)
            if not block:
                break
            size += len(block)
            if size > release.size or size > MAX_ARCHIVE:
                raise UpdateError("download size exceeded")
            output.write(block)
            digest.update(block)
    if size != release.size or digest.hexdigest() != expected:
        raise UpdateError("download checksum or size mismatch")


def safe_parts(name):
    if not name or "\\" in name or ":" in name or "\x00" in name:
        raise UpdateError("unsafe archive path")
    path = PurePosixPath(name.rstrip("/"))
    parts = name.rstrip("/").split("/")
    if path.is_absolute() or any(p in ("", ".", "..") or p.endswith((" ", "."))
                               or any(ord(c) < 32 or c in '<>:"|?*' for c in p)
                               or re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", p)
                               for p in parts):
        raise UpdateError("unsafe archive path")
    return tuple(parts)


def archive_entries(archive, target):
    entries = archive.infolist()
    if not entries or len(entries) > MAX_FILES or sum(x.file_size for x in entries) > MAX_EXTRACTED:
        raise UpdateError("archive limits exceeded")
    app = EXE if target == "windows" else APP
    paths, symlinks = {}, {}
    for entry in entries:
        # ZipInfo normalizes backslashes on Windows and truncates NULs.
        # Validate the original filename before trusting its normalized form.
        parts = safe_parts(entry.orig_filename)
        if entry.filename != entry.orig_filename:
            raise UpdateError("archive filename normalized unexpectedly")
        key = tuple(p.casefold() for p in parts)
        if key in paths or parts[0] not in ("Docs", app):
            raise UpdateError("unexpected or duplicate archive path")
        paths[key] = (parts, entry)
        mode = entry.external_attr >> 16
        kind = stat.S_IFMT(mode)
        if kind == stat.S_IFLNK:
            if target == "windows" or parts[0] != APP or entry.file_size > 1024:
                raise UpdateError("unexpected archive link")
            value = archive.read(entry).decode("utf-8")
            if "\\" in value or ":" in value or "\x00" in value or value.startswith("/"):
                raise UpdateError("unsafe bundle link")
            symlinks[key] = tuple(p.casefold() for p in value.split("/"))
        elif kind not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise UpdateError("unexpected archive file type")
        elif (entry.is_dir() and kind == stat.S_IFREG) or (not entry.is_dir() and kind == stat.S_IFDIR):
            raise UpdateError("archive file type mismatch")
        if target == "windows" and parts[0] == EXE and len(parts) != 1:
            raise UpdateError("invalid Windows package")
    # Ensure no archive entry is extracted through a link/file ancestor. For mac
    # permit only links inside the bundle (PyInstaller's normal layout).
    for key in paths:
        for i in range(1, len(key)):
            ancestor = paths.get(key[:i])
            if ancestor and (key[:i] in symlinks or not ancestor[1].is_dir()):
                raise UpdateError("archive path traverses a file or link")
    for key in symlinks:
        # Resolve the virtual POSIX path component-by-component. Resolving
        # symlinks before '..' is essential; lexical normalization alone can
        # approve a link which escapes after following a nested link.
        pending = list(key)
        resolved = []
        hops = 0
        while pending:
            part = pending.pop(0)
            if part in ("", "."):
                continue
            if part == "..":
                if len(resolved) <= 1:
                    raise UpdateError("bundle link escapes app")
                resolved.pop()
                continue
            resolved.append(part)
            link = symlinks.get(tuple(resolved))
            if link is not None:
                hops += 1
                if hops > 64:
                    raise UpdateError("bundle link cycle")
                resolved.pop()
                pending[0:0] = link
        dest = tuple(resolved)
        if not dest or dest[0] != APP.casefold() or not any(p[:len(dest)] == dest for p in paths):
            raise UpdateError("invalid bundle link target")
    expected = (EXE.casefold(),) if target == "windows" else (APP.casefold(), "contents", "macos", "nbtxdrive")
    if expected not in paths or paths[expected][1].is_dir() or expected in symlinks:
        raise UpdateError("installer executable missing")
    return list(paths.values())


def unpack_verified(zip_path, destination, target):
    with ZipFile(zip_path) as archive:
        entries = archive_entries(archive, target)
        if target == "windows":
            for parts, entry in entries:
                path = destination.joinpath(*parts)
                if entry.is_dir():
                    path.mkdir(parents=True, exist_ok=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry) as source, path.open("xb") as output:
                        shutil.copyfileobj(source, output, 65536)
            return destination / EXE
    if sys.platform != "darwin" or target != target_for():
        raise UpdateError("macOS extraction requires matching macOS host")
    # Keep macOS bundle executable permissions and normal relative symlinks.
    subprocess.run(["/usr/bin/ditto", "-x", "-k", str(zip_path), str(destination)],
                   check=True, timeout=90)
    app = destination / APP
    executable = app / "Contents/MacOS/NBTxDrive"
    if not executable.is_file() or executable.is_symlink() or not os.access(executable, os.X_OK):
        raise UpdateError("invalid macOS bundle")
    for path in app.rglob("*"):
        if path.is_symlink() and not path.resolve().is_relative_to(app):
            raise UpdateError("bundle link escapes app")
    return app


def prepare_update(release, current, parent=None):
    if (not release.usable or release.target != target_for() or
            release.name != f"NBTxDrive-{release.tag}-{release.target}.zip" or
            not 0 < release.size <= MAX_ARCHIVE or version_key(release.tag) <= version_key(current)):
        raise UpdateError("no compatible newer release")
    parent = Path(parent or app_data() / "updates")
    parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=release.tag + "-", dir=parent))
    try:
        zip_path = stage / release.name
        download_verified(release, zip_path)
        extracted = stage / "package"
        extracted.mkdir()
        executable = unpack_verified(zip_path, extracted, release.target)
        # Keep the verified ZIP and the old installer. No in-place overwrite.
        return executable
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def launch_update(path):
    path = Path(path)
    if sys.platform == "win32" and path.name == EXE and path.is_file():
        subprocess.Popen([str(path)], cwd=str(path.parent), close_fds=True)
    elif sys.platform == "darwin" and path.name == APP and path.is_dir():
        subprocess.run(["/usr/bin/open", "-n", str(path)], check=True, timeout=15)
    else:
        raise UpdateError("unsupported update executable")
