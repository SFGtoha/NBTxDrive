#!/usr/bin/env python3
"""Build only the standalone probe with an existing licensed QNX SDP 6.5."""
from pathlib import Path
import argparse
import hashlib
import os
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def verify_qnx_binary(data):
    """Check ELF32, little-endian, i386, executable and actual PT_INTERP."""
    if len(data) < 52 or data[:6] != b"\x7fELF\x01\x01":
        raise ValueError("not a little-endian ELF32")
    kind, machine = struct.unpack_from("<HH", data, 16)
    offset = struct.unpack_from("<I", data, 28)[0]
    entry_size, count = struct.unpack_from("<HH", data, 42)
    if kind != 2 or machine != 3 or entry_size != 32 or not count:
        raise ValueError("not an i386 ELF32 executable")
    if offset < 52 or offset + entry_size * count > len(data):
        raise ValueError("invalid program header table")
    interpreters = []
    for i in range(count):
        fields = struct.unpack_from("<8I", data, offset + i * entry_size)
        if fields[0] == 3:  # PT_INTERP
            start, size = fields[1], fields[4]
            if start + size > len(data):
                raise ValueError("invalid PT_INTERP")
            interpreters.append(data[start:start + size])
    if interpreters != [b"/usr/lib/ldqnx.so.2\0"]:
        raise ValueError("not a QNX 6.x ELF interpreter")
    if b"MOST_PROBE final_requested=" not in data or b"HOST_WIRE" in data:
        raise ValueError("missing probe marker or host mock linked")
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qcc", default="qcc", help="existing QNX qcc command or path")
    parser.add_argument("--output", type=Path,
                        default=HERE / "build" / "nbt_most_probe",
                        help="new executable path; never overwrites an existing file")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error("output already exists; choose a fresh path")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Keep compilation separate from installer/payload.zip and all its workers.
    with tempfile.TemporaryDirectory(prefix="probe-", dir=output.parent) as tmp:
        binary = Path(tmp) / "nbt_most_probe"
        cmd = [args.qcc, "-V4.4.2,gcc_ntox86", "-lang-c++", "-Os", "-Wall", "-Wextra",
               "-Wno-unused-function", "-s", "-Isrc/diagnostics", "-Isrc/diagnostics/ref",
               "tools/most_probe/nbt_most_probe.cpp", "src/diagnostics/ref/most/client.cpp",
               "src/diagnostics/ref/dsi_client.cpp", "-o", str(binary)]
        subprocess.run(cmd, cwd=ROOT, check=True)
        digest = verify_qnx_binary(binary.read_bytes())
        if output.exists():
            raise FileExistsError(output)
        # Exclusive destination; do not overwrite if another process created it.
        with output.open("xb") as f:
            f.write(binary.read_bytes())
        if os.name == "posix":
            output.chmod(0o755)
    print(f"QNX ELF32/i386: {output}\nSHA256 {digest}")


if __name__ == "__main__":
    main()
