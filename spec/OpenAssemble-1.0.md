# OpenAssemble PoC Standard v1.0

OpenAssemble PoC is a minimal JSON format for assembly automation and manual generation.

## Scope

- JSON only
- Mesh-based parts (for example STL paths)
- Ordered assembly steps
- Action list per step

## Required Top-Level Fields

- `standard`: must be `OpenAssemble`
- `version`: semantic version, for PoC use `1.0.0`
- `metadata.title`: manual title
- `parts`: list of parts
- `steps`: list of ordered steps

## Part (required fields)

- `id`
- `name`
- `mesh.uri`

Optional:
- `quantity` (default `1`)
- `mesh.format` (default `stl`)

## Step (required fields)

- `id`
- `sequence`
- `title`
- `actions`

Optional:
- `description`
- `partsUsed`

## Action (required fields)

- `type`: one of `pick`, `place`, `align`, `fasten`, `inspect`

Optional:
- `targetPartId`
- `targetFrame`
- `mating.position`: `[x, y, z]`
- `mating.orientationRPY`: `[roll, pitch, yaw]` in degrees
- `boltPositions`: list of bolt coordinates `[[x, y, z], ...]`
- `boltOrientationsRPY`: list of bolt orientations `[[roll, pitch, yaw], ...]`

Rule:
- If `type` is `fasten`, `boltPositions` and `boltOrientationsRPY` are required.

## Validation

- JSON Schema: `spec/schema/openassemble-1.0.schema.json`

## Extension

- `.openassemble.json`

## Minimal Example

```json
{
  "standard": "OpenAssemble",
  "version": "1.0.0",
  "metadata": { "title": "Demo Assembly" },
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
        { "type": "place", "targetPartId": "base", "targetFrame": "fixture_1" }
      ]
    }
  ]
}
```
