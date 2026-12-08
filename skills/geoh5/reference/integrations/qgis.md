# geoh5 in QGIS (lessons from geoh5-qgis)

Source project: geoh5-qgis (QGIS 4.2.3, Qt6, Python 3.12, GDAL 3.13.3,
HDF5 1.14.6). Its `CLAUDE.md` has the full list; this is the part that carries
over to any QGIS/GIS integration.

## Reading inside QGIS

- Read with **GDAL multidim** (`osgeo.gdal`); it ships with QGIS. Do not import
  h5py or geoh5py at runtime: pip h5py 3.16 (HDF5 2.0) fails to load after QGIS
  loads HDF5 1.14, and geoh5py's pins clash with QGIS's pydantic 2.13. Use
  geoh5py only in tests to build fixtures and as an oracle.
- GeoImage bytes: ctypes against the HDF5 library GDAL loaded
  (`hdf5_blob.read_blob`), the only direct HDF5 use.
- Close datasets promptly so GA can keep writing to the file.

## Mapping objects to layers

| geoh5 | QGIS |
|---|---|
| Points | memory PointZ layer, one feature per vertex, vertex data as fields |
| Curve | no data: LineStringZ per chain (split at junctions); with data: one feature per segment, vertex channels as `<name>_start` / `<name>_end` |
| Surface | binary PLY mesh (numpy-written) opened with the `mdal` provider: real Z, vertex/face datasets. Not `mesh_memory` (no Z, not saved). Option: one PolygonZ per triangle with z_min/z_max/z_mean |
| Grid2D (horizontal only) | one single-band GeoTIFF per channel, rotated geotransform (object-types.md) |
| GeoImage | VRT over the extracted image with a corner-derived geotransform |
| Drillhole group | collars (PointZ), traces (LineStringZ), interval tables (LineStringZ per interval following the trace), depth tables (PointZ) |
| Block model, Octree, Drape model | not loaded (no voxel layer in QGIS) |

## QGIS gotchas

- Memory layers default to EPSG:4326 when the URI has no `crs=`; set an empty
  `QgsCoordinateReferenceSystem()` when the object has no CRS.
- `/vsimem` rasters break GDAL Processing tools (they run as subprocesses).
  Use real temp files; sweep old temp folders at start.
- Saved projects: memory layers reopen empty. Rebuild layers from the geoh5
  file on `readProject` (store path + UID + part as custom properties).
- TIN (`TINZ`) geometry works in memory but cannot be saved to GPKG/FGB/SHP.
- PyQGIS 4.2: never call `QgsPoint3DSymbol.setBillboardSymbol()` (double free);
  `QgsMeshLayer3DRenderer` is not exposed (build from XML via the 3D renderer
  registry).
- Mesh renderer settings getters return copies; set them back. Call
  `setClassificationMinimumMaximum()` before `setColorRampShader()`.
- Vector layers without a 3D renderer are draped on terrain; give each a
  rule-based 3D renderer with absolute clamping.
- Environment: conda-forge QGIS 4.2.3 needs `libabseil=20260526` pinned or
  `import qgis.core` fails with a DLL "procedure could not be found" error.
