from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .types import BoltInstance, Pose, Vec3


def fmt_action(action: Dict[str, Any]) -> str:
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


def _mat_mul(a: List[List[float]], b: List[List[float]]) -> List[List[float]]:
    return [
        [
            (a[r][0] * b[0][c]) + (a[r][1] * b[1][c]) + (a[r][2] * b[2][c])
            for c in range(3)
        ]
        for r in range(3)
    ]


def rotation_matrix_rpy_deg(rpy: Vec3) -> List[List[float]]:
    roll, pitch, yaw = (_deg_to_rad(rpy[0]), _deg_to_rad(rpy[1]), _deg_to_rad(rpy[2]))
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    rz = [[cy, -sy, 0.0], [sy, cy, 0.0], [0.0, 0.0, 1.0]]
    ry = [[cp, 0.0, sp], [0.0, 1.0, 0.0], [-sp, 0.0, cp]]
    rx = [[1.0, 0.0, 0.0], [0.0, cr, -sr], [0.0, sr, cr]]
    return _mat_mul(_mat_mul(rz, ry), rx)


def get_action_mating_pose(action: Dict[str, Any]) -> Optional[Pose]:
    mating = action.get("mating")
    if not isinstance(mating, dict):
        return None
    p = mating.get("position")
    r = mating.get("orientationRPY")
    if not (isinstance(p, list) and isinstance(r, list) and len(p) == 3 and len(r) == 3):
        return None
    return ((float(p[0]), float(p[1]), float(p[2])), (float(r[0]), float(r[1]), float(r[2])))


def collect_mesh_paths(doc: Dict[str, Any], input_path: Path) -> Dict[str, Path]:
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
            candidates.append((input_path.parent / p).resolve())
            candidates.append((Path.cwd() / p).resolve())
            candidates.append((input_path.parent / p.name).resolve())

        resolved = None
        for cand in candidates:
            if cand.exists():
                resolved = cand
                break
        mesh_paths[part_id] = resolved if resolved is not None else candidates[0]
    return mesh_paths


def part_color(index: int) -> Tuple[float, float, float]:
    palette = [
        (0.32, 0.52, 0.74),
        (0.40, 0.64, 0.40),
        (0.78, 0.54, 0.36),
        (0.63, 0.50, 0.76),
        (0.34, 0.68, 0.67),
        (0.78, 0.45, 0.50),
    ]
    return palette[index % len(palette)]


def collect_step_bolt_instances(step: Dict[str, Any]) -> List[BoltInstance]:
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


def simulate_steps(doc: Dict[str, Any]) -> Tuple[List[Dict[str, Pose]], List[Dict[str, Any]]]:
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
                pose = get_action_mating_pose(action)
                if pose and part_id:
                    start = placed.get(part_id, ((pose[0][0] - 16.0, pose[0][1] - 12.0, pose[0][2] + 14.0), pose[1]))[0]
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

