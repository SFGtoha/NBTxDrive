import io
import json
import queue
import socket
import unittest
from unittest.mock import patch

import gui
import support as s


class InstallerTests(unittest.TestCase):
    def test_silent_pinning(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, patch.object(gui, "ask") as ask:
            key = s.paramiko.RSAKey.generate(2048)
            other = s.paramiko.RSAKey.generate(2048)
            for _ in range(5):
                gui.TrustHost(Path(tmp)).missing_host_key(None, "car", key)
            policy = gui.TrustHost(Path(tmp))
            with self.assertRaises(s.HostChanged):
                policy.missing_host_key(None, "car", other)
            policy.missing_host_key(None, "second", other)
            policy.missing_host_key(None, "car", key)
            ask.assert_not_called()

    def test_unavailable_key_store(self):
        from pathlib import Path
        with self.assertRaises(s.HostStoreError):
            gui.TrustHost(Path(__file__)).missing_host_key(None, "car", s.paramiko.RSAKey.generate(2048))

    def test_versions(self):
        tags = ["v0.1.2-beta", "v0.1.10-beta", "v0.1.10-beta.2", "v0.1.10", "v0.2.0-beta"]
        self.assertEqual(sorted(reversed(tags), key=s.version_key), tags)
        self.assertEqual(s.installed_version('<label text="© SFGtoha - NBTxDrive v0.1.2-beta">'), tags[0])
        self.assertNotEqual(s.installed_version("ABSENT"), s.installed_version("UNKNOWN"))

    def test_github(self):
        assets = [{"name": "NBTxDrive-windows.zip"}]
        data = [{"tag_name": "v0.2.1-beta", "assets": assets, "prerelease": True},
                {"tag_name": "v1.0.0", "assets": assets, "draft": True},
                {"tag_name": "v2.0.0", "assets": []},
                {"tag_name": "v3.0.0/evil", "assets": assets},
                {"tag_name": "v0.1.9", "assets": assets}]
        with patch.object(s, "urlopen", return_value=io.BytesIO(json.dumps(data).encode())):
            self.assertEqual(s.latest_release(), "v0.2.1-beta")

    def test_failures(self):
        refused = s.paramiko.ssh_exception.NoValidConnectionsError({("localhost", 22): ConnectionRefusedError()})
        cases = [(refused, "22"), (TimeoutError(), "ENET"), (socket.gaierror(), "NBT"),
                 (s.paramiko.AuthenticationException(), "root"), (s.paramiko.SSHException(), "SSH"),
                 (OSError(10051, "unreachable"), "ENET")]
        for ru in (True, False):
            with patch.object(s, "RU", ru):
                for error, hint in cases:
                    self.assertIn(hint, s.diagnosis(error, "connect"))
                self.assertIn("GitHub", s.update_error(TimeoutError()))
                self.assertIn("iDrive", s.diagnosis(EOFError(), "remote"))

    def test_connection_read_only(self):
        with patch.object(gui, "events", queue.Queue(), create=True), patch.object(gui.paramiko, "SSHClient") as ssh, \
                patch.object(gui, "remote", return_value=(0, "ABSENT")) as remote:
            gui.work("connection", "example.invalid", "sample")
            self.assertEqual(ssh.return_value.__enter__.return_value.connect.call_args.kwargs["port"], 22)
            self.assertEqual(remote.call_count, 1)
            self.assertEqual(remote.call_args.args[1], "version")
            self.assertEqual([x[0] for x in gui.events.queue], ["endpoint", "log", "installed", "log", "done"])

    def test_custom_ssh_port(self):
        for value, expected in (("1", 1), ("22", 22), (" 031 ", 31), ("65535", 65535)):
            self.assertEqual(s.parse_ssh_port(value), expected)
        for value in ("", "0", "-1", "+31", "3 1", "3.1", "65536", "３１"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                s.parse_ssh_port(value)
        with patch.object(gui, "events", queue.Queue(), create=True), patch.object(gui.paramiko, "SSHClient") as ssh:
            connect = ssh.return_value.__enter__.return_value.connect
            connect.side_effect = ConnectionRefusedError()
            gui.work("logs", "example.invalid", "sample", 31)
            self.assertEqual(connect.call_args.kwargs["port"], 31)
            self.assertIn("31", gui.events.queue[0][1])

    def test_password_redacted(self):
        with patch.object(gui, "events", queue.Queue(), create=True), patch.object(gui.paramiko, "SSHClient") as ssh:
            ssh.return_value.__enter__.return_value.connect.side_effect = ValueError("secret-value")
            gui.work("connection", "example.invalid", "secret-value")
            self.assertNotIn("secret-value", str(gui.events.queue))
            self.assertEqual(gui.events.queue[-1], ("done",))
