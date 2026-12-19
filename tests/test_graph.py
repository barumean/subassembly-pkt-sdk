import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from zipfile import ZipFile
from pkt_sdk import graph_pkt
from pkt_sdk.package import read_pkt_bytes
from pkt_sdk.cli import main

NS = ('xmlns="http://schemas.microsoft.com/netfx/2009/xaml/activities" '
      'xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml" '
      'xmlns:a="clr-namespace:Autodesk.SubassemblyComposer.ActivityLibrary;assembly=Subassembly.ActivityLibrary"')


def fixture(body, assembly="A.xaml"):
    buffer=io.BytesIO()
    with ZipFile(buffer,"w") as z:
        z.writestr("A.atc",f'<Category><DotNetClass Assembly="{assembly}"/></Category>')
        z.writestr("A.xaml",f'<Activity {NS}>{body}</Activity>')
        z.writestr("A.dll",b"synthetic")
        z.writestr("[Content_Types].xml","<Types/>")
    return read_pkt_bytes(buffer.getvalue())


def report(body):
    return graph_pkt(fixture(body))["members"][0]


POINT = '<a:CreatePoint PointNumber="P1" Geometry="[Geometry]" FromPoint="{x:Null}"/>'
LINK = '<a:CreateLink LinkNumber="L1" Geometry="[Geometry]" StartPoint="P1" EndPoint="P2"/>'


