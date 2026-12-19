"""Experimental numeric-default patch for one observed XAML profile.

Edits only two numeric lexical spans. No XML tree reserialization, no DLL
editing, and no claims of Autodesk execution compatibility.
"""
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import copy
import io
import math
import re
from pathlib import PurePosixPath
from xml.parsers import expat
import zipfile
from .analysis import analyze_pkt, _load, X, WF
from .package import Document, PackageError, read_pkt_bytes

NUMBER = re.compile(rb"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")
ATTR = re.compile(rb"""\s+([^\s=<>/]+)\s*=\s*(["'])(.*?)\2""", re.S)
START = re.compile(rb"""<(?:[^<>"']|"[^"]*"|'[^']*')*>""")


@dataclass(frozen=True)
class Change:
    member: str
    start: int
    end: int
    before: str
    after: str


@dataclass(frozen=True)
class PatchPlan:
    source_sha256: str
    parameter: str
    value: str
    changes: tuple[Change, ...]
    experimental: bool = True


def _fail(message):
    raise PackageError("EDIT-001", message)


def _numeric(value):
    if not isinstance(value, str) or not value.isascii() or len(value) > 128 or not NUMBER.fullmatch(value.encode("ascii")):
        _fail("only finite numeric literals are supported")
    try:
        decimal = Decimal(value)
        floating = float(decimal)
        if not math.isfinite(floating) or (floating == 0 and decimal != 0):
            _fail("value outside the finite double range")
    except (InvalidOperation, OverflowError):
        _fail("invalid numeric literal")
    return decimal


def _utf8(data):
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError:
        _fail("only UTF-8 XML can be patched")
    if b"\x00" in data:
        _fail("unsupported XML encoding")
    declaration = re.match(rb'(?:\xef\xbb\xbf)?\s*<\?xml[^?]*\?>', data)
    encoding = re.search(rb'encoding\s*=\s*["\']([^"\']+)["\']', declaration.group() if declaration else b"")
    if encoding and encoding.group(1).lower() not in (b"utf-8", b"utf8"):
        _fail("only UTF-8 XML can be patched")


def _element_bounds(data, target):
    """Locate a lexical element from its parser-derived element-only path."""
    _utf8(data)
    p = expat.ParserCreate()
    paths, children, hit = [], [], []
    def start(name, attrs):
        path = () if not paths else paths[-1]+(children[-1],)
        if children:
            children[-1] += 1
        paths.append(path)
        children.append(0)
        if path == tuple(target):
            hit.append(p.CurrentByteIndex)
    def end(name):
        if paths[-1] == tuple(target):
            hit.append(p.CurrentByteIndex)
        paths.pop()
        children.pop()
    def deny(*args):
        _fail("DTD prohibited")
    p.StartElementHandler = start
    p.EndElementHandler = end
    p.StartDoctypeDeclHandler = deny
    p.ExternalEntityRefHandler = deny
    p.Parse(data, True)
    if len(hit) != 2:
        _fail("ambiguous XML location")
    tag = START.match(data, hit[0])
    if not tag:
        _fail("could not locate start tag")
    return tag, hit[1]


def _leaf_change(data, param, new):
    tag, end = _element_bounds(data, param["source"]["element_path"])
    raw = data[tag.end():end]
    old = raw.strip()
    if not NUMBER.fullmatch(old) or old.decode() != param["default"].strip():
        _fail("ATC default must be a simple numeric text node")
    start = tag.end() + len(raw) - len(raw.lstrip())
    return Change(param["source"]["member"], start, start+len(old), old.decode(), new)


