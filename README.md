# NBTxDrive

> [!WARNING]
> **Updating from v0.1.3-beta.** The previous release could allow switching outside Park. Update to v0.2.1. [Details](COMPATIBILITY.md#gsb231).

**[Скачать установщик для Windows · ZIP](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.2.1/NBTxDrive-v0.2.1-windows.zip>)** · [Инструкция на русском](README.ru.md)

**[Download for Windows · ZIP](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.2.1/NBTxDrive-v0.2.1-windows.zip>)** · [All releases](https://github.com/SFGtoha/NBTxDrive/releases) · [Compatibility](COMPATIBILITY.md) · [Report a bug](https://github.com/SFGtoha/NBTxDrive/issues/new?template=bug.yml)

Extract the ZIP and open **`NBTxDrive-Installer-GUI.exe`** on your Windows PC. The green **Code → Download ZIP** button downloads the source code. The installer is in the Windows ZIP linked above.

NBTxDrive adds **Vehicle information → xDrive** to the original BMW NBT. Opening the menu checks the drive status. The plugin offers xDrive ON and OFF. Switching has been tested on the 2014 X5 F15 and 2013 X3 F25. See the [matrix](COMPATIBILITY.md) for other vehicles. **NBT EVO is unsupported.**

> This plugin changes drivetrain behavior. The developer observed a stability warning with xDrive OFF and, once, a test-mode warning with a brief change in vehicle behavior. The cause remains unknown. You can check compatibility without installing or switching modes.

![Earlier NBTxDrive layout on a BMW X5 F15](images/f15-idrive-xdrive.png)

*Photo from an earlier version, when xDrive appeared in Multimedia.*

## Connection and updates

Set **SSH port** to the port your NBT uses. The default is `22`. For example, enter `31` if SSH is listening there.

**Port selection in v0.2.1**. Select **Auto** to look for SSH on 22, then 31, or enter any port from 1 to 65535. After login the installer remembers the address and actual port in %LOCALAPPDATA%\NBTxDrive\connection.json. It never saves the password or retries authentication on another port after a login failure or key change.

**Test connection** also checks the Plugins directory. If unavailable, let iDrive finish starting and check again. Report the exact message if it persists.

Wait for the switching result. If an ECU times out or the state is unconfirmed, avoid repeated commands. Use **Save logs** before restarting NBT. The file includes installer and plugin versions, request timings, the last ten attempts and the latest polling and switching errors. Extra LMV readings reflect export time. An ECU response alone cannot establish mechanical disengagement.

[Suggest an improvement](https://github.com/SFGtoha/NBTxDrive/issues/new?template=feature.yml)

The installer uses Russian on Windows with a Russian display language and English otherwise. Confirmation phrases and exported NBT logs stay unchanged.

- **Test connection** checks root access over SSH on the selected port and reads the version from the plugin XML without querying vehicle modules. A dash means no reading yet. An unknown version means the installer could not identify the installed version.
- **Check for updates** queries public GitHub releases including betas. **Open release** opens the download page. Updates are manual. NBT access works offline.
- For a timeout, check NBT power, ENET, Ethernet settings and the address. For a refused connection, check that SSH is listening on the selected port. For a login failure, check the root password and keyboard layout.

## Check your car first

1. Park the vehicle. Connect the Windows PC to the car over ENET. You need SSH access to the NBT and its root password. SSH can be enabled independently for free. This project covers NBTxDrive only.
2. Open the extracted installer. It includes an SSH client. Enter the **NBT address** (default `169.254.199.99`) and **Root password**. Use a trusted direct connection on first use. The installer automatically remembers the SSH fingerprint per address and blocks changed keys. When replacing the NBT or switching cars at the same address, independently verify the new device first. Then close the installer and rename `%LOCALAPPDATA%\NBTxDrive\hosts` to reset all saved fingerprints.
3. Click **Check compatibility**. Copy the three software IDs next to DSC, LMV and EGS. On the 40e, also check the EME ID. See the [compatibility matrix](COMPATIBILITY.md).

![Windows installer](images/installer.jpg)

| Installer result | What to do |
| --- | --- |
| Verified | All required IDs match, including EME for the 40e. See the matrix for vehicle test results. The plugin rechecks compatibility before switching. |
| Diagnostic only | Type `I CONFIRM` to install for diagnostics. Switching is blocked. |
| Identification failed | An ID could not be read. Installation and switching are blocked. Check the connection and retry. |

After the check, click **Save logs** while parked in P. On the 40e, record the READY indication and whether the petrol engine is running. On other vehicles, leave the engine idling. Then click **Request compatibility** to open a GitHub draft with the installer version and three IDs. Missing IDs appear as `Unknown`. Edit the title, add your vehicle and year, and attach the required `.log` file manually. Remove VIN, serial numbers, credentials and personal information before uploading.

## Install and open the menu

1. Click **Install / Update**. The installer checks the IDs again. Wait for `Installation verified. Restart iDrive.`
2. Click **Reboot HU** and confirm. SSH disconnects while iDrive restarts.
3. Open **Vehicle information → xDrive**. Wait for the first line to show the current status. Reopen the menu to refresh the status.

## BMW X5 xDrive40e (F15)

Version 0.2.0 enables xDrive switching for the 40e profile in [report #8](https://github.com/SFGtoha/NBTxDrive/issues/8). Check all four IDs against the matrix. Switching requires **READY, zero speed and Park**. The Park check is mandatory. The petrol engine may be off. In READY the vehicle can move under electric power.

The plugin reads READY from the EME when the menu opens and again before switching. An unavailable READY signal blocks switching. Reopen the menu to refresh the status. The public logs in #8 document READY readings. The menu check alone does not verify switching on your vehicle.

## Park check on non-hybrid vehicles

In **Vehicle information → xDrive → Settings**, **Check selector in P** is enabled by default and persists across reboots. When enabled, the worker reads the selector display once using EGS `0xDA27`. A missing response or a response that differs from the recorded Park payload blocks switching. Turning the checkbox off skips this check and hides the Park hint. The engine must be running and vehicle speed must be zero with either setting.

## Verify files and update

1. Park and confirm the status is already **xDrive ON** before leaving the menu. Otherwise postpone the update. Save any logs you need before restarting.
2. **Verify files** compares all seven installed files with this installer and checks executable permissions. See the log for differences. Differences are expected across versions. Use the matching installer to verify an older release.
3. Click **Install / Update** and confirm the replacement. Compatibility is checked again. No uninstall is needed. Matching files are left untouched. Reinstalling the same version repairs missing or changed files. Recognised newer versions cannot be downgraded.
4. Wait for verification to finish before rebooting. Keep power connected. The temporary previous directory is removed after successful verification. If disconnected, reconnect and verify files. For an unfinished update, retry **Install / Update** with the same package. If the warning persists, save the message and leave the plugin installed.

## Troubleshooting and removal

- **No EXE in the archive?** Download [the Windows ZIP](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.2.1/NBTxDrive-v0.2.1-windows.zip>) on your PC. The `.sha256` file is a [checksum](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.2.1/NBTxDrive-v0.2.1-windows.zip.sha256>).
- **Connection failed?** Check the ENET connection, NBT address, SSH access and root password. Copy the exact error text for your report.
- **Need logs?** Before rebooting, click **Save logs** and choose a file. The file includes available menu and switching logs plus a fresh read-only snapshot with raw DSC and LMV replies, engine RPM, vehicle speed, EGS selector data and DSC/LMV fault codes and status bytes. This works over SSH even before plugin installation. Enter the NBT software version manually in the compatibility report. `(missing)` means the file was unavailable. For installer errors, also copy the window output. Remove VIN, credentials and personal information before [submitting a report](https://github.com/SFGtoha/NBTxDrive/issues/new?template=bug.yml).
- **Remove the plugin?** Proceed only if the status is already **xDrive ON**. Click **Uninstall**, type `UNINSTALL`, then **Reboot HU**.

[License](LICENSE) · [Credits and third-party notices](NOTICE.md)
