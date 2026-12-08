# Object types: geometry and data order

Tags as in `layout.md`: **[GA]** real GA files, **[gpy]** geoh5py-written files,
**[src]** geoh5py 0.13.1 source, **[gv]** found and tested in geoh5vista
(not re-checked here), **[inferred]**. Type UIDs are in `../data/type_uids.json`.

Every object stores data channels by **association**: `Vertex` (one value per
vertex), `Cell` (one per cell: segment, triangle, grid cell, block), `Object`
(one value, or a short array, for the whole object). Values are in the same
order as `Vertices` / `Cells` / the grid's cell order below. The stored array
can be **shorter** than the vertex or cell count (see data.md, "Trailing
no-data").

## Summary

| Type | UID | Geometry stored as | Cell data order |
|---|---|---|---|
| Points | `{202c5db1-a56d-4004-9cad-baafd8899406}` | `Vertices` | — |
| Curve | `{6a057fdc-b355-11e3-95be-fd84a7ffcb88}` | `Vertices` + `Cells` (m, 2) segments | per segment |
| Surface | `{f26feba3-aded-494b-b9e9-b2bbcbe298e1}` | `Vertices` + `Cells` (m, 3) triangles | per triangle |
| Grid2D ("2D grid") | `{48f5054a-1c5c-4ca4-9048-80f36dc60a06}` | attributes only | U fastest, then V |
| Block Model | `{b020a277-90e2-4cd7-84d6-612ee3f25051}` | `Origin`, `Rotation` + delimiter datasets | Z fastest, then U, then V |
| GeoImage | `{77ac043c-fe8d-4d14-8167-75e300fb835a}` | 4 corner `Vertices` + embedded image | — |
| Octree | `{4ea87376-3ece-438b-bf12-3479733ded46}` | attributes + `Octree Cells` | per octree cell |
| Draped Model | `{c94968ea-cf7d-11eb-b8bc-0242ac130003}` | `Prisms` + `Layers` | per layer cell |
| Label | `{e79f449d-74e3-4598-9c9c-351a28b8b69e}` | attributes + Visual Parameters XML | — |
| Slicer | `{238f961d-ae63-43de-ab64-e1a079271cf5}` | Visual Parameters XML only | — |
| Drillhole | `{7caebf0e-d16e-11e3-bc69-e4632694aa37}` | collar + surveys (see drillholes.md) | intervals / depths |

## Points [GA]

`Vertices` compound `{x,y,z}` f8, shape (n,). Convert:
`np.column_stack([v["x"], v["y"], v["z"]])`. Vertex data has n values.

## Curve [GA]

- `Cells` (m, 2) vertex indices; **each row is one segment**. There is no
  `Parts` dataset in GA files. A curve's separate polylines are the
  **connected components** of the segment graph [GA, gv]. Chain segments into
  polylines yourself; split at junctions (vertices of degree ≠ 2).
- GA writes `Cells` as `<u4`; geoh5py writes `<i8`.
- Cell data: one value per segment. Vertex data: one per vertex.
- Attribute `Current line property ID` (UID, all zeros when unset) [GA].

## Surface [GA]

- `Cells` (m, 3) triangle vertex indices, `<u4` [GA] or `<i4` [other writers].
- GA can write placeholder/degenerate surfaces (zero area, out-of-range or
  repeated indices) [gv]. Validate indices `< n_vertices` and drop degenerate
  triangles before handing to a mesh library.
- Closed solids are ordinary Surfaces (no "solid" flag).

## Grid2D [GA, src, tested]

Attributes on the object group:

| Attribute | Type | Meaning |
|---|---|---|
| `Origin` | compound `{x,y,z: <f8}` scalar | **corner** of the grid (not a cell centre) |
| `U Count`, `V Count` | i4 | number of cells |
| `U Size`, `V Size` | f8 | cell size; **may be negative** |
| `Rotation` | f8 | degrees about Z, **counter-clockwise from +X (east)** in the maths, whatever geoh5py's docstring says ("clockwise") |
| `Dip` | f8 | degrees about the U axis; GA stores e.g. `-35`, `-90`, `-0.0` |
| `Vertical` | i1 | 1 = vertical section (geoh5py then uses dip = +90) |

No `Vertices` or `Cells`. Values are **cell-centred**, `U Count × V Count`
values, **U fastest** (index = iu + nu·iv).

Cell centres, exactly as geoh5py computes them (`GridObject.uvw_to_xyz`):

```python
u = (np.arange(nu) + 0.5) * u_size  # local cell centres
v = (np.arange(nv) + 0.5) * v_size
uu, vv = np.meshgrid(u, v)  # shape (nv, nu) -> ravel is U-fastest
local = np.c_[uu.ravel(), vv.ravel(), np.zeros(nu * nv)]
dip_deg = 90.0 if vertical else dip
Rz = rot_z(np.deg2rad(rotation))  # [[c,-s,0],[s,c,0],[0,0,1]]
Rx = rot_x(np.deg2rad(dip_deg))  # [[1,0,0],[0,c,-s],[0,s,c]]
xyz = (Rz @ (Rx @ local.T)).T + origin
```

So the U axis is `(cos r, sin r, 0)` and the V axis is
`Rz @ (0, cos d, sin d)`. A negative dip tilts V downward.

**Horizontal grid → GDAL raster** (north-up readers expect row 0 at the top,
i.e. at the far-V edge):

```python
c, s = cos(r), sin(r)
x0, y0, _ = origin
ve = nv * v_size
geotransform = (
    x0 - ve * s,
    u_size * c,
    v_size * s,
    y0 + ve * c,
    u_size * s,
    -v_size * c,
)
band = values.reshape(nv, nu)[::-1]  # flip V so row 0 is the top
```

Only `Vertical == 0` and `|Dip| < 1e-6` grids can be map rasters; dipping and
vertical grids need 3D cells (or a section view).

## Block Model [GA, src]

Attributes: `Origin` (compound x,y,z), `Rotation` (degrees about Z, same sense
as Grid2D). No dip. Datasets: `U cell delimiters`, `V cell delimiters`,
`Z cell delimiters` (f8), each `n + 1` long, **relative to the origin**, may
start at a non-zero offset and may be **descending** (negative cell sizes).

- Cells: `nu = len(U delimiters) - 1`, etc. Values: `nu·nv·nz`.
- **Order: Z fastest, then U, then V.** index = iz + nz·(iu + nu·iv).
  (geoh5py: `np.meshgrid(u_centres, v_centres, z_centres)` then `ravel`.)
  To get a `(nu, nv, nz)` array: `values.reshape(nv, nu, nz).transpose(1, 0, 2)`.
- Cell centres in local coords are the midpoints of consecutive delimiters;
  world = `rot_z(rotation) @ local + origin`.
- Delimiters usually start at 0 and ascend (origin = bottom corner), but GA
  files also have descending Z (origin z = 350, Z delimiters 0, -50 … -3500 in
  `bm_reference_values_test`) and irregular spacing (U steps 313.7, 241.3, …)
  [GA].

## GeoImage [GA]

- `Vertices` (4,): corners **top-left, top-right, bottom-right, bottom-left**
  of the image (pixel (0, 0) = top-left).
- `Cells` (2, 4) `[[0,1,2,0],[0,2,3,0]]` (two triangles, padded) [GA].
- The image is a `Filename` data channel named `GeoImageMesh_Image`
  (association Object). Its `Data` holds the file name (e.g. `…_prop.jpg`);
  the bytes are an **opaque** dataset of that name in the same data group:
  `Data/{uid}/<file name>`, dtype `|V<nbytes>`, shape (1,). Read with
  `bytes(ds[0])` in h5py (`ds[0].tobytes()`).
- geoh5py can also georeference through TIFF tags 33550/33922 [src].
- A tilted image has corners at different z; a warped one has corners that
  are not a parallelogram.

## Octree [gpy, src]

Attributes `Origin`, `Rotation`, `NU`, `NV`, `NW` (base cell counts, i4),
`U Cell Size`, `V Cell Size`, `W Cell Size` (f8). Dataset `Octree Cells`
compound `{I, J, K, NCells: <i4}`: each row is a cube with corner index
(I, J, K) in base-cell units and edge `NCells` base cells. Cell data follows
row order. Not seen in GA sample files.

## Draped Model [gpy, src]

`Prisms` compound `{Top easting, Top northing, Top elevation: f8, First layer,
Layer count: i4}` (one prism column per row) and `Layers` compound
`{I, K: i4, Bottom elevation: f8}` (I = prism index, K = layer index). Cell
data follows `Layers` order. Not seen in GA sample files.

## Label [gv]

Positions are raw object attributes `Label position` and `Target position`
(geoh5py does not model them). The text is the `<Text>` element of the
object's Visual Parameters XML.

## Slicer [GA, gv]

No geometry datasets. The plane lives in Visual Parameters XML:
`<Position>100;{x,y,z}</Position>` and `<Orientation>{nx,ny,nz}</Orientation>`
(normal). GA nests Slicers in a "Tools" group (type UID
`{a2befc38-3207-46aa-95a2-16b40117a5d8}`, not in geoh5py) inside a Container.

## Drillholes

Modern files (geoh5 ≥ 2.0) store holes inside a Drillholes group in
**concatenated storage**, not as `Objects/{uid}`. See drillholes.md.

## Survey and other types

geoh5py knows ~30 survey types (airborne TEM/FEM, MT, ZTEM, DC electrodes,
gravity, magnetics, Maxwell plate, VP model…). They are Points/Curve-like
objects with extra metadata. Treat them as unsupported unless needed; their
UIDs are in `type_uids.json`.
