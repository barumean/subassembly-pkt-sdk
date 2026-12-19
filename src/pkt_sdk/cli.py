"""Command-line interface for static package operations."""
from dataclasses import asdict
import argparse
import json
import sys
from .analysis import analyze_pkt
from .graph import graph_pkt
from .registry import registry
from .model import load_model, validate_model
from .generator import generate_pkt
from .editor import plan_parameter, apply_parameter
from .package import PackageError, inspect_pkt, read_pkt, validate_pkt, write_pkt


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="pkt")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "validate", "roundtrip", "analyze", "graph", "plan-parameter", "set-parameter"):
        command = commands.add_parser(name)
        command.add_argument("input")
        if name in ("roundtrip", "set-parameter"):
            command.add_argument("--out", required=True)
        if name in ("plan-parameter", "set-parameter"):
            command.add_argument("name")
            command.add_argument("value")
            command.add_argument("--experimental", action="store_true")
        if name == "set-parameter":
            command.add_argument("--expected-sha256", required=True)
    commands.add_parser("registry")
    check = commands.add_parser("check-model")
    check.add_argument("input")
    generate = commands.add_parser("generate")
    generate.add_argument("input")
    generate.add_argument("--out", required=True)
    generate.add_argument("--experimental", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command in ("registry","check-model","generate"):
            if args.command=="registry":
                result=registry()
            elif args.command=="check-model":
                result=validate_model(load_model(args.input))
            else:
                doc,result=generate_pkt(load_model(args.input),experimental=args.experimental)
                result["output"]=args.out
                write_pkt(doc,args.out)
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return 0
        doc = read_pkt(args.input)
        if args.command == "inspect":
            result = inspect_pkt(doc)
        elif args.command == "validate":
            result = validate_pkt(doc)
        elif args.command == "analyze":
            result = analyze_pkt(doc)
        elif args.command == "graph":
            result = graph_pkt(doc)
        elif args.command in ("plan-parameter", "set-parameter"):
            plan = plan_parameter(doc, args.name, args.value, experimental=args.experimental)
            result = asdict(plan)
            result["host_verified"] = False
            if args.command == "set-parameter":
                if args.expected_sha256 != doc.sha256:
                    raise PackageError("EDIT-001", "expected source hash differs")
                edited = apply_parameter(doc, plan)
                result["output"] = args.out
                result["output_sha256"] = write_pkt(edited, args.out)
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
