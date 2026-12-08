# Writing geoh5 files

**Status: thin.** Our projects mostly read geoh5. What follows is what is
known; anything not listed is unverified. Check a written file by opening it
in GEOSCIENCE ANALYST before relying on it.

## Recommended: write with geoh5py

```python
import numpy as np
from geoh5py.groups import ContainerGroup
from geoh5py.objects import Points
from geoh5py.workspace import Workspace

xyz = np.array([[0.0, 0.0, 0.0], [10.0, 5.0, -2.0]])  # (n, 3) float64
au = np.array([0.5, 1.2])
keys = np.array([1, 2])
rock = {
    "type": "referenced",
    "values": keys.astype(np.uint32),
    "value_map": {1: "granite", 2: "basalt"},
}

with Workspace.create("out.geoh5") as ws:  # or Workspace("existing.geoh5")
    folder = ContainerGroup.create(ws, name="results")
    pts = Points.create(ws, name="samples", vertices=xyz, parent=folder)
    pts.add_data({"Au": {"values": au}, "rock": rock})
```

geoh5py handles the flat index, child links, `Root`, `Types` and hard links.
It is Mira Geoscience's own library for GA files, so its output is the safest
way to make files GA opens. geoh5vista writes through it.

## What geoh5py writes differently from GA [gpy]

| Item | geoh5py 0.13 | GA |
|---|---|---|
| `GA Version` | `"1"` | real version string |
| `Distance unit` | `"meter"` | `"metres"` |
| Object/group type `Name` | the entity's own name | canonical type name |
| Float data | `<f8` (even when given float32) | `<f4` |
| Referenced data | `<i4` | `<u4` |
| `Cells` | follows the input array (`int64` → `<i8`; a `uint32` surface was stored `<i4`) | `<u4` |
| Data type `Units` | not written | written |
| `Visual Parameters` | none unless you add them | always |
| Drillhole `Trace`/`TraceDepth` | not written (readers must desurvey) | written |
| `Visualisation/`, per-view `Visible` | none | present |
| Trailing no-data | stored in full | truncated |

## Known rules for writers

- Keep coordinates float64. geoh5vista once wrote VTK float32 points and
  rounded UTM coordinates by ~0.5 m; the loss cannot be undone later.
- One value per vertex/cell: split multi-component arrays
  (`Normals` → `Normals_x/_y/_z`). geoh5py writes uint8 RGB/RGBA arrays as
  `Colour` data on Points, Curve, Grid2D, BlockModel.
- Grid2D: values in U-fastest order, cell-centred; write `origin` as the
  **corner**, not the first cell centre (a half-cell shift otherwise).
- Block model: values in Z-fastest, then U, then V order (object-types.md).
- Object colour: `entity.add_default_visual_parameters()` then
  `entity.visual_parameters.colour = [r, g, b]` (geoh5py ≥ 0.12.1 uses RGB).
- Units: geoh5py 0.13 does not write `Units`; set the attribute with h5py
  afterwards if needed [inferred].
- CRS: write `{"Coordinate Reference System": {"Current": {"Code": "EPSG:…",
  "Name": "…"}}}` to the entity `Metadata` (geoh5py:
  `entity.coordinate_reference_system = {...}` [src]).
- Close the workspace (context manager) before GA opens the file. Do not write
  to a file GA has open [inferred: HDF5 has no concurrent writers].

## Unknown / untested

- Files written from scratch with raw h5py (no geoh5py): which attributes GA
  requires. Not tried.
- Whether GA needs `Visualisation/` or per-view `Visible` datasets (geoh5py
  files have neither and open fine).
- Writing concatenated drillholes outside geoh5py.
- Editing a GA file in place without losing GA-only metadata.
