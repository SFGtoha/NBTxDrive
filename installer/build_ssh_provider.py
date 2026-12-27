"""Build a separately licensed, pinned SSH companion. Never open a connection.

This is a release-build step, not an installer runtime download. The upstream
source/license are packaged alongside the independent executable, not imported
or committed into NBTxDrive. All downloaded files are pinned by SHA-256.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen

from ssh_access import PROVIDER_REV, PROVIDER_FILES, MAX_SOURCE

ROOT = Path(__file__).resolve().parent
BASE = f"https://raw.githubusercontent.com/mmsa-tech/nbt-tool/{PROVIDER_REV}/"
LICENSE_SHA = "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986"


def verified_inputs(directory, local=None):
    directory.mkdir(parents=True, exist_ok=True)
    files = {f"app/{name}": digest for name, digest in PROVIDER_FILES.items()}
    files["LICENSE"] = LICENSE_SHA
    for relative, digest in files.items():
        name = Path(relative).name
        if local is not None:
            with (local / name).open("rb") as stream:
                data = stream.read(MAX_SOURCE + 1)
        else:
            with urlopen(BASE + relative, timeout=30) as reply:
                data = reply.read(MAX_SOURCE + 1)
        if len(data) > MAX_SOURCE or hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(f"SSH companion input verification failed: {name}")
        (directory / name).write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Use locally supplied reviewed upstream files, offline")
    args = parser.parse_args()
    root = ROOT / "build" / "ssh-provider"
    sources = root / "Source"
    verified_inputs(sources, args.source)
    # Separate CLI executable with its own runtime; does not link to NBTxDrive.
    binary = root / ("nbt-ssh-access.exe" if sys.platform == "win32" else "nbt-ssh-access")
    binary.unlink(missing_ok=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
                    "--name", "nbt-ssh-access", "--distpath", str(root), "--workpath", str(root / "work"),
                    "--specpath", str(root), str(sources / "nbt_ssh_open.py")], check=True, cwd=sources)
    # Only CLI help, never the network or diagnostic operations.
    help_output = subprocess.run([str(binary), "--help"], capture_output=True, timeout=60, check=True).stdout
    if not all(token in help_output for token in (b"--discover", b"--check", b"--open", b"--json")):
        raise SystemExit("SSH companion CLI smoke test failed")
    (root / "ssh-provider.sha256").write_text(hashlib.sha256(binary.read_bytes()).hexdigest() + "\n", encoding="ascii")
    print("Separate SSH companion built and checked (CLI help only).")


if __name__ == "__main__":
    main()
