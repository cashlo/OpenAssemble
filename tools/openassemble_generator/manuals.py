from __future__ import annotations

import base64
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any, Dict, List

from .model import fmt_action


def build_web_manual_html(doc: Dict[str, Any], step_images: List[Path]) -> str:
    metadata = doc.get("metadata", {})
    title = metadata.get("title", "OpenAssemble Manual")
    description = metadata.get("description", "")
    generated_at = datetime.now(timezone.utc).isoformat()
    steps = sorted(doc.get("steps", []), key=lambda s: int(s.get("sequence", 0)))

    parts_rows = []
    part_map = {str(p.get("id", "")): p for p in doc.get("parts", [])}
    for part in doc.get("parts", []):
        mesh = part.get("mesh", {})
        parts_rows.append(
            "<tr>"
            f"<td>{escape(str(part.get('id', '')))}</td>"
            f"<td>{escape(str(part.get('name', '')))}</td>"
            f"<td>{escape(str(part.get('quantity', 1)))}</td>"
            f"<td>{escape(str(mesh.get('uri', '-')))}</td>"
            f"<td>{escape(str(mesh.get('format', '-')))}</td>"
            "</tr>"
        )
    if not parts_rows:
        parts_rows.append("<tr><td colspan='5'>No parts defined</td></tr>")

    step_blocks = []
    for idx, step in enumerate(steps):
        actions = step.get("actions", [])
        action_items = "".join(f"<li>{escape(fmt_action(action))}</li>" for action in actions) or "<li>No actions</li>"
        parts_used_ids = step.get("partsUsed", [])
        part_chips = []
        for pid in parts_used_ids:
            p = part_map.get(pid, {})
            label = f"{pid}"
            if p:
                label = f"{p.get('name', pid)} ({pid})"
            qty = p.get("quantity", 1) if isinstance(p, dict) else 1
            part_chips.append(f"<span class='part-chip'>{escape(str(label))} x{escape(str(qty))}</span>")
        parts_used = "".join(part_chips) if part_chips else "<span class='part-chip part-chip-empty'>No explicit part list</span>"
        render_img = ""
        if idx < len(step_images) and step_images[idx].exists():
            b64 = base64.b64encode(step_images[idx].read_bytes()).decode("ascii")
            render_img = f"<img class='step-image' alt='Step {idx + 1} render' src='data:image/png;base64,{b64}' />"
        step_blocks.append(
            "<article class='step-card'>"
            "<div class='parts-strip'>"
            "<div class='parts-title'>Parts Needed</div>"
            f"<div class='parts-list'>{parts_used}</div>"
            "</div>"
            f"<div class='step-number'>{escape(str(step.get('sequence', '?')))}</div>"
            f"<h3 class='step-title'>{escape(str(step.get('title', '')))}</h3>"
            f"<p class='step-desc'>{escape(str(step.get('description', '')))}</p>"
            f"<div class='render-wrap'>{render_img}</div>"
            f"<ol class='action-list'>{action_items}</ol>"
            "</article>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{escape(title)}</title>
  <style>
    :root {{
      --bg: #d8efff;
      --panel: #f7fdff;
      --ink: #121212;
      --accent: #0055b8;
      --line: #90c8ee;
      --chip: #ffffff;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", Tahoma, Geneva, Verdana, sans-serif;
      color: var(--ink);
      background: var(--bg);
      line-height: 1.5;
    }}
    .wrap {{
      max-width: 980px;
      margin: 0 auto;
      padding: 1.2rem 1rem 3rem;
    }}
    header {{
      background: var(--panel);
      border: 2px solid #c0dff8;
      border-radius: 12px;
      padding: 1rem 1.2rem;
    }}
    h1 {{ margin: 0; font-size: 1.7rem; font-weight: 900; letter-spacing: 0.2px; }}
    .subtitle {{ margin-top: 0.4rem; opacity: 0.85; }}
    section {{
      margin-top: 1rem;
      background: var(--panel);
      border: 2px solid #c0dff8;
      border-radius: 12px;
      padding: 0.9rem 1rem;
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
    th {{ color: var(--accent); font-weight: 800; }}
    .step-card {{
      border: 2px solid #9dcdf0;
      border-radius: 12px;
      margin-top: 0.8rem;
      padding: 0.9rem;
      background: #dff2ff;
      position: relative;
    }}
    .parts-strip {{
      background: #cde9fb;
      border: 2px solid #333;
      border-radius: 12px;
      padding: 0.45rem 0.6rem;
      display: flex;
      align-items: center;
      gap: 0.6rem;
      flex-wrap: wrap;
    }}
    .parts-title {{
      font-weight: 800;
      font-size: 0.9rem;
      padding-right: 0.2rem;
    }}
    .parts-list {{
      display: flex;
      gap: 0.4rem;
      flex-wrap: wrap;
    }}
    .part-chip {{
      background: var(--chip);
      border: 2px solid #333;
      border-radius: 10px;
      padding: 0.2rem 0.45rem;
      font-size: 0.85rem;
      font-weight: 700;
    }}
    .part-chip-empty {{
      border-style: dashed;
      color: #333;
    }}
    .step-number {{
      font-weight: 900;
      font-size: 2.1rem;
      line-height: 1;
      margin-top: 0.65rem;
    }}
    .step-title {{
      margin: 0.2rem 0 0;
      font-size: 1.15rem;
    }}
    .step-desc {{
      margin: 0.25rem 0 0.6rem;
      font-size: 0.95rem;
    }}
    .render-wrap {{
      background: #eef9ff;
      border: 2px solid #a9d7f5;
      border-radius: 10px;
      padding: 0.4rem;
    }}
    .step-image {{
      width: 100%;
      max-width: 920px;
      border: 0;
      border-radius: 8px;
      background: #ffffff;
    }}
    .action-list {{
      margin: 0.55rem 0 0 1.1rem;
      padding: 0;
      font-size: 0.9rem;
    }}
    .generated {{ margin-top: 1rem; font-size: 0.8rem; opacity: 0.7; }}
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
      {"".join(step_blocks)}
    </section>
    <div class="generated">Generated at {escape(generated_at)} UTC by OpenAssemble PoC Manual Generator</div>
  </div>
</body>
</html>
"""


def generate_pdf_manual(doc: Dict[str, Any], out_path: Path, step_images: List[Path]) -> None:
    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Image as RLImage
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError as exc:
        raise RuntimeError("reportlab is not installed. Run: pip install reportlab") from exc

    styles = getSampleStyleSheet()
    part_map = {str(p.get("id", "")): p for p in doc.get("parts", [])}
    story = []
    metadata = doc.get("metadata", {})
    title = metadata.get("title", "OpenAssemble Manual")
    description = metadata.get("description", "")

    title_style = styles["Title"].clone("TitleStyle")
    title_style.fontName = "Helvetica-Bold"
    title_style.fontSize = 24
    title_style.textColor = colors.HexColor("#111111")
    story.append(Paragraph(title, title_style))
    if description:
        story.append(Paragraph(description, styles["BodyText"]))
    story.append(Spacer(1, 12))
    story.append(Paragraph("Parts List", styles["Heading2"]))

    table_data = [["ID", "Name", "Qty", "Mesh URI"]]
    for part in doc.get("parts", []):
        table_data.append(
            [
                str(part.get("id", "")),
                str(part.get("name", "")),
                str(part.get("quantity", 1)),
                str(part.get("mesh", {}).get("uri", "-")),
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

    heading_style = styles["Heading2"].clone("HeadingStyle")
    heading_style.textColor = colors.HexColor("#0055b8")
    story.append(Paragraph("Assembly Steps", heading_style))
    steps = sorted(doc.get("steps", []), key=lambda s: int(s.get("sequence", 0)))
    for idx, step in enumerate(steps):
        step_title_style = styles["Heading3"].clone("StepTitle")
        step_title_style.fontName = "Helvetica-Bold"
        step_title_style.fontSize = 16
        step_title_style.textColor = colors.HexColor("#111111")
        story.append(Paragraph(f"Step {step.get('sequence')} - {step.get('title', '')}", step_title_style))
        if step.get("description"):
            story.append(Paragraph(str(step["description"]), styles["BodyText"]))
        parts_used_ids = step.get("partsUsed", [])
        parts_used = []
        for pid in parts_used_ids:
            p = part_map.get(pid, {})
            if p:
                parts_used.append(f"{p.get('name', pid)} ({pid}) x{p.get('quantity', 1)}")
            else:
                parts_used.append(pid)
        parts_line = ", ".join(parts_used) if parts_used else "-"
        story.append(Paragraph(f"Parts Needed: {parts_line}", styles["BodyText"]))
        if idx < len(step_images) and step_images[idx].exists():
            img = RLImage(str(step_images[idx]))
            img.drawWidth = 500
            img.drawHeight = 290
            story.append(Spacer(1, 4))
            story.append(img)
            story.append(Spacer(1, 6))
        story.append(Paragraph("Actions:", styles["BodyText"]))
        for action_i, action in enumerate(step.get("actions", []), start=1):
            story.append(Paragraph(f"{action_i}. {fmt_action(action)}", styles["BodyText"]))
        story.append(Spacer(1, 10))

    doc_template = SimpleDocTemplate(str(out_path), pagesize=A4)
    doc_template.build(story)
