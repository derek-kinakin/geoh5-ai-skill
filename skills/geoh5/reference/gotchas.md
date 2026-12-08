# Gotchas

Each entry: **symptom** → cause → fix. Tags as in `layout.md`. Most expensive
first.

## Reading structure

1. **Objects missing from the tree, or deleted objects reappearing.**
   `/GEOSCIENCE/Root` and `Groups/{root uid}` can be distinct groups with
   different child links [GA 4.7–4.8]. → Walk children from the **indexed**
   root group; use `Root` only when the index has no root. Never union both.
2. **Empty tree / KeyError on `Root` or `Groups`.** Many GA exports have no
   `Root`, no `Groups/`, no `Visualisation/` [GA]. Drillhole-only files have no
   `Objects/`. → Treat as a forest of indexed entities that no group links to.
3. **An entity in the tree is not in `Objects/` or `Groups/`.** Hierarchy-only
   entities exist [gv]. → Resolve each child link through the flat index, then
   fall back to the linked group itself.
4. **Wrong object kind (a Surface called "Topography", a Points called "pts").**
   Type `Name` is the writer's choice; geoh5py writes the entity's own name
   [GA, gpy]. → Identify by `Type/@ID` UID only.
5. **Unknown type UID** (GA "Tools" group, survey types). → Keep as
   unsupported; never crash. Table: `../data/type_uids.json`.
6. **UID mismatches.** Keys are braced lower-case, JSON fields can be
   braceless (`"Type ID"`, `"Object Type ID"`). → Normalise
   `"{" + s.strip("{}").lower() + "}"` everywhere.

## Values

7. **Channels silently dropped, or index errors.** GA does not store trailing
   no-data, so `Data` is shorter than the vertex/cell count [GA, confirmed on
   Points and Grid2D]. → Pad to the expected length with no-data.
8. **Huge negative or tiny values in plots.** No-data sentinels
   `1.17549435e-38` (float) and `-2147483648` (int) are stored literally. →
   Convert to NaN / mask; compare floats with `rtol=1e-6`.
9. **Channels with no values (X, Y, Z).** `Geometric` primitive channels have
   no `Data` dataset [GA]. → Skip them.
10. **Boolean read as int8, Referenced as signed int.** Decode by `Primitive
    type`, not dtype. Referenced is `<u4` (GA) or `<i4` (geoh5py).
11. **Strings come back as `bytes`** from h5py datasets. → `ds.asstr()[()]`.
12. **Key 0 shown as no-data.** Referenced key 0 is "Unknown", a real category.

## Geometry

13. **Grid2D shifted by half a cell.** `Origin` is the grid corner; values are
    cell-centred [GA, src].
14. **Grid2D rotated the wrong way.** `Rotation` is counter-clockwise (standard
    rotation matrix) even though geoh5py's docstring says clockwise [src,
    tested against `Grid2D.centroids`].
15. **Grid2D/BlockModel mirrored.** Cell sizes can be negative and block-model
    delimiters can descend [GA]. Keep signs in the direction vectors.
16. **Block model values scrambled.** Order is Z fastest, then U, then V:
    `values.reshape(nv, nu, nz)` [src, tested].
17. **`Vertices` treated as (n, 3).** It is a 1-D compound `{x, y, z}`. →
    `np.column_stack([v["x"], v["y"], v["z"]])`.
18. **Curve drawn as one zig-zag line.** `Cells` are independent segments; parts
    are connected components [GA].
19. **Bad triangles.** GA writes placeholder/degenerate surfaces [gv]. Validate.
20. **Coordinates off by ~0.5 m.** float32 somewhere in the pipeline. Keep
    float64, or subtract a local origin.

## Drillholes

21. **No drillholes found in `Objects/`.** Modern holes live in concatenated
    storage inside the drillhole group. Detect by `Concatenated object IDs`.
22. **Hole paths missing.** geoh5py-written files have no `Trace`. Desurvey with
    minimum curvature (drillholes.md).
23. **Wrong slice of a payload.** Index rows are not in hole order; payload is
    not contiguous by hole. Always use `Index/<channel>`.
24. **`Collar` parse error.** It is a string `"{x,y,z}"` in JSON, not an array.
25. **`End of hole` = 0.** Means unknown; use the deepest sample.
26. **Missing drillhole object type.** Not always in `Types/Object types`; fall
    back to the built-in UID `{7caebf0e-d16e-11e3-bc69-e4632694aa37}` [gv].
27. **`Attributes` vs `Attributes Jsons`.** geoh5 2.0 vs 2.1 label for the JSON
    records [gv]. Check both.
28. **Desurvey differs from geoh5py on sparse surveys.** geoh5py 0.13.1 adds
    50 m stations only when two or more intervals are ≥ 50 m, and interpolates
    azimuth without 360° wrap [src, tested]. Dense (10 m) GA surveys hide both.

## Display

29. **Colours wrong (blue/red swapped).** `<Colour>` is ARGB; byte order gives
    BGR [GA].
30. **Hidden objects shown, or visible objects hidden.** Use the `@Visible`
    attribute; ignore per-view `Visible` datasets (geoh5py overwrites
    `.visible` from them) [gv].
31. **Colour ramps look different from GA.** `Color map` values already include
    GA's equal-area/linear mapping; interpolate between stops, don't
    re-stretch.

## Tooling

32. **geoh5py import conflicts** (pydantic, h5py, numpy pins). See backends.md.
33. **h5py 3.16 fails inside QGIS** (`DLL load failed … _errors`): its wheel
    bundles HDF5 2.0. Use h5py ≤ 3.15 or GDAL.
34. **GDAL `ReadAsArray()` fails on strings / mixed compounds.** Use `Read()` or
    per-field `GetView('["Field"]')`. Opaque blobs are unreadable via GDAL.
35. **Git Bash mangles HDF5 paths** like `/GEOSCIENCE/Objects`: MSYS turns a
    leading `/` into a Windows path. Drop the leading slash
    (`GEOSCIENCE/Objects/…`) or set `MSYS_NO_PATHCONV=1`.
36. **Slow tree view on big files.** geoh5py `Workspace` loads all geometry on
    open. Read metadata with h5py; load geometry per object on demand.
37. **`ws.get_entity("2393…")` returns `[None]`.** geoh5py treats a `str` as a
    *name*. Pass `uuid.UUID(uid)` to look up by UID [src, tested].
38. **Windows: numpy crashes with `Windows fatal exception: code 0xc06d007f`**
    on the first matrix multiply when a conda env's `python.exe` is run
    without activating the env (e.g. from Git Bash). Use `mamba run -n <env>`.
