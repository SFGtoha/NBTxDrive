#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "$(uname -s)" != Darwin ]]; then
    echo "Build this app on macOS."
    exit 1
fi
python3 -c 'import tkinter,sys; assert sys.version_info >= (3,10), "Python 3.10+ with Tk required"'
python3 -m venv .venv-mac
py=.venv-mac/bin/python
"$py" -m pip install -r requirements-gui.txt
"$py" gui.py --self-test
"$py" build_ssh_provider.py
"$py" -m PyInstaller --clean --noconfirm --windowed --onedir --name NBTxDrive \
    --add-data 'version.txt:.' --add-data 'build/ssh-provider/ssh-provider.sha256:.' --add-data 'remote.sh:.' --add-data 'payload.zip:.' \
    --add-data 'nbt_compare:.' --add-data 'reboot/nbt_reset:reboot' gui.py
dist/NBTxDrive.app/Contents/MacOS/NBTxDrive --self-test
echo "Ready: dist/NBTxDrive.app"
