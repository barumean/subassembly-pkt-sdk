"""Static metadata inventory, not execution or a complete workflow interpreter."""
from __future__ import annotations
import io
import zipfile
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath
from .package import Document, read_pkt_bytes

X = "{http://schemas.microsoft.com/winfx/2006/xaml}"
WF = "{http://schemas.microsoft.com/netfx/2009/xaml/activities}"
SAC = "{clr-namespace:Autodesk.SubassemblyComposer.ActivityLibrary;assembly=Subassembly.ActivityLibrary}"
CONTROLS = {"Flowchart", "FlowStep", "FlowDecision", "FlowSwitch", "Sequence", "Variable"}
REF_ATTRS = {"FromPoint", "StartPoint", "EndPoint", "PointNumber", "LinkNumber",
             "ShapeNumber", "LinkNames", "Links", "AutoLinkGeometryName"}


def local(tag):
    return tag.rsplit("}", 1)[-1]


def walk(element, path=()):
    """Element-only sibling indexes; paths anchored at one member root."""
    yield path, element
    for i, child in enumerate(element):
        yield from walk(child, path + (i,))


def _load(doc):
    # A Document is publicly constructible; recheck bytes before using XML.
    checked = read_pkt_bytes(doc.original)
    with zipfile.ZipFile(io.BytesIO(checked.original)) as z:
        return {m.name: z.read(m.name) for m in checked.members
                if PurePosixPath(m.name).suffix.lower() in {".atc", ".xaml", ".cfg"}}


def _xaml_tree(data):
    """Capture the in-scope x prefix for QName-valued property types."""
    scopes, pending, type_namespaces = [], {}, {}
    parser = ET.iterparse(io.BytesIO(data), events=("start-ns", "start", "end"))
    for event, obj in parser:
        if event == "start-ns":
            pending[obj[0]] = obj[1]
        elif event == "start":
            current = dict(scopes[-1]) if scopes else {}
            current.update(pending)
            pending.clear()
            scopes.append(current)
            if obj.tag == X+"Property":
                type_namespaces[id(obj)] = current.get("x")
        else:
            scopes.pop()
    return parser.root, type_namespaces


def _loc(member, path):
    return {"member": member, "element_path": list(path)}


def analyze_pkt(doc: Document) -> dict:
    """Inspect actual XML names, declarations and reference occurrences.
    No inference about branch execution, expression semantics or host support.
    """
    doc = read_pkt_bytes(doc.original)
    xml = _load(doc)
    params, declarations, activities, references, profiles = [], [], [], [], []
    for member, data in xml.items():
        suffix = PurePosixPath(member).suffix.lower()
        root, type_namespaces = _xaml_tree(data) if suffix == ".xaml" else (ET.fromstring(data), {})
        if suffix == ".cfg":
            profiles.append({"member": member, "fields": [
                {"name": local(n.tag), "value": n.text, "source": _loc(member, path)}
                for path, n in walk(root) if len(n) == 0]})
        if suffix == ".atc":
            for path, node in walk(root):
                if local(node.tag) != "AeccDbSubassembly":
                    continue
                assembly = [n.get("Assembly") for n in node if local(n.tag) == "DotNetClass"]
                for i, child in enumerate(node):
                    if local(child.tag) != "Params":
                        continue
                    for j, p in enumerate(child):
                        params.append({"name": local(p.tag), "default": p.text,
                                       "attributes": dict(p.attrib), "assembly": assembly,
                                       "has_children": bool(len(p)), "source": _loc(member, path+(i,j))})
        if suffix != ".xaml":
            continue
        class_name = root.get(X+"Class", "")
        for path, node in walk(root):
            if node.tag == X+"Property" and len(path) == 2 and root[path[0]].tag == X+"Members":
                name = node.get("Name")
                raw_keys = [k for k in root.attrib if class_name and name and local(k) == class_name+"."+name]
                declarations.append({"name": name, "type": node.get("Type"),
                                     "default": root.attrib[raw_keys[0]] if len(raw_keys)==1 else None,
                                     "default_attribute": raw_keys[0] if len(raw_keys)==1 else None,
                                     "type_x_namespace": type_namespaces.get(id(node)),
                                     "root_type": root.tag,
                                     "source": _loc(member, path)})
            if (node.tag.startswith(SAC) and "." not in local(node.tag)) or (
                    node.tag.startswith(WF) and local(node.tag) in CONTROLS):
                arguments = []
                for i, child in enumerate(node):
                    if local(child.tag).endswith(".Arguments"):
                        for j, arg in enumerate(child):
                            arguments.append({"key": arg.get(X+"Key"), "type": arg.get(X+"TypeArguments"),
                                              "value": arg.text, "source": _loc(member,path+(i,j))})
                activities.append({"kind": local(node.tag), "qualified_name": node.tag,
                                   "attributes": dict(node.attrib), "arguments": arguments,
                                   "source": _loc(member,path)})
            if node.tag == X+"Reference":
                references.append({"kind": "xaml-reference", "value": node.text or node.get("Name"),
                                   "source": _loc(member,path)})
            if node.tag.startswith(SAC) or node.tag.startswith(WF):
                for k,v in node.attrib.items():
                    if k in REF_ATTRS:
                        references.append({"kind": "observed-attribute", "attribute": k, "value": v,
                                           "source": _loc(member,path)})
    return {"schema_version":"0.1-observation", "package_sha256":doc.sha256,
            "profiles":profiles, "atc_parameters":params, "xaml_declarations":declarations,
            "activities":activities, "reference_occurrences":references,
            "host_verified":False,
            "limitations":["XML declaration inventory only", "Reference resolution and control-flow execution not implemented",
                           "DLL-associated XAML is analysis-only"]}
