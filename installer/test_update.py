"""Run the actual transaction in an isolated tree with simulated QNX workers."""
import io
import os
from pathlib import Path
import queue
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import gui


def git_bash():
    # A QNX or WSL bash on PATH cannot run these Windows transaction fixtures.
    if os.name != "nt":
        return shutil.which("bash")
    override = os.environ.get("NBT_GIT_BASH")
    if override:
        if not Path(override).is_file():
            raise FileNotFoundError(override)
        return Path(override)
    roots = []
    git = shutil.which("git.exe")
    if git:
        folder = Path(git).resolve().parent
        if folder.name.lower() in {"cmd", "bin"}:
            roots.append(folder.parent)
    for var in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)"):
        if os.environ.get(var):
            roots.append(Path(os.environ[var]) / "Git")
    for root in roots:
        bash = root / "bin/bash.exe"
        if bash.is_file() and (root / "cmd/git.exe").is_file():
            return bash
    return None


BASH = git_bash()


@unittest.skipUnless(BASH, "Git Bash required")
class Transaction(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plugin = self.root / "Plugins/NbtXDrive"
        self.plugin.parent.mkdir()
        self.previous = self.root / "NbtXDrive-installer-previous"
        self.script = (gui.ROOT / "remote.sh").read_text("ascii").replace(
            "root=/var/opt/hmi/data/rw", 'root="$PWD"').replace("/fs/ram3/", "$root/")
        self.assertIn('root="$PWD"', self.script)
        self.assertNotIn("/fs/ram3/", self.script)
        buf = io.BytesIO()
        with tarfile.open(fileobj=io.BytesIO(gui.payload())) as src, tarfile.open(fileobj=buf, mode="w") as out:
            for item in src:
                data = src.extractfile(item).read()
                if item.name.endswith("/nbt_xdrive_check"):
                    data = b'#!/bin/sh\necho "XDRIVE STATUS $STATUS"\necho "XDRIVE DSC_LMV_FUNCTION 01"\necho "XDRIVE QUALIFIER 20"\n'
                # MSYS recognises shebangs as executable but not QNX ELF images.
                if item.name.endswith(("/libNbtXDrive.so", "/nbt_xdrive_switch")):
                    data = b"#!/bin/sh\nexit 99\n"
                if item.name == "nbt_compare":
                    data = b'#!/bin/sh\nexec cmp "$@"\n'
                item.size = len(data)
                out.addfile(item, io.BytesIO(data))
        self.archive = buf.getvalue()

    def invoke(self, action, code=0, status="Verified", expected=None):
        xml = self.plugin / "NbtXDrive.xml"
        if expected is None:
            expected = gui.installed_version(xml.read_text("utf8")) if xml.exists() else ""
        script_path = self.root / "remote.sh"
        script_path.write_text(self.script, encoding="ascii")
        env = os.environ.copy()
        env["STATUS"] = status
        result = subprocess.run([BASH, "--noprofile", "--norc", str(script_path), action, expected],
                                cwd=self.root, env=env, input=self.archive, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def symlink(self, target, link):
        env = os.environ.copy()
        env["MSYS"] = "winsymlinks:sys"
        result = subprocess.run([BASH, "--noprofile", "--norc", "-c", 'ln -s "$1" "$2"',
                                 "ln", str(target), str(link)], env=env, capture_output=True, timeout=10)
        if result.returncode:
            self.skipTest(f"Git Bash symlinks unavailable: {result.stderr.decode(errors='replace')}")

    def test_install_update_repair(self):
        self.invoke("verify", 5)
        self.assertIn("ON", gui.drive_state(self.invoke("check").decode()))
        with patch.object(gui, "events", queue.Queue(), create=True):
            result = gui.installation_output(io.BytesIO(self.invoke("install")))
            self.assertNotIn(b"STEP ", result)
            self.assertEqual([x[1] for x in gui.events.queue], ["identify","inspect","stage","verify","commit"])
        self.invoke("verify")
        self.assertIn(b"Already installed", self.invoke("update"))
        xml = self.plugin / "NbtXDrive.xml"
        xml.write_bytes(xml.read_bytes().replace(gui.VERSION.encode(), b"v0.1.0-beta"))
        (self.plugin / "libNbtXDrive.so").unlink()
        report = self.invoke("verify", 5)
        self.assertIn(b"MISSING: libNbtXDrive.so", report)
        self.assertIn(b"DIFF: NbtXDrive.xml", report)
        self.invoke("update", 4, expected="stale")
        self.invoke("update")
        self.invoke("verify")
        self.assertFalse(self.previous.exists())
        self.assertIn(gui.VERSION.encode(), xml.read_bytes())

    def test_restore_and_interruption(self):
        self.invoke("install")
        old = self.plugin / "libNbtXDrive.so"
        old.write_bytes(b"old")
        self.script = self.script.replace('&& verify "$plugin";', '&& false;')
        self.assertIn(b"restored", self.invoke("update", 5))
        self.assertEqual(old.read_bytes(), b"old")
        self.plugin.rename(self.previous)
        self.invoke("uninstall", 6)
        self.invoke("install", 6)
        self.assertEqual(old.read_bytes(), b"old")

    def test_verified_upgrade(self):
        profile = "Verified"
        result = self.invoke("check", status=profile)
        self.assertIn(b"XDRIVE STATUS Verified", result)
        self.assertNotIn(b"Switching is blocked", result)
        self.invoke("install", status=profile)
        xml = self.plugin / "NbtXDrive.xml"
        for previous in (b"v0.1.8", b"v0.1.9", b"v0.1.10-beta.1"):
            xml.write_bytes(xml.read_bytes().replace(gui.VERSION.encode(), previous))
            self.invoke("update", status=profile)
            self.assertEqual(gui.installed_version(xml.read_text("utf8")), gui.VERSION)
            self.invoke("verify")

    def test_guardrails(self):
        self.invoke("install")
        self.invoke("update", 3, "Diagnostic only")
        self.invoke("update-confirmed", 2, "Identification failed")
        self.invoke("update-confirmed", 0, "Diagnostic only")
        extra = self.plugin / "notes"
        extra.write_bytes(b"keep")
        self.invoke("update", 4)
        self.assertEqual(extra.read_bytes(), b"keep")


    def test_foreign_etch_id_conflict_and_no_modification(self):
        foreign=self.plugin.parent/"OtherApp"; foreign.mkdir()
        manifest=foreign/"Other.manifest"
        template='<plugin><config><dependencies><pluginAppConnector><type>Etch</type><id>{}</id></pluginAppConnector></dependencies></config></plugin>'
        manifest.write_text(template.format(214),encoding="ascii")
        self.assertIn(b"ETCH_CONFLICT 214 OtherApp", self.invoke("check"))
        self.assertIn(b"ETCH_SELECTED 600",self.invoke("install"))
        self.assertIn(b"<id>600</id>",(self.plugin/"NbtXDrive.manifest").read_bytes())
        self.assertEqual(manifest.read_text(),template.format(214))
        self.invoke("verify")
        manifest.write_text(template.format(215),encoding="ascii")
        # The installed ID remains stable even if the default becomes free.
        self.assertIn(b"ETCH_SELECTED 600",self.invoke("update"))
        manifest.write_text(template.format(600),encoding="ascii")
        # Renew the conflicting ID automatically; the original default is free.
        self.assertIn(b"ETCH_SELECTED 214",self.invoke("update"))
        self.assertEqual(manifest.read_text(),template.format(600))
        self.invoke("verify")

    def test_etch_manifest_scan_without_wc_or_printf(self):
        self.script = 'wc() { return 127; }\nprintf() { return 127; }\n' + self.script
        foreign = self.plugin.parent / "Other App"
        foreign.mkdir()
        manifest = foreign / "Other.manifest"
        contents = b"<plugin><id>214</id></plugin>"
        for size in (0, 65537):
            manifest.write_bytes(contents.ljust(size) if size else b"")
            self.assertIn(b"ETCH_UNKNOWN", self.invoke("install", 4))
            self.assertFalse(self.plugin.exists())

        manifest.write_bytes(contents.ljust(65536))
        self.assertIn(b"ETCH_SELECTED 600", self.invoke("check"))
        self.invoke("install")
        self.invoke("verify")
        self.assertEqual(manifest.read_bytes(), contents.ljust(65536))

    def test_etch_unknown_and_own_manifest(self):
        self.invoke("install")
        self.assertIn(b"ETCH_CLEAR 214",self.invoke("check"))
        foreign=self.plugin.parent/"Foreign"; foreign.mkdir()
        manifest=foreign/"Foreign.manifest"; manifest.write_text("<plugin><id>&#214;</id></plugin>")
        self.assertIn(b"ETCH_UNKNOWN",self.invoke("check"))
        self.invoke("update",4)
        manifest.write_text("<plugin><pluginAppConnector><type>Etch</type></pluginAppConnector></plugin>")
        self.invoke("update",4)
        manifest.unlink(); own=self.plugin/"NbtXDrive.manifest"
        own.write_text(own.read_text().replace("<name>NbtXDrive</name>","<name>Different</name>"))
        self.assertIn(b"ETCH_UNKNOWN",self.invoke("check"))
        self.invoke("update",4)

    def test_missing_plugins_folder(self):
        self.plugin.parent.rmdir()
        self.assertIn(b"PLUGINS_UNAVAILABLE", self.invoke("version"))
        self.assertFalse(self.plugin.parent.exists())
        self.invoke("install")
        self.assertTrue(self.plugin.is_dir())
        self.invoke("verify")

    def test_missing_plugins_read_only_update_and_uninstall(self):
        self.plugin.parent.rmdir()
        self.assertIn(b"PLUGINS_UNAVAILABLE", self.invoke("version"))
        self.invoke("update", 5)
        self.assertFalse(self.plugin.parent.exists())
        self.invoke("uninstall")
        self.assertFalse(self.plugin.parent.exists())

    def test_missing_plugins_confirmation(self):
        self.plugin.parent.rmdir()
        self.invoke("install", 3, "Diagnostic only")
        self.assertFalse(self.plugin.parent.exists())
        self.invoke("install-confirmed", status="Diagnostic only")
        self.assertTrue(self.plugin.is_dir())

    def test_invalid_plugins_path_and_root(self):
        self.plugin.parent.rmdir()
        self.plugin.parent.write_text("keep", encoding="ascii")
        self.assertIn(b"PLUGINS_INVALID", self.invoke("version"))
        self.invoke("install", 5)
        self.assertEqual(self.plugin.parent.read_text("ascii"), "keep")

        self.plugin.parent.unlink()
        self.script = self.script.replace('root="$PWD"', 'root="$PWD/missing-root"')
        self.script = self.script.replace('tmp=$root/nbt-xdrive-installer', 'tmp="$PWD/nbt-xdrive-installer"')
        self.assertIn(b"PLUGINS_DENIED", self.invoke("version"))
        self.invoke("install", 5)
        self.assertFalse((self.root / "missing-root").exists())

    def test_missing_plugins_path_conflicts(self):
        self.plugin.parent.rmdir()
        for name in ("NbtXDrive-installer-stage", "NbtXDrive-installer-previous",
                     "NbtXDrive-installer-backup"):
            conflict = self.root / name
            conflict.write_bytes(b"keep")
            self.invoke("install", 4)
            self.assertFalse(self.plugin.parent.exists())
            self.assertEqual(conflict.read_bytes(), b"keep")
            conflict.unlink()

    def test_symlink_plugins_folder(self):
        self.plugin.parent.rmdir()
        self.symlink(self.root / "missing-target", self.plugin.parent)
        self.assertIn(b"PLUGINS_INVALID", self.invoke("version"))
        self.invoke("install", 5)
        self.plugin.parent.unlink()

    def test_symlink_payload_file(self):
        self.invoke("install")
        outside = self.root / "outside"
        outside.write_bytes(b"keep")
        payload = self.plugin / "NbtXDrive.manifest"
        payload.unlink()
        self.symlink(outside, payload)
        self.invoke("update", 4)
        self.assertEqual(outside.read_bytes(), b"keep")

    def test_history_export(self):
        for suffix in ["", ".failed"]+[f".{i}" for i in range(1,10)]:
            (self.root/("nbt-xdrive-switch.log"+suffix)).write_text("entry"+suffix+"!")
        (self.root/"nbt-xdrive-check.log.failed").write_text("poll_error")
        self.archive=b'#!/bin/sh\necho "snapshot $1"\n'
        text=self.invoke("logs").decode()
        for suffix in ["", ".failed"]+[f".{i}" for i in range(1,10)]:
            self.assertIn("entry"+suffix+"!", text)
        self.assertIn("poll_error",text)
        self.assertIn("snapshot --snapshot",text)


class UpdateGUI(unittest.TestCase):
    def test_export_version(self):
        with patch.object(gui, "events", queue.Queue(), create=True), patch.object(gui.paramiko, "SSHClient"), patch.object(gui, "remote") as remote:
            remote.side_effect=[(0,'NBTxDrive v0.2.0"'),(0,"snapshot")]
            gui.work("logs","example.invalid","secret")
            data,=[item[1] for item in gui.events.queue if item[0]=="save"]
            self.assertIn("installer="+gui.VERSION+" plugin_on_disk=v0.2.0 exported_utc=",data)
            self.assertNotIn("secret",data)
            self.assertTrue(data.endswith("snapshot"))

    def test_no_downgrade_and_confirm(self):
        for version, accepted, expected in (("v9.0.0", True, ["version"]),
                                            ("v0.1.0", False, ["version"]),
                                            ("v0.1.0", True, ["version", "update"])):
            with patch.object(gui, "events", queue.Queue(), create=True), patch.object(gui.paramiko, "SSHClient"), \
                    patch.object(gui, "ask", return_value=accepted), patch.object(gui, "remote") as remote:
                remote.side_effect = [(0, f'NBTxDrive {version}"\r\n'), (0, "XDRIVE STATUS Verified")]
                gui.work("install", "example.invalid", "sample")
                self.assertEqual([call.args[1] for call in remote.call_args_list], expected)
                if len(expected) == 2:
                    self.assertEqual(remote.call_args.args[2], version)

    def test_connection_detail_distinguishes_ssh_from_most(self):
        text="XDRIVE MOST no_attach attached=0 tunnel=0000\nXDRIVE STATUS Identification failed"
        detail=gui.connection_detail(text)
        self.assertIn("SSH",detail);self.assertIn("MOST",detail)
        text+="\nXDRIVE MOST ready attached=1 tunnel=1234\nXDRIVE MOST_REQUESTED 4.3\nXDRIVE ECU_CHECK DSC timeout nrc=00"
        detail=gui.connection_detail(text)
        self.assertIn("4.3",detail);self.assertIn("DSC",detail)

    def test_gearbox_label_never_marks_candidate_verified(self):
        self.assertIn(gui.tr("candidate", "предположительно"), gui.gearbox_label("XDRIVE GEARBOX Manual candidate"))
        self.assertEqual(gui.gearbox_label("XDRIVE GEARBOX Automatic"), gui.tr("Automatic gearbox", "АКПП"))
        self.assertEqual(gui.gearbox_label("XDRIVE GEARBOX Manual candidate\nXDRIVE GEARBOX Automatic"), gui.tr("Gearbox unknown", "КПП неизвестна"))
        self.assertEqual(gui.gearbox_label(""),gui.tr("Gearbox unknown", "КПП неизвестна"))

    def test_drive_status(self):
        for pair, result in [("01/20", "ON"), ("00/28", "OFF"), ("00/70", "OFF"), ("00/E8", "OFF"),
                             ("01/E0", "Unknown"), ("00/E0", "Standby"), ("00/60", "Fallback")]:
            f, q = pair.split("/")
            raw = f"XDRIVE STATUS Verified\nXDRIVE DSC_LMV_FUNCTION {f}\nXDRIVE QUALIFIER {q}\n"
            with patch("support.RU",False):
                self.assertIn(result, gui.drive_state(raw))
                self.assertIn("Unknown", gui.drive_state(raw.replace("Verified", "Diagnostic only")))
                self.assertIn("Unknown", gui.drive_state(raw.split("XDRIVE QUALIFIER")[0]))
                self.assertIn("Unknown", gui.drive_state(raw + raw))

    def test_timestamp(self):
        self.assertEqual(gui.log_filename(gui.datetime(2026,1,2,3,4,5)), "NBTxDrive_2026-01-02_03-04-05.log")
