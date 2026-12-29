# NBTxDrive

**[Скачать установщик для Windows · ZIP](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.3.1/NBTxDrive-v0.3.1-windows.zip>)** · [Инструкция на русском](README.ru.md)

**[Download for Windows · ZIP](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.3.1/NBTxDrive-v0.3.1-windows.zip>)** · [All releases](https://github.com/SFGtoha/NBTxDrive/releases) · [Compatibility](COMPATIBILITY.md) · [Report a bug](https://github.com/SFGtoha/NBTxDrive/issues/new?template=bug.yml)

**[Mac · Apple Silicon](https://github.com/SFGtoha/NBTxDrive/releases/download/v0.3.1/NBTxDrive-v0.3.1-macos-arm64.zip)** · **[Mac · Intel](https://github.com/SFGtoha/NBTxDrive/releases/download/v0.3.1/NBTxDrive-v0.3.1-macos-x86_64.zip)**

Extract the ZIP for your system. Run **NBTxDrive-Installer-GUI.exe** on Windows or open **NBTxDrive.app** on macOS. Keep the `Docs` folder beside the Windows EXE. The Mac app is not notarized by Apple. Code → Download ZIP downloads the source code.

NBTxDrive adds **Vehicle information → xDrive** to the original BMW NBT. Opening the menu checks the drive status. The plugin offers xDrive ON and OFF. [Owner reports](COMPATIBILITY.md) · [Supported ID combinations](COMPATIBILITY.md#profiles). **NBT EVO is unsupported.**

> [!WARNING]
> This plugin changes drivetrain behavior. New v0.3.1 manual gearbox detection, early MOST fallback, alternative Etch IDs and integrated SSH access have not yet been verified on real vehicles. Do not treat command acknowledgements as proof of mechanical disengagement; retain normal AWD if the result is uncertain. The developer observed a stability warning with xDrive OFF and, once, a test-mode warning with a brief change in vehicle behavior. The cause remains unknown. You can check compatibility without installing or switching modes.

![Earlier NBTxDrive layout on a BMW X5 F15](images/f15-idrive-xdrive.png)

*Photo from an earlier version, when xDrive appeared in Multimedia.*

## Connection and updates

**Auto** checks ports 22 and 31 by default. You can enter any port from 1 to 65535 manually. The installer remembers the address and port selection mode. It never saves the password.

**Connect** keeps the SSH session open, reads the installed plugin and automatically checks compatibility without installing or switching. If Plugins is unavailable, let iDrive finish starting and retry; first installation can safely create a missing Plugins directory.
The installer scans writable and stock plugin manifests, preserves its previous ID if free, otherwise chooses 214 or a free alternative from 600–699. It changes only the NBTxDrive manifest and stops if the inventory is inconclusive; no foreign files are changed.

Wait for the switching result. If an ECU times out or the state is unconfirmed, avoid repeated commands. Use **Save logs** before restarting NBT. The file includes installer and plugin versions, request timings, the last ten attempts and the latest polling and switching errors. Extra LMV readings reflect export time. An ECU response alone cannot establish mechanical disengagement.

[Release changes](CHANGELOG.md) · [Suggest an improvement](https://github.com/SFGtoha/NBTxDrive/issues/new?template=feature.yml)

The installer supports English and Russian. Confirmation phrases and exported NBT logs stay unchanged.

- On Windows, **Settings** holds the address, SSH username (`root` by default), port and installer updates. **Diagnostics** holds compatibility checks, file verification, NBT logs and the local installer journal. On macOS, diagnostic actions remain under **More**.
- The update card checks public GitHub releases on launch and shows the check time. Stable installers check stable releases; beta installers may see betas. Use **Check for updates** in Windows Settings or ↻ on macOS to refresh. **Update installer** downloads the matching platform ZIP, checks size and SHA-256, extracts and launches a separate new desktop copy after confirmation. The old copy is preserved. No update is installed on NBT by this action. NBT access works offline.
- For a timeout, check NBT power, ENET, Ethernet settings and the address. For a refused connection, check that SSH is listening on the selected port. For a login failure, check the root password and keyboard layout.

## Check your car first

1. Park the vehicle and connect your PC or Mac to the NBT over ENET.
2. Extract the entire ZIP and open the installer. Enter the SSH password. To change the default NBT address `169.254.199.99`, open **Settings** on Windows or edit the address field on macOS.
3. Click **Connect**. The installer checks compatibility automatically after signing in. Use **Diagnostics → Check again** on Windows or **More → Check compatibility again** on macOS to repeat it. See the [compatibility matrix](COMPATIBILITY.md).

If the installer reports that SSH is unavailable, see **Open SSH…** on the Installation page in Windows or **More → SSH access…** on macOS. The SSH companion in the archive is for authorized original NBT units.

On first use, connect directly to the intended NBT. The installer stores its SSH fingerprint by address and blocks changed keys. If you have replaced the NBT or switched cars at the same address, verify the identity of the new unit independently. Then close the installer and rename the `hosts` folder to reset saved fingerprints. The folder is in `%LOCALAPPDATA%\NBTxDrive` on Windows and `~/Library/Application Support/NBTxDrive` on macOS.

![New NBTxDrive Windows installer](images/installer-v031-en.png)

*Windows installer v0.3.1.*

| Installer result | What to do |
| --- | --- |
| Verified | All required IDs match, including EME for the 40e. See the matrix for vehicle test results. The plugin rechecks compatibility before switching. |
| Manual candidate / Manual | Documentation-based manual gearbox detection. Installation is possible on matching documented ECUs; changing drive mode requires fresh positive in-car CDS, learned neutral, released clutch, engine running, zero speed and a known DSC/LMV state. Hardware result not yet verified. |
| Diagnostic only | Type `I CONFIRM` to install for diagnostics. Switching is blocked. |
| Identification failed | An ID could not be read. Installation and switching are blocked. Check the connection and retry. |

After the check, choose **Diagnostics → Save NBT logs** on Windows or **Save logs** on macOS with the vehicle safely stationary, in P for automatic gearboxes or neutral for manuals. On the 40e, record whether READY is displayed and whether the petrol engine is running. On other vehicles, leave the engine idling. **Request compatibility** under **Diagnostics** on Windows or **More** on macOS opens a GitHub draft with the installer version and the DSC, LMV and EGS IDs. Missing IDs appear as `Unknown`. Add the vehicle model, year and NBT software version if known, then attach the `.log` file. On the 40e, include the EME ID from the log if available. Remove VIN, serial numbers, credentials and personal information before uploading.

## Install and open the menu

1. Click **Install / Update**. The installer checks the IDs again. Wait for `Installation verified. Restart iDrive.`
2. Choose **Restart NBT** on Windows or **Yes** on macOS to restart now or **Later** to use **Restart NBT** when ready. The installer waits for SSH on the same port. If it times out, use **Connect** once NBT has started.
3. Open **Vehicle information → xDrive**. Wait for the first line to show the current status. Reopen the menu to refresh the status.

## BMW X5 xDrive40e (F15)

Check all four IDs against the [40e profile](COMPATIBILITY.md#profiles). Switching requires **READY, zero speed and Park**. The Park check is mandatory. The petrol engine may be off. In READY the vehicle can move under electric power.

The plugin reads READY from the EME when the menu opens and again before switching. An unavailable READY signal blocks switching. Reopen the menu to refresh the status.

## Park check on non-hybrid vehicles

In **Vehicle information → xDrive → Settings**, **Check selector in P** is enabled by default and persists across reboots. When enabled, the worker reads the selector display once using EGS `0xDA27`. A missing response or a response that differs from the recorded Park payload blocks switching. Turning the checkbox off skips this check and hides the Park hint. The engine must be running and vehicle speed must be zero with either setting.

## Verify files and update

1. Park and confirm the status is already **xDrive ON** before leaving the menu. Otherwise postpone the update. Save any logs you need before restarting.
2. **Verify files** under **Diagnostics** on Windows or **More** on macOS compares all seven installed files with this installer and checks executable permissions. See the log for differences. Differences are expected across versions. Use the matching installer to verify an older release.
3. Click **Install / Update** and confirm the replacement. Compatibility is checked again. No uninstall is needed. Matching files are left untouched. Reinstalling the same version repairs missing or changed files. Recognised newer versions cannot be downgraded.
4. Wait for verification to finish before rebooting. Keep power connected. The temporary previous directory is removed after successful verification. If disconnected, reconnect and verify files. For an unfinished update, retry **Install / Update** with the same package. If the warning persists, save the message and leave the plugin installed.

## Installer history

**Save logs** includes an `installer session` section with timings, file checks, restart responses and SSH errors. History stays in memory until you quit or use another address or port. To export installer history without contacting NBT, use **Diagnostics → Save installer journal** on Windows or **More → Save installer log** on macOS.

## Troubleshooting and removal

- **No EXE in the archive?** Download [the Windows ZIP](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.3.1/NBTxDrive-v0.3.1-windows.zip>) on your PC. The `.sha256` file is a [checksum](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.3.1/NBTxDrive-v0.3.1-windows.zip.sha256>).
- **Connection failed?** Check the ENET connection, NBT address, SSH access and root password. Copy the exact error text for your report.
- **Need logs?** Before rebooting, choose **Save NBT logs** on Windows or **Save logs** on macOS and choose a file. The file includes available menu and switching logs plus a fresh read-only snapshot with raw DSC and LMV replies, engine RPM, vehicle speed, EGS selector data and DSC/LMV fault codes and status bytes. This works over SSH even before plugin installation. Enter the NBT software version manually in the compatibility report. `(missing)` means the file was unavailable. For installer errors, save the log before closing the window. Remove VIN, credentials and personal information before [submitting a report](https://github.com/SFGtoha/NBTxDrive/issues/new?template=bug.yml).
- **Remove the plugin?** Proceed only if the status is already **xDrive ON**. Click **Uninstall**, type `UNINSTALL`, then confirm the restart.

[License](LICENSE) · [Credits and third-party notices](NOTICE.md)
