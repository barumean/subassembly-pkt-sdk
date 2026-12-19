# Experimental linear PKT generator (W30–W32 prototype)

**Not host-certified.** No Autodesk runtime was used. The ordinary generation
gate remains disabled. The candidate CFG uses the observed SAC 13.7.145.0 /
ForVail compatibility marker; this is not a statement that Autodesk produced
the file. Do not import into production drawings.

## Run

```sh
python -m pip install -e .
pkt registry
pkt check-model examples/linear-rectangle.json
pkt generate examples/linear-rectangle.json --experimental --out trial.pkt
pkt validate trial.pkt
pkt graph trial.pkt
```

Use an isolated, writable test directory. Existing output cannot be overwritten.
A new random package GUID and category/tool identifiers are allocated each time;
outputs therefore are not byte-reproducible. Python:
`doc, report = generate_pkt(load_model(path), experimental=True)`, then
`write_pkt(doc, output)`. The generator accepts the model, not executable
XAML or third-party template fragments.

## Input contract

See [linear-model.schema.json](../schemas/linear-model.schema.json) and
[linear-rectangle.json](../examples/linear-rectangle.json).
`0.1-linear` is a restricted generation input, not the general IR promised
in the integrated specification. Activity order is the array order; data/control
edges and outputs are derived, not supplied. The validation report's version is
`0.1-linear-report`; numeric report values are decimal strings for exactness,
not directly the input JSON. The runtime validator is authoritative for
semantic checks; JSON Schema checks only structural constraints.

- Metric right-side default, one initial zero-offset origin, literal dx/dy or a
  reference to a declared input double. Parameter names are restricted and
  common reserved VB/system names rejected. No caller-supplied expressions.
- Only CreatePoint with DeltaXAndDeltaY, CreateLink, CreateShape. Each object
  is defined once and all geometry references must precede the consumer.
- At defaults: reject zero-length links, repeated vertices/coordinates,
  noncontiguous shape boundaries, zero-area or self-intersecting rings
  (including overlapping adjacent edges). Shape links are ordered, may be
  traversed in either direction without reversing the serialized link itself.
- Shapes are simple straight-edged rings, no holes. Up to 256 nodes, 64
  parameters, 128 links per shape, 32 codes per activity. Numeric literals
  are finite, absolute value <= 1,000,000 with max six decimal places.
- Independent Decimal geometry checks default inputs only; changing parameters
  can make an otherwise accepted model invalid. The experimental editor does
  not itself perform these geometry checks.
- Parameter references emit a fixed bracketed identifier, not arbitrary VB
  syntax. Side is a fixed right default catalog enum; left-side behavior
  is not certified.

## Generated members and checks

The code constructs independent XML using observed element/attribute names:
shared GUID filenames for ATC/XAML/CFG/CDMD/EMD/PVD and Content_Types.
ATC includes catalog identity, stock-tool type identifier and numeric defaults;
XAML includes matching declarations, a single Flowchart/FlowStep/Sequence,
system argument declarations, Point/Link/Shape fields, codes and shape
component list. CDMD and EMD have empty data lists; PVD has empty preview
cross-slope and cant lists, whose host acceptance is untested. No third-party
PKT, binary, help/image assets, or copied template is emitted.

Generation re-reads the archive with the static reader, audits the member set,
ATC XAML assembly reference, CFG profile, both default declarations, recognized
control graph, geometry candidate ordering and selected activity fields.
Passing these checks is not equivalent to importing the PKT, computing geometry
or saving in Autodesk.

## Next validation gate

Follow [host-test-protocol.md](host-test-protocol.md): test the synthetic
rectangle and a simple link in SAC and Civil 3D; verify visible inputs, workflow,
preview, import, corridor rebuild, measured dimensions and codes. Record actual
build and hashes. If minimal auxiliary metadata or XAML settings fail, amend the
profile from controlled host experiments. No general generation activation
until representative host tests pass.
