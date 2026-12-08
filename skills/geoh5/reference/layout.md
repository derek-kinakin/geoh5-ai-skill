# geoh5 HDF5 layout

A `.geoh5` file is an HDF5 file. Everything below is checked against real files
unless tagged otherwise. Tags: **[GA]** seen in files written by GEOSCIENCE
ANALYST (GA) 4.3–4.9; **[gpy]** seen in files written by geoh5py 0.13; **[src]**
read from geoh5py 0.13.1 source; **[inferred]** reasoned, not proven. See
`sources.md` for the evidence files.

The official spec is
https://mirageoscience-geoh5py.readthedocs-hosted.com/en/stable/content/geoh5_format/
(Mira Geoscience). This document records what real files actually contain,
including where they differ from that spec.

## Tree

```
/                                   HDF5 root
└── GEOSCIENCE/                     project group (exactly one top-level group)
    │  @Version          f8   2.1 in every file seen (2.0 exists in older files)
    │  @Distance unit    str  "metres" [GA] | "meter" [gpy]
    │  @GA Version       str  "4.7.1-rc.2+1.sha.… (date)" [GA] | "1" [gpy]
    │  @Contributors     str[] optional
    ├── Groups/{uid}/               FLAT INDEX of every group   (may be absent)
    ├── Objects/{uid}/              FLAT INDEX of every object  (may be absent)
    ├── Data/{uid}/                 FLAT INDEX of every data channel
    ├── Types/
    │   ├── Group types/{uid}/      @ID @Name @Description
    │   ├── Object types/{uid}/     @ID @Name @Description
    │   └── Data types/{uid}/       @ID @Name @Primitive type … (+ Color map, Value map)
    ├── Root/                       the root group (optional; see "Root" below)
    └── Visualisation/              GA view state (Views, Viewports, Stereonet…)
```

`{uid}` keys are braced, lower-case UUID strings: `{239339e0-26a6-40af-b0de-f2829c3dbca5}`.
Match UIDs case-insensitively and with or without braces: some JSON fields store
them without braces (`"Type ID": "86594677-…"`).

### Entity group (a group, object or data channel)

```
Objects/{uid}/
│  @ID              str   braced UID (same as the key)
│  @Name            str   display name (not unique)
│  @Visible         i1    1/0, the tree checkbox — the only visibility to use
│  @Public @Partially hidden @Allow delete @Allow move @Allow rename   i1 flags
│  @Last focus      str   "None" | "Object" | "Vertex" …   (objects)
│  @Clipping IDs    str[] UIDs of clipping tools applied   (optional)
│  @…geometry attributes (Grid2D, BlockModel, Octree; see object-types.md)
├── Type/           hard link to Types/Object types/{type uid}  (@ID identifies the kind)
├── Vertices        compound {x:<f8, y:<f8, z:<f8}, shape (n,)    — NOT (n, 3)
├── Cells           (m, 2) or (m, 3) integer vertex indices
├── Metadata        scalar vlen str: JSON text (CRS, import info, tool inputs)
├── Visible         compound {ViewID: str, Visible: <i4}  per-view state — IGNORE
├── PropertyGroups/{uid}/  @ID @Group Name @Association @Properties (str[]) @Property Group Type
├── Data/{data uid}/       child links to this object's data channels
├── Groups/{uid}/          child links (groups only)
└── Objects/{uid}/         child links (groups only)
```

Data channel:

```
Data/{uid}/
│  @ID @Name @Visible @Public @Allow …  as above
│  @Association     str   "Vertex" | "Cell" | "Object" [GA]; "Face", "Group" [src];
│                         "Depth" in drillhole JSON records [GA]
│  @Modifiable @Pinned  i1
├── Type/           hard link to Types/Data types/{type uid}
├── Data            1-D values (ABSENT for Geometric channels X/Y/Z and empty Text)
├── Metadata        scalar str JSON (often "{}" or absent)
├── Visible         per-view compound — ignore
└── <file name>     opaque blob (GeoImage image, Filename data) — see data.md
```

Data type (`Types/Data types/{uid}`):

