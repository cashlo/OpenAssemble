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
import base64
import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


Vec3 = Tuple[float, float, float]
Pose = Tuple[Vec3, Vec3]
BoltInstance = Tuple[str, Pose]


@dataclass
class GenerationResult:
    web_path: Optional[Path] = None
    pdf_path: Optional[Path] = None


def load_openassemble_json(path: Path) -> Dict[str, Any]:
    if path.suffix.lower() != ".json":
        raise ValueError("OpenAssemble PoC accepts JSON input only (.json).")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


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
    mating = action.get("mating")
    if isinstance(mating, dict):
        position = mating.get("position")
        orientation = mating.get("orientationRPY")
        if isinstance(position, list) and len(position) == 3:
            parts.append(f"mating_pos={position}")
        if isinstance(orientation, list) and len(orientation) == 3:
            parts.append(f"mating_rpy={orientation}")
    bolt_positions = action.get("boltPositions")
    if isinstance(bolt_positions, list):
        parts.append(f"bolt_positions={len(bolt_positions)}")
    bolt_orientations = action.get("boltOrientationsRPY")
    if isinstance(bolt_orientations, list):
        parts.append(f"bolt_orientations={len(bolt_orientations)}")
    return ", ".join(parts)


def _deg_to_rad(v: float) -> float:
    return v * math.pi / 180.0


def _rotation_matrix_rpy_deg(rpy: Vec3) -> List[List[float]]:
    roll, pitch, yaw = (_deg_to_rad(rpy[0]), _deg_to_rad(rpy[1]), _deg_to_rad(rpy[2]))
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    rz = [[cy, -sy, 0.0], [sy, cy, 0.0], [0.0, 0.0, 1.0]]
    ry = [[cp, 0.0, sp], [0.0, 1.0, 0.0], [-sp, 0.0, cp]]
    rx = [[1.0, 0.0, 0.0], [0.0, cr, -sr], [0.0, sr, cr]]
    return _mat_mul(_mat_mul(rz, ry), rx)


def _mat_mul(a: List[List[float]], b: List[List[float]]) -> List[List[float]]:
    return [
        [
            (a[r][0] * b[0][c]) + (a[r][1] * b[1][c]) + (a[r][2] * b[2][c])
            for c in range(3)
        ]
        for r in range(3)
    ]


def _get_action_mating_pose(action: Dict[str, Any]) -> Optional[Pose]:
    mating = action.get("mating")
    if not isinstance(mating, dict):
        return None
    p = mating.get("position")
    r = mating.get("orientationRPY")
    if not (isinstance(p, list) and isinstance(r, list) and len(p) == 3 and len(r) == 3):
        return None
    return ((float(p[0]), float(p[1]), float(p[2])), (float(r[0]), float(r[1]), float(r[2])))


def _simulate_steps(doc: Dict[str, Any]) -> Tuple[List[Dict[str, Pose]], List[Dict[str, Any]]]:
    steps = sorted(doc.get("steps", []), key=lambda s: int(s.get("sequence", 0)))
    placed: Dict[str, Pose] = {}
    pre_states: List[Dict[str, Pose]] = []
    step_fx: List[Dict[str, Any]] = []

    for step in steps:
        pre_states.append(dict(placed))
        moving_arrow: Optional[Tuple[Vec3, Vec3]] = None
        bolt_arrows: List[Tuple[Vec3, Vec3]] = []

        for action in step.get("actions", []):
            a_type = str(action.get("type", ""))
            part_id = str(action.get("targetPartId", ""))
            if a_type in ("place", "align"):
                pose = _get_action_mating_pose(action)
                if pose and part_id:
                    start = placed.get(part_id, ((pose[0][0] - 30.0, pose[0][1] - 25.0, pose[0][2] + 25.0), pose[1]))[0]
                    moving_arrow = (start, pose[0])
                    placed[part_id] = pose
            elif a_type == "fasten":
                bps = action.get("boltPositions")
                if isinstance(bps, list):
                    for raw in bps:
                        if isinstance(raw, list) and len(raw) == 3:
                            end = (float(raw[0]), float(raw[1]), float(raw[2]))
                            start = (end[0], end[1], end[2] + 18.0)
                            bolt_arrows.append((start, end))

        step_fx.append({"moving_arrow": moving_arrow, "bolt_arrows": bolt_arrows})
    return pre_states, step_fx


