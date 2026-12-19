"""Strict linear generation IR and independent default-geometry checks."""
from __future__ import annotations
from decimal import Decimal, InvalidOperation, localcontext
import json
import re
from pathlib import Path
from .package import PackageError
from .registry import PROFILE, registry

MAX_JSON = 512 * 1024
MAX_NODES = 256
MAX_PARAMETERS = 64
MAX_LINKS_PER_SHAPE = 128
MAX_ABS = Decimal("1000000")
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
ID = re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}")
CODE = re.compile(r"[A-Za-z0-9_ -]{1,64}")
RESERVED = {n.casefold() for n in ("Geometry", "SubassemblyErrorCenter", "SubassemblyRunMode", "Side",
    "Subassembly", "True", "False", "Nothing", "If", "Then", "Else", "End", "As", "Dim", "New", "Class",
    "Integer", "Double", "String", "Boolean", "Object", "Me", "MyBase", "Left", "Right",
    "And", "Or", "Not", "Mod", "Is", "IsNot", "Function", "Sub", "Return")}
RESERVED.update("""AddHandler AddressOf Alias AndAlso As Boolean ByRef Byte ByVal Call Case Catch
CBool CByte CChar CDate CDbl CDec Char CInt Class CLng CObj Const Continue CSByte CShort CSng CStr
CType CUInt CULng CUShort Date Decimal Declare Default Delegate DirectCast Do Each ElseIf Enum
Erase Error Event Exit Finally For Friend Get GetType GetXmlNamespace Global GoSub GoTo Handles
Implements Imports In Inherits Interface Let Lib Like Long Loop Module MustInherit MustOverride
MyClass Namespace Narrowing Next NotInheritable NotOverridable Of On Operator Option Optional
OrElse Out Overloads Overridable Overrides ParamArray Partial Private Property Protected Public
RaiseEvent ReadOnly ReDim REM RemoveHandler Resume SByte Select Set Shadows Shared Short Single
Static Step Stop Structure SyncLock Then Throw To Try TryCast TypeOf UInteger ULong UShort Using
Variant Wend When While Widening With WithEvents WriteOnly Xor""".lower().split())


def fail(detail):
    raise PackageError("MODEL-001", detail)


def fields(obj, required, optional=()):
    if type(obj) is not dict or not set(required)<=obj.keys() or obj.keys()-set(required)-set(optional):
        fail("unexpected or missing model fields: "+str(sorted(required)))
    return obj


def seq(obj, cap, label):
    if type(obj) is not list or len(obj)>cap:
        fail(label+" must be an array within its limit")
    return obj


def identifier(value, pattern, label):
    if type(value) is not str or not pattern.fullmatch(value):
        fail("invalid "+label)
    return value


def number(value):
    if type(value) not in (int, float, Decimal):
        fail("numeric literal required")
    try:
        d=Decimal(str(value))
        if not d.is_finite() or abs(d)>MAX_ABS or (d and d.as_tuple().exponent < -6):
            fail("numeric literal outside supported range/precision (6 decimal places)")
    except (InvalidOperation, ValueError):
        fail("invalid numeric literal")
    return d if d else Decimal(0)


def numeric_text(value):
    return format(value, "f")


def literal(value):
    fields(value,{"kind","value"})
    if value["kind"]!="literal":
        fail("parameter default must be a literal")
    return number(value["value"])


def arg(value, parameters):
    fields(value,{"kind","value"})
    if value["kind"]=="literal":
        d=number(value["value"])
        return {"kind":"literal","value":numeric_text(d)},d
    if value["kind"]=="reference" and type(value["value"]) is str and value["value"] in parameters:
        return dict(value),parameters[value["value"]]
    fail("only numeric literal or declared parameter reference is supported")


def codes(values):
    result=[identifier(v,CODE,"code") for v in seq(values,32,"codes")]
    if len(set(result))!=len(result):
        fail("duplicate codes within activity")
    return result


def geometry_name(value,prefix):
    return identifier(value,re.compile(prefix+r"[1-9][0-9]{0,5}"),prefix+" identifier")


def _orientation(a,b,c):
    v=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    return (v>0)-(v<0)


def _on(a,b,c):
    return min(a[0],b[0])<=c[0]<=max(a[0],b[0]) and min(a[1],b[1])<=c[1]<=max(a[1],b[1])


