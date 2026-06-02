from __future__ import annotations

import math
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .model import collect_mesh_paths, collect_step_bolt_instances, get_action_mating_pose, part_color, rotation_matrix_rpy_deg, simulate_steps
from .types import BoltInstance, Pose, Vec3


def _draw_arrow_2d(draw: Any, start: Tuple[float, float], end: Tuple[float, float], color: Tuple[int, int, int], width: int = 4) -> None:
    draw.line([start, end], fill=color, width=width)
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    n = math.hypot(dx, dy)
    if n < 1e-6:
        return
    ux, uy = (dx / n), (dy / n)
    left = (end[0] - (ux * 16) + (-uy * 8), end[1] - (uy * 16) + (ux * 8))
    right = (end[0] - (ux * 16) - (-uy * 8), end[1] - (uy * 16) - (ux * 8))
    draw.polygon([end, left, right], fill=color)


def render_step_png_with_library(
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
        import pyvista as pv
        import trimesh
    except ImportError as exc:
        raise RuntimeError("3D rendering requires pyvista and trimesh. Install: pip install pyvista trimesh") from exc

    transformed_meshes: List[Tuple[str, Any]] = []
    color_index_by_part = {pid: idx for idx, pid in enumerate(sorted(mesh_paths.keys()))}
    all_vertices: List[Any] = []

    def load_and_transform(mesh_path: Path, pose: Pose, anchor_bottom_center: bool = False) -> Any:
        tm = trimesh.load_mesh(str(mesh_path), force="mesh")
        vertices = np.array(tm.vertices, dtype=float)
        faces = np.array(tm.faces, dtype=np.int64)
        if vertices.size == 0 or faces.size == 0:
            return None
        if anchor_bottom_center:
            anchor = np.array(
                [
                    float((vertices[:, 0].min() + vertices[:, 0].max()) * 0.5),
                    float((vertices[:, 1].min() + vertices[:, 1].max()) * 0.5),
                    float(vertices[:, 2].min()),
                ],
                dtype=float,
            )
            vertices = vertices - anchor
        r = np.array(rotation_matrix_rpy_deg(pose[1]), dtype=float)
        t = np.array(pose[0], dtype=float)
        vertices = (vertices @ r.T) + t
        return vertices, faces

    for part_id in sorted(pid for pid in part_state.keys() if pid in mesh_paths):
        mesh_path = mesh_paths[part_id]
        if not mesh_path.exists():
            continue
        loaded = load_and_transform(mesh_path, part_state[part_id], anchor_bottom_center=False)
        if loaded is None:
            continue
        vertices, faces = loaded
        transformed_meshes.append((part_id, (vertices, faces)))
        all_vertices.append(vertices)

    for part_id, pose in bolt_instances:
        mesh_path = mesh_paths.get(part_id)
        if mesh_path is None or not mesh_path.exists():
            continue
        loaded = load_and_transform(mesh_path, pose, anchor_bottom_center=True)
        if loaded is None:
            continue
        vertices, faces = loaded
        transformed_meshes.append((part_id, (vertices, faces)))
        all_vertices.append(vertices)

    if moving_arrow:
        all_vertices.append(np.array([moving_arrow[0], moving_arrow[1]], dtype=float))
    for s, e in bolt_arrows:
        all_vertices.append(np.array([s, e], dtype=float))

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
    floor_z = float(min_xyz[2] - max(radius * 0.015, 0.2))
    floor_half = radius * 0.52

    pv.set_plot_theme("document")
    plotter = pv.Plotter(off_screen=True, window_size=(width, height))
    # LEGO-style instruction canvas: light blue, no render legend text.
    plotter.set_background((0.86, 0.95, 1.0))

    floor = pv.Plane(center=(center[0], center[1], floor_z), direction=(0, 0, 1), i_size=floor_half * 2, j_size=floor_half * 2)
    plotter.add_mesh(
        floor,
        color=(0.96, 0.99, 1.0),
        opacity=0.72,
        smooth_shading=True,
        ambient=0.6,
        diffuse=0.35,
        specular=0.0,
    )

    for part_id, (vertices, faces) in transformed_meshes:
        face_array = np.hstack([np.full((faces.shape[0], 1), 3, dtype=np.int64), faces]).astype(np.int64).ravel()
        poly = pv.PolyData(vertices, face_array)
        poly = poly.clean(tolerance=1e-6, absolute=False)
        poly = poly.compute_normals(
            cell_normals=False,
            point_normals=True,
            split_vertices=False,
            consistent_normals=True,
            auto_orient_normals=True,
            feature_angle=170.0,
            inplace=False,
        )
        c = part_color(color_index_by_part.get(part_id, 0))
        plotter.add_mesh(
            poly,
            color=c,
            smooth_shading=True,
            split_sharp_edges=False,
            ambient=0.36,
            diffuse=0.60,
            specular=0.03,
            specular_power=14,
        )

    overlay_arrows: List[Tuple[Vec3, Vec3, Tuple[int, int, int], Optional[str]]] = []

    if moving_arrow:
        s, e = moving_arrow
        lift = radius * 0.12
        s_lift = np.array([s[0], s[1], s[2] + lift], dtype=float)
        e_lift = np.array([e[0], e[1], e[2] + lift], dtype=float)
        direction = e_lift - s_lift
        norm = np.linalg.norm(direction)
        if norm > 1e-6:
            max_len = radius * 0.75
            if norm > max_len:
                unit = direction / norm
                s_lift = e_lift - (unit * max_len)
                direction = e_lift - s_lift
                norm = np.linalg.norm(direction)
            overlay_arrows.append(((float(s_lift[0]), float(s_lift[1]), float(s_lift[2])), (float(e_lift[0]), float(e_lift[1]), float(e_lift[2])), (37, 99, 235), None))

    for i, (s, e) in enumerate(bolt_arrows, start=1):
        s_np = np.array(s, dtype=float)
        e_np = np.array(e, dtype=float)
        direction = e_np - s_np
        norm = np.linalg.norm(direction)
        if norm <= 1e-6:
            continue
        overlay_arrows.append(((float(s_np[0]), float(s_np[1]), float(s_np[2])), (float(e_np[0]), float(e_np[1]), float(e_np[2])), (185, 28, 28), f"B{i}"))

    camera_pos = (center[0] + (radius * 2.75), center[1] - (radius * 2.35), center[2] + (radius * 1.95))
    plotter.camera_position = [camera_pos, tuple(center), (0.0, 0.0, 1.0)]
    plotter.camera.zoom(0.76)
    plotter.enable_anti_aliasing("ssaa")

    with BytesIO() as buf:
        plotter.render()
        renderer = plotter.renderer

        def world_to_image(pt: Vec3) -> Tuple[float, float]:
            renderer.SetWorldPoint(float(pt[0]), float(pt[1]), float(pt[2]), 1.0)
            renderer.WorldToDisplay()
            dx, dy, _ = renderer.GetDisplayPoint()
            return (float(dx), float(height - dy))

        img_arr = plotter.screenshot(return_img=True)
        try:
            from PIL import Image, ImageDraw
        except ImportError as exc:
            raise RuntimeError("Pillow is required to encode screenshots. Install: pip install pillow") from exc
        image = Image.fromarray(img_arr)
        draw = ImageDraw.Draw(image)
        for start3d, end3d, color, label in overlay_arrows:
            s2d = world_to_image(start3d)
            e2d = world_to_image(end3d)
            _draw_arrow_2d(draw, s2d, e2d, color, width=4)
            if label:
                draw.text((e2d[0] + 6, e2d[1] - 10), label, fill=color)
        plotter.close()
        image.save(buf, format="PNG")
        return buf.getvalue()


def render_step_images(doc: Dict[str, Any], input_path: Path, out_dir: Path) -> List[Path]:
    steps = sorted(doc.get("steps", []), key=lambda s: int(s.get("sequence", 0)))
    mesh_paths = collect_mesh_paths(doc, input_path)
    pre_states, step_fx = simulate_steps(doc)
    render_dir = out_dir / "step_renders"
    render_dir.mkdir(parents=True, exist_ok=True)
    out_paths: List[Path] = []

    for idx, step in enumerate(steps):
        part_state = dict(pre_states[idx])
        bolt_instances = collect_step_bolt_instances(step)
        for action in step.get("actions", []):
            if str(action.get("type", "")) in ("place", "align"):
                part_id = str(action.get("targetPartId", ""))
                pose = get_action_mating_pose(action)
                if part_id and pose:
                    part_state[part_id] = pose

        png = render_step_png_with_library(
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