| Attribute | Type | Values seen |
|---|---|---|
| `ID`, `Name`, `Description` | str | Name is free text, e.g. "Logged Lithology-litho-Referenced" |
| `Primitive type` | str | `Float`, `Integer`, `Referenced`, `Boolean`, `Text`, `DateTime`, `Filename`, `Blob`, `Geometric` [GA]; also `Colour`, `Multi-Text` [src] |
| `Mapping` | str | `equal_area`, `linear` (colour stretch GA uses) |
| `Number of bins` | i4 | 50 |
| `Scale` | str | `Linear` |
| `Transparent no data` | i1 | 1 |
| `Hidden`, `Duplicate type on copy`, `Complement filter`, `Scientific notation` | i1 | GA display flags |
| `Units` | str | optional; often `NA`. geoh5py 0.13 does not write it |
| `Precision` | i4 | Geometric types |
| `Filter min` / `Filter max` | f8 | optional |
| `Expected DH property name` | str | drillhole channels |

Datasets inside a data type: `Color map`, `Value map` (see data.md), and a
`StatsCache` group (GA's cached statistics; ignore).

## Links: flat index vs hierarchy

Every entity is normally stored once, in the flat index (`Groups/`, `Objects/`,
`Data/`). The tree is made of **HDF5 hard links**: a parent's `Groups/{uid}`,
`Objects/{uid}` or `Data/{uid}` child is the same HDF5 object as the flat-index
entry. h5py: `parent["Objects"][uid].id == project["Objects"][uid].id`.

- The tree tells you parentage; the flat index tells you what exists. They can
  disagree (see "Root" and gotchas.md).
- **Hierarchy-only entities** exist: an entity reachable through child links but
  missing from the flat index [GA, per geoh5vista]. Resolve a child link through
  the flat index first, and fall back to the linked group itself.
- A link may point at an entity already visited (shared links). Walk with a
  `seen` set; never assume a strict tree.
- Data channels are children of their object via `Objects/{uid}/Data/{data uid}`.
  The flat `Data/` index has every channel of every object; you cannot tell the
  owner from `Data/{uid}` alone.

## Root

The spec says `/GEOSCIENCE/Root` is an optional hard-link alias of the indexed
root group `Groups/{root uid}` (type `NoType`/`Workspace`,
`{dd99b610-be92-48c0-873c-5b5946ea2840}`). Real files show three layouts:

| Layout | Seen in | How to read |
|---|---|---|
| `Root` is the same HDF5 object as `Groups/{Root@ID}` | GA, geoh5py | Either works |
| `Root` and `Groups/{Root@ID}` are **distinct groups**, usually with different child links | GA 4.7.0–4.8.1 (6 of 11 rooted sample files; 5 with different links) | Use the **indexed** group's child links. `Root`'s links can include entities deleted in GA; unioning them resurrects deleted objects |
| No `Root`, no root group in `Groups/`, often no `Groups/` or `Visualisation/` at all | GA "save selected" exports (9 of 20 sample files), some drillhole-only files | Treat as a forest: top-level = indexed entities no indexed group links to |

Without `Root`, if the forest has a single top-level group whose type is NoType,
treat it as the root.

## Types

- **Identify kinds by the `Type/@ID` UID, never by `Type/@Name`.** GA writes
  canonical names ("Points", "2D grid", "Block Model"), but geoh5py writes the
  *entity's own name* as the type name (an object called "pts" gets an object
  type named "pts"), and GA keeps foreign names (a Surface typed
  "Topography"). The UID→kind table is in `../data/type_uids.json`.
- Types can be missing from `Types/…` while still referenced (seen for the
  Drillhole object type inside concatenated storage). Fall back to the
  built-in table by UID.
- Unknown type UIDs exist (e.g. GA's "Tools" group
  `{a2befc38-3207-46aa-95a2-16b40117a5d8}` is not in geoh5py 0.13's table).
  Keep them as unsupported, do not fail.

## Visualisation/

GA view state: `Views/{uid}` (camera, scene entities), `Viewports`, `Stereonet`,
`CrossPlot`, `DecayCurves`. geoh5py writes none. Readers should ignore it.
Entity-level `Visible` compound datasets refer to these view IDs.

## dtype summary

| Item | GA | geoh5py 0.13 |
|---|---|---|
| `Vertices` | `{x,y,z: <f8}` compound | same |
| `Cells` | `<u4`; `<i4` in some older/foreign files | signed int, width follows the input (`<i8` or `<i4`) |
| Float data | `<f4` (`<f8` for some tool outputs) | `<f8` |
| Integer data | `<i4` | `<i4` |
| Referenced data | `<u4` | `<i4` |
| Boolean data | `|i1` (with a False/True value map) | `|i1` |
| Text / DateTime / Filename | vlen str | vlen str |
| Colour data | — | compound `{r,g,b,a: u1}` |
| Text attributes | vlen str (h5py returns `str`) | vlen str |
| Flags | `i1` | `i1` |

Always cast on read: indices to int64, coordinates to float64, keys to int64.