def _collect_mesh_paths(doc: Dict[str, Any], input_path: Path) -> Dict[str, Path]:
    mesh_paths: Dict[str, Path] = {}
    for part in doc.get("parts", []):
        part_id = str(part.get("id", "")).strip()
        mesh_uri = str(part.get("mesh", {}).get("uri", "")).strip()
        if not part_id or not mesh_uri:
            continue
        p = Path(mesh_uri)
        candidates: List[Path] = []
        if p.is_absolute():
            candidates.append(p)
        else:
            # Prefer path relative to the OpenAssemble file location.
            candidates.append((input_path.parent / p).resolve())
            # Also support repo-root style relative paths.
            candidates.append((Path.cwd() / p).resolve())
            # If uri already includes `examples/...`, try basename in input dir.
            candidates.append((input_path.parent / p.name).resolve())

        resolved = None
        for cand in candidates:
            if cand.exists():
                resolved = cand
                break
        # Keep best-effort first candidate so caller can surface empty render gracefully.
        mesh_paths[part_id] = resolved if resolved is not None else candidates[0]
    return mesh_paths


def _part_color(index: int) -> Tuple[float, float, float]:
    palette = [
        (0.32, 0.52, 0.74),
        (0.40, 0.64, 0.40),
        (0.78, 0.54, 0.36),
        (0.63, 0.50, 0.76),
        (0.34, 0.68, 0.67),
        (0.78, 0.45, 0.50),
    ]
    return palette[index % len(palette)]


def _collect_step_bolt_instances(step: Dict[str, Any]) -> List[BoltInstance]:
    instances: List[BoltInstance] = []
    for action in step.get("actions", []):
        if str(action.get("type", "")) != "fasten":
            continue
        part_id = str(action.get("targetPartId", "")).strip()
        if not part_id:
            continue
        raw_positions = action.get("boltPositions")
        raw_orientations = action.get("boltOrientationsRPY")
        if not isinstance(raw_positions, list):
            continue
        orientations: List[Vec3] = []
        if isinstance(raw_orientations, list):
            for raw in raw_orientations:
                if isinstance(raw, list) and len(raw) == 3:
                    orientations.append((float(raw[0]), float(raw[1]), float(raw[2])))
        for i, raw in enumerate(raw_positions):
            if not (isinstance(raw, list) and len(raw) == 3):
                continue
            position: Vec3 = (float(raw[0]), float(raw[1]), float(raw[2]))
            orientation: Vec3 = orientations[i] if i < len(orientations) else (0.0, 0.0, 0.0)
            instances.append((part_id, (position, orientation)))
    return instances


