import hashlib
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch, Mock
from zipfile import ZipFile, ZipInfo

import updater as u


def item(tag, target="windows", *, prerelease=False, draft=False, checksum=True):
    name = f"NBTxDrive-{tag}-{target}.zip"
    url = f"{u.REPO_DOWNLOAD}/{tag}/{name}"
    assets = [{"name": name, "size": 20, "digest": "sha256:" + "a"*64, "browser_download_url": url}]
    if checksum:
        assets.append({"name": name+".sha256", "size": 100, "browser_download_url": url+".sha256"})
    return {"tag_name": tag, "prerelease": prerelease, "draft": draft, "assets": assets}


def zip_bytes(entries):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        for path, data in entries:
            z.writestr(path, data)
    return buf.getvalue()


def link(name):
    entry = ZipInfo(name)
    entry.create_system = 3
    entry.external_attr = (stat.S_IFLNK | 0o777) << 16
    return entry


class UpdaterTests(unittest.TestCase):
    def test_select_latest_stable_for_stable_install(self):
        data = [item("v0.2.4"), item("v0.3.0-beta.1", prerelease=True),
                item("v9.0.0", draft=True), item("v0.2.3")]
        self.assertEqual(u.select_release(data, "v0.2.3", "windows").tag, "v0.2.4")
        self.assertEqual(u.select_release(data, "v0.2.4-beta.1", "windows").tag, "v0.3.0-beta.1")

    def test_platform_exact_and_missing_digest_file_are_not_downloadable(self):
        a = item("v0.2.4", "macos-arm64")
        self.assertFalse(u.select_release([a], "v0.2.3", "windows").usable)
        self.assertTrue(u.select_release([a], "v0.2.3", "macos-arm64").usable)
        self.assertFalse(u.select_release([item("v0.2.4", checksum=False)], "v0.2.3", "windows").usable)

    def test_missing_package_at_latest_does_not_claim_older_is_latest(self):
        old = item("v0.2.3")
        new = item("v0.2.4", "macos-arm64")
        result = u.select_release([old, new], "v0.2.3", "windows")
        self.assertEqual(result.tag, "v0.2.4")
        self.assertFalse(result.usable)

    def test_malicious_metadata_is_rejected(self):
        a = item("v0.2.4")
        a["assets"][0]["browser_download_url"] = "https://evil.example/installer.zip"
        self.assertFalse(u.select_release([a], "v0.2.3", "windows").usable)
        b = item("v0.2.5"); b["assets"][0]["size"] = u.MAX_ARCHIVE+1
        self.assertFalse(u.select_release([b], "v0.2.3", "windows").usable)
        c = item("v0.2.6"); c["assets"][0]["digest"] = "bad"
        self.assertFalse(u.select_release([c], "v0.2.3", "windows").usable)

    def test_duplicate_assets_are_not_downloadable(self):
        a = item("v0.2.4"); a["assets"].append(a["assets"][0])
        self.assertFalse(u.select_release([a], "v0.2.3", "windows").usable)

    def test_origin_guard(self):
        for url in ("http://github.com/x", "https://github.com.evil.example/a",
                    "https://github.com@evil.example/a", "https://github.com:123/x", "https://evil.example/x"):
            with self.subTest(url=url), self.assertRaises((u.UpdateError, ValueError)):
                u.checked_url(url)
        self.assertEqual(u.checked_url("https://release-assets.githubusercontent.com/a"), "https://release-assets.githubusercontent.com/a")

    def test_checksum_file_name(self):
        name = "NBTxDrive-v0.2.4-windows.zip"
        self.assertEqual(u.decode_checksum(("A"*64+"  "+name+"\n").encode(),name),"a"*64)
        for text in ("a"*64+"  other.zip", "a"*64, "a"*64+"  "+name+"\nextra"):
            with self.subTest(text=text),self.assertRaises(u.UpdateError):u.decode_checksum(text.encode(),name)

    def test_download_size_and_both_hashes(self):
        raw = b"example bytes"
        h = hashlib.sha256(raw).hexdigest()
        name = "NBTxDrive-v0.2.4-windows.zip"
        release = u.Release("v0.2.4","windows",name,len(raw),h,True)
        good = (h+"  "+name+"\n").encode()
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/name
            with patch.object(u,"request",side_effect=[io.BytesIO(good),io.BytesIO(raw)]):
                u.download_verified(release,p)
            self.assertEqual(p.read_bytes(),raw)
            with patch.object(u,"request",side_effect=[io.BytesIO(good),io.BytesIO(raw+b"x")]),self.assertRaises(u.UpdateError):
                u.download_verified(release,Path(tmp)/"bad")
            with patch.object(u,"request",return_value=io.BytesIO(("d"*64+"  "+name).encode())),self.assertRaises(u.UpdateError):
                u.download_verified(release,Path(tmp)/"conflict")

    def test_windows_package(self):
        raw = zip_bytes([(u.EXE,b"test exe"),("Docs/README.md",b"doc")])
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"pkg.zip"; p.write_bytes(raw)
            dest=Path(tmp)/"app";dest.mkdir()
            out=u.unpack_verified(p,dest,"windows")
            self.assertEqual(out.read_bytes(),b"test exe")
            self.assertEqual((dest/"Docs/README.md").read_bytes(),b"doc")

    def test_reject_zip_traversal_and_extra_root(self):
        for name in ("../escape", "/abs", "C:/bad", "Docs/../escape",
                     "Docs/CON.txt", "unexpected/file"):
            with self.subTest(name=name),ZipFile(io.BytesIO(zip_bytes([(u.EXE,b"x"),(name,b"x")]))) as z:
                with self.assertRaises(u.UpdateError):u.archive_entries(z,"windows")
        # Write the malformed name at the ZIP byte level: ZipInfo normalizes
        # backslashes on Windows and truncates NULs before writing a fixture.
        fixture = zip_bytes([(u.EXE,b"x"),("Docs/bad",b"x")])
        for raw in (b"Docs\\bad", b"Docs/\x00ad"):
            altered = fixture.replace(b"Docs/bad", raw)
            with self.subTest(raw=raw),ZipFile(io.BytesIO(altered)) as z:
                with self.assertRaises(u.UpdateError):u.archive_entries(z,"windows")

    def test_reject_case_collision_and_link(self):
        for member in ("Docs/A", link("Docs/link")):
            extra = [(member,b"target"),("Docs/a",b"x")] if isinstance(member,str) else [(member,b"../outside")]
            with self.subTest(member=member),ZipFile(io.BytesIO(zip_bytes([(u.EXE,b"x"),*extra]))) as z:
                with self.assertRaises(u.UpdateError):u.archive_entries(z,"windows")

    def test_macos_valid_internal_link_chain(self):
        a = u.APP+"/Contents"
        raw=zip_bytes([(a+"/MacOS/NBTxDrive",b"exe"),
                       (a+"/Frameworks/Python.framework/Versions/3.12/Python",b"dylib"),
                       (link(a+"/Frameworks/Python.framework/Versions/Current"),b"3.12"),
                       (link(a+"/Frameworks/Python.framework/Python"),b"Versions/Current/Python")])
        with ZipFile(io.BytesIO(raw)) as z:self.assertEqual(len(u.archive_entries(z,"macos-arm64")),4)

    def test_macos_reject_nested_escape_and_cycle(self):
        a = u.APP+"/Contents"
        base=[(a+"/MacOS/NBTxDrive",b"exe")]
        cases=[
            [(link(a+"/L"),b".."),(link(a+"/Escape"),b"L/../outside")],
            [(link(a+"/L1"),b"L2"),(link(a+"/L2"),b"L1")],
            [(link(a+"/L"),b"../../outside")],
        ]
        for extra in cases:
            with self.subTest(extra=extra),ZipFile(io.BytesIO(zip_bytes(base+extra))) as z:
                with self.assertRaises(u.UpdateError):u.archive_entries(z,"macos-arm64")

    def test_prepare_no_downgrade_and_cleanup_failure(self):
        r=u.select_release([item("v0.2.4")],"v0.2.3","windows")
        with tempfile.TemporaryDirectory() as tmp,patch.object(u,"target_for",return_value="windows"):
            with self.assertRaises(u.UpdateError):u.prepare_update(r,"v0.2.4",tmp)
            with patch.object(u,"download_verified",side_effect=u.UpdateError("bad")),self.assertRaises(u.UpdateError):
                u.prepare_update(r,"v0.2.3",tmp)
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_prepare_side_by_side_does_not_replace_old(self):
        r=u.select_release([item("v0.2.4")],"v0.2.3","windows")
        raw=zip_bytes([(u.EXE,b"new")])
        with tempfile.TemporaryDirectory() as tmp,patch.object(u,"target_for",return_value="windows"):
            old=Path(tmp)/u.EXE;old.write_bytes(b"old")
            with patch.object(u,"download_verified",side_effect=lambda r,p:p.write_bytes(raw)):
                new=u.prepare_update(r,"v0.2.3",tmp)
            self.assertEqual(old.read_bytes(),b"old")
            self.assertEqual(new.read_bytes(),b"new")
            self.assertNotEqual(new,old)


    def test_api_metadata_fetch_is_read_only(self):
        data = json.dumps([item("v0.2.4")]).encode()
        with patch.object(u, "request", return_value=io.BytesIO(data)) as get:
            result = u.latest_update("v0.2.3", "windows")
        self.assertEqual(result.tag, "v0.2.4")
        get.assert_called_once_with(u.REPO_API, timeout=8)

    def test_launch_windows_uses_verified_side_by_side_path(self):
        with tempfile.TemporaryDirectory() as root:
            exe = Path(root) / u.EXE
            exe.write_bytes(b"mock executable")
            with patch.object(u.sys, "platform", "win32"), patch.object(u.subprocess, "Popen") as launch:
                u.launch_update(exe)
            launch.assert_called_once_with([str(exe)], cwd=str(exe.parent), close_fds=True)

if __name__ == "__main__":
    unittest.main()