class GraphTests(unittest.TestCase):
    def test_inline_and_reference_cycle(self):
        r=report('''<Flowchart>
          <Flowchart.StartNode><FlowStep x:Name="A"><FlowStep.Next><FlowStep x:Name="B" Next="{x:Reference A}"/></FlowStep.Next></FlowStep></Flowchart.StartNode>
          <x:Reference>A</x:Reference><x:Reference>B</x:Reference>
        </Flowchart>''')
        g=r["flowcharts"][0]
        self.assertTrue(g["complete_recognized_structure"])
        self.assertTrue(g["recognized_cycle"])
        self.assertEqual(len(g["recognized_reachable_ids"]),2)
        self.assertEqual([e["label"] for e in g["edges"]],["start","next","next"])
        self.assertEqual(len(g["membership"]),2)

    def test_nested_chart_scope_and_dangling(self):
        r=report('''<Flowchart StartNode="{x:Reference A}">
          <FlowStep x:Name="A" Next="{x:Reference INNER}">
            <Flowchart StartNode="{x:Reference INNER}"><FlowStep x:Name="INNER"/></Flowchart>
          </FlowStep>
        </Flowchart>''')
        outer,inner=r["flowcharts"]
        self.assertEqual(len(outer["nodes"]),1)
        self.assertEqual(outer["edges"][1]["status"],"unresolved")
        self.assertFalse(outer["complete_recognized_structure"])
        self.assertTrue(inner["complete_recognized_structure"])

    def test_ambiguous_and_conflicting_targets(self):
        r=report('''<Flowchart StartNode="{x:Reference A}">
          <FlowStep x:Name="A" Next="{x:Reference B}"><FlowStep.Next><x:Reference>A</x:Reference></FlowStep.Next></FlowStep>
          <FlowStep x:Name="A"/><FlowStep x:Name="B"/>
        </Flowchart>''')
        g=r["flowcharts"][0]
        self.assertEqual([e["status"] for e in g["edges"]],["ambiguous","ambiguous"])
        self.assertEqual({d["code"] for d in r["diagnostics"]},{"FLOW-DUPLICATE-NAME","FLOW-AMBIGUOUS","FLOW-CONFLICTING-SLOT"})

    def test_namespace_prefix_and_terminal(self):
        r=report('''<Flowchart xmlns:q="http://schemas.microsoft.com/winfx/2006/xaml" StartNode="{q:Reference A}">
          <FlowStep x:Name="A" xmlns:n="urn:not-xaml" Next="{n:Reference A}"/>
          <FlowStep x:Name="B" Next="{q:Null}"/>
        </Flowchart>''')
        g=r["flowcharts"][0]
        self.assertEqual([e["status"] for e in g["edges"]],["resolved","unsupported","terminal"])
        self.assertEqual(len(g["not_reached_by_recognized_edges"]),1)

    def test_empty_chart_with_explicit_terminal(self):
        g=report('<Flowchart><Flowchart.StartNode><x:Null/></Flowchart.StartNode></Flowchart>')["flowcharts"][0]
        self.assertTrue(g["complete_recognized_structure"])
        self.assertFalse(g["recognized_cycle"])
        self.assertEqual(g["nodes"],[])

    def test_switch_cases_and_default(self):
        r=report('''<Flowchart StartNode="{x:Reference S}">
          <FlowSwitch x:Name="S" Expression="[choice]">
            <FlowSwitch.Default><x:Reference>A</x:Reference></FlowSwitch.Default>
            <FlowStep x:Name="A" x:Key="one"/><FlowStep x:Name="B" x:Key="two"/>
          </FlowSwitch>
        </Flowchart>''')
        g=r["flowcharts"][0]
        self.assertTrue(g["complete_recognized_structure"])
        self.assertEqual([e["case_key"] for e in g["edges"] if e["label"]=="case"],["one","two"])
        self.assertEqual(len(g["recognized_reachable_ids"]),3)

    def test_order_and_missing_geometry(self):
        r=report(f'<Sequence>{POINT}{LINK}<a:CreateShape ShapeNumber="S1" Geometry="[Geometry]" Links="L1,L9"/></Sequence>')
        self.assertEqual([d["name"] for d in r["geometry_definitions"]],["P1","L1","S1"])
        refs=r["geometry_references"]
        self.assertEqual([x["status"] for x in refs],["unique_candidate","no_observed_definition","unique_candidate","no_observed_definition"])
        self.assertEqual(refs[0]["candidates"][0]["order_evidence"],"same_sequence_before")
        self.assertEqual(len(r["sequences"][0]["actions"]),3)

    def test_branch_evidence_is_not_runtime_resolution(self):
        r=report(f'''<Flowchart StartNode="{{x:Reference A}}">
        <FlowStep x:Name="A" Next="{{x:Reference D}}">{POINT}</FlowStep>
        <FlowDecision x:Name="D" True="{{x:Reference B}}" False="{{x:Reference C}}" Condition="[flag]"/>
        <FlowStep x:Name="B" Next="{{x:Reference E}}"><a:CreatePoint PointNumber="P2" FromPoint="P1" Geometry="[Geometry]"/></FlowStep>
        <FlowStep x:Name="C" Next="{{x:Reference E}}"/>
        <FlowStep x:Name="E">{LINK}</FlowStep>
        </Flowchart>''')
        refs=r["geometry_references"]
        self.assertEqual([x["candidates"][0]["flow_order_evidence"] for x in refs],
                         ["dominates_consumer_step","dominates_consumer_step","may_precede_consumer_step"])

    def test_multiple_candidates_and_geometry_separation(self):
        r=report(f'<Sequence>{POINT}{POINT}{POINT.replace("[Geometry]","[Other]")}{LINK}</Sequence>')
        ref=r["geometry_references"][0]
        self.assertEqual(ref["status"],"multiple_candidates")
        self.assertEqual(ref["candidate_count"],2)

    def test_autolink_and_complex_literal(self):
        r=report('''<Sequence><a:CreatePoint PointNumber="P1" Geometry="[Geometry]" AutoLink="True" AutoLinkGeometryName="L1"/>
        <a:CreateShape ShapeNumber="S1" Geometry="[Geometry]" Links="L1,[expr]"/></Sequence>''')
        self.assertEqual([x["status"] for x in r["geometry_references"]],["unique_candidate","unsupported"])

    def test_dll_analysis_only_and_cli(self):
        doc=fixture('<Sequence/>',"A.dll")
        r=graph_pkt(doc)
        self.assertFalse(r["host_verified"])
        self.assertEqual(r["members"][0]["runtime_association"],"not_directly_referenced")
        with tempfile.TemporaryDirectory() as t, redirect_stdout(io.StringIO()) as out:
            p=Path(t)/"in.pkt"
            p.write_bytes(doc.original)
            self.assertEqual(main(["graph",str(p)]),0)
            self.assertEqual(json.loads(out.getvalue())["package_mode"],"dll")


if __name__=="__main__":
    unittest.main()
