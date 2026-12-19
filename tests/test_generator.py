import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from decimal import Decimal, localcontext
from pathlib import Path
from zipfile import ZipFile
from pkt_sdk import generate_pkt, validate_model, load_model, graph_pkt, registry, PackageError, read_pkt
from pkt_sdk.cli import main

EXAMPLE = Path(__file__).resolve().parents[1]/"examples"/"linear-rectangle.json"


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.model=load_model(EXAMPLE)

    def bad(self,mutate):
        model=copy.deepcopy(self.model)
        mutate(model)
        with self.assertRaises(PackageError):
            validate_model(model)

    def test_registry_is_independent(self):
        r=registry()
        r["activities"].clear()
        self.assertEqual(len(registry()["activities"]),3)
        self.assertFalse(registry()["generation_enabled"])

    def test_model_geometry_and_edges(self):
        with localcontext() as ctx:
            ctx.prec=2
            r=validate_model(self.model)
        self.assertEqual(r["default_geometry"]["points"]["P3"],["3.5","-0.2"])
        self.assertEqual(Decimal(r["default_geometry"]["shapes"]["S1"]["area"]),Decimal("0.7"))
        self.assertEqual(len([e for e in r["edges"] if e["kind"]=="control"]),8)
        self.assertFalse(r["host_verified"])

    def test_explicit_generation_gate(self):
        for flag in (False,1,"yes"):
            with self.subTest(flag=flag),self.assertRaises(PackageError):
                generate_pkt(self.model,experimental=flag)

    def test_generated_candidate(self):
        d,r=generate_pkt(self.model,experimental=True)
        self.assertTrue(all(v=="pass" for k,v in r["checks"].items() if k!="autodesk_host"))
        self.assertEqual(r["checks"]["autodesk_host"],"not_run")
        self.assertEqual(d.package_mode,"xaml")
        self.assertEqual(len(d.members),7)
        self.assertEqual(graph_pkt(d)["summary"]["geometry_reference_statuses"],{"unique_candidate":15})
        d2,_=generate_pkt(self.model,experimental=True)
        self.assertNotEqual(d.references,d2.references)
        with ZipFile(io.BytesIO(d.original)) as z:
            self.assertTrue(z.read("[Content_Types].xml").startswith(b"\xef\xbb\xbf"))
            self.assertTrue(z.read(d.references[0][1]).startswith(b"\xef\xbb\xbf"))

    def test_default_numeric_parameter_edit_roundtrip(self):
        from pkt_sdk import plan_parameter,apply_parameter,analyze_pkt
        d,_=generate_pkt(self.model,experimental=True)
        patched=apply_parameter(d,plan_parameter(d,"Width","4",experimental=True))
        p=next(x for x in analyze_pkt(patched)["atc_parameters"] if x["name"]=="Width")
        self.assertEqual(p["default"],"4")

    def test_duplicate_and_forward_reference(self):
        self.bad(lambda m:m["nodes"][1]["attrs"].update(point="P1"))
        self.bad(lambda m:m["nodes"][1]["attrs"].update(from_point="P3"))
        self.bad(lambda m:m["nodes"][1].update(id="n1"))
        self.bad(lambda m:m["nodes"][4]["attrs"].update(end_point="P1"))

    def test_reject_bad_parameters(self):
        for name in ("Geometry","width","For","P1","A[B]"):
            self.bad(lambda m:m["parameters"][1].update(name=name))
        self.bad(lambda m:m["nodes"][1]["arguments"]["dx"].update(value="Missing"))
        self.bad(lambda m:m["nodes"][1]["arguments"]["dx"].update(kind="expression",value="Width * 2"))
        for v in (True,float("inf"),Decimal("NaN"),Decimal("0.0000001"),1000001):
            self.bad(lambda m:m["parameters"][0]["default"].update(value=v))

    def test_reject_bad_model(self):
        self.bad(lambda m:m.update(units="ft"))
        self.bad(lambda m:m.update(schema_version="0.1"))
        self.bad(lambda m:m.update(edges=[]))
        self.bad(lambda m:m["nodes"][0]["arguments"]["dx"].update(value=1))
        self.bad(lambda m:m["nodes"][1]["attrs"].update(from_point=None))
        self.bad(lambda m:m["nodes"][1].update(activity="FlowDecision"))
        self.bad(lambda m:m["nodes"][4]["attrs"].update(codes=["[unsafe]"]))

    def test_shape_errors(self):
        self.bad(lambda m:m["nodes"][-1]["attrs"].update(links=["L1","L2","L3"]))
        self.bad(lambda m:m["nodes"][-1]["attrs"].update(links=["L1","L1","L2","L3"]))
        self.bad(lambda m:m["nodes"][-1]["attrs"].update(links=["L1","L3","L2","L4"]))
        # Bow-tie with distinct vertices and crossing non-adjacent edges.
        def bowtie(m):
            m["nodes"][2]["attrs"]["from_point"]="P1"
            m["nodes"][3]["attrs"]["from_point"]="P2"
        self.bad(bowtie)

    def test_xml_escape_and_cli_no_overwrite(self):
        self.model["metadata"]["description"]="시험 & <단면>"
        d,_=generate_pkt(self.model,experimental=True)
        with ZipFile(io.BytesIO(d.original)) as z:
            self.assertIn("시험 &amp; &lt;단면&gt;".encode(),z.read(d.references[0][0]))
        with tempfile.TemporaryDirectory() as td, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            out=Path(td)/"test.pkt"
            opts=["generate",str(EXAMPLE),"--out",str(out)]
            self.assertEqual(main(opts),3)
            self.assertFalse(out.exists())
            self.assertEqual(main(opts+["--experimental"]),0)
            original=out.read_bytes()
            self.assertEqual(main(opts+["--experimental"]),5)
            self.assertEqual(out.read_bytes(),original)
            self.assertEqual(read_pkt(out).package_mode,"xaml")

    def test_duplicate_json_key(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"bad.json"
            p.write_text('{"name":"one","name":"two"}')
            with self.assertRaises(PackageError):
                load_model(p)

if __name__=="__main__":
    unittest.main()
