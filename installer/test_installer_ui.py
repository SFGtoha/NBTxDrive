"""Desktop smoke test: construct the real UI without running its event loop.

No SSH, network, update download, or external provider is invoked. Requires
a working Tk display (Windows CI; macOS when available).
"""
from pathlib import Path
import os
import runpy
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch


class InstallerLayout(unittest.TestCase):
    def test_real_layout_keeps_four_main_actions_and_connect(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display unavailable: {error}")
        root.withdraw()
        seen = {}

        def visit(w):
            if isinstance(w, ttk.Button):
                seen[str(w.cget("text"))] = w
            for child in w.winfo_children():
                visit(child)

        def inspect(*_):
            root.update_idletasks()
            visit(root)
            connect = seen.get("Connect") or seen.get("Подключиться")
            self.assertIsNotNone(connect)
            self.assertEqual(str(connect.cget("state")), "normal")
            for en, ru in (("Install / Update", "Установить / обновить"),
                           ("Save logs", "Сохранить логи"), ("Restart NBT", "Перезапустить NBT"),
                           ("Uninstall", "Удалить")):
                button = seen.get(en) or seen.get(ru)
                self.assertIsNotNone(button)
                self.assertEqual(str(button.cget("state")), "disabled")
                self.assertTrue(button.winfo_manager())
            opening = seen.get("Open SSH…") or seen.get("Открыть SSH…")
            self.assertIsNotNone(opening)
            self.assertFalse(opening.winfo_manager())  # shown only if needed
            self.assertTrue("↻" in seen)
            self.assertNotIn("Check compatibility", seen)
            self.assertNotIn("Проверить совместимость", seen)
            self.assertGreaterEqual(root.winfo_reqwidth(), 400)

        try:
            with tempfile.TemporaryDirectory() as appdata, \
                 patch.dict(os.environ, {"LOCALAPPDATA": appdata}), \
                 patch.object(tk, "Tk", return_value=root), \
                 patch.object(root, "mainloop", side_effect=inspect), \
                 patch.object(sys, "argv", ["gui.py"]):
                # update_idletasks processes only geometry; scheduled startup
                # update/SSH events are never run.
                ui = runpy.run_path(str(Path(__file__).with_name("gui.py")), run_name="__main__")
                more = ui["advanced"]
                panel = ui["advanced_panel"]
                self.assertFalse(panel.winfo_manager())
                more.invoke()
                self.assertEqual(panel.winfo_manager(), "pack")
                check = ui["action_buttons"]["check"]
                self.assertEqual(str(check.cget("state")), "disabled")
                with patch.object(check, "configure", wraps=check.configure) as configure:
                    ui["refresh_controls"]()
                    configure.assert_not_called()
                more.invoke()
                self.assertFalse(panel.winfo_manager())
            self.assertTrue(seen)
        finally:
            # The mocked mainloop never ran scheduled update/poll callbacks.
            # Cancel them before destroying this Tcl/Tk interpreter.
            for token in root.tk.splitlist(root.tk.call("after", "info")):
                root.after_cancel(token)
            root.destroy()


if __name__ == "__main__":
    unittest.main()