def _render_step_png_with_library(
    mesh_paths: Dict[str, Path],
    part_state: Dict[str, Pose],
    bolt_instances: List[BoltInstance],
    moving_arrow: Optional[Tuple[Vec3, Vec3]],
    bolt_arrows: List[Tuple[Vec3, Vec3]],
    width: int = 1000,
    height: int = 620,
) -> bytes:
    try:
        import numpy as np
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.colors import LightSource
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection
        from stl import mesh as stl_mesh
    except ImportError as exc:
        raise RuntimeError("3D rendering requires numpy-stl and matplotlib. Install: pip install numpy-stl matplotlib") from exc

    fig = plt.figure(figsize=(width / 100.0, height / 100.0), dpi=100)
    ax = fig.add_subplot(111, projection="3d")
    ax.set_facecolor((0.965, 0.95, 0.92))
    fig.patch.set_facecolor((0.965, 0.95, 0.92))
    ax.grid(False)
    ax.set_axis_off()

    all_vertices: List[Any] = []
    transformed_meshes: List[Tuple[str, Any]] = []
    color_index_by_part = {pid: idx for idx, pid in enumerate(sorted(mesh_paths.keys()))}

    # Render only parts that are actually present in this step state.
    part_ids = sorted(pid for pid in part_state.keys() if pid in mesh_paths)
    for part_id in part_ids:
        mesh_path = mesh_paths[part_id]
        if not mesh_path.exists():
            continue
        try:
            m = stl_mesh.Mesh.from_file(str(mesh_path))
        except Exception:
            continue
        vectors = np.array(m.vectors, dtype=float)
        if vectors.size == 0:
            continue
        pose = part_state.get(part_id, ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)))
        r = np.array(_rotation_matrix_rpy_deg(pose[1]), dtype=float)
        t = np.array(pose[0], dtype=float)
        vectors = vectors @ r.T
        vectors = vectors + t
        all_vertices.append(vectors.reshape(-1, 3))
        transformed_meshes.append((part_id, vectors))

    # Render bolt meshes at each fasten position for this step.
    for part_id, pose in bolt_instances:
        mesh_path = mesh_paths.get(part_id)
        if mesh_path is None or not mesh_path.exists():
            continue
        try:
            m = stl_mesh.Mesh.from_file(str(mesh_path))
        except Exception:
            continue
        vectors = np.array(m.vectors, dtype=float)
        if vectors.size == 0:
            continue
        # Anchor bolt local bottom-center to boltPosition for robust placement.
        flat = vectors.reshape(-1, 3)
        anchor = np.array(
            [
                float((flat[:, 0].min() + flat[:, 0].max()) * 0.5),
                float((flat[:, 1].min() + flat[:, 1].max()) * 0.5),
                float(flat[:, 2].min()),
            ],
            dtype=float,
        )
        vectors = vectors - anchor
        r = np.array(_rotation_matrix_rpy_deg(pose[1]), dtype=float)
        t = np.array(pose[0], dtype=float)
        vectors = vectors @ r.T
        vectors = vectors + t
        all_vertices.append(vectors.reshape(-1, 3))
        transformed_meshes.append((part_id, vectors))

    arrow_points: List[Any] = []
    if moving_arrow:
        arrow_points.append(moving_arrow[0])
        arrow_points.append(moving_arrow[1])
    for a in bolt_arrows:
        arrow_points.append(a[0])
        arrow_points.append(a[1])
    if arrow_points:
        all_vertices.append(np.array(arrow_points, dtype=float))

    if all_vertices:
        allv = np.vstack(all_vertices)
        min_xyz = allv.min(axis=0)
        max_xyz = allv.max(axis=0)
    else:
        min_xyz = np.array([-10.0, -10.0, -10.0], dtype=float)
        max_xyz = np.array([10.0, 10.0, 10.0], dtype=float)

    center = (min_xyz + max_xyz) * 0.5
    span = np.maximum(max_xyz - min_xyz, np.array([1.0, 1.0, 1.0], dtype=float))
    radius = max(float(span.max()) * 0.72, 24.0)
    floor_z = float(min_xyz[2] - (radius * 0.55))
    floor_half = radius * 0.52

    # Ground plane (for receiving shadows)
    floor = np.array(
        [
            [center[0] - floor_half, center[1] - floor_half, floor_z],
            [center[0] + floor_half, center[1] - floor_half, floor_z],
            [center[0] + floor_half, center[1] + floor_half, floor_z],
            [center[0] - floor_half, center[1] + floor_half, floor_z],
        ],
        dtype=float,
    )
    floor_poly = Poly3DCollection([floor], alpha=1.0)
    floor_poly.set_facecolor((0.93, 0.91, 0.86, 0.95))
    floor_poly.set_edgecolor((0.82, 0.79, 0.71, 0.30))
    floor_poly.set_linewidth(0.6)
    floor_poly.set_zsort("min")
    ax.add_collection3d(floor_poly)

    # Main mesh pass with light-based face shading and no triangle edges.
    # Render order is intentionally floor -> parts -> arrows.
    light = np.array([0.35, -0.45, 0.82], dtype=float)
    light = light / max(np.linalg.norm(light), 1e-9)
    ls = LightSource(azdeg=315, altdeg=55)
    for part_id, vectors in transformed_meshes:
        base = np.array(_part_color(color_index_by_part.get(part_id, 0)), dtype=float)
        tri_v1 = vectors[:, 1, :] - vectors[:, 0, :]
        tri_v2 = vectors[:, 2, :] - vectors[:, 0, :]
        tri_n = np.cross(tri_v1, tri_v2)
        n_norm = np.linalg.norm(tri_n, axis=1, keepdims=True)
        n_norm[n_norm == 0.0] = 1.0
        tri_n = tri_n / n_norm
        intensity = np.clip(np.dot(tri_n, light), 0.05, 1.0)
        # Blend directional shading with LightSource intensity for smoother results.
        ls_intensity = ls.hillshade(vectors[:, :, 2], vert_exag=0.2, dx=1.0, dy=1.0).mean(axis=1)
        shade = np.clip((0.65 * intensity) + (0.35 * ls_intensity), 0.12, 1.0)
        facecolors = np.clip(base[None, :] * (0.45 + (0.65 * shade[:, None])), 0.0, 1.0)

        poly = Poly3DCollection(vectors, alpha=1.0)
        poly.set_facecolor(facecolors)
        poly.set_edgecolor((0.0, 0.0, 0.0, 0.0))
        poly.set_linewidth(0.0)
        poly.set_zsort("average")
        ax.add_collection3d(poly)

    ax.set_xlim(center[0] - radius, center[0] + radius)
    ax.set_ylim(center[1] - radius, center[1] + radius)
    ax.set_zlim(floor_z - (radius * 0.08), center[2] + (radius * 0.95))
    try:
        ax.set_box_aspect((1.0, 1.0, 0.55))
    except Exception:
        pass
    ax.view_init(elev=30, azim=-48)

    if moving_arrow:
        s, e = moving_arrow
        arrow_lift = radius * 0.12
        s_lift = (s[0], s[1], s[2] + arrow_lift)
        e_lift = (e[0], e[1], e[2] + arrow_lift)
        d = (e_lift[0] - s_lift[0], e_lift[1] - s_lift[1], e_lift[2] - s_lift[2])
        ax.quiver(s_lift[0], s_lift[1], s_lift[2], d[0], d[1], d[2], color="#2563eb", linewidth=2.6, arrow_length_ratio=0.14)

    for i, (s, e) in enumerate(bolt_arrows, start=1):
        d = (e[0] - s[0], e[1] - s[1], e[2] - s[2])
        ax.quiver(s[0], s[1], s[2], d[0], d[1], d[2], color="#b91c1c", linewidth=2.0, arrow_length_ratio=0.22)
        ax.text(e[0], e[1], e[2], f"B{i}", color="#7f1d1d", fontsize=8)

    ax.text2D(0.02, 0.96, "3D Step Render", transform=ax.transAxes, fontsize=11, color="#0f172a")
    ax.text2D(0.02, 0.92, "Blue arrow: motion, Red arrows: bolts", transform=ax.transAxes, fontsize=9, color="#334155")

    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=100, bbox_inches="tight", pad_inches=0.06)
    plt.close(fig)
    return buf.getvalue()


