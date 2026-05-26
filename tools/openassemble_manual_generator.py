#!/usr/bin/env python3
"""
OpenAssemble manual generator.

Generates:
- Web manual (HTML)
- PDF manual

Input:
- OpenAssemble JSON (.json)
- OpenAssemble XML (.xml)
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any, Dict, List, Optional
from xml.etree import ElementTree as ET


@dataclass
class GenerationResult:
    web_path: Optional[Path] = None
    pdf_path: Optional[Path] = None


def _parse_csv_numbers(text: Optional[str]) -> Optional[List[float]]:
    if not text:
        return None
    values = [v.strip() for v in text.split(",") if v.strip()]
    if not values:
        return None
    return [float(v) for v in values]


def _parse_csv_strings(text: Optional[str]) -> List[str]:
    if not text:
        return []
    return [v.strip() for v in text.split(",") if v.strip()]


def load_openassemble_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def load_openassemble_xml(path: Path) -> Dict[str, Any]:
    tree = ET.parse(path)
    root = tree.getroot()
    if root.tag != "OpenAssemble":
        raise ValueError("Root element must be <OpenAssemble> for XML input.")

    doc: Dict[str, Any] = {
        "standard": root.attrib.get("standard", "OpenAssemble"),
        "version": root.attrib.get("version", "1.0.0"),
        "units": root.attrib.get("units", "mm"),
        "metadata": {},
        "frames": [],
        "parts": [],
        "tools": [],
        "steps": [],
    }

    metadata_el = root.find("metadata")
    if metadata_el is not None:
        doc["metadata"] = dict(metadata_el.attrib)

    frames_el = root.find("frames")
    if frames_el is not None:
        for frame_el in frames_el.findall("frame"):
            frame: Dict[str, Any] = {"id": frame_el.attrib["id"]}
            if "parent" in frame_el.attrib:
                frame["parent"] = frame_el.attrib["parent"]
            transform = _parse_csv_numbers(frame_el.attrib.get("transform"))
            if transform:
                frame["transform"] = transform
            doc["frames"].append(frame)

    parts_el = root.find("parts")
    if parts_el is None:
        raise ValueError("XML input is missing required <parts> block.")

    for part_el in parts_el.findall("part"):
        part: Dict[str, Any] = {
            "id": part_el.attrib["id"],
            "name": part_el.attrib["name"],
        }
        for key in ("description", "material", "color"):
            if key in part_el.attrib:
                part[key] = part_el.attrib[key]
        if "quantity" in part_el.attrib:
            part["quantity"] = int(part_el.attrib["quantity"])
        if "mass_g" in part_el.attrib:
            part["mass_g"] = float(part_el.attrib["mass_g"])

        mesh_el = part_el.find("mesh")
        if mesh_el is not None:
            mesh: Dict[str, Any] = {"uri": mesh_el.attrib["uri"]}
            if "format" in mesh_el.attrib:
                mesh["format"] = mesh_el.attrib["format"]
            scale = _parse_csv_numbers(mesh_el.attrib.get("scale"))
            if scale:
                mesh["scale"] = scale
            part["mesh"] = mesh

        source_el = part_el.find("source")
        if source_el is not None:
            part["source"] = dict(source_el.attrib)

        doc["parts"].append(part)

    tools_el = root.find("tools")
    if tools_el is not None:
        for tool_el in tools_el.findall("tool"):
            tool: Dict[str, Any] = {
                "id": tool_el.attrib["id"],
                "name": tool_el.attrib["name"],
            }
            if "description" in tool_el.attrib:
                tool["description"] = tool_el.attrib["description"]
            doc["tools"].append(tool)

    steps_el = root.find("steps")
    if steps_el is None:
        raise ValueError("XML input is missing required <steps> block.")

    for step_el in steps_el.findall("step"):
        step: Dict[str, Any] = {
            "id": step_el.attrib["id"],
            "sequence": int(step_el.attrib["sequence"]),
            "title": step_el.attrib["title"],
            "actions": [],
        }
        for key in ("description",):
            if key in step_el.attrib:
                step[key] = step_el.attrib[key]
        if "partsUsed" in step_el.attrib:
            step["partsUsed"] = _parse_csv_strings(step_el.attrib["partsUsed"])
        if "toolsRequired" in step_el.attrib:
            step["toolsRequired"] = _parse_csv_strings(step_el.attrib["toolsRequired"])
        if "estimatedTimeSec" in step_el.attrib:
            step["estimatedTimeSec"] = int(step_el.attrib["estimatedTimeSec"])

        actions_el = step_el.find("actions")
        if actions_el is None:
            raise ValueError(f"Step {step['id']} is missing <actions>.")
        for action_el in actions_el.findall("action"):
            action: Dict[str, Any] = {"type": action_el.attrib["type"]}
            for key in ("targetPartId", "targetFrame"):
                if key in action_el.attrib:
                    action[key] = action_el.attrib[key]
            if "position" in action_el.attrib or "orientationRPY" in action_el.attrib:
                pose: Dict[str, Any] = {}
                pos = _parse_csv_numbers(action_el.attrib.get("position"))
                ori = _parse_csv_numbers(action_el.attrib.get("orientationRPY"))
                if pos:
                    pose["position"] = pos
                if ori:
                    pose["orientationRPY"] = ori
                if pose:
                    action["pose"] = pose
            if "forceN" in action_el.attrib:
                action["forceN"] = float(action_el.attrib["forceN"])
            if "torqueNm" in action_el.attrib:
                action["torqueNm"] = float(action_el.attrib["torqueNm"])
            if "durationSec" in action_el.attrib:
                action["durationSec"] = float(action_el.attrib["durationSec"])

            params_el = action_el.find("parameters")
            if params_el is not None:
                params: Dict[str, str] = {}
                for p in params_el.findall("param"):
                    params[p.attrib["key"]] = p.attrib["value"]
                action["parameters"] = params
            step["actions"].append(action)

        def parse_string_list(el_name: str) -> List[str]:
            block = step_el.find(el_name)
            if block is None:
                return []
            return [item_el.text.strip() for item_el in block.findall("item") if item_el.text and item_el.text.strip()]

        safety = parse_string_list("safety")
        if safety:
            step["safety"] = safety
        checks = parse_string_list("qualityChecks")
        if checks:
            step["qualityChecks"] = checks

        doc["steps"].append(step)

    return doc


def load_openassemble(path: Path) -> Dict[str, Any]:
    suffix = path.suffix.lower()
    if suffix == ".json":
        return load_openassemble_json(path)
    if suffix == ".xml":
        return load_openassemble_xml(path)
    raise ValueError("Input must be a .json or .xml file.")


def validate_openassemble_json_schema(doc: Dict[str, Any], schema_path: Path) -> None:
    try:
        import jsonschema
    except ImportError as exc:
        raise RuntimeError("jsonschema is not installed. Run: pip install jsonschema") from exc

    with schema_path.open("r", encoding="utf-8") as f:
        schema = json.load(f)
    jsonschema.validate(instance=doc, schema=schema)


def _fmt_action(action: Dict[str, Any]) -> str:
    parts = [f"type={action.get('type', 'unknown')}"]
    if "targetPartId" in action:
        parts.append(f"part={action['targetPartId']}")
    if "targetFrame" in action:
        parts.append(f"frame={action['targetFrame']}")
    if "torqueNm" in action:
        parts.append(f"torque={action['torqueNm']}Nm")
    if "forceN" in action:
        parts.append(f"force={action['forceN']}N")
    if "durationSec" in action:
        parts.append(f"duration={action['durationSec']}s")
    return ", ".join(parts)


def build_web_manual_html(doc: Dict[str, Any]) -> str:
    metadata = doc.get("metadata", {})
    title = metadata.get("title", "OpenAssemble Manual")
    description = metadata.get("description", "")
    generated_at = datetime.now(timezone.utc).isoformat()

    parts_rows = []
    for p in doc.get("parts", []):
        mesh = p.get("mesh", {})
        parts_rows.append(
            "<tr>"
            f"<td>{escape(str(p.get('id', '')))}</td>"
            f"<td>{escape(str(p.get('name', '')))}</td>"
            f"<td>{escape(str(p.get('quantity', 1)))}</td>"
            f"<td>{escape(str(mesh.get('uri', '-')))}</td>"
            f"<td>{escape(str(mesh.get('format', '-')))}</td>"
            "</tr>"
        )
    if not parts_rows:
        parts_rows.append("<tr><td colspan='5'>No parts defined</td></tr>")

    steps_blocks = []
    steps = sorted(doc.get("steps", []), key=lambda s: int(s.get("sequence", 0)))
    for s in steps:
        actions = s.get("actions", [])
        action_items = "".join(f"<li>{escape(_fmt_action(a))}</li>" for a in actions) or "<li>No actions</li>"
        safety_items = "".join(f"<li>{escape(v)}</li>" for v in s.get("safety", []))
        checks_items = "".join(f"<li>{escape(v)}</li>" for v in s.get("qualityChecks", []))
        parts_used = ", ".join(s.get("partsUsed", [])) or "-"
        tools_req = ", ".join(s.get("toolsRequired", [])) or "-"
        est = s.get("estimatedTimeSec", "-")

        steps_blocks.append(
            "<article class='step'>"
            f"<h3>Step {escape(str(s.get('sequence', '?')))} - {escape(str(s.get('title', '')))}</h3>"
            f"<p>{escape(str(s.get('description', '')))}</p>"
            "<div class='meta'>"
            f"<span><strong>Parts:</strong> {escape(parts_used)}</span>"
            f"<span><strong>Tools:</strong> {escape(tools_req)}</span>"
            f"<span><strong>Est. Time:</strong> {escape(str(est))} sec</span>"
            "</div>"
            "<h4>Actions</h4>"
            f"<ol>{action_items}</ol>"
            + ("<h4>Safety</h4><ul>" + safety_items + "</ul>" if safety_items else "")
            + ("<h4>Quality Checks</h4><ul>" + checks_items + "</ul>" if checks_items else "")
            + "</article>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{escape(title)}</title>
  <style>
    :root {{
      --bg: #f4f1e8;
      --panel: #fffdf8;
      --ink: #12213a;
      --accent: #c04a2f;
      --line: #d9cfbf;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", Tahoma, Geneva, Verdana, sans-serif;
      color: var(--ink);
      background:
        radial-gradient(circle at 10% 10%, #eadfc8 0%, transparent 45%),
        radial-gradient(circle at 90% 20%, #d9e6f2 0%, transparent 35%),
        var(--bg);
      line-height: 1.5;
    }}
    .wrap {{
      max-width: 1000px;
      margin: 0 auto;
      padding: 2rem 1rem 4rem;
    }}
    header {{
      background: var(--panel);
      border: 2px solid var(--line);
      border-radius: 16px;
      padding: 1.2rem 1.4rem;
      box-shadow: 0 8px 26px rgba(0, 0, 0, 0.08);
    }}
    h1 {{
      margin: 0;
      font-size: 1.8rem;
      letter-spacing: 0.3px;
    }}
    .subtitle {{ margin-top: 0.4rem; opacity: 0.85; }}
    section {{
      margin-top: 1rem;
      background: var(--panel);
      border: 2px solid var(--line);
      border-radius: 16px;
      padding: 1rem 1.2rem;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin-top: 0.6rem;
    }}
    th, td {{
      border-bottom: 1px solid var(--line);
      text-align: left;
      padding: 0.5rem;
      vertical-align: top;
      font-size: 0.95rem;
    }}
    th {{
      color: var(--accent);
      font-weight: 700;
    }}
    .step {{
      border: 1px solid var(--line);
      border-radius: 12px;
      margin-top: 0.8rem;
      padding: 0.8rem;
      background: #fff;
    }}
    .step h3 {{ margin: 0; }}
    .step h4 {{ margin: 0.6rem 0 0.2rem; color: var(--accent); }}
    .meta {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.8rem;
      font-size: 0.9rem;
    }}
    .generated {{
      margin-top: 1rem;
      font-size: 0.8rem;
      opacity: 0.7;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>{escape(title)}</h1>
      <div class="subtitle">{escape(description)}</div>
    </header>
    <section>
      <h2>Parts List</h2>
      <table>
        <thead>
          <tr><th>ID</th><th>Name</th><th>Qty</th><th>Mesh URI</th><th>Format</th></tr>
        </thead>
        <tbody>
          {"".join(parts_rows)}
        </tbody>
      </table>
    </section>
    <section>
      <h2>Assembly Steps</h2>
      {"".join(steps_blocks)}
    </section>
    <div class="generated">Generated at {escape(generated_at)} UTC by OpenAssemble Manual Generator</div>
  </div>
</body>
</html>
"""


