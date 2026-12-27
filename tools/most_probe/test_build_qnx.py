"""Offline tests of the QNX executable gate, using synthetic ELF headers."""
import struct
import unittest
from build_qnx import verify_qnx_binary


def elf(interp=b"/usr/lib/ldqnx.so.2\0", machine=3, marker=b"MOST_PROBE final_requested="):
    data = bytearray(52 + 32)
    data[:6] = b"\x7fELF\x01\x01"
    struct.pack_into("<HH", data, 16, 2, machine)
    struct.pack_into("<I", data, 28, 52)
    struct.pack_into("<HH", data, 42, 32, 1)
    struct.pack_into("<8I", data, 52, 3, 84, 0, 0, len(interp), len(interp), 0, 1)
    return bytes(data) + interp + marker


class BinaryGate(unittest.TestCase):
    def test_valid_synthetic_qnx_elf(self):
        self.assertEqual(len(verify_qnx_binary(elf())), 64)

    def test_linux_interpreter(self):
        with self.assertRaises(ValueError):
            verify_qnx_binary(elf(b"/lib/ld-linux.so.2\0"))

    def test_wrong_machine(self):
        with self.assertRaises(ValueError):
            verify_qnx_binary(elf(machine=62))

    def test_truncated_elf(self):
        with self.assertRaises(ValueError):
            verify_qnx_binary(elf()[:60])

    def test_host_mock(self):
        with self.assertRaises(ValueError):
            verify_qnx_binary(elf(marker=b"MOST_PROBE final_requested= HOST_WIRE"))

    def test_missing_marker(self):
        with self.assertRaises(ValueError):
            verify_qnx_binary(elf(marker=b"x"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
