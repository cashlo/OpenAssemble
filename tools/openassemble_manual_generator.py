#!/usr/bin/env python3
"""
OpenAssemble PoC manual generator.

Generates:
- Web manual (HTML)
- PDF manual

Input:
- OpenAssemble JSON (.json) only
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List

from openassemble_generator.pipeline import generate_manuals


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate OpenAssemble PoC web/PDF manuals from JSON.")
    parser.add_argument("--input", required=True, help="Path to .json OpenAssemble file.")
    parser.add_argument("--outdir", default="output", help="Output directory for generated manuals.")
    parser.add_argument(
        "--formats",
        nargs="+",
        choices=["web", "pdf"],
        default=["web", "pdf"],
        help="Output format(s). Default: web pdf",
    )
    parser.add_argument("--validate", action="store_true", help="Validate against JSON Schema before generating manuals.")
    parser.add_argument("--json-schema", help="Path to OpenAssemble JSON Schema file.")
    return parser.parse_args(argv)


def main(argv: List[str]) -> int:
    args = parse_args(argv)
    input_path = Path(args.input).resolve()
    output_dir = Path(args.outdir).resolve()
    schema_path = Path(args.json_schema).resolve() if args.json_schema else None

    try:
        result = generate_manuals(
            input_path=input_path,
            output_dir=output_dir,
            generate_web="web" in args.formats,
            generate_pdf="pdf" in args.formats,
            validate_schema=bool(args.validate),
            schema_path=schema_path,
        )
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if result.web_path:
        print(f"Web manual: {result.web_path}")
    if result.pdf_path:
        print(f"PDF manual: {result.pdf_path}")
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

