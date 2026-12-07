"""Command line entry point."""
import argparse
import json
from pathlib import Path
import sys

from .package import build
from .render import ASPECTS
from .schema import load


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m carousel_studio")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("validate","render","package"):
        p = sub.add_parser(command)
        p.add_argument("--input", required=True, type=Path)
        p.add_argument("--assets-dir", type=Path)
        p.add_argument("--strict-style", action="store_true")
        if command != "validate":
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--aspect", choices=ASPECTS, default="portrait")
            p.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        options = {"assets_dir":args.assets_dir, "strict_style":args.strict_style}
        if args.command == "validate":
            board, _, warnings = load(args.input, **options)
            result = {"valid":True,"slug":board["slug"],"slides":len(board["slides"]),"warnings":warnings}
        else:
            result = build(args.input,args.out,aspect=args.aspect,dry_run=args.dry_run,
                           packaged=args.command == "package",**options)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(f"carousel-studio: {exc}",file=sys.stderr)
        return 1
    except Exception as exc:
        from playwright.sync_api import Error
        if not isinstance(exc,Error):
            raise
        print(f"carousel-studio: Chromium error: {exc}",file=sys.stderr)
        return 1
