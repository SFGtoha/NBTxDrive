#!/usr/bin/env python3
"""POSIX host tests. The DSI mock asserts every wire request is read-only F150."""
from pathlib import Path
import os
import signal
import subprocess
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DIAG = ROOT / "src/diagnostics"


class ProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="nbt-most-probe-test-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.fast = Path(cls.temp.name) / "probe-fast"
        cls.real_wait = Path(cls.temp.name) / "probe-real-wait"
        base = [
            os.environ.get("CXX", "g++"), "-std=c++98", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
            "-pthread", "-I" + str(DIAG), "-I" + str(DIAG / "ref"),
            str(HERE / "nbt_most_probe.cpp"),
            str(DIAG / "ref/most/client.cpp"), str(HERE / "test_most_probe_dsi.cpp"),
        ]
        subprocess.run(base + ["-DNBT_MOST_PROBE_HOST_TEST", "-o", str(cls.fast)], check=True)
        subprocess.run(base + ["-o", str(cls.real_wait)], check=True)

    def invoke(self, scenario, rc, final, attempts=("4.4",), args=(), wires=None, real_wait=False):
        env = dict(os.environ, PROBE_TEST_SCENARIO=scenario,
                   NBT_MOST_MINOR="99", NBT_MOST_MAJOR="99", NBT_MOST_ROLE="unexpected",
                   NBT_DSI_LIB="/must/not/be/loaded")
        binary = self.real_wait if real_wait else self.fast
        result = subprocess.run([str(binary), *args], env=env, text=True,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, rc, result.stdout + result.stderr)
        self.assertIn(final, result.stdout)
        self.assertEqual(
            [x.split("=")[1] for x in result.stdout.splitlines()
             if x.startswith("MOST_PROBE attempt=")], list(attempts), result.stdout)
        self.assertIn("switch_authorized=0", result.stdout)
        self.assertNotIn("XDRIVE STATUS Verified", result.stdout)
        if wires is not None:
            self.assertEqual(result.stdout.count("HOST_WIRE "), wires, result.stdout)
        return result.stdout

    def test_modern_44(self):
        out = self.invoke("modern", 0, "final_requested=4.4 result=all_ids_read", wires=3)
        for label in ("DSC id=0F1BD0", "LMV id=0F1480", "EGS id=0F14B0"):
            self.assertIn(label, out)

    def test_early_fallback_serial(self):
        out = self.invoke("early", 0, "final_requested=4.3 result=all_ids_read",
                          attempts=("4.4", "4.3"), wires=3)
        self.assertLess(out.index("requested=4.4 result=no_attach"),
                        out.index("attempt=4.3"))
        self.assertIn("fallback=4.3 reason=4.4_no_attach", out)

    def test_explicit_43(self):
        self.invoke("modern", 0, "final_requested=4.3 result=all_ids_read",
                    attempts=("4.3",), args=("--minor", "3"), wires=3)

    def test_explicit_44_no_fallback(self):
        self.invoke("early", 10, "final_requested=4.4 result=no_attach",
                    args=("--minor", "4"), wires=0)

    def test_both_absent(self):
        self.invoke("silent", 10, "final_requested=4.3 result=no_attach",
                    attempts=("4.4", "4.3"), wires=0)

    def test_library_open_error(self):
        self.invoke("open_error", 11, "result=open_failed", wires=0)

    def test_registration_refused(self):
        self.invoke("refused", 12, "result=link_failed", wires=0)

    def test_registration_silent_is_not_no_attachment(self):
        self.invoke("registration_silent", 12, "result=link_failed", wires=0)

    def test_missing_registry_target(self):
        self.invoke("no_tunnel", 13, "result=no_tunnel", wires=0)

    def test_invalid_registry_count(self):
        self.invoke("bad_registry", 12, "result=link_failed", wires=0)

    def test_duplicate_registry_target(self):
        self.invoke("duplicate", 12, "result=link_failed", wires=0)

    def test_partial_negative_reply(self):
        out = self.invoke("partial", 14, "result=incomplete_ids", wires=3)
        self.assertIn("valid_ids=2", out)
        self.assertIn("LMV id=unknown", out)

    def test_missing_egs_not_a_manual_classification(self):
        out = self.invoke("no_egs", 14, "result=incomplete_ids", wires=3)
        self.assertIn("EGS id=unknown", out)
        self.assertIn("valid_ids=2", out)
        self.assertNotIn("gearbox=manual", out)

    def test_invalid_ids(self):
        out = self.invoke("invalid_id", 14, "result=incomplete_ids", wires=3)
        self.assertIn("valid_ids=0", out)

    def test_send_error(self):
        out = self.invoke("send_error", 14, "result=incomplete_ids", wires=3)
        self.assertIn("result=send_failed", out)

    def test_detach_stops_remaining_reads(self):
        self.invoke("detach", 12, "result=link_failed", wires=1)

    def test_registry_disappears_stops_remaining_reads(self):
        out = self.invoke("registry_lost", 12, "result=link_failed", wires=1)
        self.assertIn("registry=changed", out)

    def test_wrong_destination_rejected(self):
        out = self.invoke("wrong_destination", 16, "result=worker_timeout", wires=1)
        self.assertIn("ignored_reply", out)
        self.assertNotIn("id=0F", out)

    def test_wrong_source_rejected(self):
        self.invoke("wrong_source", 16, "result=worker_timeout", wires=1)

    def test_wrong_ecu_rejected(self):
        self.invoke("wrong_ecu", 16, "result=worker_timeout", wires=1)

    def test_malformed_declared_length_rejected(self):
        self.invoke("malformed", 16, "result=worker_timeout", wires=1)

    def test_real_request_timeout_then_two_valid_reads(self):
        start = time.monotonic()
        out = self.invoke("one_bad_reply", 14, "result=incomplete_ids", wires=3,
                          real_wait=True)
        self.assertGreaterEqual(time.monotonic() - start, 3.8)
        self.assertIn("result=timeout", out)
        self.assertIn("valid_ids=2", out)

    def test_watchdog_open_hang(self):
        self.invoke("hang", 16, "result=worker_timeout", wires=0)

    def test_interruption_reaps_child(self):
        env = dict(os.environ, PROBE_TEST_SCENARIO="hang")
        p = subprocess.Popen([str(self.fast)], env=env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.assertIn("attempt=4.4", p.stdout.readline())
            p.send_signal(signal.SIGINT)
            out, err = p.communicate(timeout=4)
            self.assertEqual(p.returncode, 130, out + err)
            self.assertIn("result=interrupted", out)
            self.assertNotIn("attempt=4.3", out)
        finally:
            if p.poll() is None:
                p.kill()
                p.communicate()

    def test_invalid_arguments_never_open(self):
        p = subprocess.run([str(self.fast), "--minor", "5"], capture_output=True,
                           text=True, timeout=2)
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("attempt=", p.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
