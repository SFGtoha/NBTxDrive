import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from analyze_save_logs import analyze, read_log


ACCEPTED_OFF = """TRACE worker=v0.2.3 operation=OFF monotonic_ms=2 epoch_s=1797865685
PROBE before: DSC=01 LMV=20 Park=1 RPM=750 speed=0
TRACE preconditions fresh=1 ready=-1
TRACE ecu=29 service=2E id=DBE1 elapsed_ms=21 result=reply pending=1 wait_rc=0 bytes=3
TRACE readback=1 DSC=0 LMV=40 match=1
XDRIVE DSC_LMV_FUNCTION 00
XDRIVE QUALIFIER 28
XDRIVE ACTION accepted
TRACE total_ms=55 rc=0
TRACE menu=v0.2.3 total_ms=60 rc=0 mode=15 result=accepted
"""


def log(section, content):
    return f"\n=== {section} ===\n{content}"


class SaveLogs(unittest.TestCase):
    def test_worker_ack_and_readback_are_separate_from_snapshot(self):
        text = log("switch.log", ACCEPTED_OFF) + log("live diagnostic snapshot (read only)", """
SNAPSHOT DSC DBE1: 62 DB E1 01
SNAPSHOT LMV 4002: 62 40 02 00 00 20
SNAPSHOT LMV 4003 actual torque: 62 40 03 00 00 00
""")
        result = analyze(text)
        record, = result["attempts"]
        self.assertEqual(record["command"], {"state": "acknowledged", "evidence": "write_trace"})
        self.assertEqual(record["readback"]["state"], "matches_target")
        self.assertEqual(record["readback"]["pair"], "00/28")
        self.assertEqual(record["preconditions"]["pair"], "01/20")
        self.assertEqual(record["most"][0]["pending"], 1)
        self.assertEqual(record["menu"]["elapsed_ms"], 60)
        snap, = result["snapshots"]
        self.assertEqual((snap["source"], snap["pair"]), ("export_time", "01/20"))
        self.assertEqual(snap["readings"]["LMV 4003 actual torque"]["state"], "present")
        for item in (record, snap):
            self.assertEqual(item["physical_state"], "unknown")

    def test_legacy_rotation_and_copy_of_last_failure(self):
        past = "PROBE before: DSC=01 LMV=20 Park=1 RPM=710 speed=0\n"
        past += "XDRIVE DSC_LMV_FUNCTION 00\nXDRIVE QUALIFIER 28\nXDRIVE ACTION accepted\n"
        current = past.replace("FUNCTION 00", "FUNCTION 01").replace("QUALIFIER 28", "QUALIFIER 20")
        result = analyze(log("switch.log", current) + log("switch.prev.log", past)
                         + log("switch.log.failed", past))
        previous, latest = result["attempts"]
        self.assertEqual([x["readback"]["pair"] for x in (previous, latest)], ["00/28", "01/20"])
        self.assertEqual(previous["command"]["evidence"], "worker_result")
        self.assertEqual(previous["readback"]["state"], "unknown")
        self.assertIsNone(previous["target"])
        self.assertEqual(result["archived_failures"], [])
        failure = "TRACE menu=v0.2.3 total_ms=40000 rc=-1 mode=9 result=menu_timeout\n"
        entry, = analyze(log("switch.log.failed", failure))["archived_failures"]
        self.assertEqual(entry["menu"]["result"], "menu_timeout")

    def test_modern_rotation_and_invalid_device_clock(self):
        text = log("switch.log", ACCEPTED_OFF.replace("epoch_s=1797865685", "epoch_s=0"))
        text += log("switch.log.1", ACCEPTED_OFF) + log("switch.log.9", ACCEPTED_OFF)
        records = analyze(text)["attempts"]
        self.assertEqual([x["source"] for x in records], ["switch.log.9", "switch.log.1", "switch.log"])
        self.assertIsNone(records[-1]["started_utc"])
        self.assertIsNotNone(records[0]["started_utc"])

    def test_timeout_unconfirmed_no_ack_and_blocked(self):
        for terminal, protocol, expected in (
            ("unconfirmed", "result=reply pending=0 bytes=3", "acknowledged"),
            ("no-ack", "result=timeout pending=2 bytes=0", "no_ack"),
            ("no-ack", "result=ecu_negative pending=0 nrc=31 bytes=3", "no_ack"),
        ):
            with self.subTest(terminal=terminal, protocol=protocol):
                text = (f"TRACE worker=v0.2.3 operation=OFF monotonic_ms=4 epoch_s=0\n"
                        f"TRACE ecu=29 service=2E id=DBE1 elapsed_ms=4000 {protocol}\n"
                        f"TRACE readback=1 DSC=-1 LMV=40 match=0\n"
                        f"XDRIVE ACTION {terminal}\nTRACE total_ms=4500 rc=0")
                record, = analyze(log("switch.log", text))["attempts"]
                self.assertEqual(record["command"]["state"], expected)
                self.assertEqual(record["readback"]["state"], "unknown")
                self.assertIsNone(record["readback"]["pair"])
                self.assertEqual(record["worker_rc"], 0)
        record, = analyze(log("switch.log", "XDRIVE BLOCK_REASON 30\nXDRIVE ACTION blocked\n"))["attempts"]
        self.assertEqual(record["command"]["state"], "not_sent")
        self.assertEqual(record["readback"]["state"], "unknown")

    def test_conflict_and_final_incomplete_readback(self):
        text = ACCEPTED_OFF.replace("result=reply", "result=link_lost")
        text = text.replace("XDRIVE DSC_LMV_FUNCTION", "TRACE readback=2 DSC=-1 LMV=256 match=0\n"
                            "XDRIVE DSC_LMV_FUNCTION")
        record, = analyze(log("switch.log", text))["attempts"]
        self.assertEqual(record["command"]["state"], "unknown")
        self.assertEqual(record["readback"]["state"], "unknown")
        self.assertIsNone(record["readback"]["pair"])
        self.assertEqual(record["physical_state"], "unknown")

    def test_snapshot_validity_and_decoder(self):
        eme = "62 DE 00 00 00 00 00 00 01 " + " ".join(["00"] * 19)
        text = log("live diagnostic snapshot (read only)", f"""
SNAPSHOT RPM PID 0C: 41 0C 0B B8
SNAPSHOT speed PID 0D: 41 0D FF
SNAPSHOT EGS DA27 selector: 62 DA 27 00 01 00 00 00 00
SNAPSHOT selector display P
SNAPSHOT LMV 4002: 62 40 02 00
SNAPSHOT EME DE00: {eme}
SNAPSHOT EME READY ON (STAT_FAHRB=1)
SNAPSHOT DSC DTC: 59 02 FF 48 06 84 19
SNAPSHOT LMV DTC: unavailable
SNAPSHOT LMV 400B actuator: 7F 22 31
""")
        item, = analyze(text)["snapshots"]
        data = item["readings"]
        self.assertEqual(data["RPM PID 0C"]["value"], 750)
        self.assertEqual(data["speed PID 0D"]["state"], "invalid")
        self.assertEqual(data["EGS DA27 selector"]["value"], "P")
        self.assertEqual(data["LMV 4002"]["state"], "invalid")
        self.assertEqual(data["EME DE00"]["value"], "ON")
        self.assertEqual(data["DSC DTC"]["value"], [{"code": "480684", "status": "19"}])
        self.assertEqual(data["LMV DTC"]["state"], "unavailable")
        self.assertEqual(data["LMV 400B actuator"]["state"], "negative")
        self.assertIsNone(item["pair"])
        bad, = analyze(text.replace("STAT_FAHRB=1", "STAT_FAHRB=0"))["snapshots"]
        self.assertIsNone(bad["readings"]["EME DE00"]["value"])

    def test_export_session_and_privacy(self):
        stamp = "2026-12-27T15:15:15.000+00:00"
        data = "NBTxDrive installer=v0.2.3 plugin_on_disk=unknown exported_utc=" + stamp
        data += log("installer session", f"""{stamp} action=connection port=auto
{stamp} ssh stage=banner port=31 ms=3000 result=probe_timeout
{stamp} stage=connect error=AuthenticationException errno=None secret=PRIVATE
{stamp} end=connection ms=3000
""")
        data += log("arbitrary PRIVATE section", ACCEPTED_OFF)
        result = analyze(data)
        self.assertEqual(result["versions"]["installer"], "v0.2.3")
        self.assertEqual(result["versions"]["exported_at"], stamp.replace(".000", ""))
        self.assertEqual(len(result["installer_events"]), 4)
        self.assertEqual(result["installer_events"][1]["stage"], "banner")
        self.assertEqual(result["attempts"], [])
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_partial_snapshot_and_unsectioned_non_switch_record(self):
        result = analyze(log("check.log", "XDRIVE EGS 0F14B0")
                         + log("live diagnostic snapshot (read only)", "(snapshot unavailable)"))
        self.assertEqual(result["checks"][0]["values"]["EGS"], "0F14B0")
        self.assertEqual(result["snapshots"][0]["state"], "unavailable")
        self.assertEqual(result["attempts"], [])
        self.assertEqual(analyze("TRACE worker=v0.2.3 operation=check\nTRACE menu=v0.2.3 result=check")
                         ["attempts"], [])

    def test_fallback_and_delayed_divergence_are_one_attempt(self):
        trace = ACCEPTED_OFF.replace("PROBE before:", "TRACE transport attempt=4.4\nTRACE discovery_ms=8000 result=no_attach wait_rc=110\nTRACE transport requested=4.4 rc=10\nTRACE transport fallback=4.3 reason=no_attach\nTRACE transport attempt=4.3\nXDRIVE MOST_REQUESTED 4.3\nPROBE before:")
        trace = trace.replace("XDRIVE DSC_LMV_FUNCTION 00", "TRACE settlement sample=1 elapsed_ms=1100 DSC=0 LMV=40 match=1\nTRACE settlement_raw sample=1 did=4003 bytes=4 raw=62400300 truncated=0\nTRACE settlement sample=2 elapsed_ms=3100 DSC=1 LMV=32 match=0\nXDRIVE DSC_LMV_FUNCTION 01")
        trace = trace.replace("XDRIVE QUALIFIER 28", "XDRIVE QUALIFIER 20").replace("XDRIVE ACTION accepted", "XDRIVE ACTION unconfirmed")
        record, = analyze(log("switch.log",trace))["attempts"]
        self.assertEqual(record["most_requested"],"4.3")
        self.assertEqual(record["command"]["state"],"acknowledged")
        self.assertEqual(record["settling_state"],"observed_divergence")
        self.assertEqual(record["readback"]["state"],"differs_from_target")
        self.assertEqual(record["physical_state"],"unknown")
        self.assertEqual(record["settling_raw"][0]["raw"],"62400300")

    def test_cli_json_utf16_and_unknown_input(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "PRIVATE.txt"
            path.write_text(log("switch.log", ACCEPTED_OFF), encoding="utf-16")
            runner = [sys.executable, "-B", str(Path(__file__).with_name("analyze_save_logs.py")),
                      "--json", str(path)]
            result = subprocess.run(runner, capture_output=True, check=True)
            data, = json.loads(result.stdout)
            self.assertEqual(data["attempts"][0]["target"], "OFF")
            self.assertNotIn(b"PRIVATE", result.stdout)
            path.write_text("arbitrary content PRIVATE", encoding="utf-8")
            result = subprocess.run(runner, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertNotIn(b"PRIVATE", result.stdout)
            path.write_bytes(b"binary\x00PRIVATE")
            with self.assertRaisesRegex(ValueError, "text log"):
                read_log(path)
