# Evidence and sample files

Where the facts in this skill come from. Last checked 2026-12-08 with
h5py 3.15.1 / HDF5 1.14.6 and geoh5py 0.13.1.

## Projects

| Project | What it contributed |
|---|---|
| geoh5-qgis (QGIS 4.2.3 plugin) | GDAL multidim reader, trailing no-data padding, colour/value maps, drillhole concatenated reading + desurvey, Root handling, QGIS lessons. Its `CLAUDE.md` and `docs/research/geoh5-qgis-plugin-research.md` (local only) |
| geoh5vista (PyVista converter, v0.13) | Hierarchy discovery (hierarchy-only entities, divergent roots, rootless forests), visibility policy, Grid2D/BlockModel maths, drillhole edge cases, geoh5py workarounds. README and CHANGELOG |
| geoh5py 0.13.1 (Mira Geoscience) | Type registry, NDV constants, geometry maths (`uvw_to_xyz`, `centroids`, `desurvey`), writer behaviour |

## Sample files examined

All GA files are `Version` 2.1. No geoh5 2.0 or 1.x file was available.

| File (repo/assets/…) | Writer | Shows |
|---|---|---|
| geoh5-qgis `GeoscienceANALYST_demo_data.geoh5` | GA 4.8.1 | Mira's Flin Flon demo project (distributed with GA) + a block model. Distinct Root; Points, Curves, Surfaces, Grid2D (rot 20°), GeoImage (JPEG blob), 2 drillhole groups, PropertyGroups, colour/value maps, truncated channels |
| geoh5-qgis `Hanson Lake.geoh5`, `Hanson Lake_noNDV.geoh5` | GA 4.5.2 / 4.9.0-alpha | Grid2D with truncated cell channels; no-Root export vs rooted file |
| geoh5vista `points/pts_test_a.geoh5`, `pts_test_b` | GA 4.7.1 | No Root; Boolean with value map; channels of 100 for 103 vertices |
| geoh5vista `surface/surface_b.geoh5` | GA 4.7.1 | CRS `EPSG:26914` in Metadata; `Cells` `<u4` |
| geoh5vista `surface/open_pit.geoh5`, `surface_a` | GA 4.7.1 | Distinct Root (open_pit) |
| geoh5vista `grid2d/grid2d_examples.geoh5` | GA 4.7.0 | 8 grids: dip 0/−0.0/−35/−90, rotation 325 vs −35, distinct Root |
| geoh5vista `grid2d/grid2d_test_a.geoh5` | GA | Multi-element property groups |
| geoh5vista `block_model/*.geoh5` | GA 4.3–4.7 | Delimiters ascending, irregular, descending Z; rotation −50; Referenced colour map |
| geoh5vista `drillholes/dh_test_a`, `dh_test_b` | GA 4.7.1 | Concatenated storage, `Attributes Jsons`, Trace/TraceDepth, Static-Survey depth table, text intervals |
| geoh5vista `slicer/test_slicer.geoh5` | GA 4.7.0 | Tools group, Slicer XML, Surface typed "Topography" |
| geoh5vista `workspace/*.geoh5` | GA 4.3–4.7 | Mixed projects; `workspace_test_file` is converted from OMF's MIT-licensed test file |
| geoh5vista `other formats/EM072_clipped.geoh5` | geoh5py-like (`GA Version` "1") | Object type named after the object; `Cells` `<i4` |
| generated with geoh5py 0.13.1 (scratch) | geoh5py | Octree, DrapeModel, Colour, DateTime, Text, legacy-free concatenated drillholes without Trace, type names = entity names, `<f8` floats, `<i8` curve cells |

These files are not copied into this repo: most are client/demo data whose
redistribution terms have not been checked. Tests that need real GA files
read them from `GEOH5_SAMPLES` (see the repo README) and are skipped if it is
not set.

## Re-checking a fact

```bash
python skills/geoh5/scripts/inspect_geoh5.py FILE              # tree
python skills/geoh5/scripts/inspect_geoh5.py FILE --raw GEOSCIENCE/Types --depth 2
```
