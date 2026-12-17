# NBTxDrive

**[Скачать установщик для Windows · ZIP](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.1.2-beta/NBTxDrive-v0.1.2-beta-windows.zip>)** · [Инструкция на русском](README.ru.md)

**[Download for Windows · ZIP](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.1.2-beta/NBTxDrive-v0.1.2-beta-windows.zip>)** · [All releases](https://github.com/SFGtoha/NBTxDrive/releases) · [Compatibility](COMPATIBILITY.md) · [Report a bug](https://github.com/SFGtoha/NBTxDrive/issues/new?template=bug.yml)

Extract the ZIP and open **`NBTxDrive-Installer-GUI.exe`** on your Windows PC. The green **Code → Download ZIP** button downloads the source code. The installer is in the Windows ZIP linked above.

NBTxDrive adds **Multimedia → xDrive** to the original BMW NBT. Opening the menu checks the drive status. The plugin offers xDrive ON and OFF. The only tested vehicle so far is a 2014 BMW X5 F15. **NBT EVO is unsupported.**

> [!WARNING]
> This beta changes drivetrain behavior. The developer observed a stability warning with xDrive OFF and, once, a test-mode warning with a brief change in vehicle behavior. The cause remains unknown. Use a closed course for testing. You can check compatibility without installing or switching modes.

![NBTxDrive in the Multimedia menu on a BMW X5 F15](images/f15-idrive-xdrive.png)

## Check your car first

1. Park the vehicle. Connect the Windows PC to the car over ENET. You need SSH access to the NBT and its root password. SSH can be enabled independently for free. This project covers NBTxDrive only.
2. Open the extracted installer. It includes an SSH client. Enter the **NBT address** (default `169.254.199.99`) and **Root password**. Verify the SSH host fingerprint when prompted.
3. Click **Check compatibility**. Copy the three software IDs next to DSC, LMV and EGS. Compare all three with the [tested configuration](COMPATIBILITY.md).

| Installer result | What to do |
| --- | --- |
| ECU IDs match | The IDs match the tested F15. You can proceed to installation. |
| Untested combination | Cancel and [submit the IDs for review](https://github.com/SFGtoha/NBTxDrive/issues/new?template=compatibility.yml). Typing `I CONFIRM` allows installation at your own risk. Switching still requires the supported DSC and LMV IDs. |
| Identification incomplete | Installation is blocked. Check the connection and vehicle power, then retry. If it persists, report the output with missing IDs marked `Unknown`. |

## Install and open the menu

1. Click **Install**. The installer checks the IDs again. Wait for `Installed. Restart iDrive.`
2. Click **Reboot HU** and confirm. SSH disconnects while iDrive restarts.
3. Open **Multimedia → xDrive**. Wait for the first line to show the current status. Switching requires a running engine, zero speed and the selector in **P**. Reopen the menu to refresh the status.

## Troubleshooting and removal

- **No EXE in the archive?** Download [the Windows ZIP](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.1.2-beta/NBTxDrive-v0.1.2-beta-windows.zip>) on your PC. The `.sha256` file is a [checksum](<https://github.com/SFGtoha/NBTxDrive/releases/download/v0.1.2-beta/NBTxDrive-v0.1.2-beta-windows.zip.sha256>).
- **Connection failed?** Check the ENET connection, NBT address, SSH access and root password. Copy the exact error text for your report.
- **Different versions?** The Windows installer is `v0.1.2-beta`. The plugin in iDrive displays `v0.1.0-beta`. This is expected.
- **Need logs?** Before rebooting, click **Save logs** and choose a file. It includes the menu check and up to two recent switching logs. `(missing)` means the file was unavailable. For installer errors, also copy the window output. Remove VIN, credentials and personal information before [submitting a report](https://github.com/SFGtoha/NBTxDrive/issues/new?template=bug.yml).
- **Remove or change versions?** Restore **xDrive ON** and verify the status first. Click **Uninstall**, type `UNINSTALL`, then **Reboot HU**. To install another version, use its [release package](https://github.com/SFGtoha/NBTxDrive/releases).

[License](LICENSE) · [Credits and third-party notices](NOTICE.md)
