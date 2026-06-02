from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict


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

