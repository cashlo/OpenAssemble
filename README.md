# OpenAssemble PoC

Small Proof-of-Concept for a JSON-based assembly format and manual generator.

## Included

- Spec: `spec/OpenAssemble-1.0.md`
- JSON Schema: `spec/schema/openassemble-1.0.schema.json`
- JSON example: `examples/robotic-gripper.openassemble.json`
- Manual generator (web + PDF): `tools/openassemble_manual_generator.py`

## Install

```bash
pip install -r requirements.txt
```

## Generate Manuals

```bash
python tools/openassemble_manual_generator.py \
  --input examples/robotic-gripper.openassemble.json \
  --outdir output \
  --formats web pdf \
  --validate \
  --json-schema spec/schema/openassemble-1.0.schema.json
```

Generated files:

- `output/robotic-gripper.manual.html`
- `output/robotic-gripper.manual.pdf`

## PoC Constraints

- JSON input only
- Minimal required fields for parts and steps
