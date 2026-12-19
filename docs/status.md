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
4. Verification: 20 local tests passed. 28 local reference files yielded 261 ATC parameter entries, 447 XAML declarations, 1,971 activity element occurrences, and 2,025 raw reference occurrences. One eligible numeric change per XAML-reference package (8/8) passed static re-read and unrelated member hash checks. These counts are occurrences, not unique kinds or successfully resolved references. Prior bootstrap GitHub Actions run passed; current commit CI pending at time of writing.
5. Remaining risk: no SAC/Civil 3D execution, no semantic expression evaluation, no target interpretation or reference graph resolution, no stable full IR. Exact version and lexical structure are necessary but not sufficient for compatibility. Editing remains experimental; all host tests are pending.

## Next milestones
- Expand parameter and CFG/profile inventory into typed IR; classify targets and resolve references.
- Expand round-trip regression coverage with 43-sample original corpus when available.
- Run PktForge/SAC/Civil 3D compatibility baseline on Windows.
- Expand patch cross-file checks and profile coverage only after host results.
- Implement activity registry for generation only after compatible host profile verification.

Do not mark the SDK as Autodesk-compatible until successful host results are recorded.
