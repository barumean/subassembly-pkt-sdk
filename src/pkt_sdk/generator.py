"""Experimental independent PKT serializer for the strict linear model.

The package is a static candidate, never an Autodesk-certified output.
"""
from __future__ import annotations
import io
import uuid
import zipfile
import xml.etree.ElementTree as ET
from .analysis import X, WF, SAC, analyze_pkt, _load
from .graph import graph_pkt
from .model import validate_model
from .package import PackageError, read_pkt_bytes
from .registry import VERSION, registry

ASW="clr-namespace:Autodesk.SubassemblyComposer.WorkflowEngine;assembly=Subassembly.WorkflowEngine"
CG="clr-namespace:System.Collections.Generic;assembly=mscorlib"
VB="clr-namespace:Microsoft.VisualBasic.Activities;assembly=System.Activities"
CT="http://schemas.openxmlformats.org/package/2006/content-types"
# Observed catalog stock-tool type identifier, not a new package or tool identity.
STOCK_TOOL="{7F55AAC0-0256-48D7-BFA5-914702663FDE}"
EXTENSIONS=("xaml","atc","cfg","cdmd","emd","pvd")


def _add(parent,tag,attrs=None,text=None):
    node=ET.SubElement(parent,tag,attrs or {})
    node.text=text
    return node


def _xml(root,bom=False):
    ET.indent(root,space="  ")
    raw=ET.tostring(root,encoding="utf-8",xml_declaration=True)
    return (b"\xef\xbb\xbf" if bom else b"")+raw


def _codes(node,activity,field,values):
    prop=_add(node,"a:"+activity+"."+field)
    seq=_add(prop,"scg:List",{"x:TypeArguments":"InArgument(x:String)","Capacity":str(len(values))})
    for code in values:
        _add(seq,"InArgument",{"x:TypeArguments":"x:String"},code)


def _xaml(report):
    ns={"xmlns":WF[1:-1],"xmlns:x":X[1:-1],"xmlns:a":SAC[1:-1],"xmlns:asw":ASW,
        "xmlns:scg":CG,"xmlns:mva":VB,"xmlns:this":"clr-namespace:",
        "xmlns:asa":"clr-namespace:Autodesk.SubassemblyComposer.API;assembly=Subassembly.API",
        "xmlns:asa1":"clr-namespace:Autodesk.SubassemblyComposer.API;assembly=Subassembly.WorkflowEngine",
        "xmlns:s":"clr-namespace:System;assembly=mscorlib"}
    attrs={**ns,"x:Class":"Subassembly","this:Subassembly.Side":'[new EnumType(0, "Right", "Side")]'}
    for p in report["parameters"]:
        attrs["this:Subassembly."+p["name"]]=p["default"]["value"]
    root=ET.Element("Activity",attrs)
    members=_add(root,"x:Members")
    for name in ("Geometry","SubassemblyErrorCenter","SubassemblyRunMode"):
        _add(members,"x:Property",{"Name":name,"Type":"InOutArgument(asw:"+name+")"})
    for name,typ in [("Side","asw:EnumType")]+[(p["name"],"x:Double") for p in report["parameters"]]:
        prop=_add(members,"x:Property",{"Name":name,"Type":"InArgument("+typ+")"})
        _add(_add(prop,"x:Property.Attributes"),"asw:EnabledFlag2Attribute",{"EnabledFlag":"True"})
    settings="Assembly references and imported namespaces serialized as XML namespaces"
    _add(root,"mva:VisualBasic.Settings",text=settings)
    chart=_add(root,"Flowchart",{"mva:VisualBasic.Settings":settings})
    start=_add(_add(chart,"Flowchart.StartNode"),"FlowStep",{"x:Name":"__Start"})
    sequence=_add(start,"Sequence",{"DisplayName":"Linear geometry"})
    rules=registry()["activities"]
    for i,n in enumerate(report["nodes"],1):
        activity=n["activity"]
        a=n["attrs"]
        common={"ActivityId":str(i),"DisplayName":n["produces"][0],"Geometry":"[Geometry]","ShowErrors":"True",
                "SubassemblyErrorCenter":"[SubassemblyErrorCenter]","SubassemblyRunMode":"[SubassemblyRunMode]"}
        if activity=="CreatePoint":
            common.update({"PointNumber":a["point"],"FromPoint":a["from_point"] or "{x:Null}",
                           "Positioning":rules[activity]["positioning"],"ApplyAOR":"False","AutoLink":"False",
                           "AutoLinkCodes":"{x:Null}","AutoLinkGeometryName":"{x:Null}","Side":"[Side]"})
            node=_add(sequence,"a:"+activity,common)
            args=_add(node,"a:"+activity+".Arguments")
            for key,val in n["arguments"].items():
                val_text=val["value"] if val["kind"]=="literal" else "["+val["value"]+"]"
                _add(args,"InArgument",{"x:TypeArguments":"x:Double","x:Key":rules[activity]["arguments"][key]},val_text)
            _codes(node,activity,"PointCodes",a["codes"])
        elif activity=="CreateLink":
            common.update({"LinkNumber":a["link"],"StartPoint":a["start_point"],"EndPoint":a["end_point"],
                           "ApplyAOR":"False","IsEnabled":"True"})
            node=_add(sequence,"a:"+activity,common)
            _codes(node,activity,"LinkCodes",a["codes"])
        else:
            common.update({"ShapeNumber":a["shape"],"Links":",".join(a["links"])})
            node=_add(sequence,"a:"+activity,common)
            components=_add(node,"a:"+activity+".ComponentNames")
            for link in a["links"]:
                _add(components,"x:String",text=link)
            _codes(node,activity,"ShapeCodes",a["codes"])
    _add(chart,"x:Reference",text="__Start")
    return _xml(root,True)


