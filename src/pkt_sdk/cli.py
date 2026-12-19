"""Command-line interface for static package operations."""
import argparse
import json
import sys
from .package import PackageError, inspect_pkt, read_pkt, validate_pkt, write_pkt


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="pkt")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "validate", "roundtrip"):
        command = commands.add_parser(name)
        command.add_argument("input")
        if name == "roundtrip":
            command.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        doc = read_pkt(args.input)
        if args.command == "inspect":
            result = inspect_pkt(doc)
        elif args.command == "validate":
            result = validate_pkt(doc)
        else:
            result = {"output": args.out, "sha256": write_pkt(doc, args.out), "host_verified": False}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 4 if args.command == "validate" and not result["valid_static"] else 0
    except PackageError as exc:
        print(json.dumps({"error": exc.code, "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 3
    except OSError as exc:
        print(json.dumps({"error": "IO-001", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
