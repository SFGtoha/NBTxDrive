"""Exercise the Qt front end and shared worker against a simulated SSH session."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from qt_gui import Installer, worker

CHECK = """ETCH_SELECTED 214
XDRIVE DSC 0F1BD0
XDRIVE LMV 0F1480
XDRIVE EGS 0F14B0
XDRIVE STATUS Verified
XDRIVE DSC_LMV_FUNCTION 01
XDRIVE QUALIFIER 20"""


class QtInstallerTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.prefix = Path(self.temp.name)
        self.patch("qt_gui.last_endpoint", return_value=("169.254.199.99", None))
        self.persist = self.patch("qt_gui.remember_endpoint", return_value=True)
        self.client = MagicMock()
        self.client.__enter__.return_value = self.client
        self.client.get_transport().is_active.return_value = True
        self.client.get_transport().is_authenticated.return_value = True
        self.patch("gui.paramiko.SSHClient", return_value=self.client)
        self.patch("gui.detect_ssh", side_effect=AssertionError("automatic network probe is forbidden in this test"))
        self.patch("gui.open_peer", side_effect=AssertionError("network reconnect is forbidden in this test"))
        self.installed_reply = "ABSENT"
        self.remote = self.patch("gui.remote", side_effect=self.reply)
        self.window = Installer(auto_update=False)
        self.window.show()
        self.addCleanup(self.window.close)
        self.window.port.setText("2202")
        self.window.username.setText("operator")
        self.window.password.setText("test-password")

    def patch(self, name, **kwargs):
        mock = patch(name, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def reply(self, _client, action, _expected):
        if action == "version":
            return 0, self.installed_reply
        if action == "check":
            return 0, CHECK
        if action == "logs":
            return 0, "Vehicle snapshot fixture"
        if action == "install":
            worker.events.put(("progress", "stage"))
            return 0, CHECK + "\nInstallation verified. Restart iDrive."
        if action == "update":
            return 0, CHECK + "\nAlready installed. All seven files match."
        raise AssertionError(f"Unexpected operation: {action}")

    def wait_for(self, predicate):
        for _ in range(160):
            if predicate():
                return
            QTest.qWait(15)
        self.fail("Qt worker did not reach the expected state")

    def test_connect_install_and_export_separately(self):
        window = self.window
        self.assertFalse(window.actions["logs"].isEnabled())
        window.actions["connect"].click()
        self.wait_for(lambda: not window.busy)
        self.client.connect.assert_called_once()
        self.assertEqual(self.client.connect.call_args.kwargs["username"], "operator")
        self.assertEqual(self.client.connect.call_args.kwargs["port"], 2202)
        self.persist.assert_called_once_with("169.254.199.99", 2202, False)
        self.assertIn("0F14B0", window.ecus.text())
        self.assertTrue(window.actions["logs"].isEnabled())

        snapshot, journal = self.prefix / "vehicle.log", self.prefix / "installer.log"
        with patch("qt_gui.QFileDialog.getSaveFileName", side_effect=[(str(snapshot), ""), (str(journal), "")]):
            window.actions["logs"].click()
            self.wait_for(lambda: not window.busy)
            window.actions["installer-log"].click()
        self.assertIn("Vehicle snapshot fixture", snapshot.read_text(encoding="utf-8"))
        self.assertNotIn("Vehicle snapshot fixture", journal.read_text(encoding="utf-8"))
        self.assertNotIn("test-password", snapshot.read_text(encoding="utf-8"))

        with patch.object(window, "offer_restart", return_value=False) as offer:
            window.actions["install"].click()
            self.wait_for(lambda: not window.busy)
        offer.assert_called_once()
        self.assertEqual(window.progress.value(), 100)
        self.assertTrue(window.progress.isHidden())
        self.assertFalse(window.progress.isTextVisible())
        self.assertEqual(window.installed.text(), worker.VERSION)
        self.assertTrue(window.restart_pending)
        self.assertTrue(window.actions["reboot"].isEnabled())
        self.assertTrue(window.password.isEnabled())
        self.assertEqual(self.client.connect.call_count, 1)

        window.username.setText("another-user")
        self.assertIsNone(window.session.connected_port())
        window.actions["connect"].click()
        self.wait_for(lambda: not window.busy)
        self.assertEqual(self.client.connect.call_args.kwargs["username"], "another-user")

    def test_declined_plugin_update_clears_progress_without_writing(self):
        self.installed_reply = '<label text="NBTxDrive v0.2.3">'
        window = self.window
        window.actions["connect"].click()
        self.wait_for(lambda: not window.busy)
        with patch.object(window, "confirm", return_value=False) as confirm:
            window.actions["install"].click()
            self.wait_for(lambda: not window.busy)
        confirm.assert_called_once()
        self.assertTrue(window.progress.isHidden())
        self.assertEqual(window.installed.text(), "v0.2.3")
        self.assertEqual([call.args[1] for call in self.remote.call_args_list], ["version", "check", "version"])

    def test_matching_files_report_no_change_and_do_not_offer_restart(self):
        self.installed_reply = f'<label text="NBTxDrive {worker.VERSION}">'
        window = self.window
        window.actions["connect"].click()
        self.wait_for(lambda: not window.busy)
        with patch.object(window, "confirm", return_value=True), patch.object(window, "offer_restart") as offer:
            window.actions["install"].click()
            self.wait_for(lambda: not window.busy)
        offer.assert_not_called()
        self.assertTrue(window.progress.isHidden())
        self.assertEqual(window.phase.text(), worker.STEPS["unchanged"][1])
        self.assertFalse(window.restart_pending)

    def test_installer_update_uses_shared_verification_and_launch(self):
        window = self.window
        release = SimpleNamespace(tag="v0.9.9", usable=True)
        path = self.prefix / "prepared-installer.exe"
        with patch("gui.updater.latest_update", return_value=release), \
             patch("gui.updater.prepare_update", return_value=path) as prepare, \
             patch("gui.updater.launch_update") as launch, \
             patch.object(window, "confirm", side_effect=[False, True]):
            window.check_updates()
            self.wait_for(lambda: window.update_button.isEnabled() and window.candidate is release)
            window.update_button.click()
            prepare.assert_not_called()
            window.update_button.click()
            self.wait_for(lambda: not window.isVisible())
            prepare.assert_called_once_with(release, worker.VERSION)
            launch.assert_called_once_with(path)
        self.client.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