def _intersect(a,b,c,d):
    o1,o2,o3,o4=(_orientation(a,b,c),_orientation(a,b,d),_orientation(c,d,a),_orientation(c,d,b))
    return ((o1*o2<0 and o3*o4<0) or (o1==0 and _on(a,b,c)) or (o2==0 and _on(a,b,d))
            or (o3==0 and _on(c,d,a)) or (o4==0 and _on(c,d,b)))


def _polygon(names, links, points):
    if len(names)<3 or len(names)!=len(set(names)):
        fail("shape requires at least three distinct links")
    first=links[names[0]]
    for start,end in (first,first[::-1]):
        trail=[start,end]
        for name in names[1:]:
            a,b=links[name]
            if a==trail[-1]:
                trail.append(b)
            elif b==trail[-1]:
                trail.append(a)
            else:
                break
        if len(trail)==len(names)+1 and trail[0]==trail[-1]:
            break
    else:
        fail("shape links must form a contiguous closed ring in supplied order")
    if len(set(trail[:-1]))!=len(trail)-1:
        fail("shape repeats a vertex")
    ring=[points[n] for n in trail[:-1]]
    if len(set(ring))!=len(ring):
        fail("shape repeats a coordinate")
    n=len(ring)
    for i in range(n):
        a,b=ring[i],ring[(i+1)%n]
        c=ring[(i+2)%n]
        if _orientation(a,b,c)==0 and (_on(a,b,c) or _on(b,c,a)):
            fail("shape has overlapping adjacent edges")
        for j in range(i+2,n):
            if i==0 and j==n-1:
                continue
            if _intersect(a,b,ring[j],ring[(j+1)%n]):
                fail("shape self-intersects")
    area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(ring,ring[1:]+ring[:1])))/2
    if area==0:
        fail("shape area is zero")
    return numeric_text(area)


def _unique_pairs(pairs):
    d={}
    for k,v in pairs:
        if k in d:
            fail("duplicate JSON key: "+k)
        d[k]=v
    return d


def load_model(path):
    try:
        with Path(path).open("rb") as stream:
            raw=stream.read(MAX_JSON+1)
        if len(raw)>MAX_JSON:
            fail("model JSON too large")
        def reject_constant(x):
            fail("non-finite JSON constant")
        return json.loads(raw.decode("utf-8-sig"),parse_float=Decimal,
                          object_pairs_hook=_unique_pairs,parse_constant=reject_constant)
    except (UnicodeError,ValueError,RecursionError) as exc:
        if isinstance(exc,PackageError):
            raise
        fail("invalid model JSON")


