import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from pkt_sdk import Limits, PackageError, inspect_pkt, read_pkt, validate_pkt, write_pkt


def fixture(path, assembly="A.xaml", xml="<Activity/>", extras=()):
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as z:
        z.writestr("A.atc", f'<Category><DotNetClass Assembly="{assembly}">Test</DotNetClass></Category>')
        z.writestr("A.xaml", xml)
        z.writestr("[Content_Types].xml", "<Types/>")
        for name, content in extras:
            z.writestr(name, content)


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "input.pkt"

    def test_xaml_inspection_and_roundtrip(self):
        fixture(self.path)
        doc = read_pkt(self.path)
        self.assertEqual(inspect_pkt(doc)["package_mode"], "xaml")
        self.assertTrue(validate_pkt(doc)["valid_static"])
        self.assertFalse(validate_pkt(doc)["host_verified"])
        copy = self.path.with_name("copy.pkt")
        self.assertEqual(write_pkt(doc, copy), doc.sha256)
        self.assertEqual(copy.read_bytes(), self.path.read_bytes())

    def test_dll_classified_without_execution(self):
        fixture(self.path, "A.dll", extras=[("A.dll", b"not executable")])
        self.assertEqual(read_pkt(self.path).package_mode, "dll")

    def test_unresolved_reference(self):
        fixture(self.path, "missing.xaml")
        self.assertFalse(validate_pkt(read_pkt(self.path))["valid_static"])

    def test_no_overwrite(self):
        fixture(self.path)
        with self.assertRaises(FileExistsError):
            write_pkt(read_pkt(self.path), self.path)

    def test_traversal(self):
        fixture(self.path, extras=[("../bad.txt", b"bad")])
        with self.assertRaises(PackageError):
            read_pkt(self.path)

    def test_dtd_utf16(self):
        fixture(self.path, xml='<!DOCTYPE x [<!ENTITY a "bad">]><x>&a;</x>'.encode("utf-16"))
        with self.assertRaises(PackageError):
            read_pkt(self.path)

    def test_malformed_xml(self):
        fixture(self.path, xml="<Activity>")
        with self.assertRaises(PackageError):
            read_pkt(self.path)

    def test_limit(self):
        fixture(self.path)
        with self.assertRaises(PackageError):
            read_pkt(self.path, limits=Limits(members=2))

    def test_case_duplicate(self):
        fixture(self.path, extras=[("a.XAML", b"<Other/>")])
        with self.assertRaises(PackageError):
            read_pkt(self.path)

    def test_corrupt_zip(self):
        self.path.write_bytes(b"not a zip")
        with self.assertRaises(PackageError):
            read_pkt(self.path)


if __name__ == "__main__":
    unittest.main()
