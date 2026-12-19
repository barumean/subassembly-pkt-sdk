# Development status

## Bootstrap: v0.1.0.dev0

1. Objective: establish a safe static reader and non-destructive round-trip baseline.
2. Implementation: ZIP size/path/ratio checks, CRC-by-read, XML parsing with DTD rejection, ATC Assembly reference classification, manifests, SHA256 and exact-copy writer.
3. Regression prevention: synthetic unittest fixtures (including invalid XML, path traversal, duplicate names and overwrite prevention).
4. Verification: Python 3.12.16, 10/10 unit tests passed locally. Private local inspection of 28 reference PKT files: 28 read, 8 XAML reference and 20 DLL reference; 2 package entries lacked Content_Types manifest and were flagged. All 28 also passed byte-identical round-trip comparison. No original PKTs were committed. CI and Autodesk host tests not yet run.
5. Remaining risk: static validity is preliminary; no XML schema, parameter interpretation or activity graph validation yet. File-system hard-link support required for atomic no-overwrite round trip. Hosts, old package variants, resource limits and malformed archive edge cases still need expanded tests. Parameter editing and PKT generation are not implemented.

## Next milestones
- Add full parameter and CFG/profile inspection with original source mapping.
- Expand round-trip regression coverage with 43-sample original corpus when available.
- Run PktForge/SAC/Civil 3D compatibility baseline on Windows.
- Implement patch planning, editing and cross-file checks.
- Implement activity registry for generation only after compatible host profile verification.

Do not mark the SDK as Autodesk-compatible until successful host results are recorded.