def _guid():
    return "{"+str(uuid.uuid4())+"}"


def _atc(report,stem):
    root=ET.Element("Category",{"xmlns:xsd":"http://www.w3.org/2001/XMLSchema","xmlns:xsi":"http://www.w3.org/2001/XMLSchema-instance"})
    _add(root,"ItemID",{"idValue":_guid()})
    _add(_add(root,"Properties"),"ItemName",text="SDK test category")
    for tag in ("CustomData","Source","Palettes","Packages"):
        _add(root,tag)
    tool=_add(_add(root,"Tools"),"Tool",{"Name":report["name"]})
    _add(tool,"ItemID",{"idValue":_guid()})
    props=_add(tool,"Properties")
    _add(props,"ItemName",text=report["name"])
    _add(props,"Description",text=report["metadata"]["description"])
    _add(props,"ToolTip",text=report["metadata"]["description"])
    help_node=_add(props,"Help")
    for tag in ("HelpFile","HelpCommand","HelpData"):
        _add(help_node,tag)
    _add(tool,"Source")
    _add(tool,"StockToolRef",{"idValue":STOCK_TOOL})
    data=_add(tool,"Data")
    sub=_add(data,"AeccDbSubassembly")
    _add(sub,"GeometryGenerateMode",text="UseDotNet")
    _add(sub,"DotNetClass",{"Assembly":stem+".xaml"},"Subassembly."+report["name"])
    _add(sub,"Version",text="1.0")
    params=_add(sub,"Params")
    side=_add(params,"Side",{"DataType":"long","TypeInfo":"16","DisplayName":"Side","Description":"Side"},"0")
    enum=_add(side,"Enum")
    _add(enum,"Left",{"DisplayName":"Left"},"1")
    _add(enum,"Right",{"DisplayName":"Right"},"0")
    for p in report["parameters"]:
        _add(params,p["name"],{"DataType":"double","TypeInfo":"16","DisplayName":p["name"],"Description":p["name"]},
             p["default"]["value"])
    _add(data,"Units",text="m")
    _add(root,"StockTools")
    return _xml(root)


def _auxiliary():
    cfg=ET.Element("Configuration")
    created=_add(cfg,"CreatedWith")
    for key,value in (("ProductName","Autodesk Subassembly Composer"),("Version","ForVail"),("VersionNumber",VERSION)):
        _add(created,key,text=value)
    code=ET.Element("CodeData")
    _add(code,"CodeItems")
    enum=ET.Element("EnumData")
    enums=_add(enum,"EnumDatas")
    _add(enums,"Groups"); _add(enums,"DefinedVariables")
    preview=ET.Element("PreviewData")
    # No superelevation or cant is consumed by this linear model.
    _add(_add(preview,"Superelevation"),"CrossSlopes")
    _add(_add(preview,"Cant"),"CantParams")
    types=ET.Element("Types",{"xmlns":CT})
    for ext in EXTENSIONS:
        _add(types,"Default",{"Extension":ext,"ContentType":""})
    return {"cfg":_xml(cfg),"cdmd":_xml(code),"emd":_xml(enum),"pvd":_xml(preview),
            "[Content_Types].xml":_xml(types,True)}


