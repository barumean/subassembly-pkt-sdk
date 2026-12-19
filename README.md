# Subassembly PKT SDK

Independent Python tools for Autodesk Civil 3D Subassembly PKT packages. Not an official Autodesk SDK.

## Status: v0.1 development

Implemented: static ZIP inspection, XML safety checks, ATC execution-reference classification, file manifests and byte-identical round trips. ATC/XAML/CFG metadata analysis, static workflow/geometry-reference graphs, and experimental numeric input-default patching are available. No Autodesk execution, production editing, or generation yet. The package is never executed.

## Quick start

Python 3.11+; no runtime dependencies for the first milestone.

```sh
python -m pip install -e .
pkt inspect input.pkt
pkt validate input.pkt
pkt analyze input.pkt
pkt graph input.pkt
pkt roundtrip input.pkt --out copy.pkt
python -m unittest discover -s tests -v
```

## Static activity graph

`pkt graph input.pkt` reports recognized Flowchart edges, scoped XAML references,
Sequence child order, and candidate Point/Link/Shape dependencies. A unique
candidate is not a runtime binding. No XAML or expressions are executed.
See [graph contract and limits](docs/activity-graph.md).

## Experimental parameter patch (test copies only)

`pkt analyze` lists declarations and source paths; it does not interpret expressions or resolve the execution graph. For the observed SAC profile 13.7.145.0, a matching literal Double input default may be changed in both ATC and XAML. Use an isolated test directory, inspect the plan, and substitute the plan's source hash in the second command.

```sh
pkt plan-parameter input.pkt Width 4.25 --experimental
pkt set-parameter input.pkt Width 4.25 --experimental --expected-sha256 SOURCE_HASH --out test-copy.pkt
```

The original and unrelated member bytes remain intact; archive compression metadata may change. DLL mode, conflicting values, unsupported types/versions, and default overwrite are blocked. Autodesk compatibility remains unverified. See [host test protocol](docs/host-test-protocol.md).

- [Integrated SDK specification (Korean)](docs/sdk-specification.md)
- [Development status](docs/status.md)
- [Agent instructions](AGENTS.md)

Third-party source, vendor binaries, and sample PKTs are not checked in. Use synthetic fixtures for public CI. A static pass is not evidence of SAC/Civil 3D compatibility.