def generate_pdf_manual(doc: Dict[str, Any], out_path: Path) -> None:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise RuntimeError("reportlab is not installed. Run: pip install reportlab") from exc

    styles = getSampleStyleSheet()
    story = []
    metadata = doc.get("metadata", {})
    title = metadata.get("title", "OpenAssemble Manual")
    desc = metadata.get("description", "")

    story.append(Paragraph(title, styles["Title"]))
    if desc:
        story.append(Paragraph(desc, styles["BodyText"]))
    story.append(Spacer(1, 12))
    story.append(Paragraph("Parts List", styles["Heading2"]))

    table_data = [["ID", "Name", "Qty", "Mesh URI"]]
    for p in doc.get("parts", []):
        table_data.append(
            [
                str(p.get("id", "")),
                str(p.get("name", "")),
                str(p.get("quantity", 1)),
                str(p.get("mesh", {}).get("uri", "-")),
            ]
        )
    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 14))

    story.append(Paragraph("Assembly Steps", styles["Heading2"]))
    for step in sorted(doc.get("steps", []), key=lambda s: int(s.get("sequence", 0))):
        story.append(Paragraph(f"Step {step.get('sequence')} - {step.get('title', '')}", styles["Heading3"]))
        if step.get("description"):
            story.append(Paragraph(str(step["description"]), styles["BodyText"]))
        parts_used = ", ".join(step.get("partsUsed", [])) or "-"
        tools_req = ", ".join(step.get("toolsRequired", [])) or "-"
        est = step.get("estimatedTimeSec", "-")
        story.append(Paragraph(f"Parts: {parts_used}", styles["BodyText"]))
        story.append(Paragraph(f"Tools: {tools_req}", styles["BodyText"]))
        story.append(Paragraph(f"Estimated Time: {est} sec", styles["BodyText"]))
        story.append(Paragraph("Actions:", styles["BodyText"]))
        for idx, action in enumerate(step.get("actions", []), start=1):
            story.append(Paragraph(f"{idx}. {_fmt_action(action)}", styles["BodyText"]))
        for heading, key in [("Safety", "safety"), ("Quality Checks", "qualityChecks")]:
            values = step.get(key, [])
            if values:
                story.append(Paragraph(f"{heading}:", styles["BodyText"]))
                for value in values:
                    story.append(Paragraph(f"- {value}", styles["BodyText"]))
        story.append(Spacer(1, 10))

    doc_template = SimpleDocTemplate(str(out_path), pagesize=A4)
    doc_template.build(story)


