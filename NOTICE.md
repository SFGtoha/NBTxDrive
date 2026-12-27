# Notices

NbtXDrive incorporates NBT Android Auto code, including the iDrive ABI and diagnostic integration.

Required Notice: Copyright (c) 2026 the NBT Android Auto contributors

The MOST/DSI client derives from NBT-AAD under the PolyForm Noncommercial License 1.0.0. See LICENSE.NBT-AAD.md.

Required Notice: Copyright (c) 2026 nanaisu - NBT-AAD (https://github.com/Sq00ky/Supra-iDrive6-Android-Auto)

The legacy console installer uses the system OpenSSH client. The Windows GUI uses Paramiko. The package does not bundle OpenSSH, BMW HMI libraries, the QNX SDK or EDIABAS files. The top-level LICENSE follows the upstream PolyForm Noncommercial terms. NBTxDrive project author attribution: SFGtoha.

## iDriveDeck

The upstream native xDrive source related to this component (iDriveDeck by inotbarnacle) is covered by the MIT license in [source/LICENSE](https://github.com/inotbarnacle/iDriveDeck/blob/9c947a55efd6a197d061fc9aa2828380d62a6ebb/source/LICENSE). Its copyright and permission notice are preserved in [LICENSE.iDriveDeck](LICENSE.iDriveDeck) and should accompany release packages.

## Windows GUI and reboot helper

The GUI bundles Python, Tcl/Tk, Paramiko and its dependencies through PyInstaller. Their notices accompany the GUI package.

The separate nbt_reset helper is from valinet/nbt-aacp (Copyright (C) 2026 Valentin Radu), GPL-3.0-only. Its source, header and license are in installer/reboot. Build it with QNX SDP 6.5 x86: qcc -V4.4.2,gcc_ntox86 -O2 nbt_reset.c -o nbt_reset -lsocket.

## Independent SSH access companion

The separately executable SSH access companion is the unmodified GPL-3.0-only
[nbt-tool CLI source](https://github.com/mmsa-tech/nbt-tool/tree/fcfe56a31e7bd2a624508b0e6756096f0be67c6a/app)
from mmsa-tech, revision `fcfe56a31e7bd2a624508b0e6756096f0be67c6a`.
Its corresponding source and GPL license are supplied in `Docs/SSH/Source`.
The Python runtime and PyInstaller notices are included with the desktop package;
the companion communicates only through its separate CLI process and JSON.