def _attr_change(data, declaration, new):
    tag, _ = _element_bounds(data, ())
    key = declaration["default_attribute"]
    # The observed root property is attached to the generated class namespace.
    if not key or not key.startswith("{clr-namespace:}"):
        _fail("unsupported XAML default attribute namespace")
    raw_local = key.split("}",1)[1].encode()
    matches = [m for m in ATTR.finditer(tag.group()) if m.group(1).split(b":")[-1] == raw_local]
    if len(matches) != 1:
        _fail("ambiguous XAML default attribute")
    m = matches[0]
    raw = m.group(3)
    if not NUMBER.fullmatch(raw) or raw.decode() != declaration["default"]:
        _fail("XAML default must be a simple numeric attribute")
    return Change(declaration["source"]["member"], tag.start()+m.start(3), tag.start()+m.end(3), raw.decode(), new)


def plan_parameter(doc: Document, name: str, value: str, *, experimental=False) -> PatchPlan:
    if not experimental:
        _fail("experimental=True required; Autodesk compatibility unverified")
    _numeric(value)
    doc = read_pkt_bytes(doc.original)
    if doc.package_mode != "xaml" or doc.diagnostics or len(doc.references) != 1:
        _fail("only single-tool, structurally valid XAML-reference packages are supported")
    report = analyze_pkt(doc)
    versions = [f["value"] for p in report["profiles"] for f in p["fields"] if f["name"] == "VersionNumber"]
    if versions != ["13.7.145.0"]:
        _fail("only observed SAC 13.7.145.0 candidate profile is supported")
    atc, ref = doc.references[0]
    xaml = str(PurePosixPath(atc).parent / ref)
    params = [p for p in report["atc_parameters"] if p["name"] == name]
    declarations = [d for d in report["xaml_declarations"] if d["name"] == name]
    if len(params) != 1 or len(declarations) != 1:
        _fail("parameter not found or ambiguous")
    param, decl = params[0], declarations[0]
    if (param["source"]["member"] != atc or decl["source"]["member"] != xaml
            or param["assembly"] != [ref] or param["attributes"].get("DataType") != "double"
            or param["attributes"].get("TypeInfo") != "16" or param["has_children"]
            or decl["type"] != "InArgument(x:Double)" or decl["type_x_namespace"] != X[1:-1]
            or decl["root_type"] != WF+"Activity" or param["default"] is None or decl["default"] is None):
        _fail("only matching input Double numeric defaults are supported")
    if _numeric(param["default"].strip()) != _numeric(decl["default"]):
        _fail("ATC/XAML defaults disagree")
    data = _load(doc)
    changes = (_leaf_change(data[atc], param, value), _attr_change(data[xaml], decl, value))
    return PatchPlan(doc.sha256, name, value, changes)


def apply_parameter(doc: Document, plan: PatchPlan) -> Document:
    # Rebuild the plan from the actual bytes; callers cannot inject raw spans.
    doc = read_pkt_bytes(doc.original)
    expected = plan_parameter(doc, plan.parameter, plan.value, experimental=plan.experimental)
    if expected != plan:
        _fail("source hash or patch plan changed")
    if all(c.before == c.after for c in plan.changes):
        return doc
    replacements = {c.member: c for c in plan.changes}
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(doc.original)) as src, zipfile.ZipFile(buffer, "w") as dst:
        dst.comment = src.comment
        for info in src.infolist():
            raw = src.read(info)
            if info.filename in replacements:
                c = replacements[info.filename]
                if raw[c.start:c.end] != c.before.encode():
                    _fail("source span changed")
                raw = raw[:c.start]+c.after.encode()+raw[c.end:]
            dst.writestr(copy.copy(info), raw)
    edited = read_pkt_bytes(buffer.getvalue())
    if edited.diagnostics or edited.package_mode != "xaml" or edited.references != doc.references:
        _fail("edited package failed static checks")
    # Re-inspect, verifying that both new defaults are present and numeric-equivalent.
    check = plan_parameter(edited, plan.parameter, plan.value, experimental=True)
    if any(c.before != plan.value for c in check.changes):
        _fail("post-edit defaults mismatch")
    before = {m.name:m.sha256 for m in doc.members}
    after = {m.name:m.sha256 for m in edited.members}
    if list(before) != list(after) or any(after[k]!=v for k,v in before.items() if k not in replacements):
        _fail("unrelated package member changed")
    return edited
