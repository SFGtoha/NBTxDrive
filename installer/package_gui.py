"""Package an already built Windows GUI with the documentation and notices."""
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
    raise SystemExit("Expected a version such as v0.1.3-beta")

if version != (installer / "version.txt").read_text().strip():
    raise SystemExit("Package version must match installer/version.txt")
dist = installer / "dist"
archive = dist / f"NBTxDrive-{version}-windows.zip"
python = Path(sys.base_prefix)
files = {name: repo / name for name in (
    "README.md", "README.ru.md", "NOTICE.md", "COMPATIBILITY.md",
    "LICENSE", "LICENSE.NBT-AAD.md", "LICENSE.iDriveDeck",
    "images/installer.jpg", "images/f15-idrive-xdrive.png",
)}
exe = "NBTxDrive-Installer-GUI.exe"
files[exe] = dist / exe
for name in ("nbt_reset.c", "hsfz.h", "LICENSE-GPL-3.0.txt"):
    files["nbt_reset-source/" + name] = installer / "reboot" / name
files["third-party/Python-LICENSE.txt"] = python / "LICENSE.txt"
files["third-party/Tk-license.terms"] = python / "tcl/tk8.6/license.terms"
files["third-party/Tcl-license.terms"] = installer / "Tcl-license.terms"
for package in ("paramiko", "bcrypt", "cryptography", "PyNaCl", "cffi", "pycparser",
                "pyinstaller", "pywin32-ctypes"):
    dep = distribution(package)
    notices = [item for item in dep.files if item.name.lower().startswith(("license", "copying", "notice"))]
    if not notices:
        raise SystemExit(f"Missing license for {package}")
    for item in notices:
        files[f"third-party/{package}/{item.name}"] = dep.locate_file(item)

with ZipFile(archive, "w", ZIP_DEFLATED) as output:
    for name, path in files.items():
        if name in ("README.md", "README.ru.md"):
            guide = path.read_text(encoding="utf-8")
            current = re.search(r"/releases/download/([^/]+)/", guide)
            if not current:
                raise SystemExit(f"Missing download URL in {name}")
            guide = guide.replace("/releases/download/" + current.group(1) + "/", "/releases/download/" + version + "/")
            output.writestr(name, guide)
        else:
            output.write(path, name)
with ZipFile(archive) as check:
    if check.testzip() or set(check.namelist()) != set(files):
        raise SystemExit("Invalid ZIP")
digest = hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
print(archive, digest)