def _validate_model(model):
    """Return normalized candidate model, derived edges and default geometry.
    This is not a full general-purpose IR nor a check over all parameter values.
    """
    fields(model,{"schema_version","profile_id","package_mode","name","units","parameters","nodes"},
           {"metadata"})
    if (model["schema_version"]!="0.1-linear" or model["profile_id"]!=PROFILE or
            model["package_mode"]!="xaml" or model["units"]!="m"):
        fail("unsupported model schema/profile/mode/units")
    name=identifier(model["name"],NAME,"subassembly name")
    metadata=fields(model.get("metadata",{}),set(),{"description"})
    description=metadata.get("description","")
    if type(description) is not str or len(description)>256 or any(ord(c)<32 or 0xD800<=ord(c)<=0xDFFF or ord(c) in (0xFFFE,0xFFFF) for c in description):
        fail("invalid description")
    params, pnames, normalized_params = {},set(),[]
    for p in seq(model["parameters"],MAX_PARAMETERS,"parameters"):
        fields(p,{"name","type","direction","default"})
        pname=identifier(p["name"],NAME,"parameter name")
        if (pname.casefold() in RESERVED|pnames or re.fullmatch(r"(?:AP|AL|P|L|S)[0-9]+",pname,re.I)
                or p["type"]!="double" or p["direction"]!="input"):
            fail("unsupported or duplicate parameter name/type/direction")
        pnames.add(pname.casefold())
        params[pname]=literal(p["default"])
        normalized_params.append({"name":pname,"type":"double","direction":"input",
                                  "default":{"kind":"literal","value":numeric_text(params[pname])}})
    points,links,shapes,producer={}, {}, {}, {}
    normalized,edges,node_ids=[],[],set()
    rules=registry()["activities"]
    def produce(symbol,nodeid):
        if symbol in producer:
            fail("duplicate geometry definition: "+symbol)
        producer[symbol]=nodeid
    def reference(symbol, table, nodeid):
        if symbol not in table:
            fail("reference must be defined earlier: "+symbol)
        edges.append({"from":producer[symbol],"to":nodeid,"kind":"data","symbol":symbol})
    for n in seq(model["nodes"],MAX_NODES,"nodes"):
        fields(n,{"id","kind","activity","attrs","arguments"})
        nid=identifier(n["id"],ID,"node ID")
        activity=n["activity"]
        if nid in node_ids or n["kind"]!="activity" or type(activity) is not str or activity not in rules:
            fail("duplicate node ID or unsupported activity")
        node_ids.add(nid)
        if normalized:
            edges.append({"from":normalized[-1]["id"],"to":nid,"kind":"control","port":"next"})
        a=n["attrs"]
        arguments=n["arguments"]
        if activity=="CreatePoint":
            fields(a,{"point","from_point"},{"codes"})
            fields(arguments,{"dx","dy"})
            point=geometry_name(a["point"],"P")
            base=a["from_point"]
            if base is None:
                if points:
                    fail("only the first point may use the origin")
                origin=(Decimal(0),Decimal(0))
            else:
                base=geometry_name(base,"P")
                reference(base,points,nid)
                origin=points[base]
            dx,x=arg(arguments["dx"],params)
            dy,y=arg(arguments["dy"],params)
            if base is None and (dx["kind"]!="literal" or dy["kind"]!="literal" or x or y):
                fail("first point must be a literal zero-offset origin")
            coords=(origin[0]+x,origin[1]+y)
            if any(abs(v)>MAX_ABS for v in coords):
                fail("coordinate exceeds independent preview bound")
            produce(point,nid)
            points[point]=coords
            attrs={"point":point,"from_point":base,"codes":codes(a.get("codes",[]))}
            args={"dx":dx,"dy":dy}
            for argument in args.values():
                if argument["kind"]=="reference":
                    edges.append({"from":"parameter:"+argument["value"],"to":nid,"kind":"data","symbol":argument["value"]})
            symbol=point
        elif activity=="CreateLink":
            fields(a,{"link","start_point","end_point"},{"codes"})
            fields(arguments,set())
            symbol=geometry_name(a["link"],"L")
            start,end=geometry_name(a["start_point"],"P"),geometry_name(a["end_point"],"P")
            reference(start,points,nid); reference(end,points,nid)
            if points[start]==points[end]:
                fail("zero-length link at defaults: "+symbol)
            produce(symbol,nid)
            links[symbol]=(start,end)
            attrs={"link":symbol,"start_point":start,"end_point":end,"codes":codes(a.get("codes",[]))}
            args={}
        else:
            fields(a,{"shape","links"},{"codes"})
            fields(arguments,set())
            symbol=geometry_name(a["shape"],"S")
            names=[geometry_name(v,"L") for v in seq(a["links"],MAX_LINKS_PER_SHAPE,"shape links")]
            for link in names:
                reference(link,links,nid)
            area=_polygon(names,links,points)
            produce(symbol,nid)
            shapes[symbol]={"links":names,"area":area}
            attrs={"shape":symbol,"links":names,"codes":codes(a.get("codes",[]))}
            args={}
        normalized.append({"id":nid,"kind":"activity","activity":activity,"attrs":attrs,"arguments":args,"produces":[symbol]})
    if not normalized or not points:
        fail("model requires a point origin")
    return {"schema_version":"0.1-linear-report","profile_id":PROFILE,"name":name,"units":"m",
            "metadata":{"description":description},"parameters":normalized_params,"nodes":normalized,"edges":edges,
            "entry_node":normalized[0]["id"],"default_geometry":{"points":{k:[numeric_text(x) for x in v] for k,v in points.items()},
            "links":{k:list(v) for k,v in links.items()},"shapes":shapes},"host_verified":False,
            "limitations":["Independent right-side metric coordinates at declared defaults only",
                           "No runtime expressions, branches, targets, or Autodesk geometry certification"]}


def validate_model(model):
    """Validate under a fixed decimal context independent of the caller."""
    with localcontext() as ctx:
        ctx.prec=40
        return _validate_model(model)