def generate_manuals(
    input_path: Path,
    output_dir: Path,
    generate_web: bool,
    generate_pdf: bool,
    validate_schema: bool,
    schema_path: Optional[Path],
) -> GenerationResult:
    doc = load_openassemble(input_path)
    if doc.get("standard") != "OpenAssemble":
        raise ValueError("Input file is not an OpenAssemble package (standard != OpenAssemble).")

    if validate_schema:
        if not schema_path:
            raise ValueError("--validate requires --json-schema for JSON schema validation.")
        validate_openassemble_json_schema(doc, schema_path)

    output_dir.mkdir(parents=True, exist_ok=True)
    result = GenerationResult()

    base_name = input_path.stem.replace(".openassemble", "")
    if generate_web:
        html_out = output_dir / f"{base_name}.manual.html"
        html_out.write_text(build_web_manual_html(doc), encoding="utf-8")
        result.web_path = html_out

    if generate_pdf:
        pdf_out = output_dir / f"{base_name}.manual.pdf"
        generate_pdf_manual(doc, pdf_out)
        result.pdf_path = pdf_out

    return result


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate OpenAssemble web/PDF manuals from JSON or XML.")
    parser.add_argument("--input", required=True, help="Path to .json or .xml OpenAssemble file.")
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
    out_dir = Path(args.outdir).resolve()
    schema_path = Path(args.json_schema).resolve() if args.json_schema else None

    try:
        result = generate_manuals(
            input_path=input_path,
            output_dir=out_dir,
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

