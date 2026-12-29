"""Package an already built desktop GUI with the documentation and notices."""
import hashlib
from importlib.metadata import distribution
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZIP_DEFLATED

installer = Path(__file__).resolve().parent
repo = installer.parent
version = sys.argv[1]
if not re.fullmatch(r"v\d+\.\d+\.\d+(?:-beta(?:\.\d+)?)?", version):
    raise SystemExit("Expected vMAJOR.MINOR.PATCH with an optional beta suffix")

if version != (installer / "version.txt").read_text().strip():
    raise SystemExit("Package version must match installer/version.txt")
dist = installer / "dist"
import platform
import shutil
import subprocess
import tempfile

subprocess.run([sys.executable, repo / "tools/compatibility.py", "--check"], check=True)

mac = sys.platform == "darwin"
qt = "--qt" in sys.argv[2:]
if qt and sys.platform != "win32":
    raise SystemExit("The Qt packaging option currently targets Windows")
target = "macos-" + platform.machine() if mac else "windows"
archive = dist / f"NBTxDrive-{version}-{target}.zip"
app = "NBTxDrive.app" if mac else "NBTxDrive-Installer-GUI.exe"
bundle = dist / "NBTxDrive-Installer-GUI" if qt else dist
files = {"Docs/" + name: repo / name for name in (
    "README.md", "README.ru.md", "CHANGELOG.md", "COMPATIBILITY.md", "VEHICLES.csv",
)}
# Preserve the relative links in both guides when the next release is packaged.
files["Docs/docs/INSTALLER-UX.md"] = repo / "docs/INSTALLER-UX.md"
for picture in ("installer-v024-en.png", "installer-v024-ru.png", "installer-v031-en.png", "installer-v031-ru.png"):
    files["Docs/images/"+picture] = repo / "images" / picture
for name in ("NOTICE.md", "LICENSE", "LICENSE.NBT-AAD.md", "LICENSE.iDriveDeck"):
    files["Docs/Licenses/" + name] = repo / name
for name in ("nbt_reset.c", "hsfz.h", "LICENSE-GPL-3.0.txt"):
    files["Docs/nbt_reset-source/" + name] = installer / "reboot" / name
# Companion is a separate program with complete pinned corresponding sources.
provider = installer / "build" / "ssh-provider"
provider_binary = provider / ("nbt-ssh-access" if mac else "nbt-ssh-access.exe")
from ssh_access import companion_bytes
companion_bytes(provider_binary, provider / "ssh-provider.sha256")
files["Docs/SSH/" + provider_binary.name] = provider_binary
files["Docs/SSH/Source/BUILD.txt"] = installer / "ssh-companion-build.txt"
for name in ("nbt_ssh_open.py", "vpn_link.py", "LICENSE"):
    files["Docs/SSH/Source/" + name] = provider / "Source" / name
third = "Docs/Licenses/third-party/"
if mac:
    import sysconfig
    files[third + "Python-LICENSE.txt"] = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    files[third + "Tk-license.terms"] = installer / "Tk-license.terms"
    if platform.machine() == "x86_64":
        files[third + "OpenSSL-LICENSE.txt"] = installer / "build/openssl-license.txt"
else:
    python = Path(sys.base_prefix)
    files[third + "Python-LICENSE.txt"] = python / "LICENSE.txt"
    files[third + "Tk-license.terms"] = python / "tcl/tk8.6/license.terms"
files[third + "Tcl-license.terms"] = installer / "Tcl-license.terms"
packages = ["paramiko", "bcrypt", "cryptography", "PyNaCl", "cffi", "pycparser", "pyinstaller"]
if not mac:
    packages.append("pywin32-ctypes")
for package in packages:
    dep = distribution(package)
    notices = [item for item in dep.files if item.name.lower().startswith(("license", "copying", "notice"))]
    if not notices:
        raise SystemExit(f"Missing license for {package}")
    for item in notices:
        files[f"{third}{package}/{item.name}"] = dep.locate_file(item)

if qt:
    runtime = bundle / "Docs"
    if not (runtime / "PySide6" / "plugins" / "platforms" / "qwindows.dll").is_file():
        raise SystemExit("Qt Windows platform plugin missing")
    notices = installer / "qt_notices"
    for name in ("Qt-README.txt", "LGPL-3.0-only.txt", "GPL-3.0-only.txt"):
        files[third + "Qt/" + name] = notices / name
    for item in runtime.rglob("*"):
        if item.is_file():
            relative = item.relative_to(bundle).as_posix()
            if relative in files:
                raise SystemExit(f"Duplicate package file: {relative}")
            files[relative] = item

with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    for name, path in files.items():
        dest = stage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path.name.startswith("README"):
            guide = path.read_text(encoding="utf-8")
            guide = guide.replace("images/f15-idrive-xdrive.png","https://raw.githubusercontent.com/SFGtoha/NBTxDrive/main/images/f15-idrive-xdrive.png")
            dest.write_text(guide, encoding="utf-8")
        else:
            shutil.copy2(path, dest)
    if mac:
        # Preserve bundle permissions, symlinks and signatures.
        subprocess.run(["ditto", dist / app, stage / app], check=True)
        archive.unlink(missing_ok=True)
        subprocess.run(["ditto", "-c", "-k", "--norsrc", stage, archive], check=True)
        with tempfile.TemporaryDirectory() as extracted:
            subprocess.run(["ditto", "-x", "-k", archive, extracted], check=True)
            subprocess.run([Path(extracted) / app / "Contents/MacOS/NBTxDrive", "--self-test"], check=True)
    else:
        with ZipFile(archive, "w", ZIP_DEFLATED) as output:
            output.write(bundle / app, app)
            for name in files:
                output.write(stage / name, name)
with ZipFile(archive) as check:
    names = set(check.namelist())
    if (check.testzip() or not set(files).issubset(names) or
            {name.split("/")[0] for name in names} != {"Docs", app}):
        raise SystemExit("Invalid ZIP")
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
print(archive, digest)
