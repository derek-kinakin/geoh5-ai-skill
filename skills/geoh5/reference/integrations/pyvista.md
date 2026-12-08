# geoh5 in PyVista / VTK (lessons from geoh5vista)

Source project: geoh5vista 0.13 (geoh5py 0.13.1, h5py ≥ 3.15, numpy 2.4,
PyVista 0.49.2). Its README documents every conversion rule in detail.

## Mapping

| geoh5 | PyVista |
|---|---|
| Points | `PolyData` / `PointSet` |
| Curve | `PolyData` lines; `Line Index` cell array = connected component |
| Surface | `PolyData` triangles (validated) |
| Grid2D | `ImageData` with `(nu+1, nv+1, 1)` **points** and values as **cell data** (U fastest). Signed sizes go in the direction matrix; spacing stays positive |
| Block model | `ImageData` if each axis is uniformly spaced, else `StructuredGrid`; descending axes reversed for positive volumes, cell data reordered to match |
| Drillholes | nested `MultiBlock` per hole: `collar`, `trace`, `intervals`, `points` |
| Label | two-point line (label → target), text in `user_dict` |
| Slicer | plane from Visual Parameters |

## Lessons

- **Metadata-only discovery**: build the tree/catalogue with h5py (links,
  attributes, type records, Visual Parameters) and load geometry only for
  selected entities. geoh5py `Workspace` loads everything on open.
- Selective drillhole reading: read the index arrays in full, then only the
  selected holes' payload slices.
- VTK points are float32 by default → UTM coordinates lose ~0.5 m. Keep
  float64 (`pv.PolyData(points.astype(np.float64))`) and check after every
  filter.
- VTK rejects non-ASCII string arrays: raise a clear error rather than
  silently dropping text.
- Keep validity arrays (`<name>__valid`) next to values so a real 0/False is
  distinguishable from no-data after conversion.
- `MultiBlock.save` loses nested metadata; geoh5vista packs it into a root
  registry (`save_drillholes` / `read_drillholes`).
- Drillhole densification: bound chord error (`curve_tolerance=0.01` units) and
  depth step (≤ 5 units) when sampling the desurveyed path.
