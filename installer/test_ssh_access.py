"""No actual gateway, SSH session, provider program or network is invoked."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import ssh_access as a
import gui

GATEWAY = "169.254.10.1"
HU = "169.254.199.99"
LOCAL = "169.254.20.2"
BTLD = "BTLD_00001275_003_013_001"


def reply(**kwargs):
    return dict(gateway=GATEWAY, hu_ip=HU, supported_nbt=True, btld_number="00001275",
                btld_full=BTLD, open_sequence_started=False, ssh_port="closed",
                ssh_banner_verified=False, **kwargs)


class AccessTests(unittest.TestCase):
    def provider(self):
        return a.Provider("nbt_ssh_open.py", HU, LOCAL)

    def test_only_local_enet(self):
        for ip in ("127.0.0.1", "192.168.1.1", "8.8.8.8", "::1", "not-an-ip", "169.254.0.1"):
            with self.subTest(ip=ip), self.assertRaises(a.AccessError):
                a.link_local(ip)
        with self.assertRaises(a.AccessError):
            a.Provider("provider", HU, HU)
        self.assertEqual(a.link_local(HU), HU)

    def test_discovery_only_one_gateway(self):
        p = self.provider()
        for values in ([], [GATEWAY,"169.254.10.2"], ["8.8.8.8"]):
            with self.subTest(values=values), patch.object(p,"_invoke",return_value=(0,{"gateways": values})) as run:
                with self.assertRaises(a.AccessError):p.check()
                run.assert_called_once_with("discover")

    def test_check_then_confirmed_single_open(self):
        p = self.provider()
        opened = reply(success=True)
        opened.update(open_sequence_started=True, ssh_banner_verified=True, ssh_port="open")
        with patch.object(p,"_invoke",side_effect=[(0,{"gateways":[GATEWAY]}),(3,reply()),(0,opened)]) as run:
            checked=p.check()
            self.assertFalse(checked.already_open)
            with self.assertRaises(a.AccessError):p.open(checked,False)
            self.assertEqual(run.call_count,2)
            result=p.open(checked,True)
            self.assertTrue(result.already_open)
            self.assertEqual([x.args[0] for x in run.call_args_list],["discover","check","open"])
            with self.assertRaises(a.AccessError):p.open(checked,True)

    def test_wrong_identity_ip_or_port_blocks_open(self):
        cases=[{"hu_ip":"169.254.30.5"},{"supported_nbt":False},{"btld_full":"OTHER"},
               {"open_sequence_started":True},{"ssh_port":"unknown"},{"gateway":"169.254.40.2"}]
        for change in cases:
            p=self.provider();data=reply();data.update(change)
            with self.subTest(change=change),patch.object(p,"_invoke",side_effect=[(0,{"gateways":[GATEWAY]}),(3,data)]) as run:
                with self.assertRaises(a.AccessError):p.check()
                self.assertEqual(run.call_count,2)
                self.assertIsNone(p.checked)

    def test_already_open_does_not_invoke_open(self):
        p=self.provider();data=reply();data.update(ssh_port="open",ssh_banner_verified=True)
        with patch.object(p,"_invoke",side_effect=[(0,{"gateways":[GATEWAY]}),(0,data)]) as run:
            checked=p.check();self.assertTrue(checked.already_open)
            p.open(checked,True);self.assertEqual(run.call_count,2)

    def test_failed_open_not_retried(self):
        p=self.provider()
        with patch.object(p,"_invoke",side_effect=[(0,{"gateways":[GATEWAY]}),(3,reply()),(2,reply())]) as run:
            checked=p.check()
            with self.assertRaises(a.AccessError):p.open(checked,True)
            with self.assertRaises(a.AccessError):p.open(checked,True)
            self.assertEqual(run.call_count,3)

    def test_provider_hashes_both_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); data=b"fixture"
            names={"nbt_ssh_open.py":hashlib.sha256(data).hexdigest(),
                   "vpn_link.py":hashlib.sha256(data).hexdigest()}
            for name in names:(root/name).write_bytes(data)
            with patch.object(a,"PROVIDER_FILES",names):
                self.assertEqual(a.provider_sources(root/"nbt_ssh_open.py"),{k:data for k in names})
                (root/"vpn_link.py").write_bytes(b"modified")
                with self.assertRaises(a.AccessError):a.provider_sources(root/"nbt_ssh_open.py")

    def test_invocation_check_uses_reported_hu_and_open_rechecks_identity(self):
        p=self.provider()
        calls=[]
        def run(args,**kw):
            calls.append(args)
            dest=Path(args[args.index("--json")+1]); dest.write_text(json.dumps(reply()))
            return Mock(returncode=3)
        with patch.object(a,"companion_bytes",return_value=b"mock"), patch.object(a.subprocess,"run",side_effect=run):
            p._invoke("check",GATEWAY)
            p._invoke("open",GATEWAY,BTLD)
        check,opening=calls
        self.assertNotIn("--hu-ip",check)
        self.assertIn("--hu-ip",opening)
        self.assertEqual(opening[opening.index("--hu-ip")+1],HU)
        self.assertIn("--expect-btld",opening)
        self.assertNotIn("--checked",opening)
        self.assertEqual(opening[opening.index("--vpn")+1],"off")
        self.assertEqual(Path(check[0]).name,"nbt_ssh_open.py")
        self.assertNotIn("python",check[0:1])

    def test_bundled_companion_hash_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); binary=root/"nbt-ssh-access.exe"; digest=root/"ssh-provider.sha256"
            binary.write_bytes(b"fixture")
            digest.write_text(hashlib.sha256(b"fixture").hexdigest())
            self.assertEqual(a.companion_bytes(binary,digest),b"fixture")
            with patch.object(a,"companion_paths",return_value=(binary,digest)):
                self.assertEqual(a.bundled_provider(HU,LOCAL).path,binary)
                binary.write_bytes(b"changed")
                with self.assertRaises(a.AccessError):a.bundled_provider(HU,LOCAL)
                binary.unlink()
                with self.assertRaises(a.AccessError):a.bundled_provider(HU,LOCAL)

    def test_auth_failure_does_not_offer_unlock(self):
        self.assertTrue(gui.ssh_port_not_found(ConnectionRefusedError()))
        self.assertFalse(gui.ssh_port_not_found(TimeoutError()))
        self.assertFalse(gui.ssh_port_not_found(gui.paramiko.AuthenticationException()))
        self.assertFalse(gui.ssh_port_not_found(gui.HostChanged()))


if __name__ == "__main__":
    unittest.main()
