# NbtXDrive

[Русский](README.ru.md) · [Compatibility](COMPATIBILITY.md) · [Report compatibility](https://github.com/SFGtoha/NBTxDrive/issues/new?template=compatibility.yml)

A standalone iDrive Multimedia plugin for the tested BMW F15 with NBT. The menu reads DSC and LMV on entry and offers xDrive ON and OFF. This is a local beta.

![NBTxDrive menu on the BMW F15 iDrive screen](images/f15-idrive-xdrive.png)

## Windows installer

1. Enable SSH to your NBT independently and connect the PC. This can be done without a paid tool. SSH enablement is outside this project's scope.
2. Run `NbtXDrive-Installer.exe` on Windows with the OpenSSH Client feature enabled. Select `check`, enter the NBT IPv4 address and authenticate in the SSH console. Verify the host fingerprint on first connection.
3. Attach the displayed DSC, LMV and EGS IDs to a compatibility issue. With EDIABAS or ISTA, read control-unit identification for those same modules and report the software IDs when available.
4. Select `install` to repeat the compatibility check and install the plugin. Restart iDrive after success. A complete but untested ECU combination requires typing `I CONFIRM` and pressing Enter. Missing IDs block installation. Confirm the head unit is NBT before installing.
6. Select `logs` to download the NbtXDrive check log and the two most recent switch logs as a text file. Review the file before attaching it. Restarting NBT can clear these RAM logs.

To uninstall, restore xDrive ON first, then choose `uninstall` and type `UNINSTALL`. This removes the menu plugin. Restart iDrive afterward. To change versions, uninstall first, then run the installer from the desired release.

## Known behavior

The tested OFF command can trigger a stability warning. A test-mode warning and transient change in vehicle behavior were observed once. The cause remains open. See the matrix for the tested configuration.

See [LICENSE](LICENSE) and [NOTICE](NOTICE.md).

## Graphical installer

The GUI uses its built-in SSH client. Enter the NBT address and root password, then choose Check compatibility, Install, Uninstall, Save logs, or Reboot HU. Restart requires confirmation and disconnects SSH while iDrive restarts. GUI releases use their own package version; the unchanged plugin still displays v0.1.0-beta.