def _audit(doc,report,stem):
    def guard(ok,detail):
        if not ok:
            raise PackageError("GEN-002","generated candidate audit: "+detail)
    guard(not doc.diagnostics and doc.package_mode=="xaml" and doc.references==((stem+".atc",stem+".xaml"),),"package references")
    guard({m.name for m in doc.members}=={stem+"."+ext for ext in EXTENSIONS}|{"[Content_Types].xml"},"member set")
    inventory=analyze_pkt(doc)
    defaults={p["name"]:p["default"] for p in report["parameters"]}
    atc={p["name"]:p["default"] for p in inventory["atc_parameters"]}
    xaml={p["name"]:p["default"] for p in inventory["xaml_declarations"]}
    guard(atc.get("Side")=="0" and xaml.get("Side")=='[new EnumType(0, "Right", "Side")]',"side defaults")
    guard(all(atc.get(k)==xaml.get(k)==v["value"] for k,v in defaults.items()),"parameter defaults")
    guard([p["value"] for c in inventory["profiles"] for p in c["fields"] if p["name"]=="VersionNumber"]==[VERSION],"CFG version")
    member=graph_pkt(doc)["members"][0]
    guard(len(member["flowcharts"])==1 and member["flowcharts"][0]["complete_recognized_structure"]
          and len(member["flowcharts"][0]["nodes"])==1 and not member["flowcharts"][0]["recognized_cycle"],"flow structure")
    guard(all(r["status"]=="unique_candidate" and r["candidates"][0]["order_evidence"]=="same_sequence_before"
              for r in member["geometry_references"]),"geometry references")
    guard([d["name"] for d in member["geometry_definitions"]]==[n["produces"][0] for n in report["nodes"]],"geometry output order")
    root=ET.fromstring(_load(doc)[stem+".xaml"])
    actual=root.findall(".//"+WF+"Sequence")[0]
    guard(len(actual)==len(report["nodes"]),"activity count")
    for element,n in zip(actual,report["nodes"]):
        activity=n["activity"]; a=n["attrs"]
        guard(element.tag==SAC+activity,"activity kind")
        all_codes=element.findall(SAC+activity+"."+{"CreatePoint":"PointCodes","CreateLink":"LinkCodes","CreateShape":"ShapeCodes"}[activity]
                                   +"/{"+CG+"}List/"+WF+"InArgument")
        guard([c.text for c in all_codes]==a["codes"],"code values")
        if activity=="CreatePoint":
            guard(element.get("FromPoint")== (a["from_point"] or "{x:Null}"),"base point")
            args={c.get(X+"Key"):c.text for c in element.find(SAC+activity+".Arguments")}
            expected={registry()["activities"][activity]["arguments"][key]:val["value"] if val["kind"]=="literal" else "["+val["value"]+"]"
                      for key,val in n["arguments"].items()}
            guard(args==expected,"point arguments")
        elif activity=="CreateLink":
            guard((element.get("StartPoint"),element.get("EndPoint"))==(a["start_point"],a["end_point"]),"link endpoints")
        else:
            guard(element.get("Links")==",".join(a["links"]) and
                  [e.text for e in element.find(SAC+activity+".ComponentNames")]==a["links"],"shape components")
    return {"package_read":"pass","cross_file_defaults":"pass","recognized_graph":"pass","activity_fields":"pass","autodesk_host":"not_run"}


def generate_pkt(model, *, experimental=False):
    """Create a new static candidate Document and validation report (opt-in)."""
    if experimental is not True:
        raise PackageError("GEN-001","generation requires experimental=True; host compatibility is unverified")
    report=validate_model(model)
    stem=uuid.uuid4().hex
    members={stem+".xaml":_xaml(report),stem+".atc":_atc(report,stem)}
    for ext,data in _auxiliary().items():
        members[ext if ext=="[Content_Types].xml" else stem+"."+ext]=data
    output=io.BytesIO()
    # Stored archive avoids compression-ratio false positives for repeated generated XML.
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_STORED) as archive:
        for name,data in members.items():
            archive.writestr(name,data)
    doc=read_pkt_bytes(output.getvalue())
    report["checks"]=_audit(doc,report,stem)
    report["package_sha256"]=doc.sha256
    report["experimental"]=True
    return doc,report
