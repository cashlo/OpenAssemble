from __future__ import annotations

from pathlib import Path
from typing import Optional

from .io_utils import load_openassemble_json, validate_openassemble_json_schema
from .manuals import build_web_manual_html, generate_pdf_manual
from .render_pyvista import render_step_images
from .types import GenerationResult


def generate_manuals(
    input_path: Path,
    output_dir: Path,
    generate_web: bool,
    generate_pdf: bool,
    validate_schema: bool,
    schema_path: Optional[Path],
) -> GenerationResult:
    doc = load_openassemble_json(input_path)
    if doc.get("standard") != "OpenAssemble":
        raise ValueError("Input file is not an OpenAssemble package (standard != OpenAssemble).")

    if validate_schema:
        if not schema_path:
            raise ValueError("--validate requires --json-schema for JSON schema validation.")
        validate_openassemble_json_schema(doc, schema_path)

    output_dir.mkdir(parents=True, exist_ok=True)
    step_images = render_step_images(doc, input_path, output_dir)
    result = GenerationResult()

    base_name = input_path.stem.replace(".openassemble", "")
    if generate_web:
        html_out = output_dir / f"{base_name}.manual.html"
        html_out.write_text(build_web_manual_html(doc, step_images), encoding="utf-8")
        result.web_path = html_out

    if generate_pdf:
        pdf_out = output_dir / f"{base_name}.manual.pdf"
        generate_pdf_manual(doc, pdf_out, step_images)
        result.pdf_path = pdf_out

    return result

