# Drillholes: concatenated storage and desurveying

Tags as in `layout.md`. Checked against GA 4.7–4.8 files (`dh_test_a`,
`dh_test_b`, the GA demo project) and a geoh5py 0.13.1-written file.

## Where holes live

In geoh5 ≥ 2.0, holes are **not** `Objects/{uid}` entries. A drillhole group
(group type `Drillholes`, `{825424fb-c2c6-4fea-9f2b-6cd00023d393}`) holds all
its holes and their data in shared ("concatenated") arrays. Detect a
drillhole group by the dataset `Concatenated object IDs`, not by type name.

```
Groups/{group uid}/
├── Concatenated object IDs          vlen str (n_holes,) braced hole UIDs
├── Concatenated Data/
│   ├── Attributes Jsons             vlen str: one JSON record per hole, channel
│   │                                and property group  ("Attributes" in geoh5 2.0)
│   ├── Surveys                      compound {Depth, Azimuth, Dip: <f4, Info: str}
│   ├── Trace                        compound {x,y,z: <f8}   GA only (desurveyed path)
│   ├── TraceDepth                   <f8                     GA only
│   ├── Property Group IDs           vlen str (hole -> its property-group UIDs)
│   ├── Index/<channel>              compound {Start index: <u4, Size: <u4,
│   │                                          Object ID: str, Data ID: str}
│   └── Data/<channel>               payload arrays, one per channel NAME
├── Data/                            group-level data (rare)
├── Metadata, Type, Visible
```

`Trace`, `TraceDepth`, `Surveys`, `Property Group IDs` are directly under
`Concatenated Data/` [GA, gpy]; channel payloads are under `Concatenated Data/Data/`.
geoh5vista found writers that put channel payloads directly under
`Concatenated Data/` [gv]. Look in both.

### Index → slice

For channel `<name>` and hole `H`: find the `Index/<name>` row with
`Object ID == H` (and `Data ID == channel uid` when channel names repeat); its
values are `payload[start : start + size]`.

- Index rows are **not in hole order**, and payload slices are not contiguous
  by hole. Always go through the index.
- Hole-level rows (`Surveys`, `Trace`, `Property Group IDs`) have
  `Data ID = {00000000-0000-0000-0000-000000000000}`.
- Channel name → dataset name. Names containing `/` are stored with
  U+2044 FRACTION SLASH (`⁄`) in place of `/` [gv]; map back for display.
- Some writers leave `Index` rows with no payload array. geoh5py 0.13 crashes on
  these; treat as absent [gv].
- In every sample file each `Index/<name>` has at most one row per hole. Payload
  datasets are keyed by channel *name*, so match on `(Object ID, Data ID)` when
  you can and fall back to `Object ID` [inferred: guards against repeated names].
- The fraction-slash names, missing payloads and payloads directly under
  `Concatenated Data/` were handled in geoh5vista for files outside this sample
  set; none of the sample files show them.

### JSON records (`Attributes Jsons`)

Three kinds, told apart by keys:

**Hole** (has `Collar`):
```json
{"ID": "{115f…}", "Name": "FFS033", "Object Type ID": "7caebf0e-d16e-11e3-bc69-e4632694aa37",
 "Collar": "{312932.600000,6067951.300000,331.000000}", "End of hole": 610,
 "Planning": "No status", "Visible": true,
 "Property:Logged Lithology": "be3796f0-…",           // channel name -> data UID
 "Metadata": {"Collar": {...}, "Import time": {...}},  "Clipping IDs": [...], ...}
```
`Collar` is a **string** `"{x,y,z}"`. `Object Type ID` is braceless. The
Drillhole object type may be **missing** from `Types/Object types`; fall back
to the built-in UID.

**Data channel** (has `Association`, `Type ID`):
```json
{"ID": "{a2eb…}", "Name": "Dip", "Association": "Depth", "Type ID": "86594677-…",
 "Visible": false, "Visibility": {"{view uid}": false, ...}, ...}
```
`Type ID` is braceless; look it up in `Types/Data types`. `Visible: true` marks
the channel GA colours the holes by. Ignore `Visibility` (per view).

**Property group** (has `Property Group Type`):
```json
{"ID": "{4031…}", "Group Name": "Static-Survey", "Association": "Depth",
 "Property Group Type": "Depth table", "Properties": ["{91c8…}", "{9028…}", "{53a2…}"]}
```

### Interval and depth tables

- `Interval table`: `Properties[0]` = FROM, `Properties[1]` = TO, the rest are
  channels with one value per interval.
- `Depth table`: `Properties[0]` = DEPTH, the rest are point samples.
- GA names the key channels `FROM (litho)`, `TO (litho)`, `DEPTH (Static-Survey)`;
  geoh5py names them `FROM`, `TO`, `DEPTH` (with suffixes for further tables).
- GA also stores the surveys as a `Static-Survey` depth table (DEPTH, Azimuth,
  Dip), alongside the `Surveys` dataset.
- `Strike & dip` groups only name an existing azimuth/dip pair.
- A hole's tables: `Property Group IDs` slice for the hole → the property-group
  records. Rows with `from >= to` exist in real data: drop or flag them.

## Legacy drillholes (geoh5 1.x and old geoh5py)

Holes as ordinary `Objects/{uid}` of type Drillhole, with `Surveys` and data
`from-to` / `depth` arrays on the object. geoh5vista handles both; when
`Version > 1.0` geoh5py uses the concatenated classes [gv].

## Desurveying

GA stores each hole's path (`Trace` + `TraceDepth`); **geoh5py-written files
do not**, so a reader must desurvey when `Trace` is missing.

Survey convention: depth along hole; azimuth in degrees clockwise from north;
**dip negative downwards** (−90 = vertical down). Direction (east, north, up):

```python
t = [cos(dip) * sin(az), cos(dip) * cos(az), sin(dip)]
```

**Minimum curvature** between stations i and i+1 (length L, angle
β = arccos(t1·t2)): the path is the circular arc tangent to both directions:
`offset(f) = R·sin(fβ)·t1 + R·(1 − cos(fβ))·n`, with R = L/β and
n = (t2 − cos β·t1)/sin β; straight line when β ≈ 0.

Conventions matching GA/geoh5py:

- Sort stations by depth; prepend a station at depth 0 with the first
  direction if the first survey is deeper.
- Extend straight from the last station to `End of hole` (or the deepest
  sample when `End of hole` is 0/None).
- No surveys → vertical down.
- Survey intervals of 50 m or more get extra stations every 50 m with linearly
  interpolated azimuth/dip before fitting arcs (geoh5py `densify_survey_values`).
  **geoh5py 0.13.1 quirk:** it only adds them when *two or more* intervals
  need them (`if len(new_points) > 1`); a hole with one long interval gets a
  single arc. How GA treats long intervals is unverified: the GA sample holes
  are surveyed every 10 m.
- geoh5py interpolates azimuth linearly with no 360° wrap (350° → 10° passes
  through 180°). The reference implementation takes the short way round.
- `End of hole` of 0 or None means "unknown", not zero length.

Verification (2026-12-08): the reference implementation
(`geoh5_ai.drillholes.minimum_curvature`) and geoh5py both reproduce GA's
stored `Trace` within 0.02 m on 133 GA holes, and agree with geoh5py's
`desurvey` within 0.05 m when geoh5py densifies.

GA stores `Trace` points at irregular depths (0, 12.8, 25.6, 32, 35.2 …); do
not assume a fixed step.
