# Building the Windows installer

Use Windows, PowerShell and 64-bit Python 3.12 with Tcl/Tk. From the repository root run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r installer/requirements-gui.txt
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
.\installer\build_gui.ps1 -Python $python
& $python installer/package_gui.py v0.1.3-beta
```

Set installer/version.txt to the intended tag before building. Use the same version for packaging. Edit the verified triples in src/diagnostics/compatibility.hpp and rebuild both native workers together whenever compatibility changes. The build runs the GUI self-test. Packaging checks the ZIP and writes a SHA-256 file next to it in `installer/dist/`. The archive contains the plugin from `installer/payload.zip` and the existing QNX reboot helper. Changes under `src/` require a separate native rebuild and payload update before packaging. The Windows build does not compile QNX binaries.

The **Build Windows installer** workflow accepts a manual version or a pushed version tag. Download the artifact and extract it once to get the release ZIP and checksum. Test installation, log export, reboot and removal on the target NBT before publishing. Attach both files to the matching GitHub release. Update the download URLs and installer version in both repository READMEs and the issue chooser after the assets are available. Keep the plugin version separate.

The GUI adds `installer/nbt_compare` to the temporary upload only. Rebuild it with `qcc -Vgcc_ntox86 -Os -Wall -Wextra -s -o installer/nbt_compare installer/compare.c` using QNX 6.5. Run `python -m unittest discover -s installer` with Git for Windows installed. The transaction tests use Git Bash and temporary directories with simulated QNX programs. Verify the native comparison helper, update and recovery on NBT separately.

The older console installer can be built with `installer/legacy/build.ps1`. It shares the payload and remote script with the GUI.