def _render_step_images(doc: Dict[str, Any], input_path: Path, out_dir: Path) -> List[Path]:
    steps = sorted(doc.get("steps", []), key=lambda s: int(s.get("sequence", 0)))
    mesh_paths = _collect_mesh_paths(doc, input_path)
    pre_states, step_fx = _simulate_steps(doc)
    render_dir = out_dir / "step_renders"
    render_dir.mkdir(parents=True, exist_ok=True)
    out_paths: List[Path] = []

    for idx, step in enumerate(steps):
        part_state = dict(pre_states[idx])
        bolt_instances = _collect_step_bolt_instances(step)
        for action in step.get("actions", []):
            if str(action.get("type", "")) in ("place", "align"):
                part_id = str(action.get("targetPartId", ""))
                pose = _get_action_mating_pose(action)
                if part_id and pose:
                    part_state[part_id] = pose

        png = _render_step_png_with_library(
            mesh_paths=mesh_paths,
            part_state=part_state,
            bolt_instances=bolt_instances,
            moving_arrow=step_fx[idx]["moving_arrow"],
            bolt_arrows=step_fx[idx]["bolt_arrows"],
        )
        out_path = render_dir / f"step-{int(step.get('sequence', idx + 1)):03d}.png"
        out_path.write_bytes(png)
        out_paths.append(out_path)
    return out_paths


