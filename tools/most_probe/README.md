# NBTxDrive: MOST preflight 0.1 (research only)

Standalone **read-only** ECU identification for early original BMW NBT.
This is **not v0.2.4, not a plugin, not an installer and not a switching build**.
It does not modify the existing payload and cannot authorize switching.

## Why this separate probe?

Current NBTxDrive already accepts `NBT_MOST_MINOR=3` in its MOST client,
but its normal default is 4.4. Public reports show early NBT versions can
remain detached when a client asks for 4.4:

* [JayJay #203 / early NBT](https://github.com/JayJay3071/nbt-android-auto/issues/203#issuecomment-7875315060):
  a 4.3 override restored controller connectivity. Later
  [F31 #169 report](https://github.com/JayJay3071/nbt-android-auto/issues/203#issuecomment-8103539615)
  confirmed the controller and HUD while parked without the override.
* [Valinet f2580048, MOST client](https://github.com/valinet/nbt-aacp/blob/f2580048/src/android_auto/knob/ref/most/client.cpp):
  asks for 4.3 by default; the author describes a service-broker rule where a
  same-major server with an equal or newer minor may attach.
* [myNBT v1.3.2](https://github.com/Kammelleon/myNBT-iD4-Apps/releases/tag/v1.3.2)
  and its [MOST client](https://github.com/Kammelleon/myNBT-iD4-Apps/blob/v1.3.2/platform/most-dsi/most/client.cpp):
  tries an older client after a short no-attach wait. In
  [#53](https://github.com/Kammelleon/myNBT-iD4-Apps/issues/53) the owner of a
  2012 car confirmed data reading, but later reported data loss and a problem
  with Fault Memory. These are other applications; there is no NBTxDrive 4.3
  hardware result yet.

This independent probe retains 4.4 as the first requested version and tries
4.3 **only after no attachment at all** (8 seconds). It starts a fresh worker
process for every attempt to avoid two active diagnostic clients, because
the existing DSI wrapper lacks a reliable close/join method. The parent
waits for the worker to exit before any fallback. It also has a 25-second
watchdog per attempt. It doesn't fall back on refusal, lost link, damaged
registry, missing diagnostic tunnel, an incomplete ECU read or a DSI library
failure. Explicit `--minor 3` or `--minor 4` tests just that minor.

The probe validates the registry and invalidates a selected address if it
disappears/changes or the link detaches. It reads only software ID DID F150
from DSC, LMV and EGS via the existing NBTxDrive diagnostic tunnel. The
existing request matcher checks the ECU/source/UDS prefix; the probe adds a
destination-device guard. The exact return addressing is not yet validated
on early hardware; it may cause a conservative false negative, for which
the probe logs a bounded ignored-reply header. No ECU write, mode change,
DTC clear, reset, NBT reboot, application or persistent config installation.
DSI registration/subscription is temporary and uses the existing transport.

**The version in output is the requested minor**, not a proven server minor
or vehicle model year. A 4.3 request may attach to a 4.4 server. Three read
IDs don't verify a compatibility profile, axle state, transmission type or
operation. Missing EGS remains unknown; this probe never enables MT.

## Build and tests

The archive contains the exact required read-only source subset of
NBTxDrive main `775ba00524d09cbd37cc7801e66ed07053fce471`, original notices,
and the new files under `tools/most_probe/`. Extract to a **new short
directory**, not over a working checkout. No third-party competitor source
was copied.

On a POSIX host with Python 3 and g++, without QNX or a car:

```sh
python3 tools/most_probe/test_probe.py
python3 tools/most_probe/test_build_qnx.py
```

These tests compile the actual CLI and existing MOST client with a host-only
DSI mock. The mock asserts that every diagnostic wire request is exactly the
read-only F150 service and the expected ECU address. It doesn't simulate the
real BMW broker/ABI or prove QNX behavior. Never link the mock into a native
release. Tests set shorter supervisor discovery/watchdog bounds for fast
failure fixtures and also test an actual four-second worker read timeout.

On the authorized machine with the existing licensed QNX SDP 6.5 x86 and
initialized environment, from the extracted archive root (keep the output
path short and without spaces):

```powershell
py -3.12 tools/most_probe/build_qnx.py --output C:\BMW-Test\most-preflight\nbt_most_probe
```

This compiles *only* the standalone probe, validates the ELF32/i386 QNX
interpreter and program marker, refuses mock binaries, prints SHA-256 and
refuses to overwrite an existing output. It does not rebuild or touch
`installer/payload.zip`, the GUI, the installed plugin, or the switch worker.
No SDK is bundled. A native compile and hardware validation remain required.

## Hardware validation (separate owner approval)

Only after the QNX build has been verified, on a safely parked vehicle or
authorized bench with existing SSH access: use a fresh temporary RAM
directory and the standalone native probe. Record firmware version as
reported, access method, output, exit code and binary SHA. Do not install
the plugin, do not switch xDrive, do not operate the vehicle during tests.
Use the normal authorized diagnostic connection only. No credentials in
logs. Do not touch the production plugin directory.

* First compare on known 4.4 reference NBT: `nbt_most_probe` with expected
  three read IDs. Try explicit 3 separately only when approved to establish
  whether the requested lower minor attaches on this firmware. A successful
  3 request is not proof of actual 3.
* On an early 2012/2013 NBT, compare automatic and explicit 3, twice, record
  whether 4.4 ever attaches and the successful read IDs; if no safe access,
  stop. Do not enable switching on the basis of these results.
* If IDs are missing or ignored replies/registry failure occur, preserve
  the raw probe output privately and stop. A native response trace is
  evidence for investigation, not justification to remove a guard.

Return codes: 0 all three IDs read; 10 no attachment; 11 DSI setup failure;
12 link/registration/registry invalid; 13 no tunnel; 14 incomplete IDs;
15 worker failure; 16 watchdog timeout; 130 interrupted; 2 invalid args.
Every result states `switch_authorized=0`. Inherited TRACE helper's
`worker=v0.2.3` identifies the base diagnostic helper, not a new product release.

The production sources now use the same no-attachment-only fallback rule in
a separate supervisor. This standalone probe remains strictly read-only; it
is still valuable for an independent early-NBT transport trace. A request at
minor 4.3 does not determine the actual server minor or the physical mode.
