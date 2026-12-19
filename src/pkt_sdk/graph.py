"""Conservative static workflow and geometry-reference index.

No XAML instantiation, expression evaluation or geometry construction.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque
import io
import re
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath
from .analysis import X, WF, SAC, local, walk, _load, _loc
from .package import Document, PackageError, read_pkt_bytes

FLOW_NODES = {WF + name for name in ("FlowStep", "FlowDecision", "FlowSwitch")}
FLOWCHART, SEQUENCE = WF+"Flowchart", WF+"Sequence"
MARKUP = re.compile(r"\{([A-Za-z_][\w.-]*):(Reference|Null)(?:\s+([^{}\s]+))?\}")
GEOMETRY_NAME = re.compile(r"(?:AP|AL|P|L|S)[0-9]+")
CANDIDATE_LIMIT = 32
FLOW_ORDER_LIMIT = 256
GRAPH_ELEMENT_LIMIT = 100_000
LINK_LIST_LIMIT = 1024
# Observed direct output fields; complex/implicit producers are not exhaustive.
OUTPUTS = {
    "CreatePoint": ("PointNumber", "P"), "CreateAuxPoint": ("PointNumber", "AP"),
    "CreateLink": ("LinkNumber", "L"), "CreateAuxLink": ("LinkNumber", "AL"),
    "CreateShape": ("ShapeNumber", "S"), "CreateCurve": ("LinkNumber", "L"),
    "CreateAuxCurve": ("LinkNumber", "AL"), "LinkIntersection": ("PointNumber", "P"),
    "AuxIntersection": ("PointNumber", "AP"), "GetMarkPointActivity": ("PointNumber", "P"),
}
POINT_INPUTS = {
    "CreatePoint": ("FromPoint",), "CreateAuxPoint": ("FromPoint",),
    "CreateLink": ("StartPoint", "EndPoint"), "CreateAuxLink": ("StartPoint", "EndPoint"),
    "CreateCurve": ("StartPoint", "EndPoint"), "CreateAuxCurve": ("StartPoint", "EndPoint"),
    "SetMarkPointActivity": ("PointNumber",),
}


def _parse(data):
    """Record only recognized markup whose prefix really maps to XAML."""
    parser = ET.iterparse(io.BytesIO(data), events=("start-ns", "start", "end"))
    scopes, pending, markup = [], {}, {}
    count=0
    for event, obj in parser:
        if event == "start-ns":
            pending[obj[0]] = obj[1]
        elif event == "start":
            count+=1
            if count>GRAPH_ELEMENT_LIMIT:
                raise PackageError("GRAPH-001","XAML element count exceeds graph analysis limit")
            scope = dict(scopes[-1]) if scopes else {}
            scope.update(pending)
            pending.clear()
            scopes.append(scope)
            for key, value in obj.attrib.items():
                match = MARKUP.fullmatch(value)
                if match and scope.get(match[1]) == X[1:-1]:
                    kind, name = match[2], match[3]
                    if (kind == "Null" and name is None) or (kind == "Reference" and name):
                        markup[(id(obj), key)] = (kind, name)
        else:
            scopes.pop()
    return parser.root, markup


def _id(path):
    return "/" + "/".join(map(str, path))


def _is_property(node):
    return "." in local(node.tag)


def _reachable(start, adjacency):
    visited, queue = set(), deque(start)
    while queue:
        node = queue.popleft()
        if node not in visited:
            visited.add(node)
            queue.extend(adjacency[node])
    return visited


def _has_cycle(nodes, adjacency):
    indegree = dict.fromkeys(nodes, 0)
    for source in nodes:
        for target in adjacency[source]:
            indegree[target] += 1
    queue = deque(n for n in nodes if indegree[n] == 0)
    removed = 0
    while queue:
        node = queue.popleft()
        removed += 1
        for target in adjacency[node]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    return removed != len(nodes)


def _flow_order(start, reached, adjacency):
    """Bitset dominators in a bounded recognized graph, not runtime dataflow."""
    if not start or len(reached)>FLOW_ORDER_LIMIT:
        return None
    nodes=sorted(reached)
    indexes={n:1<<i for i,n in enumerate(nodes)}
    predecessors=defaultdict(set)
    for src in nodes:
        for dst in adjacency[src]:
            predecessors[dst].add(src)
    all_bits=(1<<len(nodes))-1
    dom={n:all_bits for n in nodes}
    dom[start]=indexes[start]
    for _ in range(len(nodes)+1):
        changed=False
        for n in nodes:
            if n==start:
                continue
            bits=all_bits
            for pred in predecessors[n]:
                bits &= dom[pred]
            new=bits|indexes[n]
            if new!=dom[n]:
                dom[n]=new
                changed=True
        if not changed:
            return indexes,dom,predecessors,{}
    return None


def _member_graph(member, data, runtime_association):
    root, markup = _parse(data)
    elements = dict(walk(root))
    chart_at, flow_at, charts, chart_nodes = {}, {}, [], defaultdict(list)
    for path, node in elements.items():
        parent = path[:-1] if path else None
        chart = path if node.tag == FLOWCHART else chart_at.get(parent)
        chart_at[path] = chart
        flow = None if node.tag == FLOWCHART else (path if node.tag in FLOW_NODES else flow_at.get(parent))
        flow_at[path] = flow
        if node.tag == FLOWCHART:
            charts.append(path)
        elif node.tag in FLOW_NODES and chart is not None:
            chart_nodes[chart].append(path)

    sequences = []
    sequence_positions = {}
    for path, node in elements.items():
        if node.tag != SEQUENCE:
            continue
        actions = []
        for i, child in enumerate(node):
            if _is_property(child):
                continue
            child_path = path+(i,)
            sequence_positions[child_path] = (path, len(actions))
            actions.append({"id": _id(child_path), "kind": child.tag})
        sequences.append({"id": _id(path), "source": _loc(member,path), "actions": actions})

    diagnostics, flowcharts, order_indexes = [], [], {}
    for chart in charts:
        diag_start=len(diagnostics)
        paths = chart_nodes[chart]
        names = defaultdict(list)
        for path in paths:
            name = elements[path].get(X+"Name")
            if name:
                names[name].append(path)
        edges, membership = [], []
        def diagnostic(code, path, detail):
            diagnostics.append({"code": code, "source": _loc(member,path), "detail": detail})
        for name, candidates in names.items():
            if len(candidates)>1:
                diagnostic("FLOW-DUPLICATE-NAME", candidates[0], name)

        def target(source, label, path, *, attr=None, membership_edge=False, key=None):
            node = elements[path]
            ref, candidates, raw, status = None, [], None, "unsupported"
            if attr is not None:
                raw = node.get(attr)
                parsed = markup.get((id(node), attr))
                if parsed and parsed[0] == "Reference":
                    ref = parsed[1]
                elif parsed and parsed[0] == "Null":
                    status = "terminal"
                else:
                    status = "unsupported"
            elif node.tag in FLOW_NODES and chart_at[path] == chart:
                candidates = [path]
            elif node.tag == X+"Reference":
                raw = (node.text or "").strip() or node.get("Name")
                if not len(node) and not ((node.text or "").strip() and node.get("Name")):
                    ref = raw
            elif node.tag == X+"Null":
                status = "terminal"
            else:
                status = "unsupported"
            if ref:
                candidates = names.get(ref, [])
                status = "resolved" if len(candidates)==1 else "ambiguous" if candidates else "unresolved"
            elif candidates:
                status = "resolved"
            record = {"source_id": _id(source), "label": label, "target_id": _id(candidates[0]) if status=="resolved" else None,
                      "status": status, "reference": ref, "raw": raw, "case_key": key, "source": _loc(member,path)}
            (membership if membership_edge else edges).append(record)
            if status not in ("resolved", "terminal"):
                diagnostic("FLOW-"+status.upper(), path, label)
            return record

        def slot(path, property_name, label, required=False):
            node = elements[path]
            found = [(path+(i,), ch) for i,ch in enumerate(node) if ch.tag == node.tag+"."+property_name]
            if (property_name in node.attrib and found) or len(found)>1:
                diagnostic("FLOW-CONFLICTING-SLOT", path, property_name)
                edges.append({"source_id":_id(path), "label":label, "target_id":None,"status":"ambiguous",
                              "reference":None,"raw":None,"case_key":None,"source":_loc(member,path)})
            elif property_name in node.attrib:
                target(path,label,path,attr=property_name)
            elif found:
                prop_path, prop = found[0]
                if len(prop)==1:
                    target(path,label,prop_path+(0,))
                else:
                    diagnostic("FLOW-UNSUPPORTED-SLOT",prop_path,property_name)
                    edges.append({"source_id":_id(path),"label":label,"target_id":None,"status":"unsupported",
                                  "reference":None,"raw":None,"case_key":None,"source":_loc(member,prop_path)})
            elif required:
                diagnostic("FLOW-MISSING-START", path, property_name)
            # An absent optional edge has no declared successor.

        slot(chart,"StartNode","start",required=True)
        for i,ch in enumerate(elements[chart]):
            if ch.tag in FLOW_NODES or ch.tag == X+"Reference":
                target(chart,"member",chart+(i,),membership_edge=True)
            elif not _is_property(ch):
                diagnostic("FLOW-UNSUPPORTED-MEMBER",chart+(i,),ch.tag)
        nodes = []
        for path in paths:
            node = elements[path]
            k = local(node.tag)
            parent=path[:-1]
            parent_tag=elements[parent].tag if path else None
            legal_parent=(parent==chart or parent_tag in {
                WF+"Flowchart.StartNode", WF+"FlowStep.Next", WF+"FlowDecision.True",
                WF+"FlowDecision.False", WF+"FlowSwitch.Default", WF+"FlowSwitch"})
            if not legal_parent:
                diagnostic("FLOW-UNSUPPORTED-NODE-PLACEMENT", path, k)
            record = {"id":_id(path),"kind":k,"name":node.get(X+"Name"),"source":_loc(member,path),
                      "display_name":node.get("DisplayName"),"action_ids":[],
                      "condition_raw":node.get("Condition"),"expression_raw":node.get("Expression")}
            if k=="FlowStep":
                slot(path,"Next","next")
                for i,ch in enumerate(node):
                    if ch.tag == WF+"FlowStep.Action":
                        record["action_ids"].extend(_id(path+(i,j)) for j in range(len(ch)))
                    elif not _is_property(ch):
                        record["action_ids"].append(_id(path+(i,)))
                if "Action" in node.attrib or len(record["action_ids"])>1:
                    diagnostic("FLOW-UNSUPPORTED-ACTION",path,"Action")
            elif k=="FlowDecision":
                slot(path,"True","true")
                slot(path,"False","false")
            else:
                slot(path,"Default","default")
                keys = set()
                for i,ch in enumerate(node):
                    if _is_property(ch):
                        if ch.tag == WF+"FlowSwitch.Cases":
                            diagnostic("FLOW-UNSUPPORTED-CASES",path+(i,),"explicit Cases property")
                        continue
                    key = ch.get(X+"Key")
                    if key is None or key in keys:
                        diagnostic("FLOW-INVALID-CASE-KEY",path+(i,),key)
                        continue
                    keys.add(key)
                    target(path,"case",path+(i,),key=key)
            nodes.append(record)
        node_ids = {_id(p) for p in paths}
        adjacency = defaultdict(set)
        starts = []
        for edge in edges:
            if edge["status"] != "resolved":
                continue
            if edge["label"]=="start":
                starts.append(edge["target_id"])
            elif edge["source_id"] in node_ids:
                adjacency[edge["source_id"]].add(edge["target_id"])
        reached = _reachable(starts,adjacency)
        start_edges=[e for e in edges if e["label"]=="start"]
        empty_terminal=(not paths and len(start_edges)==1 and start_edges[0]["status"]=="terminal")
        complete = ((len(starts)==1 or empty_terminal) and all(e["status"] in ("resolved","terminal") for e in edges+membership)
                    and len(diagnostics)==diag_start)
        if complete and starts:
            order_indexes[chart]=_flow_order(starts[0],reached,adjacency)
        flowcharts.append({"id":_id(chart),"source":_loc(member,chart),"nodes":nodes,"edges":edges,
                           "membership":membership,"recognized_reachable_ids":sorted(reached),
                           "not_reached_by_recognized_edges":sorted(node_ids-reached),
                           "recognized_cycle":_has_cycle(node_ids,adjacency),"complete_recognized_structure":complete})

    def direct_step_action(path):
        """Only direct FlowStep action or a chain of direct Sequence children."""
        current=path
        while current:
            parent=current[:-1]
            tag=elements[parent].tag
            if tag==WF+"FlowStep":
                return parent
            if tag==WF+"FlowStep.Action" and parent and elements[parent[:-1]].tag==WF+"FlowStep":
                return parent[:-1]
            if tag!=SEQUENCE:
                return None
            current=parent
        return None

    def flow_order_evidence(producer, consumer):
        chart=chart_at[consumer]
        index=order_indexes.get(chart)
        if not index or chart_at[producer]!=chart:
            return "not_established"
        src,dst=direct_step_action(producer),direct_step_action(consumer)
        if src is None or dst is None or src==dst:
            return "not_established"
        indexes,dom,predecessors,cache=index
        src,dst=_id(src),_id(dst)
        if src not in indexes or dst not in indexes:
            return "not_established"
        if dom[dst]&indexes[src]:
            return "dominates_consumer_step"
        if dst not in cache:
            cache[dst]=_reachable([dst],predecessors)
        if src in cache[dst]:
            return "may_precede_consumer_step"
        return "no_recognized_path_to_consumer_step"

    definitions, requests = [], []
    for path,node in elements.items():
        if not node.tag.startswith(SAC) or _is_property(node):
            continue
        kind = local(node.tag)
        attrs = node.attrib
        def define(field,prefix):
            name = attrs.get(field)
            if name and re.fullmatch(re.escape(prefix)+r"[0-9]+",name):
                definitions.append({"name":name,"field":field,"activity_id":_id(path),
                    "kind":kind,"geometry_raw":attrs.get("Geometry"),"source":_loc(member,path)})
        if kind in OUTPUTS:
            define(*OUTPUTS[kind])
        if kind in ("CreatePoint","CreateAuxPoint") and attrs.get("AutoLink")=="True":
            define("AutoLinkGeometryName","L" if kind=="CreatePoint" else "AL")
        for field in POINT_INPUTS.get(kind,()) + (("Links",) if kind=="CreateShape" else ()):
            value = attrs.get(field)
            if value is None:
                continue
            if markup.get((id(node),field)) == ("Null",None):
                continue
            if field=="Links" and value.count(",")>=LINK_LIST_LIMIT:
                raise PackageError("GRAPH-001","link list exceeds graph analysis limit")
            values = [v.strip() for v in value.split(",")] if field=="Links" else [value]
            for name in values:
                requests.append((path,kind,field,name,value,attrs.get("Geometry")))

    by_name = defaultdict(list)
    for definition in definitions:
        by_name[(definition["geometry_raw"],definition["name"])].append(definition)
    refs=[]
    for path,kind,field,name,raw,geometry in requests:
        valid = GEOMETRY_NAME.fullmatch(name) and (name.startswith(("L","AL")) if field=="Links" else name.startswith(("P","AP")))
        candidates = by_name.get((geometry,name),[]) if valid and geometry is not None else []
        status = ("unsupported" if not valid or geometry is None else "no_observed_definition" if not candidates
                  else "unique_candidate" if len(candidates)==1 else "multiple_candidates")
        evidence=[]
        for definition in candidates[:CANDIDATE_LIMIT]:
            dp = tuple(definition["source"]["element_path"])
            pos, source_pos = sequence_positions.get(dp), sequence_positions.get(path)
            order = "not_established"
            if pos and source_pos and pos[0]==source_pos[0]:
                order = "same_sequence_before" if pos[1]<source_pos[1] else "same_sequence_not_before"
            evidence.append({"activity_id":definition["activity_id"],"order_evidence":order,
                             "flow_order_evidence":flow_order_evidence(dp,path),
                             "same_flowchart":chart_at[dp] is not None and chart_at[dp]==chart_at[path],
                             "same_flow_node":flow_at[dp] is not None and flow_at[dp]==flow_at[path]})
        refs.append({"activity_id":_id(path),"kind":kind,"field":field,"name":name,"raw":raw,"geometry_raw":geometry,
                     "source":_loc(member,path),"status":status,"candidate_count":len(candidates),
                     "candidates":evidence,"candidates_truncated":len(candidates)>CANDIDATE_LIMIT})
    return {"member":member,"runtime_association":runtime_association,"flowcharts":flowcharts,
            "sequences":sequences,"geometry_definitions":definitions,"geometry_references":refs,
            "diagnostics":diagnostics}


def graph_pkt(doc: Document) -> dict:
    """Return static evidence, not an executable graph or validity certificate."""
    doc = read_pkt_bytes(doc.original)
    referenced = {str(PurePosixPath(atc).parent/ref) for atc,ref in doc.references}
    members=[]
    for name,data in _load(doc).items():
        if PurePosixPath(name).suffix.lower()==".xaml":
            association = "atc_xaml_reference" if name in referenced else "not_directly_referenced"
            members.append(_member_graph(name,data,association))
    statuses=Counter(r["status"] for m in members for r in m["geometry_references"])
    edges=Counter(e["status"] for m in members for c in m["flowcharts"] for e in c["edges"])
    return {"schema_version":"0.1-graph-observation","package_sha256":doc.sha256,"package_mode":doc.package_mode,
            "members":members,"summary":{"flowcharts":sum(len(m["flowcharts"]) for m in members),
            "flow_nodes":sum(len(c["nodes"]) for m in members for c in m["flowcharts"]),
            "flow_edge_statuses":dict(edges),"geometry_reference_statuses":dict(statuses),
            "diagnostics":sum(len(m["diagnostics"]) for m in members)},
            "host_verified":False,"limitations":["Static recognized XML edges only; conditions and switch keys are not evaluated",
                "Geometry candidates match literal identifiers and raw Geometry attribute, not runtime objects",
                "Dominance and reachability are structural evidence only; runtime branch availability is not proven",
                "Complex or implicit producers, expressions and nested execution not resolved",
                "DLL-associated XAML is analysis-only; no validity or generation claim"]}
