# Display settings: visibility, colours, CRS, units

Tags as in `layout.md`.

## Visibility

- Use the entity's own `@Visible` attribute (int8, 1/0): the checkbox in GA's
  object tree. **Missing means visible.**
- Ignore the per-view `Visible` **dataset** (compound `{ViewID, Visible}`) on
  entities. It records state per GA view in `Visualisation/Views`, and often
  disagrees with the checkbox. geoh5py 0.13 overwrites `entity.visible` from
  it when loading; read the attribute directly if you use geoh5py [gv].
- A parent's visibility is not folded into the child's attribute. "Effectively
  visible" = the entity and every ancestor visible (compute it yourself).
- For drillholes, use the JSON record's `"Visible"`, not `"Visibility"`.
- On a data channel, `@Visible = 1` means "the channel GA colours the object
  by" (see data.md).

## Object colour

Stored in the object's `Visual Parameters` Text channel (association Object),
XML like:

```xml
<IParameterList Version="1.0">
 <Colour>4291493759</Colour>
 <Transparency>0</Transparency>
 <Nodesize>10</Nodesize> …
</IParameterList>
```

`<Colour>` is an unsigned 32-bit **ARGB** integer:

```python
argb = int(xml.findtext("Colour"))
r, g, b, a = (argb >> 16) & 255, (argb >> 8) & 255, argb & 255, (argb >> 24) & 255
```

Gotcha: taking the little-endian bytes `[0], [1], [2]` gives **B, G, R**, not
R, G, B. An older helper (`RGB_from_GA` in geoh5-mapmaker) made this mistake.
geoh5py before 0.12.1 also used BGR order.

`<Transparency>` is 0–1 (0.5 seen on GeoImage). Other elements depend on the
object type (`Showcollar`, `Linethickness`, `Nodesymbol`, `Smooth`,
`USection`…). Drillholes carry one Visual Parameters payload per hole in
concatenated storage. Slicer and Label geometry is also in this XML
(object-types.md).

Some elements hold embedded JSON (`<Font>{…}</Font>`, `<Profiles>`) or the
text `[NO STRING REPRESENTATION]`. Parse with an XML parser and treat values
as strings.

## Data colouring

The channel to colour by: data channel with `@Visible = 1`. Its data type's
`Color map` gives value→RGBA stops (data.md). Referenced/Boolean: one colour
per key; key 0 "Unknown" has alpha 0.

## Coordinate reference system

Per entity, in the `Metadata` JSON dataset (objects, and drillhole/other groups):

```json
{"Coordinate Reference System": {"Current": {"Code": "EPSG:26914",
                                             "Name": "NAD83 / UTM zone 14N"}}}
```

- Absent on most objects. `"Unknown"` code means unset. GA writes it only on
  objects it imports (GA 4.5–4.9: Flin Flon demo file, only the `DEM` grid of
  ~140 entities; Hanson Lake files, only the imported grid); objects created in
  GA get none. No file-level CRS exists, but all entities share one frame, so a
  CRS stored on any entity applies to the whole file (geoh5-qgis uses it as the
  fallback when every stored code agrees). geoh5py exposes
  `entity.coordinate_reference_system`, default `{"Code": "Unknown", "Name": "Unknown"}`.
- Mine grids have no EPSG code. Ask the user or keep a per-file override.
- geoh5 has no reprojection; coordinates are a local Cartesian frame.
- `Metadata` may also hold import info (`"Import time"`), tool inputs (`"One-way
  surface cut"`, `"Closed surface inputs"`) and drillhole collar extras. It is
  free-form JSON; `{}` and `"{\n}"` are common.

## Units

- Project `@Distance unit`: `"metres"` (GA), `"meter"` (geoh5py); feet
  possible [inferred]. Applies to all coordinates.
- Per data type `@Units` (often `"NA"`) — optional.

## Precision

Coordinates are UTM/mine-grid scale (northings ~6 000 000). float32 loses
about 0.5 m at that magnitude. Keep coordinates float64 end to end; when a
library forces float32 (VTK, some GPU paths), subtract a local origin first.
