# Subassembly PKT SDK

Independent Python tools for Autodesk Civil 3D Subassembly PKT packages. Not an official Autodesk SDK.

## Status: v0.1 development

Implemented: static ZIP inspection, XML safety checks, ATC execution-reference classification, file manifests and byte-identical round trips. No Autodesk execution, parameter editing, or generation yet. The package is never executed.

## Quick start

Python 3.11+; no runtime dependencies for the first milestone.

```sh
python -m pip install -e .
pkt inspect input.pkt
pkt validate input.pkt
pkt roundtrip input.pkt --out copy.pkt
python -m unittest discover -s tests -v
```

- [Integrated SDK specification (Korean)](docs/sdk-specification.md)
- [Development status](docs/status.md)
- [Agent instructions](AGENTS.md)

Third-party source, vendor binaries, and sample PKTs are not checked in. Use synthetic fixtures for public CI. A static pass is not evidence of SAC/Civil 3D compatibility.
