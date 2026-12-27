import queue
import unittest
from unittest.mock import patch

import gui


OK = (0, "Installation verified. Restart iDrive.")
RESET = (0, "  -> (2): 11 01\n  <- (2): 51 01\nreset accepted (51 01), rebooting")
VERSION = (0, 'NBTxDrive v0.2.3"')


class Restart(unittest.TestCase):
    def setUp(self):
        def mock(name, **kwargs):
            manager = patch(name, **kwargs)
            self.addCleanup(manager.stop)
            return manager.start()
        self.events = mock("gui.events", new=queue.Queue(), create=True)
        self.ssh = mock("gui.paramiko.SSHClient").return_value.__enter__.return_value
        self.remote = mock("gui.remote")
        self.ask = mock("gui.ask")
        self.probe = mock("gui.socket.create_connection")
        self.clock = mock("gui.time")
        self.clock.monotonic.return_value = 0
        self.clock.sleep.side_effect = self.advance
        self.pool = gui.SSHSession()
        self.addCleanup(self.pool.close)

    def advance(self, seconds):
        self.clock.monotonic.return_value += seconds

    def perform(self, action, replies):
        self.remote.side_effect = replies
        gui.work(action, "car", "secret123", 31, self.pool)
        self.assertEqual(self.events.queue[-1], ("done",))
        return "\n".join(self.pool.history)

    def test_later_and_no_change(self):
        self.ask.return_value = False
        for action, replies in [("install", [(0, "ABSENT"), OK]),
                                ("uninstall", [(0, "Plugin removed. Restart iDrive.")])]:
            self.ask.reset_mock()
            self.assertIn("restart_choice=later", self.perform(action, replies))
            self.assertEqual(self.ask.call_args.args[0], "restart")
        self.ask.reset_mock()
        self.ask.return_value = True
        self.perform("install", [VERSION, (0, "Already installed. All seven files match.")])
        self.assertEqual([x.args[0] for x in self.ask.call_args_list], ["replace"])
        self.assertNotIn("reboot", [x.args[1] for x in self.remote.call_args_list])

    def test_cancel_or_failure(self):
        self.ask.return_value = False
        self.perform("install", [(0, "ABSENT"), (3, "Diagnostic only")])
        self.perform("install", [(0, "ABSENT"), (5, OK[1])])
        self.perform("uninstall", [(6, "Unfinished update")])
        self.assertEqual([x.args[0] for x in self.ask.call_args_list], ["confirm"])

    def test_update_restart_and_export(self):
        self.ask.return_value = True
        self.probe.side_effect = ConnectionRefusedError()
        self.ssh.connect.side_effect = [None, ConnectionRefusedError(), None]
        history = self.perform("install", [(0, 'NBTxDrive v0.2.2"'), OK, RESET, VERSION])
        self.assertEqual([x.args[0] for x in self.ask.call_args_list], ["replace", "restart"])
        self.assertEqual([x.args[1] for x in self.remote.call_args_list],
                         ["version", "update", "reboot", "version"])
        self.assertIn("reboot=connected", history)
        self.assertEqual(self.pool.connected_port(), 31)
        self.perform("verify", [VERSION, (5, "DIFF: NbtXDrive.xml")])
        self.perform("logs", [VERSION, (0, "snapshot")])
        data = next(x[1] for x in self.events.queue if x[0] == "save")
        for item in ("11 01", "51 01", "verify rc=5", "DIFF: NbtXDrive.xml", "snapshot"):
            self.assertIn(item, data)
        self.assertNotIn("secret123", data)

    def test_refused(self):
        h = self.perform("reboot", [(2, "reset refused: 7F 11 22")])
        self.assertIn("7F 11 22", h)
        self.assertIn("reboot=failed", h)
        self.ssh.connect.assert_called_once()

    def test_still_connected(self):
        h = self.perform("reboot", [RESET])
        self.assertIn("no_disconnect", h)
        self.assertNotIn("reboot=connected", h)
        self.ssh.connect.assert_called_once()

    def test_offline_timeout(self):
        self.probe.side_effect = TimeoutError()
        self.ssh.connect.side_effect = lambda *a, **k: self.offline()
        h = self.perform("reboot", [EOFError()])
        self.assertIn("reboot=timeout", h)
        self.remote.assert_called_once()
        self.perform("logs", [])
        data = next(x[1] for x in self.events.queue if x[0] == "save")
        self.assertIn("TimeoutError", data)
        self.assertNotIn("secret123", data)

    def offline(self):
        if self.clock.monotonic():
            raise TimeoutError("secret123")

    def test_no_retry_after_auth_or_key_change(self):
        self.probe.side_effect = ConnectionRefusedError()
        for error in [gui.HostChanged(), gui.paramiko.AuthenticationException("secret123")]:
            self.ssh.connect.reset_mock()
            self.ssh.connect.side_effect = [None, error]
            h = self.perform("reboot", [RESET])
            self.assertEqual(self.ssh.connect.call_count, 2)
            self.assertIn(type(error).__name__, h)
            self.assertNotIn("secret123", h)

    def test_auth_timeout_can_recover_on_same_port(self):
        self.probe.side_effect = TimeoutError()
        self.ssh.connect.side_effect = [None, gui.paramiko.AuthenticationException("Authentication timeout."), None]
        history = self.perform("reboot", [RESET, VERSION])
        self.assertIn("reboot=connected", history)
        self.assertEqual([x.kwargs["port"] for x in self.ssh.connect.call_args_list], [31, 31, 31])

    def test_reconnect_respects_remaining_budget(self):
        self.probe.side_effect = TimeoutError()

        def delayed(*_, **kwargs):
            if self.clock.monotonic() == 5:
                self.advance(141)
                raise TimeoutError()
            if self.clock.monotonic() > 0:
                self.assertEqual(kwargs["timeout"], 1)
                self.advance(1)

        self.ssh.connect.side_effect = delayed
        history = self.perform("reboot", [RESET])
        self.assertEqual(self.clock.monotonic(), 150)
        self.assertEqual(self.ssh.connect.call_count, 3)
        self.assertIn("reboot=timeout", history)
        self.assertIsNone(self.pool.client)
        self.remote.assert_called_once()

    def test_transport_caps_negotiation_and_auth_at_deadline(self):
        conn = gui.LoginTransport.__new__(gui.LoginTransport)
        conn.phase = lambda _: None
        conn.deadline = 150
        conn.banner_timeout = conn.auth_timeout = 30
        self.clock.monotonic.return_value = 120
        with patch.object(gui.paramiko.Transport, "start_client") as negotiate:
            conn.start_client(timeout=4)
            negotiate.assert_called_once_with(event=None, timeout=30)
        self.clock.monotonic.return_value = 149
        with patch.object(gui.paramiko.Transport, "auth_password"):
            conn.auth_password("root", "secret123")
            self.assertEqual(conn.auth_timeout, 1)
        self.clock.monotonic.return_value = 149.5
        with patch.object(gui.paramiko.Transport, "auth_interactive"):
            conn.auth_interactive("root", lambda *_: [])
            self.assertEqual(conn.auth_timeout, 0.5)

    def test_reconnect_reuses_resolved_peer_and_host_key_name(self):
        self.pool.port = 31
        self.pool.peer = (gui.socket.AF_INET6, ("fe80::1", 31, 0, 3))
        peer = self.pool.peer
        self.remote.side_effect = [RESET, VERSION]
        with patch.object(gui, "open_peer") as dial:
            gui.restart(self.pool, self.ssh, "configured-name", "secret123", None)
            dial.assert_called_once_with(peer, 4)
            self.ssh.connect.assert_called_once()
            self.assertEqual(self.ssh.connect.call_args.args[0], "configured-name")
            self.assertEqual(self.ssh.connect.call_args.kwargs["port"], 31)
            self.assertIs(self.ssh.connect.call_args.kwargs["sock"], dial.return_value)

    def test_dialog_languages_and_choices(self):
        def buttons(widget):
            for child in widget.winfo_children():
                if isinstance(child, gui.ttk.Button):
                    yield child
                yield from buttons(child)

        root = gui.tk.Tk()
        root.withdraw()
        try:
            for ru, labels in [(True, ["Да", "Позже"]), (False, ["Yes", "Later"])]:
                for index in (0, 1):
                    seen = []

                    def click():
                        controls = list(buttons(root))
                        seen.extend(item["text"] for item in controls)
                        controls[index].invoke()

                    with patch("support.RU", ru):
                        root.after(100, click)
                        result = gui.RestartDialog(root, "NBT").result
                    self.assertEqual(seen, labels)
                    self.assertEqual(bool(result), index == 0)
        finally:
            root.destroy()
