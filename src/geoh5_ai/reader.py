"""Read geoh5 structure, geometry and data with h5py and numpy only.

Reference implementation of the rules in skills/geoh5/reference/. Functions take
the project group yielded by ``open_geoh5`` (or an entity group inside it) and
return plain numpy arrays and frozen dataclasses.
"""

import json
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import h5py
import numpy as np

from geoh5_ai.constants import (
    CONCATENATED_IDS,
    FLOAT_NDV,
    GROUP_KINDS,
    INTEGER_NDV,
    OBJECT_KINDS,
    ROOT_GROUP_UID,
    TEXT_PRIMITIVES,
    VISUAL_PARAMETERS,
)

FAMILIES = ("Groups", "Objects")


@dataclass(frozen=True)
class Node:
    """A group or object in the file's tree.

    ``path`` is the HDF5 path of the group holding the entity, so
    hierarchy-only entities (absent from the flat index) can still be opened
    with ``project.file[node.path]``.
    """

    uid: str
    name: str
    family: str  # "Groups" or "Objects"
    kind: str  # e.g. "Points", "Container", "Drillholes"; "Unknown" if unrecognised
    type_uid: str
    visible: bool
    path: str
    children: tuple["Node", ...] = ()


@dataclass(frozen=True)
class Channel:
    """A data channel with decoded values and its data type's display hints.

    ``values`` by primitive type: Float as float64 with NaN for no-data;
    Integer and Referenced as int64 (INTEGER_NDV = no-data); Boolean as bool;
    text types as an object array of str; Colour as (n, 4) uint8; None when
    nothing is stored (Geometric X/Y/Z, empty Text, Blob).
    """

    uid: str
    name: str
    association: str
    primitive_type: str
    values: np.ndarray | None
    units: str | None = None
    value_map: dict[int, str] | None = None
    color_map: np.ndarray | None = None  # (n, 5): value, r, g, b, a
    visible: bool = False


