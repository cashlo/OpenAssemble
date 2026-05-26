# OpenAssemble

OpenAssemble is a standard assembly package format and documentation toolchain for:

- Automatic assembly by 3D printers and robot arms
- Human-readable build manuals (web + PDF)

## Included

- Format specification: `spec/OpenAssemble-1.0.md`
- JSON Schema: `spec/schema/openassemble-1.0.schema.json`
- XML XSD: `spec/schema/openassemble-1.0.xsd`
- JSON example: `examples/robotic-gripper.openassemble.json`
- XML example: `examples/robotic-gripper.openassemble.xml`
- Manual generator CLI: `tools/openassemble_manual_generator.py`

## Install

```bash
pip install -r requirements.txt
```

## Generate Manuals

From JSON input:

```bash
python tools/openassemble_manual_generator.py \
  --input examples/robotic-gripper.openassemble.json \
  --outdir output \
  --formats web pdf \
  --validate \
  --json-schema spec/schema/openassemble-1.0.schema.json
```

From XML input:

```bash
python tools/openassemble_manual_generator.py \
  --input examples/robotic-gripper.openassemble.xml \
  --outdir output \
  --formats web pdf
```

Generated files:

- `output/robotic-gripper.manual.html`
- `output/robotic-gripper.manual.pdf`

## Notes

- The generator accepts OpenAssemble JSON and XML.
- JSON validation uses JSON Schema (`--validate`).
- XML input is parsed into OpenAssemble internal JSON model, then rendered.

