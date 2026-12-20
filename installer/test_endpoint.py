import os
import queue
import tempfile
import unittest
from unittest.mock import patch, Mock
import gui
import support as s


class Endpoint(unittest.TestCase):
    def test_auto(self):
        for label in ("Auto", "Авто"):
            self.assertIsNone(s.port_choice(label))
        self.assertEqual(s.port_choice("65535"), 65535)
        a, b = Mock(), Mock()
        a.recv.return_value = b"HTTP"
        b.recv.return_value = b"SSH-"
        with patch.object(s.socket, "create_connection", side_effect=[a,b]) as probe:
            self.assertEqual(s.detect_ssh("test"), (31,b))
            self.assertEqual([x.args[0] for x in probe.call_args_list], [("test",22),("test",31)])
            a.close.assert_called_once()
            b.close.assert_not_called()

    def test_no_retry_after_login_failure(self):
        for error in (s.paramiko.AuthenticationException(), s.HostChanged()):
            sock = Mock()
            sock.recv.return_value = b"SSH-"
            with patch.object(s.socket,"create_connection",return_value=sock) as probe, \
                 patch.object(gui,"events",queue.Queue(),create=True), patch.object(gui.paramiko,"SSHClient") as ssh:
                login = ssh.return_value.__enter__.return_value.connect
                login.side_effect = error
                gui.work("connection","test","secret",None)
                probe.assert_called_once()
                login.assert_called_once()
                self.assertNotIn("endpoint",str(gui.events.queue))
                self.assertNotIn("secret",str(gui.events.queue))

    def test_save(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,LOCALAPPDATA=folder):
            self.assertEqual(s.last_endpoint()[1],22)
            self.assertTrue(s.remember_endpoint("test",31))
            self.assertEqual(s.last_endpoint(),("test",31))
            self.assertEqual(s.json.loads(s.endpoint_file().read_text()),dict(host="test",port=31))
            self.assertFalse(s.remember_endpoint("root:secret@test",22))
            s.endpoint_file().write_text("{")
            self.assertEqual(s.last_endpoint()[1],22)

    def test_preflight(self):
        for code in ("UNAVAILABLE","INVALID","DENIED","READONLY"):
            with patch.object(gui,"events",queue.Queue(),create=True), patch.object(gui.paramiko,"SSHClient"), \
                 patch.object(gui,"remote",return_value=(0,"PLUGINS_"+code)) as remote, patch.object(gui,"ask") as ask:
                gui.work("install","test","secret")
                remote.assert_called_once()
                ask.assert_not_called()
                self.assertIn(s.plugin_problem("PLUGINS_"+code),str(gui.events.queue))
