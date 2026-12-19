# Development status

## Bootstrap: v0.1.0.dev0

1. Objective: establish a safe static reader and non-destructive round-trip baseline.
2. Implementation: ZIP size/path/ratio checks, CRC-by-read, XML parsing with DTD rejection, ATC Assembly reference classification, manifests, SHA256 and exact-copy writer.
3. Regression prevention: synthetic unittest fixtures (including invalid XML, path traversal, duplicate names and overwrite prevention).
4. Verification: Python 3.12.16, 10/10 unit tests passed locally. Private local inspection of 28 reference PKT files: 28 read, 8 XAML reference and 20 DLL reference; 2 package entries lacked Content_Types manifest and were flagged. All 28 also passed byte-identical round-trip comparison. No original PKTs were committed. CI and Autodesk host tests not yet run.
5. Remaining risk: static validity is preliminary; no XML schema, parameter interpretation or activity graph validation yet. File-system hard-link support required for atomic no-overwrite round trip. Hosts, old package variants, resource limits and malformed archive edge cases still need expanded tests. Parameter editing and PKT generation are not implemented.

## Static inventory and experimental patch

1. Objective: inspect parameters, profile fields and activity/reference occurrences; test a minimal synchronized default edit without relying on proprietary runtime.
2. Implementation: ATC Params and XAML members/source paths, CFG leaf fields, SAC activities and selected WF elements, raw reference occurrences, opt-in patch plan and two UTF-8 lexical replacements for matching numeric input Double defaults in one XAML-reference profile (13.7.145.0).
3. Regression prevention: revalidate source bytes, require exact plan/source hash, reject DLL/mixed/ambiguous/incompatible packages, reparse edited archive and verify unrelated member contents. Synthetic fixtures only in public CI.
4. Verification: 20 local tests passed. 28 local reference files yielded 261 ATC parameter entries, 447 XAML declarations, 1,971 activity element occurrences, and 2,025 raw reference occurrences. One eligible numeric change per XAML-reference package (8/8) passed static re-read and unrelated member hash checks. These counts are occurrences, not unique kinds or successfully resolved references. Prior bootstrap GitHub Actions run passed; this patch commit also passed GitHub Actions (run 50461259786).
5. Remaining risk: no SAC/Civil 3D execution, no semantic expression evaluation, no target interpretation or reference graph resolution, no stable full IR. Exact version and lexical structure are necessary but not sufficient for compatibility. Editing remains experimental; all host tests are pending.

## W21: Activity reference and workflow graph (static prototype)

1. Objective: move beyond XML inventory to explicit control edges and cautious geometry-reference candidates.
2. Implementation: per-member and per-Flowchart IDs, StartNode/Next/True/False/Default/cases, scoped element and attribute XAML references, membership separate from execution edges, Sequence order, recognized reachability and cycles. Literal Point/Link/Shape definitions and references, auto-links and bounded structural dominance/reachability evidence. New `graph` CLI/API.
3. Regression prevention: synthetic tests for inline/reference syntax, cycles, nested scopes, duplicates, conflicting slots, namespace spoofing, nulls, Switch, sequence order, branch joins, missing and ambiguous geometry candidates, DLL association and CLI. No external binaries or PKTs committed.
4. Verification: 31/31 local tests passed. 28 local PKTs (26 XAML members) yielded 58 Flowcharts, 528 flow nodes, 75 Sequences, 566 resolved control edges, 3 explicit terminal edges, and 528 resolved membership entries. All 58 charts passed the recognized-structure criterion, with two nodes not reached by recognized edges; none with a recognized cycle. 584 literal definitions and 721 geometry reference occurrences: 659 unique candidates, 53 multiple candidates, 9 no observed definition. Candidate status is not a host verdict. Graph commit CI passed (run 50462979364).
5. Remaining risk: graph structure does not prove runtime behavior. Expressions, complex/implicit geometry outputs, branch-dependent availability, genuine XAML namescopes, nested execution, typed switch equality and Autodesk import remain unverified. No graph edits or generation enabled. W21 remains partial.

## W30–W32: experimental linear generation

1. Objective: create a constrained model-to-PKT path while keeping the production host gate closed.
2. Implementation: profile registry, versioned linear JSON Schema and semantic validator, numeric input references, Point/Link/Shape builders, independent default geometry/topology checks, fresh GUIDs, seven XML members, and static post-generation cross-file audit. New `registry`, `check-model`, `generate --experimental` commands.
3. Regression prevention: strict inputs and limited codes/identifiers, no external XAML/metadata, no arbitrary expressions, no overwrite; tests for invalid numbers, duplicates, forward references, zero length, invalid/self-crossing ring, XML escaping, output gating and read-back including editor interoperability.
4. Verification: 42 local unit tests passed. JSON Schema validated locally against one positive and three negative fixtures. Generated synthetic rectangular layer (4 points, 4 links, 1 shape), 3.5 m by 0.2 m, independent area 0.70 m²; archive re-read and all four static audit checks passed. No generated binary or third-party assets committed. Current CI pending.
5. Remaining risk: no actual SAC/Civil 3D import or execution; unverified minimal XAML/preview metadata and profile behavior; no targets, expression evaluator, branches, left-side or full IR support. Default geometry check does not guarantee validity after input changes. Production generation stays gated by W00/L5/L6.

## Next milestones
- Expand the restricted linear generation model toward typed full IR; classify targets and expand branch dataflow.
- Expand round-trip regression coverage with 43-sample original corpus when available.
- Run PktForge/SAC/Civil 3D compatibility baseline on Windows.
- Expand patch cross-file checks and profile coverage only after host results.
- Run host baseline for the linear generator and adjust candidate profile before expanding supported activities.

Do not mark the SDK as Autodesk-compatible until successful host results are recorded.
