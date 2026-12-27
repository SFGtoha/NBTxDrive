"""Read local Save logs. Reports protocol evidence without inferring clutch position."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys


MAX_FILE = 8 * 1024 * 1024
VERSION = r"v[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}(?:-beta(?:\.[0-9]{1,6})?)?"
SWITCH = re.compile(r"switch(?:\.log(?:\.[1-9]|\.failed)?|\.prev\.log)")
HEADING = re.compile(r"===\s+(.+?)\s+===")
SNAPSHOT = "live diagnostic snapshot (read only)"
SESSION = "installer session"
OPS = {"ON", "OFF", "check", "snapshot"}
ACTIONS = {"accepted", "unconfirmed", "no-ack", "blocked", "unsupported"}
MOST_RESULTS = {"ok", "reply", "send_failed", "timeout", "link_lost", "wait_error", "tunnel_negative", "ecu_negative", "no_attach", "link_invalid"}
SSH_STAGES = {"tcp", "banner", "connect", "transport", "handshake", "auth", "remote", "reconnect"}
SSH_RESULTS = {
    "ok", "not_ssh", "probe_timeout", "TimeoutError", "ConnectionRefusedError",
    "ConnectionResetError", "NoValidConnectionsError", "HostChanged", "HostStoreError",
    "BadHostKeyException", "AuthenticationException", "BadAuthenticationType", "EOFError",
    "SSHException", "OSError", "gaierror",
}
SESSION_OPS = {"connection", "connect", "install", "update", "install-confirmed", "update-confirmed",
               "uninstall", "check", "verify", "reboot", "logs", "version"}
REBOOT_RESULTS = {"requested", "failed", "unknown_reply", "accepted", "unconfirmed",
                  "no_disconnect", "waiting", "connected", "timeout"}
RAW_FIELDS = {
    "DSC DBE1": ("62 DB E1", 4, 4),
    "LMV 4002": ("62 40 02", 6, None),
    "RPM PID 0C": ("41 0C", 4, 4),
    "speed PID 0D": ("41 0D", 3, 3),
    "EGS DA27 selector": ("62 DA 27", 9, 9),
    "DDE F150": ("62 F1 50", 6, None),
    "DDE 402E": ("62 40 2E", 12, 12),
    "EME 3A F150": ("62 F1 50", 6, None),
    "EME DE00": ("62 DE 00", 28, 28),
    "LMV 4003 actual torque": ("62 40 03", 4, None),
    "LMV 4004 clutch service": ("62 40 04", 4, None),
    "LMV 400B actuator": ("62 40 0B", 4, None),
    "DSC DTC": ("59 02", 3, None),
    "LMV DTC": ("59 02", 3, None),
}


def number(value, lower=0, upper=2**63 - 1):
    if value is not None and re.fullmatch(r"-?[0-9]{1,19}", value):
        n = int(value)
        if lower <= n <= upper:
            return n
    return None


def hexfield(value, width):
    if value is not None and re.fullmatch(r"[0-9a-fA-F]{%d}" % width, value):
        return value.upper()
    return None


def fields(line):
    return dict(re.findall(r"(?:^| )([a-zA-Z_]+)=([^ ]+)", line))


def version(value):
    return value if value and re.fullmatch(VERSION, value) else None


def utc_epoch(value):
    t = number(value, 946684800, 4102444799)
    return datetime.fromtimestamp(t, timezone.utc).isoformat() if t is not None else None


def timestamp(value):
    if not value or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
                                     r"(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})", value):
        return None
    try:
        return datetime.fromisoformat(value).isoformat()
    except ValueError:
        return None


def sections(text):
    """Split only at real export boundaries. Unknown sections never supply switch evidence."""
    name, rows = None, []
    for line_no, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        header = HEADING.fullmatch(line)
        if header:
            if rows:
                yield name, rows
            name, rows = header[1].lower(), []
        elif line:
            rows.append((line_no, line))
    if rows:
        yield name, rows


def version_header(rows):
    for _, line in rows:
        if line.startswith("NBTxDrive installer="):
            f = fields(line)
            return {"installer": version(f.get("installer")), "plugin_on_disk": version(f.get("plugin_on_disk")),
                    "exported_at": timestamp(f.get("exported_utc"))}
    return {}


def xdrive_fields(rows):
    values = {}
    pattern = r"XDRIVE (DSC|LMV|EGS|EME|DDE|DSC_LMV_FUNCTION|QUALIFIER) ([0-9a-fA-F]+|unavailable)"
    for _, line in rows:
        match = re.fullmatch(pattern, line)
        if match:
            name, value = match.groups()
            values[name] = hexfield(value, 2 if name in {"DSC_LMV_FUNCTION", "QUALIFIER"} else 6)
    return values


def most_event(line_no, line):
    f = fields(line)
    if f.get("result") not in MOST_RESULTS:
        return None
    if line.startswith("TRACE discovery_ms="):
        return {"line": line_no, "stage": "discovery", "elapsed_ms": number(f.get("discovery_ms")),
                "result": f["result"], "wait_rc": number(f.get("wait_rc"), -1)}
    address, service = (hexfield(f.get(key), 2) for key in ("ecu", "service"))
    did = hexfield(f.get("id"), 4)
    if not (line.startswith("TRACE ecu=") and address and service and did):
        return None
    return {"line": line_no, "stage": "exchange", "ecu": address, "service": service, "id": did,
            "elapsed_ms": number(f.get("elapsed_ms")), "result": f["result"],
            "pending": number(f.get("pending")), "wait_rc": number(f.get("wait_rc"), -1),
            "nrc": hexfield(f.get("nrc"), 2), "bytes": number(f.get("bytes"))}


def pair_text(dsc, lmv):
    return f"{dsc}/{lmv}" if dsc is not None and lmv is not None else None


def decimal_byte(value):
    n = number(value, 0, 254)
    return f"{n:02X}" if n is not None else None


def expectation(target, pair):
    if pair is None or "FF" in pair:
        return "unknown"
    if target == "ON":
        return "matches_target" if pair == "01/20" else "differs_from_target"
    if target == "OFF":
        return "matches_target" if pair in {"00/28", "00/70", "00/E8"} else "differs_from_target"
    return "unknown"


def attempt(name, rows):
    result = {
        "source": name, "line": rows[0][0], "worker": None, "target": None,
        "started_utc": None, "monotonic_ms": None, "preconditions": {}, "menu": {},
        "worker_result": None, "worker_rc": None, "worker_elapsed_ms": None,
        "most": [], "readback_steps": [], "transport": [], "settling": [], "settling_raw": [],
        "command": {"state": "unknown", "evidence": None},
        "readback": {"state": "unknown", "pair": None, "evidence": None},
        "physical_state": "unknown", "archived_failure": name == "switch.log.failed",
    }
    found_actions = set()
    for line_no, line in rows:
        f = fields(line)
        if line.startswith("TRACE worker="):
            result.update(worker=version(f.get("worker")), started_utc=utc_epoch(f.get("epoch_s")),
                          monotonic_ms=number(f.get("monotonic_ms")))
            if f.get("operation") in {"ON", "OFF"}:
                result["target"] = f["operation"]
        elif line.startswith("TRACE preconditions "):
            result["preconditions"].update(fresh=number(f.get("fresh"), 0, 1),
                                           ready=number(f.get("ready"), 0, 1))
        elif line.startswith("PROBE before: "):
            dsc, lmv = (hexfield(f.get(key), 2) for key in ("DSC", "LMV"))
            result["preconditions"].update(
                pair=pair_text(None if dsc == "FF" else dsc, None if lmv == "FF" else lmv),
                park=number(f.get("Park"), 0, 1), rpm=number(f.get("RPM"), 0, 16383),
                speed_kmh=number(f.get("speed"), 0, 254))
        elif line.startswith("TRACE readback="):
            dsc, lmv = (decimal_byte(f.get(key)) for key in ("DSC", "LMV"))
            result["readback_steps"].append({
                "line": line_no, "attempt": number(f.get("readback"), 1), "dsc": dsc, "lmv": lmv,
                "worker_match": number(f.get("match"), 0, 1),
            })
        elif line.startswith("TRACE transport "):
            record = {"line": line_no}
            for key in ("attempt", "requested", "fallback"):
                if f.get(key) in {"4.3", "4.4"}:
                    record[key] = f[key]
            if f.get("reason") == "no_attach":
                record["reason"] = "no_attach"
            if f.get("result") in {"watchdog_timeout", "interrupted", "invalid_override"}:
                record["result"] = f["result"]
            if "rc" in f:
                record["rc"] = number(f["rc"], 0, 255)
            if len(record)>1:
                result["transport"].append(record)
        elif line.startswith("XDRIVE MOST_REQUESTED "):
            minor=line.removeprefix("XDRIVE MOST_REQUESTED ")
            if minor in {"4.3", "4.4"}:
                result["most_requested"] = minor
        elif line.startswith("TRACE settlement "):
            dsc,lmv=decimal_byte(f.get("DSC")),decimal_byte(f.get("LMV"))
            result["settling"].append({"line":line_no,"sample":number(f.get("sample"),1,3),
              "elapsed_ms":number(f.get("elapsed_ms"),0,10000),"pair":pair_text(dsc,lmv),
              "worker_match":number(f.get("match"),0,1)})
        elif line.startswith("TRACE settlement_raw "):
            raw=f.get("raw"); did=hexfield(f.get("did"),4)
            if did in {"4002","4003","4004","400B"} and (raw=="unavailable" or re.fullmatch(r"(?:[0-9A-Fa-f]{2}){1,64}",raw or "")):
                result["settling_raw"].append({"line":line_no,"sample":number(f.get("sample"),1,3),
                    "did":did,"raw":None if raw=="unavailable" else raw.upper(),"bytes":number(f.get("bytes"),0,65535),
                    "truncated":number(f.get("truncated"),0,1)})
        elif line.startswith("TRACE MT "):
            result["manual_conditions"] = {key:number(f.get(key),0,1) for key in ("cds","valid","neutral","learned","clutch","engine")}
        elif line.startswith("TRACE menu="):
            menu_result = f.get("result")
            result["menu"] = {"version": version(f.get("menu")), "elapsed_ms": number(f.get("total_ms")),
                              "rc": number(f.get("rc"), -1), "mode": number(f.get("mode")),
                              "result": menu_result if menu_result in ACTIONS | {
                                  "menu_timeout", "history_error", "rc_cleanup_error", "spawn_error",
                                  "poll_error", "check"} else None}
        elif line.startswith("TRACE total_ms="):
            result.update(worker_rc=number(f.get("rc"), -1), worker_elapsed_ms=number(f.get("total_ms")))
        elif line.startswith("XDRIVE ACTION "):
            action = line.removeprefix("XDRIVE ACTION ")
            if action in ACTIONS:
                found_actions.add(action)
        elif line.startswith("XDRIVE BLOCK_REASON "):
            result["block_reason"] = number(line.removeprefix("XDRIVE BLOCK_REASON "))
        elif event := most_event(line_no, line):
            result["most"].append(event)
        elif line in ("TRACE MOST start failed", "XDRIVE no MOST diagnostic tunnel"):
            result["most"].append({"line": line_no, "stage": "discovery", "result": "unavailable"})
    finish_attempt(result, found_actions, xdrive_fields(rows))
    return result


def finish_attempt(result, actions, values):
    writes = [e for e in result["most"]
              if (e.get("ecu"), e.get("service"), e.get("id")) == ("29", "2E", "DBE1")]
    action = next(iter(actions)) if len(actions) == 1 else None
    result["worker_result"] = action
    result["ecu_ids"] = {key: values[key] for key in ("DSC", "LMV", "EGS", "EME", "DDE") if key in values}
    reported = {"accepted": "acknowledged", "unconfirmed": "acknowledged", "no-ack": "no_ack",
                "blocked": "not_sent", "unsupported": "not_sent"}.get(action)
    if len(writes) == 1:
        write = writes[0]
        if write["result"] == "reply":
            ack = None if write["bytes"] is None else (
                "acknowledged" if write["bytes"] == 3 else "no_ack")
        else:
            ack = "no_ack"
        if len(actions) < 2 and (not reported or reported == ack):
            result["command"] = {"state": ack or "unknown", "evidence": "write_trace"}
    elif not writes and reported:
        result["command"] = {"state": reported, "evidence": "worker_result"}

    pair = pair_text(values.get("DSC_LMV_FUNCTION"), values.get("QUALIFIER"))
    origin = "worker_fields"
    state = expectation(result["target"], pair)
    if result["readback_steps"]:
        last = result["readback_steps"][-1]
        logged_pair = pair_text(last["dsc"], last["lmv"])
        origin = "readback_trace"
        state = expectation(result["target"], logged_pair)
        if ((pair is not None and pair != logged_pair)
                or (state != "unknown" and last["worker_match"] != int(state == "matches_target"))):
            state = "unknown"
        pair = logged_pair
    observed=[]
    for sample in result["settling"]:
        measured=expectation(result["target"],sample["pair"])
        if measured!="unknown" and sample["worker_match"]==int(measured=="matches_target"):
            observed.append((sample,measured))
    if result["settling"]:
        outcomes={value for _,value in observed}
        result["settling_state"]=("observed_divergence" if "differs_from_target" in outcomes else
            "observed_matching" if outcomes else "incomplete")
        if observed:
            final, state=observed[-1]
            pair=final["pair"]; origin="settling_trace"
            reported_pair=pair_text(values.get("DSC_LMV_FUNCTION"),values.get("QUALIFIER"))
            if reported_pair is not None and reported_pair!=pair:
                state="unknown"
    if reported == "not_sent":
        state = "unknown"
    result["readback"] = {"state": state, "pair": pair, "evidence": origin if pair else None}


def switch_rows(rows):
    """Keep attempts separate even when a direct worker log contains several."""
    group = []
    seen_probe = False
    for row in rows:
        line = row[1]
        if line.startswith("TRACE worker=") or (seen_probe and line.startswith("PROBE before:")):
            if group:
                yield group
            group, seen_probe = [], False
        group.append(row)
        seen_probe |= line.startswith("PROBE before:")
    if group:
        yield group


def has_switch_evidence(rows, named_switch=False):
    return any(line.startswith(("PROBE before:", "XDRIVE ACTION ", "TRACE readback="))
               or (named_switch and (line.startswith(("TRACE menu=", "TRACE total_ms="))
                                     or most_event(0, line) is not None))
               or (line.startswith("TRACE worker=") and fields(line).get("operation") in {"ON", "OFF"})
               for _, line in rows)


def rotation_key(name):
    if name == "switch.log":
        return 0
    if name == "switch.prev.log":
        return -10
    if name == "switch.log.failed":
        return 1
    return -int(name.rsplit(".", 1)[1])


def snapshot(rows):
    readings = {}
    for line_no, line in rows:
        if not line.startswith("SNAPSHOT "):
            continue
        label, sep, body = line.removeprefix("SNAPSHOT ").partition(": ")
        if not sep or label not in RAW_FIELDS:
            continue
        if body == "no matching records":
            # The worker emits this after the raw DTC response.
            continue
        raw = None
        state = "unavailable" if body == "unavailable" else "invalid"
        value = None
        if re.fullmatch(r"[0-9A-Fa-f]{2}(?: [0-9A-Fa-f]{2}){0,4095}", body):
            data = bytes.fromhex(body)
            prefix, minimum, exact = RAW_FIELDS[label]
            if data.startswith(bytes.fromhex(prefix)):
                raw = data.hex(" ").upper()
                if len(data) >= minimum and (exact is None or len(data) == exact):
                    state = "present"
                    if label == "RPM PID 0C":
                        rpm = int.from_bytes(data[2:], "big")
                        value = rpm / 4 if rpm != 0xFFFF else None
                    elif label == "speed PID 0D":
                        value = data[2] if data[2] != 0xFF else None
                    elif label == "DSC DBE1":
                        value = f"{data[3]:02X}" if data[3] != 0xFF else None
                    elif label == "LMV 4002":
                        value = f"{data[5]:02X}" if data[5] != 0xFF else None
                    elif label == "DDE 402E":
                        current=int.from_bytes(data[3:5],"big"); learned=int.from_bytes(data[5:7],"big")
                        if current<=10000 and learned<=10000 and all(b<=1 for b in data[7:12]):
                            value={"current_duty_percent":current/100,"learned_duty_percent":learned/100,
                                   **dict(zip(("neutral","learned","clutch","engine","learning_window"),data[7:12]))}
                        else: state="invalid"
                    elif label.endswith(" DTC"):
                        if (len(data) - 3) % 4:
                            state = "invalid"
                        else:
                            value = [{"code": data[i:i+3].hex().upper(), "status": f"{data[i+3]:02X}"}
                                     for i in range(3, len(data), 4)]
                    if value is not None:
                        state = "decoded"
                    elif label in {"RPM PID 0C", "speed PID 0D", "DSC DBE1", "LMV 4002"}:
                        state = "invalid"
            elif len(data) == 3 and data[0] == 0x7F and data[1] == bytes.fromhex(prefix)[0] - 0x40:
                raw, state = data.hex(" ").upper(), "negative"
        readings[label] = {"line": line_no, "state": state, "raw": raw, "value": value}
    values = xdrive_fields(rows)
    for label, marker, allowed in (
        ("EGS DA27 selector", r"SNAPSHOT selector display ([PRND])", "PRND"),
        ("EME DE00", r"SNAPSHOT EME READY (ON|OFF) \(STAT_FAHRB=([01])\)", ("ON", "OFF")),
    ):
        reading = readings.get(label)
        if reading and reading["state"] == "present":
            decoded = {m.groups() for _, line in rows if (m := re.fullmatch(marker, line))}
            data = bytes.fromhex(reading["raw"])
            if label == "EME DE00":
                expected = (allowed[1 - data[8]], str(data[8])) if data[8] <= 1 else None
            else:
                expected = (allowed[data[4] - 1],) if data[3] == 0 and 1 <= data[4] <= 4 else None
            if expected and decoded == {expected}:
                reading.update(state="decoded", value=expected[0])
    return {"source": "export_time", "state": "present" if readings else "unavailable",
            "ecu_ids": {key: values[key] for key in ("DSC", "LMV", "EGS", "EME") if key in values},
            "pair": pair_text(readings.get("DSC DBE1", {}).get("value"), readings.get("LMV 4002", {}).get("value")),
            "readings": readings, "physical_state": "unknown"}


def installer_events(rows):
    for line_no, line in rows:
        stamp, sep, line = line.partition(" ")
        if not sep or not (stamp := timestamp(stamp)):
            continue
        f = fields(line)
        result = f.get("result") or f.get("error")
        event = {"line": line_no, "timestamp": stamp}
        if line.startswith(("ssh ", "reconnect ", "stage=")):
            event.update(kind="ssh", stage=f.get("stage") if f.get("stage") in SSH_STAGES else None,
                         port=number(f.get("port"), 1, 65535),
                         elapsed_ms=number(f.get("ms") or f.get("elapsed_ms")),
                         result=result if result in SSH_RESULTS else ("unknown_error" if result else None))
        elif (item:=re.fullmatch(r"XDRIVE ECU_CHECK (DSC|LMV|EGS|EME|DDE) (ok|invalid_response|timeout|link_lost|send_failed|wait_error|ecu_negative|tunnel_negative|unknown) nrc=([0-9A-Fa-f]{2})",line)):
            event.update(kind="diagnostic",ecu=item[1],result=item[2],nrc=item[3].upper())
        elif (item:=re.fullmatch(r"XDRIVE MOST (ready|no_attach|link_invalid|no_tunnel|open_failed) attached=([01]) tunnel=([0-9A-Fa-f]{4})",line)):
            event.update(kind="diagnostic",stage="MOST",result=item[1],attached=int(item[2]),tunnel=item[3].upper())
        elif (item:=re.fullmatch(r"XDRIVE MOST_REQUESTED (4[.][34])",line)):
            event.update(kind="diagnostic",stage="MOST",requested=item[1])
        elif f.get("reboot") in REBOOT_RESULTS:
            event.update(kind="reboot", result=f["reboot"])
        elif (action := f.get("action") or f.get("end")) in SESSION_OPS:
            event.update(kind="installer_end" if "end" in f else "installer_start", action=action,
                         port=number(f.get("port"), 1, 65535), elapsed_ms=number(f.get("ms")))
        else:
            continue
        yield event


def analyze(text):
    report = {"versions": {}, "attempts": [], "archived_failures": [], "snapshots": [], "checks": [],
              "installer_events": [], "recognized": False}
    switch_logs = []
    for name, rows in sections(text):
        if name is None:
            report["versions"].update(version_header(rows))
            if has_switch_evidence(rows):
                switch_logs.append(("unsectioned", rows))
            elif any(line.startswith("SNAPSHOT ") for _, line in rows):
                report["snapshots"].append(snapshot(rows))
        elif SWITCH.fullmatch(name):
            switch_logs.append((name, rows))
        elif name == SNAPSHOT:
            report["snapshots"].append(snapshot(rows))
        elif name == SESSION:
            report["installer_events"].extend(installer_events(rows))
        elif name in {"check.log", "check.log.failed"}:
            values = xdrive_fields(rows)
            if values:
                report["checks"].append({"source": name, "values": values})

    seen = set()
    for name, rows in sorted(switch_logs, key=lambda section: rotation_key(section[0])
                             if section[0] != "unsectioned" else 0):
        for group in switch_rows(rows):
            if not has_switch_evidence(group, named_switch=name != "unsectioned"):
                continue
            marker = tuple(line for _, line in group)
            if name == "switch.log.failed" and marker in seen:
                continue
            seen.add(marker)
            entry = attempt(name, group)
            report["archived_failures" if entry["archived_failure"] else "attempts"].append(entry)
    report["recognized"] = bool(switch_logs or any(report[key] for key in (
        "versions", "snapshots", "checks", "installer_events")))
    return report


def read_log(path):
    if not path.is_file():
        raise ValueError("not a regular file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE:
        raise ValueError("file exceeds 8 MiB")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    if b"\x00" in raw:
        raise ValueError("expected a text log")
    return raw.decode("utf-8-sig", errors="replace")


def print_report(index, report):
    print(f"Log {index}: installer={report['versions'].get('installer') or 'unknown'} "
          f"plugin={report['versions'].get('plugin_on_disk') or 'unknown'} "
          f"exported={report['versions'].get('exported_at') or 'unknown'}")
    if not report["recognized"]:
        print("  No supported Save logs sections found.")
        return
    print(f"  Switch attempts: {len(report['attempts'])}")
    for entry in report["attempts"] + report["archived_failures"]:
        print(f"  {entry['source']}:{entry['line']} {entry['started_utc'] or 'time unknown'} "
              f"target={entry['target'] or 'unknown'} command={entry['command']['state']} "
              f"readback={entry['readback']['pair'] or 'unknown'} ({entry['readback']['state']}) "
              f"worker={entry['worker_result'] or 'unknown'} physical=unknown")
        if entry.get("settling_state"):
            print(f"    Delayed readback: {entry['settling_state']}; physical=unknown")
        if entry.get("most_requested"):
            print(f"    MOST requested version {entry['most_requested']}")
        for event in entry["most"]:
            if event["result"] not in {"ok", "reply"} or event.get("pending"):
                where = "/".join(event[key] for key in ("ecu", "service", "id")) if "ecu" in event else event["stage"]
                print(f"    line {event['line']} MOST {where} {event['result']} "
                      f"ms={event.get('elapsed_ms')} pending={event.get('pending')} nrc={event.get('nrc')}")
    for entry in report["snapshots"]:
        print(f"  Export-time snapshot: {entry['state']}, pair={entry['pair'] or 'unknown'}, physical=unknown")
    for event in report["installer_events"]:
        if event["kind"] in {"ssh", "reboot"}:
            print(f"  {event['timestamp']} {event['kind']} {event.get('stage') or ''} "
                  f"port={event.get('port')} ms={event.get('elapsed_ms')} result={event['result']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path, help="local Save logs files")
    parser.add_argument("--json", action="store_true", help="emit structured evidence in input order")
    args = parser.parse_args(argv)
    reports = []
    for index, path in enumerate(args.logs, 1):
        try:
            reports.append(analyze(read_log(path)))
        except (OSError, ValueError) as error:
            # File names and OS exception text may contain personal data.
            detail = str(error) if type(error) is ValueError else type(error).__name__
            print(f"Log {index}: {detail}", file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        for index, report in enumerate(reports, 1):
            print_report(index, report)
    return 0 if all(entry["recognized"] for entry in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
