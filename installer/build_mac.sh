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
# Recent cryptography releases no longer ship Intel macOS wheels. Building
# against dynamic Homebrew OpenSSL can collide with python.org's libssl.3 in
# a frozen app. Keep the current cryptography release, link OpenSSL statically,
# and fail closed if the dependency still imports shared OpenSSL.
if [[ "$(uname -m)" == x86_64 ]]; then
    openssl_dir="$(brew --prefix openssl@3)"
    test -f "$openssl_dir/lib/libssl.a" && test -f "$openssl_dir/lib/libcrypto.a"
    mkdir -p build
    if [[ -f "$openssl_dir/LICENSE.txt" ]]; then
        cp "$openssl_dir/LICENSE.txt" build/openssl-license.txt
    else
        cp "$openssl_dir/LICENSE" build/openssl-license.txt
    fi
    OPENSSL_STATIC=1 OPENSSL_DIR="$openssl_dir" "$py" -m pip install --no-cache-dir --no-binary=cryptography -r requirements-gui.txt
    rust_binding="$($py -c 'from cryptography.hazmat.bindings import _rust; print(_rust.__file__)')"
    otool -L "$rust_binding"
    if otool -L "$rust_binding" | grep -Eq 'lib(ssl|crypto)[.]'; then
        echo "Intel cryptography is still linked against shared OpenSSL." >&2
        exit 1
    fi
else
    "$py" -m pip install -r requirements-gui.txt
fi
"$py" gui.py --self-test
"$py" build_ssh_provider.py
"$py" -m PyInstaller --clean --noconfirm --windowed --onedir --name NBTxDrive \
    --add-data 'version.txt:.' --add-data 'build/ssh-provider/ssh-provider.sha256:.' --add-data 'remote.sh:.' --add-data 'payload.zip:.' \
    --add-data 'nbt_compare:.' --add-data 'reboot/nbt_reset:reboot' gui.py
dist/NBTxDrive.app/Contents/MacOS/NBTxDrive --self-test
echo "Ready: dist/NBTxDrive.app"
