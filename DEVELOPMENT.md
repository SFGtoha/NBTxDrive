# Building the Windows installer

Use Windows, PowerShell and 64-bit Python 3.12 with Tcl/Tk. From the repository root run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r installer/requirements-gui.txt
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
.\installer\build_gui.ps1 -Python $python
& $python installer/package_gui.py v0.2.2
```

Set installer/version.txt to the intended tag before building. Use the same version for packaging. Edit the verified triples in src/diagnostics/compatibility.hpp and rebuild both native workers together whenever compatibility changes. The build runs the GUI self-test. Packaging checks the ZIP and writes a SHA-256 file next to it in `installer/dist/`. The archive contains the plugin from `installer/payload.zip` and the existing QNX reboot helper. Changes under `src/` require a separate native rebuild and payload update before packaging. The Windows build does not compile QNX binaries.

## macOS and GitHub Actions

On a Mac with Python 3.12 and Tk, run `bash installer/build_mac.sh` followed by
`installer/.venv-mac/bin/python installer/package_gui.py v0.2.2`. Build once on each architecture.
The package includes the application and a Docs directory. No Apple Developer ID signing or notarization is configured.

**Build desktop installers** builds Windows, Apple Silicon and Intel macOS on separate runners. Manual runs and tag pushes produce artifacts only. Publishing a release triggers a build for that tag and attaches missing ZIP/checksum pairs after all three builds pass. Existing assets are preserved. Update the download links in both READMEs and the issue chooser when the release is available.

A change to the QNX plugin requires rebuilding the embedded payload before the desktop builds. With QNX 6.5 configured, run `python installer/build_native.py PATH_TO_HMI_LIBS` from the repository root. The input directory must contain the matching AppFramework and CoreFramework libraries.

The GUI adds `installer/nbt_compare` to the temporary upload only. Rebuild it with `qcc -Vgcc_ntox86 -Os -Wall -Wextra -s -o installer/nbt_compare installer/compare.c` using QNX 6.5. Run `python -m unittest discover -s installer` with Git for Windows installed. The transaction tests use Git Bash and temporary directories with simulated QNX programs. Verify the native comparison helper, update and recovery on NBT separately.

The older console installer can be built with `installer/legacy/build.ps1`. It shares the payload and remote script with the GUI.

## Maintaining the compatibility matrix

Keep one row per vehicle in [VEHICLES.csv](VEHICLES.csv). Check existing reports before adding a row. A new log, release or follow-up for the same car updates that row. Use distinct stable IDs for different cars in one issue. For private feedback use an anonymous ID such as `private-f10-02` and leave the source empty. Never record names, VINs, credentials or private messages. Keep unknown fields blank and use `Unknown` for an unconfirmed chassis. Record the NBT version as reported.

| Evidence | Counted as |
| --- | --- |
| `pending` | Contact or connection only, no usable diagnostic data or operating result |
| `owner` | Owner reports operation without a log |
| `read` | Diagnostic readout without logs of both commands |
| `cycle` | Logs show both OFF and ON accepted, including pasted diagnostic output |
| `developer` | Reference vehicle, excluded from owner counts |

Preserve any limitations in the notes, including discrepancies between command results and actual behavior. Run `python tools/compatibility.py` from the repository root after changing the register or the verified profiles. Review the short bilingual test notes separately. Run `python tools/compatibility.py --check` to validate the generated section. Packaging runs this check too. Only the verified array in the plugin source controls compatibility.
