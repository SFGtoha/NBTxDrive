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
        for code in ("INVALID","DENIED","READONLY"):
            with patch.object(gui,"events",queue.Queue(),create=True), patch.object(gui.paramiko,"SSHClient"), \
                 patch.object(gui,"remote",return_value=(0,"PLUGINS_"+code)) as remote, patch.object(gui,"ask") as ask:
                gui.work("install","test","secret")
                remote.assert_called_once()
                ask.assert_not_called()
                self.assertIn(s.plugin_problem("PLUGINS_"+code),str(gui.events.queue))

    def test_missing_plugins_starts_first_install(self):
        with patch.object(gui, "events", queue.Queue(), create=True), patch.object(gui.paramiko, "SSHClient"), \
             patch.object(gui, "remote", side_effect=[(0, "PLUGINS_UNAVAILABLE"), (0, "Installed")]) as remote, \
             patch.object(gui, "ask") as ask:
            gui.work("install", "test", "secret")
            self.assertEqual([call.args[1] for call in remote.call_args_list], ["version", "install"])
            ask.assert_not_called()

    def test_auto_waits_for_slow_banner(self):
        slow = Mock()
        slow.recv.side_effect = TimeoutError()
        with patch.object(s.socket, "create_connection", side_effect=[slow, ConnectionRefusedError()]):
            self.assertEqual(s.detect_ssh("test"), (22, slow))
        slow.close.assert_not_called()

    def test_auto_prefers_ready_ssh_to_silent_port(self):
        slow, ready = Mock(), Mock()
        slow.recv.side_effect = TimeoutError()
        ready.recv.return_value = b"SSH-"
        with patch.object(s.socket, "create_connection", side_effect=[slow, ready]):
            self.assertEqual(s.detect_ssh("test"), (31, ready))
        slow.close.assert_called_once()
        ready.close.assert_not_called()

    def test_initial_login_budgets_and_offline_export(self):
        pool = gui.SSHSession()
        with patch.object(gui, "events", queue.Queue(), create=True), patch.object(gui.paramiko, "SSHClient") as ssh, \
             patch.object(gui, "session", pool, create=True):
            client = ssh.return_value.__enter__.return_value
            client.connect.side_effect = gui.paramiko.AuthenticationException("Authentication timeout.")
            gui.work("connection", "private.test", "secret", 31, pool)
            opts = client.connect.call_args.kwargs
            self.assertEqual((opts["timeout"], opts["banner_timeout"], opts["auth_timeout"]), (10, 30, 30))
            gui.start("installer-log")
            client.connect.assert_called_once()
            report = next(event[1] for event in gui.events.queue if event[0] == "save")
            self.assertIn("port=31", report)
            self.assertIn("AuthenticationException", report)
            self.assertNotIn("secret", report)
            self.assertNotIn("private.test", report)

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


class ConnectFlow(unittest.TestCase):
    def test_connect_checks_ecus_automatically_on_persistent_session(self):
        pool = gui.SSHSession()
        replies = [(0, "ABSENT"), (0, "XDRIVE STATUS Verified\nXDRIVE DSC 0F1BD0")]
        with patch.object(gui, "events", queue.Queue(), create=True), patch.object(gui.paramiko, "SSHClient") as ssh, \
             patch.object(gui, "remote", side_effect=replies) as remote:
            gui.work("connect", "test", "secret", 22, pool)
            self.assertEqual([x.args[1] for x in remote.call_args_list], ["version", "check"])
            self.assertEqual(remote.call_args_list[0].args[0], remote.call_args_list[1].args[0])
            self.assertEqual(ssh.return_value.__enter__.return_value.connect.call_count, 1)
            self.assertIsNotNone(pool.client)
            self.assertIn(("identification", replies[1][1]), list(gui.events.queue))
            pool.close()

    def test_connect_unknown_compatibility_is_not_success(self):
        with patch.object(gui, "events", queue.Queue(), create=True), patch.object(gui.paramiko, "SSHClient"), \
             patch.object(gui, "remote", side_effect=[(0, "PLUGINS_UNAVAILABLE"), (2, "XDRIVE STATUS Identification failed")]) as remote:
            gui.work("connect", "test", "secret")
            self.assertEqual([x.args[1] for x in remote.call_args_list], ["version", "check"])
            self.assertIn(("identification", "XDRIVE STATUS Identification failed"), list(gui.events.queue))
            self.assertNotIn(("identification", "XDRIVE STATUS Verified"), list(gui.events.queue))

    def test_controls_disable_remote_actions_until_connected(self):
        initial = gui.controls_state(False, False, False, False)
        self.assertTrue(initial["connect"])
        self.assertFalse(any(initial[k] for k in ("install", "uninstall", "reboot", "verify", "logs")))
        offline = gui.controls_state(False, False, True, True)
        self.assertTrue(offline["logs"] and offline["installer-log"])
        self.assertFalse(offline["report"])
        active = gui.controls_state(True, False, True, True)
        self.assertTrue(all(v for k, v in active.items() if k != "ssh-access"))
        self.assertFalse(active["ssh-access"])
        self.assertFalse(any(gui.controls_state(True, True, True, True).values()))
