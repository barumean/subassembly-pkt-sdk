"""Read-only PKT package layer. No filesystem extraction or XAML execution."""
from __future__ import annotations

import hashlib
import io
import os
import re
import stat
import tempfile
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from xml.parsers import expat


class PackageError(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class Limits:
    archive: int = 100 * 1024**2
    total: int = 256 * 1024**2
    members: int = 1000
    xml: int = 32 * 1024**2
    ratio: int = 100
    depth: int = 256


@dataclass(frozen=True)
class Member:
    name: str
    size: int
    compressed_size: int
    sha256: str


@dataclass(frozen=True)
class Document:
    original: bytes
    sha256: str
    members: tuple[Member, ...]
    package_mode: str
    references: tuple[tuple[str, str], ...]
    diagnostics: tuple[str, ...]


_XML = {".xml", ".atc", ".xaml", ".cfg", ".emd", ".pvd", ".cdmd"}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _member_name(info: zipfile.ZipInfo) -> str:
    name = info.orig_filename
    clean = name.rstrip("/")
    if (not clean or "\x00" in name or "\\" in name or name.startswith("/")
            or ":" in clean or any(x in {"", ".", ".."} for x in clean.split("/"))):
        raise PackageError("PKG-002", f"unsafe member path: {name!r}")
    if stat.S_ISLNK(info.external_attr >> 16):
        raise PackageError("PKG-002", f"symbolic link: {name!r}")
    return clean


def _parse_xml(data: bytes, member: str, limit: Limits) -> list[str]:
    if len(data) > limit.xml:
        raise PackageError("PKG-002", f"XML size limit: {member}")
    parser = expat.ParserCreate(namespace_separator="|")
    depth = 0
    refs: list[str] = []

    def start(name, attrs):
        nonlocal depth
        depth += 1
        if depth > limit.depth:
            raise PackageError("XML-001", f"XML depth limit: {member}")
        if (PurePosixPath(member).suffix.lower() == ".atc"
                and name.rsplit("|", 1)[-1] == "DotNetClass"):
            refs.append(attrs.get("Assembly", "").strip())

    def end(_):
        nonlocal depth
        depth -= 1

    def forbidden(*_):
        raise PackageError("XML-001", f"DTD/entities forbidden: {member}")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.StartDoctypeDeclHandler = forbidden
    parser.EntityDeclHandler = forbidden
    parser.ExternalEntityRefHandler = forbidden
    try:
        parser.Parse(data, True)
    except expat.ExpatError as exc:
        raise PackageError("XML-001", f"{member}: {exc}") from exc
    return refs


def read_pkt(path: str | Path, *, limits: Limits = Limits()) -> Document:
    """Safely read and classify an archive, preserving the original ZIP bytes."""
    with Path(path).open("rb") as stream:
        original = stream.read(limits.archive + 1)
    return read_pkt_bytes(original, limits=limits)


def read_pkt_bytes(original: bytes, *, limits: Limits = Limits()) -> Document:
    """Validate a bounded ZIP byte string without extracting it."""
    if len(original) > limits.archive:
        raise PackageError("PKG-002", "archive size limit")
    members: list[Member] = []
    refs: list[tuple[str, str]] = []
    files: set[str] = set()
    seen: set[str] = set()
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(original)) as archive:
            infos = archive.infolist()
            if len(infos) > limits.members:
                raise PackageError("PKG-002", "member count limit")
            for info in infos:
                name = _member_name(info)
                key = name.casefold()
                if key in seen:
                    raise PackageError("PKG-002", f"duplicate member: {name}")
                seen.add(key)
                if info.flag_bits & 1:
                    raise PackageError("PKG-002", f"encrypted member: {name}")
                if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise PackageError("PKG-002", f"unsupported compression: {name}")
                total += info.file_size
                if total > limits.total:
                    raise PackageError("PKG-002", "uncompressed size limit")
                if info.file_size > limits.ratio * max(1, info.compress_size):
                    raise PackageError("PKG-002", f"compression ratio limit: {name}")
                if info.is_dir():
                    if info.file_size != 0:
                        raise PackageError("PKG-002", f"non-empty directory entry: {name}")
                    continue
                files.add(name)
                is_xml = PurePosixPath(name).suffix.lower() in _XML
                if is_xml and info.file_size > limits.xml:
                    raise PackageError("PKG-002", f"XML size limit: {name}")
                with archive.open(info) as entry:
                    data = entry.read(info.file_size + 1)
                    if len(data) != info.file_size or entry.read(1):
                        raise PackageError("PKG-001", f"member size mismatch: {name}")
                members.append(Member(name, len(data), info.compress_size, _sha(data)))
                if is_xml:
                    refs.extend((name, ref) for ref in _parse_xml(data, name, limits))
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as exc:
        raise PackageError("PKG-001", f"invalid ZIP: {exc}") from exc

    diagnostics: list[str] = []
    modes: set[str] = set()
    for source, ref in refs:
        ref_path = PurePosixPath(ref)
        candidate = str(PurePosixPath(source).parent / ref_path)
        if (not ref or ref_path.is_absolute() or "\\" in ref or ":" in ref
                or ".." in ref_path.parts or candidate not in files):
            diagnostics.append(f"PKG-003: unresolved Assembly reference in {source}: {ref!r}")
            modes.add("unknown")
        elif ref_path.suffix.lower() == ".xaml":
            modes.add("xaml")
        elif ref_path.suffix.lower() == ".dll":
            modes.add("dll")
        else:
            modes.add("unknown")
            diagnostics.append(f"PKG-003: unsupported Assembly reference: {ref!r}")
    if not refs:
        diagnostics.append("PKG-003: no ATC Assembly reference found")
    if "[Content_Types].xml" not in files:
        diagnostics.append("PKG-003: Content_Types manifest missing")
    mode = "unknown" if not modes or "unknown" in modes else ("mixed" if len(modes) > 1 else next(iter(modes)))
    if mode == "mixed":
        diagnostics.append("PKG-003: mixed execution modes are inspection-only")
    return Document(original, _sha(original), tuple(members), mode, tuple(refs), tuple(diagnostics))


def inspect_pkt(doc: Document) -> dict:
    return {"sha256": doc.sha256, "package_mode": doc.package_mode,
            "members": [asdict(x) for x in doc.members],
            "references": [{"member": m, "assembly": a} for m, a in doc.references],
            "diagnostics": list(doc.diagnostics), "host_verified": False}


def validate_pkt(doc: Document) -> dict:
    """Preliminary package/XML checks only, not Autodesk runtime validation."""
    return {"checks": {"zip_xml": "pass", "assembly_reference": "fail" if doc.diagnostics else "pass",
                       "autodesk_host": "not_run"},
            "valid_static": not doc.diagnostics, "host_verified": False,
            "diagnostics": list(doc.diagnostics)}


def write_pkt(doc: Document, path: str | Path) -> str:
    """Write an exact byte-for-byte copy, never overwriting an existing target."""
    destination = Path(path)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if _sha(doc.original) != doc.sha256:
        raise PackageError("IO-001", "original hash mismatch")
    fd, temporary = tempfile.mkstemp(prefix=".pkt-", dir=destination.parent)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(doc.original)
            out.flush()
            os.fsync(out.fileno())
        # Hard link is atomic and fails if the destination appears concurrently.
        # No fallback to an overwriting rename on unsupported filesystems.
        os.link(temporary, destination)
    finally:
        os.unlink(temporary)
    return doc.sha256
