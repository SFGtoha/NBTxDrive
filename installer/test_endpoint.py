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
        with tempfile.TemporaryDirectory() as folder, patch.object(s,"app_data",return_value=s.Path(folder)):
            self.assertIsNone(s.last_endpoint()[1])
            self.assertTrue(s.remember_endpoint("test",31))
            self.assertEqual(s.last_endpoint(),("test",31))
            self.assertEqual(s.json.loads(s.endpoint_file().read_text()),dict(host="test",port=31,auto=False))
            self.assertFalse(s.remember_endpoint("root:secret@test",22))
            s.remember_endpoint("test",31,True)
            self.assertEqual(s.last_endpoint(),("test",None))
            s.endpoint_file().write_text('{"host":"test","port":22}')
            self.assertIsNone(s.last_endpoint()[1])
            s.endpoint_file().write_text("{")
            self.assertIsNone(s.last_endpoint()[1])

    def test_preflight(self):
        for code in ("UNAVAILABLE","INVALID","DENIED","READONLY"):
            with patch.object(gui,"events",queue.Queue(),create=True), patch.object(gui.paramiko,"SSHClient"), \
                 patch.object(gui,"remote",return_value=(0,"PLUGINS_"+code)) as remote, patch.object(gui,"ask") as ask:
                gui.work("install","test","secret")
                remote.assert_called_once()
                ask.assert_not_called()
                self.assertIn(s.plugin_problem("PLUGINS_"+code),str(gui.events.queue))

    def test_persistent_session(self):
        session = gui.SSHSession()
        with patch.object(gui,"events",queue.Queue(),create=True), patch.object(gui.paramiko,"SSHClient") as ssh, patch.object(gui,"remote",return_value=(0,"ABSENT")) as remote:
            client = ssh.return_value.__enter__.return_value
            for action in ("connection","check","verify"):
                gui.work(action,"test","secret",31,session)
            client.connect.assert_called_once()
            client.get_transport().set_keepalive.assert_called_once_with(15)
            client.get_transport().is_active.return_value = False
            gui.work("connection","test","secret",31,session)
            self.assertEqual(client.connect.call_count,2)
            client.get_transport().is_active.return_value = True
            remote.reset_mock()
            remote.side_effect = EOFError()
            gui.work("uninstall","test","secret",31,session)
            remote.assert_called_once()
            self.assertIsNone(session.client)
            remote.side_effect = None
            gui.work("reboot","test","secret",31,session)
            self.assertIsNone(session.client)

    def test_copy_menu(self):
        root = gui.tk.Tk()
        root.withdraw()
        try:
            widget = gui.tk.Text(root)
            widget.insert("1.0","Первый\nВторой")
            widget.configure(state="disabled")
            menu = gui.setup_copy(widget)
            with patch.object(widget,"clipboard_clear"), patch.object(widget,"clipboard_append") as put:
                widget.tag_add("sel","1.0","1.end")
                menu.invoke(0)
                put.assert_called_with("Первый")
                menu.invoke(2)
                widget.event_generate("<<Copy>>")
                put.assert_called_with("Первый\nВторой")
                menu.invoke(1)
                put.assert_called_with("Первый\nВторой")
        finally:
            root.destroy()
