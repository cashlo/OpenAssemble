# OpenAssemble Standard v1.0

OpenAssemble is a neutral assembly instruction format for automated systems (3D printers, robot arms, machine vision) and human-facing build manuals.

## Goals

- Describe parts and mesh references (STL/OBJ/3MF).
- Define ordered assembly steps for robots and humans.
- Carry machine-friendly motion and process hints.
- Support deterministic manual generation for web and PDF.

## Package Identity

- `standard`: Always `OpenAssemble`.
- `version`: Semantic version for the format. Current: `1.0.0`.
- `units`: Base unit set, typically `mm`.
- `metadata`: Product and authoring info.

## Core Concepts

### Part

Represents one physical component.

Required fields:
- `id` (unique)
- `name`

Recommended fields:
- `mesh.uri`: Relative or absolute path to mesh (for example `meshes/base.stl`).
- `material`, `quantity`, `mass_g`, `color`.
- `source`: Printing or procurement info.

### Assembly Step

Ordered instruction unit.

Required fields:
- `id` (unique)
- `sequence` (integer)
- `title`
- `actions` (one or more)

Optional fields:
- `description`
- `partsUsed`
- `toolsRequired`
- `estimatedTimeSec`
- `safety`
- `qualityChecks`

### Action

Machine-action atom that can be translated to robot programs and human text.

Required:
- `type` (for example: `pick`, `place`, `align`, `fasten`, `adhere`, `inspect`, `wait`)

Optional:
- `targetPartId`
- `targetFrame`
- `pose`: Position and orientation
- `forceN`
- `torqueNm`
- `durationSec`
- `parameters`: Type-specific free-form key/value object

## Coordinate Frames

The `frames` block defines named coordinate systems.

Recommended:
- `world` frame as root.
- Per-jig/per-fixture frames.
- `transform` values as `[x, y, z, roll, pitch, yaw]` in base units and degrees.

## Validation Artifacts

- JSON Schema: `spec/schema/openassemble-1.0.schema.json`
- XML XSD: `spec/schema/openassemble-1.0.xsd`

## File Extensions

Recommended:
- JSON: `.openassemble.json`
- XML: `.openassemble.xml`

## Minimal JSON Example

```json
{
  "standard": "OpenAssemble",
  "version": "1.0.0",
  "units": "mm",
  "metadata": {
    "title": "Demo Assembly"
  },
  "parts": [
    {
      "id": "base",
      "name": "Base Plate",
      "mesh": { "uri": "meshes/base.stl", "format": "stl" }
    }
  ],
  "steps": [
    {
      "id": "s1",
      "sequence": 1,
      "title": "Place base",
      "actions": [
        { "type": "pick", "targetPartId": "base" },
        { "type": "place", "targetPartId": "base", "targetFrame": "world" }
      ]
    }
  ]
}
```

