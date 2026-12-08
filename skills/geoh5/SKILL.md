---
name: geoh5
description: Read, write, inspect or convert geoh5 files (Mira Geoscience GEOSCIENCE ANALYST / Geoscience INTEGRATOR projects, *.geoh5, HDF5-based). Use whenever a task mentions geoh5, GEOSCIENCE ANALYST (GA), geoh5py, or needs a reader/writer, converter, viewer or plugin (QGIS, PyVista, VTK, GDAL, C++, JS…) for these files — including drillholes, Grid2D, block models, surfaces, curves, points, colour maps and GA display settings. Gives the verified HDF5 layout, per-object geometry rules, a gotcha list, an inspection script and tested h5py reference code.
---

# geoh5

A `.geoh5` file is an HDF5 file written by GEOSCIENCE ANALYST (GA) or Mira's
Python library **geoh5py**. This skill records what real files contain,
checked against GA 4.3–4.9 files and geoh5py 0.13.1, including where they
differ from the official spec
(https://mirageoscience-geoh5py.readthedocs-hosted.com/en/stable/content/geoh5_format/).

## First: look at the file

Binary files can't be read directly. Dump the structure as text:

```bash
python scripts/inspect_geoh5.py FILE              # entity tree, types, data channels
python scripts/inspect_geoh5.py FILE --json       # same, machine-readable
python scripts/inspect_geoh5.py FILE --raw GEOSCIENCE/Objects --depth 2   # raw HDF5
```

(paths relative to this skill's folder; needs only h5py + numpy; read-only).
In Git Bash write HDF5 paths without the leading `/`.

## Rules that prevent most bugs

1. One project group (`/GEOSCIENCE`). Entities live in flat indexes
   `Groups/{uid}`, `Objects/{uid}`, `Data/{uid}`; the tree is hard links
   (`parent/Objects/{uid}`, `object/Data/{uid}`).
2. **Tree root:** use the indexed root group `Groups/{Root@ID}`; `/Root` can be a
   distinct group with stale links. No `Root` at all is common → read as a forest.
3. **Identify kinds by `Type/@ID` UID**, never by type name (geoh5py names a
   type after the object). Table: [data/type_uids.json](data/type_uids.json).
4. UIDs are braced lower-case in keys, braceless in some JSON. Normalise.
5. `Vertices` is a 1-D compound `{x,y,z}` (f8), not (n, 3). Keep float64.
6. **Channels can be shorter than the object**: GA drops trailing no-data. Pad.
7. No-data: float `1.17549435e-38` (compare with rtol 1e-6), integer
   `-2147483648`. Decode by `Primitive type`, not dtype. Skip `Geometric`
   channels (no `Data`).
8. Grid2D: `Origin` is the **corner**, values are cell-centred, **U fastest**,
   `Rotation` counter-clockwise degrees, `Dip` about U, sizes may be negative.
9. Block model: values **Z fastest, then U, then V**; delimiters may be
   irregular or descending.
10. Drillholes (geoh5 ≥ 2.0) are not in `Objects/`: a drillhole group holds them
    in **concatenated storage** (`Concatenated object IDs`, `Concatenated Data/
    Index/<channel>` → payload slices). geoh5py files have no `Trace`: desurvey.
11. Visibility = entity `@Visible` attribute (missing = visible); ignore per-view
    `Visible` datasets. Colour = `<Colour>` ARGB int in the object's
    `Visual Parameters` XML (byte order gives BGR — don't).
12. CRS: entity `Metadata` JSON → `Coordinate Reference System.Current.Code`;
    usually absent.
13. Open read-only and close promptly; GA may have the file open.
14. To **write** files GA opens, use geoh5py (see writing.md).

## Reference files (read what the task needs)

| File | Read when |
|---|---|
| [reference/layout.md](reference/layout.md) | Any reader: HDF5 tree, attributes, dtypes, Root layouts, types |
| [reference/object-types.md](reference/object-types.md) | Geometry of Points, Curve, Surface, Grid2D, Block Model, GeoImage, Octree, Drape, Label, Slicer |
| [reference/data.md](reference/data.md) | Data channels, primitive types, no-data, padding, value/colour maps, property groups |
| [reference/drillholes.md](reference/drillholes.md) | Drillhole groups, JSON records, interval/depth tables, minimum-curvature desurvey |
| [reference/display.md](reference/display.md) | Visibility, object colour, Visual Parameters XML, CRS, units, precision |
| [reference/backends.md](reference/backends.md) | Choosing geoh5py vs h5py vs GDAL vs ctypes; dependency pins and clashes |
| [reference/writing.md](reference/writing.md) | Writing or editing geoh5 (what's known, what isn't) |
| [reference/gotchas.md](reference/gotchas.md) | Debugging: symptom → cause → fix |
| [reference/integrations/qgis.md](reference/integrations/qgis.md) | QGIS / GIS plugins |
| [reference/integrations/pyvista.md](reference/integrations/pyvista.md) | PyVista / VTK / 3D viewers |
| [reference/sources.md](reference/sources.md) | Evidence behind each fact; sample files |

Evidence tags in the references: **[GA]** seen in GA-written files, **[gpy]**
geoh5py-written files, **[src]** geoh5py source, **[gv]** found in geoh5vista,
**[inferred]** not proven. Trust them in that order.

## Reference code

The `geoh5-ai` repository holding this skill also has a small, tested reader
(h5py + numpy only, Python ≥ 3.12) at `../../src/geoh5_ai/` (relative to this
folder):

| Module | Functions |
|---|---|
| `reader.py` | `open_geoh5`, `read_tree`/`walk` (all Root layouts, hierarchy-only entities), `read_vertices`, `read_cells`, `read_channels` (typed, padded, value/colour maps), `object_colour`, `is_visible`, `read_crs` |
| `geometry.py` | `read_grid2d_frame`, `grid2d_centroids`, `grid2d_geotransform`, `read_block_model_frame`, `block_model_centroids`, `block_model_array`, `curve_parts` |
| `drillholes.py` | `read_drillhole_group` (holes, traces, interval/depth tables), `minimum_curvature`, `positions_at` |

It is checked against geoh5py (centroids, desurvey, values) and against real
GA files. Copy or port it rather than re-deriving the rules; in another
language, port the functions one-to-one.

```python
from geoh5_ai import open_geoh5, read_tree, walk, read_vertices, read_channels

with open_geoh5("project.geoh5") as project:
    for node in walk(read_tree(project)):
        if node.kind == "Points":
            obj = project.file[node.path]
            xyz = read_vertices(obj)
            channels = {c.name: c.values for c in read_channels(project, obj)}
```

## When you learn something new

If a file contradicts these notes or shows something new, tell the user and
suggest recording it in the geoh5-ai repo (reference file + evidence tag +
sample file), so the next agent knows.
