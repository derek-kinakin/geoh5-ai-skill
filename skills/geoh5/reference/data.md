# Data channels, no-data, value maps and colour maps

Tags as in `layout.md`.

## Finding an object's channels

`Objects/{uid}/Data/{data uid}` are hard links to `Data/{data uid}`. For each:

- `@Name` (not unique: GA allows duplicates; dedupe for column names)
- `@Association`: `Vertex`, `Cell`, `Object`
- `Type/@Primitive type`: what the values mean
- `Data` dataset: the values (may be absent)
- `@Visible` on a **data channel** = the channel GA is colouring the object by
  (at most one `1` per object) [GA]. This differs from an object's `@Visible`.

## Primitive types

| Primitive | Stored `Data` | Read as | Notes |
|---|---|---|---|
| `Float` | `<f4` [GA] / `<f8` [gpy] | float64, NDV → NaN | most data |
| `Integer` | `<i4` | int64; `-2147483648` = no-data | |
| `Referenced` | `<u4` [GA] / `<i4` [gpy] | int64 keys + value map | categorical |
| `Boolean` | `|i1` 0/1 | bool | GA also stores a False/True value map and colour map |
| `Text` | vlen str | str | `Data` may be absent (e.g. `UserComments`) |
| `DateTime` | vlen str, ISO 8601 | datetime64; `""` = missing | |
| `Filename` | vlen str (the file name) | str + blob | bytes in an opaque sibling dataset named after the file |
| `Blob` | opaque | bytes | generic |
| `Geometric` | **no `Data`** | — | GA's virtual X/Y/Z channels, computed from vertices. Skip |
| `Colour` | compound `{r,g,b,a: u1}` [gpy] | (n, 4) uint8 | geoh5py writes it for uint8 RGB(A) arrays |
| `Multi-Text` | vlen str | str | [src], not seen in files |

Object-associated `Text` channel named **`Visual Parameters`** holds GA's
display settings as XML (see display.md). Do not show it as user data.

## No-data

| Type | Sentinel | Source |
|---|---|---|
| Float | `1.17549435e-38` (`FLOAT_NDV`, ≈ float32 smallest normal) | geoh5py `shared/__init__.py`; seen in GA files |
| Integer / Referenced | `-2147483648` (`INTEGER_NDV`) | same |
| Text / DateTime | empty string | [GA, gpy] |

- Compare floats with a relative tolerance (values stored as `<f4` come back
  as `1.1754943508222875e-38` in float64):
  `np.isclose(v, FLOAT_NDV, rtol=1e-6, atol=0)`.
- **No data type in any sample file had a "No data value" attribute.** The
  sentinels are fixed conventions, not per-type settings.
- Boolean has no no-data value; pad with False.
- Referenced key `0` conventionally means "Unknown" (value map row
  `(0, "Unknown")`, colour-map alpha 0) [GA]. It is a valid key, not no-data.

## Trailing no-data is not stored  (important)

GA **truncates trailing no-data values**: a channel's `Data` can be shorter than
the object's vertex or cell count [GA, confirmed]. Examples:

- Points with 103 vertices: `azimuth`, `dip`, `is_fault` store 100 values.
- Grid2D with 486 × 462 = 224 532 cells: channels store 224 514 and 224 025.

Pad on read to the expected length with the type's no-data (NaN, INTEGER_NDV,
False, None). geoh5py does the same. A reader that requires
`len(values) == n_vertices` silently drops these channels.

## Value maps (Referenced, Boolean)

`Types/Data types/{uid}/Value map`: compound `{Key: <u4, Value: vlen str}`.
Rows seen: `(0, "Unknown"), (1, "mafic rock undivided"), …`;
Boolean: `(0, "False"), (1, "True")`. Values with no row in the map are
undefined (show the key).

The map belongs to the **data type**, so several channels can share it.

## Colour maps

`Types/Data types/{uid}/Color map`: compound
`{Value: <f8, Red, Green, Blue, Alpha: u1}`, with attribute `File name`
(the GA palette, e.g. `CET-R4.tbl`, `clrc_256`).

- For Float data the `Value` column holds **data values** with GA's
  `Mapping` (`equal_area` or `linear`) already applied: 256 rows spanning the
  data range. Interpolate linearly between rows; do not re-apply the mapping.
- For Referenced/Boolean data, `Value` holds **keys** (one row per key).
- Some maps have every `Value` equal (degenerate range): spread the rows
  evenly over the data range.
- Alpha: 255 normally; 0 for the "Unknown" key; some GA files have alpha 1 on
  every row (meaning unclear, treat as opaque) [GA].
- Geometric channels (Z) can carry a colour map too (elevation colouring).
- Units: `Types/Data types/{uid}/@Units` when present (`NA` = none).

## Property groups

`Objects/{uid}/PropertyGroups/{pg uid}` groups (no datasets), attributes:
`ID`, `Group Name`, `Association`, `Properties` (list of data UIDs),
`Property Group Type`. Seen [GA]: `Multi-element`, `Strike & dip` (names an
azimuth/dip pair), `Interval table`, `Depth table`. Also defined [src]:
`Simple`, `Dip direction & dip`, `3D vector`, `Trend & plunge`.
Drillhole property groups live in concatenated JSON (drillholes.md).

## Reading values: checklist

1. Skip channels without a `Data` dataset (Geometric, empty Text).
2. Decode by primitive type, not by dtype (Boolean is `i1`, Referenced may be
   `i4` or `u4`).
3. Floats → float64, NDV → NaN. Integers → int64 (keep INTEGER_NDV or mask it).
4. Pad short arrays to the object's vertex/cell count.
5. Strings: h5py returns `bytes` from datasets; use `ds.asstr()[()]`.
   Attributes come back as `str`.
6. Attach value map / colour map from the channel's `Type` group.