def build_web_manual_html(doc: Dict[str, Any], step_images: List[Path]) -> str:
    metadata = doc.get("metadata", {})
    title = metadata.get("title", "OpenAssemble Manual")
    description = metadata.get("description", "")
    generated_at = datetime.now(timezone.utc).isoformat()
    steps = sorted(doc.get("steps", []), key=lambda s: int(s.get("sequence", 0)))

    parts_rows = []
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
        action_items = "".join(f"<li>{escape(_fmt_action(action))}</li>" for action in actions) or "<li>No actions</li>"
        parts_used = ", ".join(step.get("partsUsed", [])) or "-"
        render_img = ""
        if idx < len(step_images) and step_images[idx].exists():
            b64 = base64.b64encode(step_images[idx].read_bytes()).decode("ascii")
            render_img = f"<img class='step-image' alt='Step {idx + 1} render' src='data:image/png;base64,{b64}' />"
        step_blocks.append(
            "<article class='step'>"
            f"<h3>Step {escape(str(step.get('sequence', '?')))} - {escape(str(step.get('title', '')))}</h3>"
            f"<p>{escape(str(step.get('description', '')))}</p>"
            f"<div class='meta'><span><strong>Parts:</strong> {escape(parts_used)}</span></div>"
            "<h4>3D Step Render</h4>"
            f"<div class='step-render'>{render_img}</div>"
            "<h4>Actions</h4>"
            f"<ol>{action_items}</ol>"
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
      max-width: 1040px;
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
    h1 {{ margin: 0; font-size: 1.8rem; }}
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
    th {{ color: var(--accent); font-weight: 700; }}
    .step {{
      border: 1px solid var(--line);
      border-radius: 12px;
      margin-top: 0.8rem;
      padding: 0.8rem;
      background: #fff;
    }}
    .step h3 {{ margin: 0; }}
    .step h4 {{ margin: 0.6rem 0 0.2rem; color: var(--accent); }}
    .step-image {{
      width: 100%;
      max-width: 920px;
      border: 1px solid #cfc5b2;
      border-radius: 10px;
      background: #f8f5ed;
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
    story = []
    metadata = doc.get("metadata", {})
    title = metadata.get("title", "OpenAssemble Manual")
    description = metadata.get("description", "")

    story.append(Paragraph(title, styles["Title"]))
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

    story.append(Paragraph("Assembly Steps", styles["Heading2"]))
    steps = sorted(doc.get("steps", []), key=lambda s: int(s.get("sequence", 0)))
    for idx, step in enumerate(steps):
        story.append(Paragraph(f"Step {step.get('sequence')} - {step.get('title', '')}", styles["Heading3"]))
        if step.get("description"):
            story.append(Paragraph(str(step["description"]), styles["BodyText"]))
        parts_used = ", ".join(step.get("partsUsed", [])) or "-"
        story.append(Paragraph(f"Parts: {parts_used}", styles["BodyText"]))
        if idx < len(step_images) and step_images[idx].exists():
            img = RLImage(str(step_images[idx]))
            img.drawWidth = 500
            img.drawHeight = 300
            story.append(Spacer(1, 4))
            story.append(img)
            story.append(Spacer(1, 6))
        story.append(Paragraph("Actions:", styles["BodyText"]))
        for action_i, action in enumerate(step.get("actions", []), start=1):
            story.append(Paragraph(f"{action_i}. {_fmt_action(action)}", styles["BodyText"]))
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
    doc = load_openassemble_json(input_path)
    if doc.get("standard") != "OpenAssemble":
        raise ValueError("Input file is not an OpenAssemble package (standard != OpenAssemble).")

    if validate_schema:
        if not schema_path:
            raise ValueError("--validate requires --json-schema for JSON schema validation.")
        validate_openassemble_json_schema(doc, schema_path)

    output_dir.mkdir(parents=True, exist_ok=True)
    step_images = _render_step_images(doc, input_path, output_dir)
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