@contextmanager
def open_geoh5(path: str | Path) -> Iterator[h5py.Group]:
    """Open a geoh5 file read-only and yield its project group.

    Args:
        path: Path to a .geoh5 file.

    Yields:
        The single top-level project group (normally ``/GEOSCIENCE``).

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file does not have exactly one top-level group.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"geoh5 file not found: {path}")
    with h5py.File(path, "r") as h5:
        groups = [k for k in h5 if isinstance(h5[k], h5py.Group)]
        if len(groups) != 1:
            raise ValueError(f"{path}: expected one project group, found {groups}")
        yield h5[groups[0]]


def norm_uid(uid: object) -> str:
    """A UID in the stored form: braced and lower case.

    Args:
        uid: A UID with or without braces, any case, str or bytes.

    Returns:
        The UID as ``{xxxxxxxx-...}``.
    """
    return "{" + text(uid).strip().strip("{}").lower() + "}"


def text(value: object) -> str:
    """Decode an HDF5 string (bytes, str or 0-d array) to str."""
    if isinstance(value, np.ndarray):
        value = value.item() if value.size == 1 else value.tolist()
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


# --- tree --------------------------------------------------------------------------


def read_tree(project: h5py.Group) -> tuple[Node, ...]:
    """Read the group/object tree as GEOSCIENCE ANALYST shows it.

    Children are taken from the **indexed** root group when it exists (its
    links are authoritative; ``/Root`` can hold stale links). Without a root
    the file is read as a forest of indexed entities no group links to. Each
    entity appears once even if linked twice.

    Args:
        project: Project group from open_geoh5().

    Returns:
        The root's children (the root itself is not returned).
    """
    seen: set[str] = set()
    root = _root_group(project)
    if root is not None:
        seen.add(norm_uid(root.attrs.get("ID", "")))
        return _children(project, root, seen)
    tops = _forest_tops(project)
    if len(tops) == 1 and tops[0][0] == "Groups":
        group = project[tops[0][0]][tops[0][1]]
        if _type_uid(group) == ROOT_GROUP_UID:
            seen.add(norm_uid(tops[0][1]))
            return _children(project, group, seen)
    nodes = [_node(project, fam, project[fam][key], seen) for fam, key in tops]
    return tuple(n for n in nodes if n is not None)


def walk(nodes: tuple[Node, ...]) -> Iterator[Node]:
    """Yield every node depth first.

    Args:
        nodes: Nodes from read_tree() or a node's children.

    Yields:
        Each node, then its descendants.
    """
    for node in nodes:
        yield node
        yield from walk(node.children)


def _root_group(project: h5py.Group) -> h5py.Group | None:
    if "Root" not in project:
        return None
    root = project["Root"]
    indexed = index_get(project, "Groups", text(root.attrs.get("ID", "")))
    return indexed if indexed is not None else root


def _forest_tops(project: h5py.Group) -> list[tuple[str, str]]:
    """(family, key) of indexed entities that no indexed group links to."""
    entities = [(f, k) for f in FAMILIES if f in project for k in project[f]]
    linked = {
        norm_uid(child)
        for fam, key in entities
        if fam == "Groups"
        for child_fam in FAMILIES
        if child_fam in project[fam][key]
        for child in project[fam][key][child_fam]
    }
    return [(f, k) for f, k in entities if norm_uid(k) not in linked]


def _children(project: h5py.Group, parent: h5py.Group, seen: set[str]) -> tuple:
    nodes = [
        _node(project, fam, _link_target(project, parent, fam, key), seen)
        for fam in FAMILIES
        if fam in parent
        for key in parent[fam]
    ]
    found = [n for n in nodes if n is not None]
    return tuple(sorted(found, key=lambda n: (n.family, n.name.lower(), n.uid)))


def _link_target(
    project: h5py.Group, parent: h5py.Group, family: str, key: str
) -> h5py.Group | None:
    """The indexed entity for a child link, else the linked group itself."""
    indexed = index_get(project, family, key)
    return indexed if indexed is not None else parent[family].get(key)


def _node(
    project: h5py.Group, family: str, entity: h5py.Group | None, seen: set[str]
) -> Node | None:
    if entity is None:
        return None
    uid = norm_uid(entity.attrs.get("ID", entity.name.rsplit("/", 1)[-1]))
    if uid in seen:
        return None
    seen.add(uid)
    type_uid = _type_uid(entity)
    kind = entity_kind(entity, family)
    children = () if family == "Objects" else _children(project, entity, seen)
    return Node(
        uid=uid,
        name=text(entity.attrs.get("Name", "")),
        family=family,
        kind=kind,
        type_uid=type_uid,
        visible=is_visible(entity),
        path=entity.name,
        children=children,
    )


def entity_kind(entity: h5py.Group, family: str) -> str:
    """The kind of an entity, from its type UID (never from the type name).

    Args:
        entity: A group or object HDF5 group.
        family: "Groups" or "Objects".

    Returns:
        A short kind such as "Points" or "Drillholes", or "Unknown".
    """
    if family == "Groups" and CONCATENATED_IDS in entity:
        return "Drillholes"
    kinds = OBJECT_KINDS if family == "Objects" else GROUP_KINDS
    return kinds.get(_type_uid(entity), "Unknown")


def _type_uid(entity: h5py.Group) -> str:
    return norm_uid(entity["Type"].attrs.get("ID", "")) if "Type" in entity else ""


def index_get(parent: h5py.Group, family: str, uid: str) -> h5py.Group | None:
    """Look up ``parent[family][uid]`` ignoring case and braces.

    Args:
        parent: Group holding the index (project group, or Types group).
        family: Index name, e.g. "Objects", "Groups", "Data types".
        uid: UID to find.

    Returns:
        The entity group, or None if absent.
    """
    if family not in parent or not uid:
        return None
    index = parent[family]
    wanted = norm_uid(uid)
    if wanted in index:
        return index[wanted]
    key = next((k for k in index if norm_uid(k) == wanted), None)
    return index[key] if key else None


# --- entity attributes ----------------------------------------------------------


def is_visible(entity: h5py.Group) -> bool:
    """The entity's own visibility checkbox (missing means visible).

    The per-view ``Visible`` dataset is deliberately ignored.

    Args:
        entity: A group, object or data channel group.

    Returns:
        True unless the ``Visible`` attribute is 0.
    """
    value = entity.attrs.get("Visible")
    return True if value is None else bool(int(np.asarray(value).item()))


def read_crs(entity: h5py.Group) -> str | None:
    """The CRS code stored in an entity's Metadata JSON.

    Args:
        entity: An object or group.

    Returns:
        A code such as "EPSG:26914", or None if absent or "Unknown".
    """
    if "Metadata" not in entity:
        return None
    try:
        metadata = json.loads(text(entity["Metadata"][()]) or "{}")
    except json.JSONDecodeError:
        return None
    current = metadata.get("Coordinate Reference System", {}).get("Current", {})
    code = current.get("Code") if isinstance(current, dict) else None
    return code if code and code.lower() != "unknown" else None


def object_colour(project: h5py.Group, obj: h5py.Group) -> tuple[int, ...] | None:
    """The colour GA draws an object in, from its Visual Parameters XML.

    Args:
        project: Project group from open_geoh5().
        obj: The object group.

    Returns:
        (red, green, blue, alpha) 0-255, or None if not stored.
    """
    data = next(
        (d for d in _data_groups(project, obj) if _name(d) == VISUAL_PARAMETERS), None
    )
    if data is None or "Data" not in data:
        return None
    return decode_argb(text(data["Data"][0]))


def decode_argb(xml: str) -> tuple[int, int, int, int] | None:
    """Decode the ``<Colour>`` ARGB integer of a Visual Parameters XML string.

    Args:
        xml: The XML text.

    Returns:
        (red, green, blue, alpha), or None if absent or unparseable.
    """
    try:
        argb = int(ET.fromstring(xml).findtext("Colour") or "")
    except (ET.ParseError, ValueError):
        return None
    return (argb >> 16) & 255, (argb >> 8) & 255, argb & 255, (argb >> 24) & 255


# --- geometry -------------------------------------------------------------------


def read_vertices(obj: h5py.Group) -> np.ndarray:
    """An object's vertices as an (n, 3) float64 array.

    Args:
        obj: Object group with a ``Vertices`` compound dataset.

    Returns:
        x, y, z columns.
    """
    vertices = obj["Vertices"][()]
    return np.column_stack([vertices["x"], vertices["y"], vertices["z"]]).astype(
        np.float64
    )


def read_cells(obj: h5py.Group) -> np.ndarray:
    """An object's cells (segments, triangles…) as int64 vertex indices.

    Args:
        obj: Object group with a ``Cells`` dataset.

    Returns:
        An (m, k) int64 array.
    """
    return np.asarray(obj["Cells"][()], dtype=np.int64)


def element_count(obj: h5py.Group, association: str) -> int | None:
    """How many values a channel of this association should have.

    Args:
        obj: Object group.
        association: "Vertex" or "Cell" (others return None).

    Returns:
        The vertex or cell count, or None if unknown.
    """
    attrs = obj.attrs
    if association == "Vertex" and "Vertices" in obj:
        return int(obj["Vertices"].shape[0])
    if association != "Cell":
        return None
    if "Cells" in obj:
        return int(obj["Cells"].shape[0])
    if "U Count" in attrs:
        return int(attrs["U Count"]) * int(attrs["V Count"])
    delimiters = ("U cell delimiters", "V cell delimiters", "Z cell delimiters")
    if all(d in obj for d in delimiters):
        return int(np.prod([obj[d].shape[0] - 1 for d in delimiters]))
    for name in ("Octree Cells", "Layers"):
        if name in obj:
            return int(obj[name].shape[0])
    return None


# --- data -----------------------------------------------------------------------


def read_channels(
    project: h5py.Group, obj: h5py.Group, association: str | None = None
) -> list[Channel]:
    """Read an object's data channels, padded to the object's size.

    GA does not store trailing no-data, so short arrays are padded with the
    type's no-data value to the vertex/cell count.

    Args:
        project: Project group from open_geoh5().
        obj: Object group.
        association: Only channels with this association, or all if None.

    Returns:
        The channels in file order.
    """
    return [
        read_channel(project, data, element_count(obj, _attr(data, "Association")))
        for data in _data_groups(project, obj)
        if association is None or _attr(data, "Association") == association
    ]


def read_channel(
    project: h5py.Group, data: h5py.Group, length: int | None = None
) -> Channel:
    """Read one data channel group.

    Args:
        project: Project group from open_geoh5().
        data: The ``Data/{uid}`` group.
        length: Expected number of values; shorter arrays are padded.

    Returns:
        The decoded channel.
    """
    data_type = data.get("Type", None)
    primitive = _attr(data_type, "Primitive type") if data_type is not None else ""
    raw = data["Data"][()] if "Data" in data else None
    return Channel(
        uid=norm_uid(data.attrs.get("ID", "")),
        name=_name(data),
        association=_attr(data, "Association"),
        primitive_type=primitive,
        values=None if raw is None else decode_values(raw, primitive, length),
        **data_type_hints(data_type),
        visible=bool(int(np.asarray(data.attrs.get("Visible", 0)).item())),
    )


def data_type_hints(data_type: h5py.Group | None) -> dict:
    """Units, value map and colour map stored on a data type.

    Args:
        data_type: A ``Types/Data types/{uid}`` group, or None.

    Returns:
        Keyword arguments ``units``, ``value_map``, ``color_map`` for Channel.
    """
    if data_type is None:
        return {"units": None, "value_map": None, "color_map": None}
    units = _attr(data_type, "Units")
    return {
        "units": units if units and units != "NA" else None,
        "value_map": read_value_map(data_type),
        "color_map": read_color_map(data_type),
    }


def decode_values(raw: np.ndarray, primitive: str, length: int | None) -> np.ndarray:
    """Decode stored values by primitive type and pad to ``length``.

    Args:
        raw: The stored array.
        primitive: The data type's ``Primitive type``.
        length: Wanted length, or None to keep the stored length.

    Returns:
        Values typed as Channel describes.
    """
    raw = np.atleast_1d(raw)
    if primitive in TEXT_PRIMITIVES or h5py.check_string_dtype(raw.dtype):
        values, fill = np.array([text(v) for v in raw], dtype=object), ""
    elif raw.dtype.names:  # Colour: {r, g, b, a}
        values = np.column_stack([raw[n] for n in raw.dtype.names]).astype(np.uint8)
        fill = 0
    elif primitive == "Boolean":
        values, fill = raw.astype(bool), False
    elif raw.dtype.kind == "f":
        values = raw.astype(np.float64)
        values[np.isclose(values, FLOAT_NDV, rtol=1e-6, atol=0.0)] = np.nan
        fill = np.nan
    else:
        values, fill = raw.astype(np.int64), INTEGER_NDV
    if length is None or len(values) >= length:
        return values
    tail = np.full((length - len(values), *values.shape[1:]), fill, dtype=values.dtype)
    return np.concatenate([values, tail])


def read_value_map(data_type: h5py.Group) -> dict[int, str] | None:
    """The key → name lookup of a Referenced or Boolean data type.

    Args:
        data_type: A data type group.

    Returns:
        The map, or None if the type has none.
    """
    if "Value map" not in data_type:
        return None
    rows = data_type["Value map"][()]
    return {int(row["Key"]): text(row["Value"]) for row in rows}


def read_color_map(data_type: h5py.Group) -> np.ndarray | None:
    """A data type's colour map as (n, 5) float64: value, r, g, b, a.

    Args:
        data_type: A data type group.

    Returns:
        The rows, or None if the type has none.
    """
    if "Color map" not in data_type:
        return None
    rows = data_type["Color map"][()]
    fields = ("Value", "Red", "Green", "Blue", "Alpha")
    return np.column_stack([rows[f] for f in fields]).astype(np.float64)


def find_data_type(project: h5py.Group, uid: str) -> h5py.Group | None:
    """A data type by UID from ``Types/Data types``.

    Args:
        project: Project group from open_geoh5().
        uid: Type UID, braced or not.

    Returns:
        The data type group, or None.
    """
    return (
        index_get(project["Types"], "Data types", uid) if "Types" in project else None
    )


def _data_groups(project: h5py.Group, obj: h5py.Group) -> list[h5py.Group]:
    if "Data" not in obj:
        return []
    targets = [_link_target(project, obj, "Data", key) for key in obj["Data"]]
    return [t for t in targets if t is not None]


def _attr(item: h5py.HLObject | None, name: str) -> str:
    if item is None or name not in item.attrs:
        return ""
    return text(item.attrs[name])


def _name(item: h5py.HLObject) -> str:
    return _attr(item, "Name")
