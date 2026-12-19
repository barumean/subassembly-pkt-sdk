# Manual Autodesk compatibility gate (W00)

Status: not run. This checklist is for the operator with licensed Windows installs of SAC and Civil 3D. Use only original or user-authorized test packages in isolated directories, never production drawings. Do not publish vendor binaries, third-party packages, or confidential inputs.

1. Record Civil 3D and SAC product versions/builds, units, OS, test case ID, original PKT SHA256 and SDK commit SHA.
2. Open the original in SAC; verify flowchart, parameter list/defaults, preview and save-as. If the original fails, the case is inconclusive for SDK compatibility.
3. Run `pkt analyze`, choose a supported input Double with matching ATC/XAML defaults, record plan and source hash. Use `pkt set-parameter --experimental` with a separate output and expected source SHA256. Record edited PKT SHA256.
4. Open edited PKT in SAC. Confirm parameter value, unchanged other parameters and flowchart, preview geometry and expected dimensions. Save-as to another path and reopen. Inspect any error or warning.
5. In a clean Civil 3D drawing, import original and edited PKTs separately, create assemblies and equivalent simple corridors, assign targets when necessary, rebuild, compare station/point/link/shape codes and relevant coordinates/dimensions. Confirm edited default takes effect; record any differences.
6. Mark each step pass/fail/not run/inconclusive; retain logs, screenshots, and measured results locally. Record source, output, and re-saved hashes. A successful static pass is not an Autodesk pass. A single host success does not establish compatibility across profiles or product versions.

Do not promote editing/generation to normal release features until the agreed representative L5/L6 cases pass for the selected host build and profile. See integrated specification §§10–13.
