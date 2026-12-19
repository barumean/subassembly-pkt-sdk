# Static activity graph contract (experimental, W21)

Python: `graph_pkt(read_pkt("input.pkt"))`. CLI: `pkt graph input.pkt`.
Output is JSON, schema version `0.1-graph-observation`; not a stable IR or a validity certificate.

## Control structure

Each XAML member is independent. IDs are element-only XML paths within the member;
they are deterministic for identical XML, not persistent IDs across edits.
Each Flowchart indexes locally observed FlowStep, FlowDecision and FlowSwitch
nodes by x:Name. Nested Flowcharts receive separate candidate scopes. The
actual XAML namescope implementation is not executed.

- `edges`: StartNode, Next, True, False, Default and direct case children with x:Key.
  Inline nodes, textual x:Reference elements and namespace-checked reference
  attributes are recognized. Null is terminal. Absent optional slots have no
  declared successor. Expression text is retained, not evaluated.
- `membership`: direct chart children/references; never execution edges.
- `sequences`: direct child order, separate from flowchart control edges.
- Status is resolved, terminal, unresolved, ambiguous or unsupported.
  Conflicting slots, duplicate names and unsupported representations are
  reported; an empty chart with explicit terminal start is accepted.
- Reachability and cycle flags refer only to recognized edges, and
  `complete_recognized_structure` is a check of this limited representation,
  not Autodesk schema or execution validity. Unreached nodes are observations.

## Geometry references

Recognized literal P/AP/L/AL/S numeric identifiers are indexed by member and
raw Geometry attribute. Candidate producers include direct Point, Link, Shape,
auxiliary, curve, intersection and selected mark-point fields, plus explicit
auto-links. Consumers include the observed literal point endpoint/base fields,
SetMarkPoint's point, and comma-separated CreateShape Links.
No inference about implicit objects or geometry expressions is made.

- `unique_candidate`: exactly one observed name match.
- `multiple_candidates`: more than one; never automatically selected.
- `no_observed_definition`: no supported matching declaration, not necessarily an error.
- `unsupported`: expression, unknown identifier form or missing Geometry field.
- Order evidence includes preceding direct children of one Sequence and
  structural step dominance/reachability in a fully recognized bounded
  Flowchart (up to 256 reached nodes). Branch availability is **not** proven:
  a dominating step need not actually produce the named object.
- Candidate lists cap at 32 with total count retained. XAML graph analysis
  caps members at 100,000 element occurrences per XAML, and a Links literal
  list at 1,024 entries. Limit violations raise GRAPH-001.

DLL-associated XAML is not asserted to be the executable logic. No execution,
editing, shape closure test, VB evaluation, generator or host certification.
