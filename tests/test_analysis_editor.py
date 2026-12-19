import io
import unittest
import tempfile
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
from pkt_sdk.cli import main
from dataclasses import replace
from zipfile import ZipFile, ZIP_DEFLATED
from pkt_sdk import analyze_pkt, plan_parameter, apply_parameter, PackageError
from pkt_sdk.package import read_pkt_bytes

ATC = b"""<Category><AeccDbSubassembly><DotNetClass Assembly="A.xaml">A</DotNetClass>
<Params><Width DataType="double" TypeInfo="16"> 3.5 </Width>
<Unchanged DataType="string">test</Unchanged></Params></AeccDbSubassembly></Category>"""
XAML = b"""<Activity xmlns="http://schemas.microsoft.com/netfx/2009/xaml/activities"
 xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" xmlns:t="clr-namespace:"
 xmlns:a="clr-namespace:Autodesk.SubassemblyComposer.ActivityLibrary;assembly=Subassembly.ActivityLibrary"
 x:Class="Subassembly" t:Subassembly.Width="3.5">
 <!-- preserve formatting and comments -->
 <x:Members><x:Property Name="Width" Type="InArgument(x:Double)"/></x:Members>
 <Flowchart><FlowStep><a:Point FromPoint="P1"/><x:Reference>step1</x:Reference></FlowStep></Flowchart>
</Activity>"""
CFG = b"<Configuration><VersionNumber>13.7.145.0</VersionNumber></Configuration>"


def fixture(atc=ATC, xaml=XAML, cfg=CFG):
    buf = io.BytesIO()
    with ZipFile(buf, "w", ZIP_DEFLATED) as z:
        z.comment = b"synthetic"
        z.writestr("A.atc", atc)
        z.writestr("A.xaml", xaml)
        z.writestr("A.cfg", cfg)
        z.writestr("A.dll", b"not a real binary")
        z.writestr("[Content_Types].xml", "<Types/>")
    return read_pkt_bytes(buf.getvalue())


class AnalysisEditorTests(unittest.TestCase):
    def setUp(self):
        self.doc = fixture()

    def plan(self, doc=None, value="4.25"):
        return plan_parameter(doc or self.doc, "Width", value, experimental=True)

    def test_inventory(self):
        report = analyze_pkt(self.doc)
        self.assertEqual([p["name"] for p in report["atc_parameters"]], ["Width", "Unchanged"])
        self.assertEqual(report["xaml_declarations"][0]["default"], "3.5")
        self.assertEqual([a["kind"] for a in report["activities"]], ["Flowchart", "FlowStep", "Point"])
        self.assertEqual(len(report["reference_occurrences"]), 2)
        self.assertEqual(report["atc_parameters"][0]["source"]["element_path"], [0, 1, 0])
        self.assertFalse(report["host_verified"])

    def test_patch_exact_spans(self):
        edited = apply_parameter(self.doc, self.plan())
        with ZipFile(io.BytesIO(edited.original)) as after, ZipFile(io.BytesIO(self.doc.original)) as before:
            self.assertEqual(after.namelist(), before.namelist())
            self.assertEqual(after.comment, before.comment)
            self.assertEqual(after.read("A.atc"), ATC.replace(b" 3.5 ", b" 4.25 "))
            self.assertEqual(after.read("A.xaml"), XAML.replace(b'="3.5"', b'="4.25"'))
            for n in ("A.dll", "A.cfg", "[Content_Types].xml"):
                self.assertEqual(after.read(n), before.read(n))
        self.assertEqual(analyze_pkt(self.doc)["xaml_declarations"][0]["default"], "3.5")

    def test_noop_identity(self):
        self.assertEqual(apply_parameter(self.doc, self.plan(value="3.5")).original, self.doc.original)

    def test_bom_preserved(self):
        doc = fixture(atc=b"\xef\xbb\xbf"+ATC, xaml=b"\xef\xbb\xbf"+XAML)
        edited = apply_parameter(doc, self.plan(doc))
        with ZipFile(io.BytesIO(edited.original)) as z:
            self.assertTrue(z.read("A.atc").startswith(b"\xef\xbb\xbf"))
            self.assertTrue(z.read("A.xaml").startswith(b"\xef\xbb\xbf"))

    def test_explicit_opt_in(self):
        with self.assertRaises(PackageError):
            plan_parameter(self.doc, "Width", "4")

    def test_stale_or_forged_plan(self):
        plan = self.plan()
        with self.assertRaises(PackageError):
            apply_parameter(fixture(cfg=CFG+b" "), plan)
        with self.assertRaises(PackageError):
            apply_parameter(self.doc, replace(plan, changes=(replace(plan.changes[0], start=0), plan.changes[1])))

    def test_reject_invalid_numbers(self):
        for value in ("NaN", "Infinity", "1e1000", "1e-1000", "[2+2]", "3,5", " 4 ", "４"):
            with self.subTest(value=value), self.assertRaises(PackageError):
                self.plan(value=value)

    def test_dll_analysis_but_no_edit(self):
        doc = fixture(atc=ATC.replace(b"A.xaml", b"A.dll"))
        self.assertEqual(len(analyze_pkt(doc)["atc_parameters"]), 2)
        with self.assertRaises(PackageError):
            self.plan(doc)

    def test_cli_requires_hash_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            src, dst = Path(tmp)/"original.pkt", Path(tmp)/"test.pkt"
            src.write_bytes(self.doc.original)
            args = ["set-parameter", str(src), "Width", "4.25", "--experimental", "--out", str(dst)]
            self.assertEqual(main(args+["--expected-sha256", "wrong"]), 3)
            self.assertFalse(dst.exists())
            self.assertEqual(main(args+["--expected-sha256", self.doc.sha256]), 0)
            output = dst.read_bytes()
            self.assertEqual(main(args+["--expected-sha256", self.doc.sha256]), 5)
            self.assertEqual(dst.read_bytes(), output)
            self.assertEqual(src.read_bytes(), self.doc.original)

    def test_reject_incompatible_metadata(self):
        for doc in (
            fixture(cfg=CFG.replace(b"13.7.145.0", b"99.0")),
            fixture(atc=ATC.replace(b'TypeInfo="16"', b'TypeInfo="1"')),
            fixture(xaml=XAML.replace(b"InArgument(x:Double)", b"OutArgument(x:Double)")),
            fixture(xaml=XAML.replace(b'="3.5"', b'="4"')),
            fixture(xaml=XAML.replace(b'="3.5"', b'="[1+2]"')),
            fixture(xaml=XAML.replace(b'</x:Members>', b'<x:Property Name="Width" Type="InArgument(x:Double)"/></x:Members>')),
            fixture(atc=ATC.replace(b" 3.5 ", b" 3<!-- comment -->.5 ")),
            fixture(xaml=XAML.decode().encode("utf-16")),
            fixture(xaml=XAML.replace(b'Type="InArgument(x:Double)"', b'xmlns:x="urn:wrong" Type="InArgument(x:Double)"')),
        ):
            with self.subTest(hash=doc.sha256), self.assertRaises(PackageError):
                self.plan(doc)

if __name__ == "__main__":
    unittest.main()
