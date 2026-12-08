# Choosing how to read (and write) geoh5

| Backend | Install | Good for | Watch out for |
|---|---|---|---|
| **geoh5py** (Mira) | `pip install geoh5py` / conda-forge | Writing files GA opens; full object model; desurvey | Very tight pins; eager loading; the quirks below |
| **h5py + numpy** | small | Fast, selective, dependency-light readers | You implement the format rules (this skill) |
| **GDAL multidimensional API** | ships with QGIS/GDAL | Zero-install inside QGIS or other GDAL hosts | Compound/string quirks; cannot read opaque blobs |
| **ctypes against libhdf5** | none if HDF5 is loaded | The one thing GDAL can't do: opaque blobs | Must match the host's HDF5 build |
| HDF5 C/C++/Rust/JS libraries | varies | Non-Python tools | Same rules; vlen strings and compounds need care |

## geoh5py

- Version seen: 0.13.1 (Python ≥ 3.12, < 3.15). Pins (0.13.1):
  `h5py >=3.15,<3.16`, `numpy >=2.4,<2.5`, `pydantic >=2.12,<2.13`,
  `Pillow >=12.2,<13`, `psutil >=7.2.2,<7.3`. conda-forge had 0.13.0 when
  checked; `pip install --no-deps geoh5py==0.13.1` on top works.
- Open read-only: `Workspace(path, mode="r")`. Use it as a context manager so
  the file closes.
- **Opening a Workspace loads geometry arrays for everything** [gv]. For a
  catalogue or tree view of a large file, walk HDF5 metadata with h5py.
- `Workspace.fetch_children` / `H5Reader.fetch_uuids` only see the flat index,
  not hierarchy-only entities [gv].
- geoh5py 0.13 overwrites `entity.visible` from per-view datasets: read the
  `Visible` attribute yourself [gv].
- geoh5py 0.13 crashes on concatenated `Index` rows without a payload; geoh5vista
  monkey-patches `H5Reader.fetch_concatenated_values` [gv].
- Type lookup table: `geoh5py.workspace.workspace.TYPE_UID_TO_CLASS`.
- Useful oracles for tests: `Grid2D.centroids`, `BlockModel.centroids`,
  `Drillhole.desurvey(depths)`, `FLOAT_NDV`, `INTEGER_NDV`
  (`geoh5py.shared`).

## h5py

- `h5py.File(path, "r")`. Close promptly: GA may hold the file and want to
  write to it. HDF5 file locking on Windows when GA has the file open is
  untested; if opening fails, try `locking=False` (read-only) or copy first.
- Strings: attributes come back as `str`; **datasets return `bytes`** — use
  `ds.asstr()[()]`. Compound string fields also come back as `bytes`.
- Compounds: `ds[:]` returns a structured array; `v["x"]`.
- Opaque blobs: `ds.dtype.kind == "V"` with no fields; `ds[0].tobytes()`.
- Hard-link identity: `a.id == b.id`.
- **h5py 3.16 wheels bundle HDF5 2.0.0**; 3.15.1 and 3.14 bundle 1.14.6.
  Inside a host that already loaded HDF5 1.14 (QGIS 4.2.3), h5py 3.16 fails
  with `DLL load failed while importing _errors`. Pin `h5py<3.16` for such hosts.

## GDAL multidimensional API (`osgeo.gdal`)

```python
ds = gdal.OpenEx(path, gdal.OF_MULTIDIM_RASTER | gdal.OF_READONLY)
project = ds.GetRootGroup().OpenGroup("GEOSCIENCE")
```

- `GetGroupNames()`, `GetMDArrayNames()`, `GetAttributes()` → `attr.Read()`.
- `Vertices` → `ReadAsArray()` gives a structured array (`x`, `y`, `z`).
- **Compound attributes** (`Origin`) come back as raw bytes from `Read()`;
  decode with the datatype's component offsets (`np.frombuffer(raw, "<f8")`
  for x,y,z).
- **String datasets** (`Metadata`, Text data, `Concatenated object IDs`) need
  `MDArray.Read()` (returns a list of str); `ReadAsArray()` fails.
- **Compounds mixing numbers and strings** (`Value map`, `Index/<channel>`):
  read per field: `arr.GetView('["Key"]').ReadAsArray()`,
  `arr.GetView('["Value"]').Read()`.
- The per-view `Visible` compound `(ViewID str, Visible)` cannot be read by any
  method (not needed).
- **Opaque datasets (GeoImage image bytes) cannot be read.** Workaround:
  ctypes against the `hdf5.dll`/`libhdf5` GDAL already loaded (`H5Fopen`,
  `H5Dopen2`, `H5Dread`), which needs a thread-safe HDF5 build (QGIS's is).
  See geoh5-qgis `src/geoh5_qgis/hdf5_blob.py`.
- Release the dataset (`del`) to close the file.

## Writing

Use geoh5py unless there is a strong reason not to; see writing.md.
