"""Drillhole groups in concatenated storage, and minimum-curvature desurveying.

See skills/geoh5/reference/drillholes.md for the layout. Only geoh5 >= 2.0
(concatenated) storage is handled; legacy per-object holes are not.
"""

import json
from dataclasses import dataclass, field

import h5py
import numpy as np

from geoh5_ai.constants import CONCATENATED_IDS
from geoh5_ai.reader import (
    Channel,
    data_type_hints,
    decode_values,
    find_data_type,
    norm_uid,
    text,
)

SURVEY_SPACING = 50.0  # long survey intervals get interpolated stations this far apart
MAX_STEP = 10.0  # largest depth step between desurveyed path points
TABLE_KEYS = {"Interval table": ("from", "to"), "Depth table": ("depth",)}
HOLE_LEVEL = ("Trace", "TraceDepth", "Surveys", "Property Group IDs")


@dataclass(frozen=True)
class Hole:
    """One drillhole: collar, surveys and path (stored by GA or desurveyed)."""

    uid: str
    name: str
    collar: np.ndarray  # (3,)
    end_of_hole: float | None
    surveys: np.ndarray  # (m, 3) depth, azimuth, dip; may be empty
    trace: np.ndarray  # (n, 3) path
    trace_depth: np.ndarray  # (n,)
    trace_stored: bool  # True if the path is GA's stored Trace
    visible: bool


@dataclass(frozen=True)
class Table:
    """One interval or depth table (property group), stacked across holes.

    ``keys`` holds "from"/"to" (interval) or "depth" arrays; ``hole_index``
    maps each row to ``DrillholeGroup.holes``. Each channel has one value per
    row, with no-data where a hole lacks the channel.
    """

    name: str
    table_type: str
    hole_index: np.ndarray
    keys: dict[str, np.ndarray]
    channels: tuple[Channel, ...]


@dataclass(frozen=True)
class DrillholeGroup:
    """Holes and tables read from one drillhole group."""

    holes: tuple[Hole, ...]
    tables: tuple[Table, ...]


@dataclass(frozen=True)
class _Store:
    """Handles to one group's concatenated storage, plus a read cache."""

    data: h5py.Group
    records: dict[str, dict]
    cache: dict = field(default_factory=dict)


def read_drillhole_group(project: h5py.Group, group: h5py.Group) -> DrillholeGroup:
    """Read every hole and interval/depth table of a drillhole group.

    Args:
        project: Project group from reader.open_geoh5().
        group: The drillhole group (has ``Concatenated object IDs``).

    Returns:
        Holes in stored order and their tables.

    Raises:
        ValueError: If the group is not in concatenated storage.
    """
    if CONCATENATED_IDS not in group:
        raise ValueError(f"{group.name} is not a concatenated drillhole group")
    data = group["Concatenated Data"]
    store = _Store(data, {norm_uid(r["ID"]): r for r in _records(data)})
    hole_ids = [norm_uid(i) for i in np.atleast_1d(group[CONCATENATED_IDS][()])]
    tables = {uid: _hole_tables(store, uid) for uid in hole_ids}
    holes = tuple(_read_hole(store, uid, tables[uid]) for uid in hole_ids)
    names = dict.fromkeys(
        (g["Property Group Type"], g.get("Group Name", ""))
        for groups in tables.values()
        for g in groups
    )
    stacked = (_stack_table(project, store, hole_ids, tables, *n) for n in names)
    return DrillholeGroup(holes, tuple(t for t in stacked if t is not None))


def minimum_curvature(
    collar: np.ndarray,
    surveys: np.ndarray,
    end_of_hole: float | None = None,
    max_step: float = MAX_STEP,
) -> tuple[np.ndarray, np.ndarray]:
    """Desurvey a hole with the minimum-curvature method.

    Between stations the path is the circular arc tangent to both station
    directions. Survey intervals of SURVEY_SPACING or more are first densified
    with linearly interpolated azimuth/dip, as GA and geoh5py do. The first
    direction applies above the first station; the hole runs straight from
    the last station to ``end_of_hole``.

    Args:
        collar: (3,) collar x, y, z.
        surveys: (m, 3) depth, azimuth (degrees clockwise from north), dip
            (degrees, negative down). Empty means vertical down.
        end_of_hole: Depth to extend the path to.
        max_step: Largest depth step between returned points.

    Returns:
        (n, 3) path coordinates and (n,) depths, starting at the collar.
    """
    stations = _stations(np.asarray(surveys, dtype=float).reshape(-1, 3), end_of_hole)
    depths, directions = stations[:, 0], direction(stations[:, 1], stations[:, 2])
    points, sample_depths = [np.asarray(collar, dtype=float)[None, :]], [depths[:1]]
    start = points[0][0]
    for i in range(len(depths) - 1):
        length = depths[i + 1] - depths[i]
        if length <= 0:
            continue
        steps = max(1, int(np.ceil(length / max_step)))
        fractions = np.linspace(0.0, 1.0, steps + 1)[1:]
        offsets = _arc(directions[i], directions[i + 1], length, fractions)
        points.append(start + offsets)
        sample_depths.append(depths[i] + fractions * length)
        start = start + offsets[-1]
    return np.vstack(points), np.concatenate(sample_depths)


def direction(azimuth: np.ndarray, dip: np.ndarray) -> np.ndarray:
    """Unit vectors (east, north, up) for azimuth/dip in degrees (dip < 0 down).

    Args:
        azimuth: Degrees clockwise from north.
        dip: Degrees from horizontal, negative downwards.

    Returns:
        (n, 3) unit vectors.
    """
    az, dip = np.deg2rad(azimuth), np.deg2rad(dip)
    return np.column_stack(
        [np.cos(dip) * np.sin(az), np.cos(dip) * np.cos(az), np.sin(dip)]
    )


def positions_at(
    trace: np.ndarray, trace_depth: np.ndarray, depths: np.ndarray
) -> np.ndarray:
    """Positions at depths along a path (linear between points, clamped at ends).

    Args:
        trace: (n, 3) path coordinates.
        trace_depth: (n,) increasing depths.
        depths: Depths to locate.

    Returns:
        (k, 3) positions.
    """
    depths = np.asarray(depths, dtype=float)
    return np.column_stack(
        [np.interp(depths, trace_depth, trace[:, axis]) for axis in range(3)]
    )


# --- holes ------------------------------------------------------------------------


def _read_hole(store: _Store, uid: str, tables: list[dict]) -> Hole:
    record = store.records.get(uid, {})
    collar = _parse_collar(record.get("Collar"))
    end_of_hole = record.get("End of hole") or None  # 0 means unknown
    surveys = _surveys(store, uid)
    trace, trace_depth = _slice(store, "Trace", uid), _slice(store, "TraceDepth", uid)
    common = {
        "uid": uid,
        "name": str(record.get("Name", "")),
        "collar": collar,
        "end_of_hole": end_of_hole,
        "surveys": surveys,
        "visible": bool(record.get("Visible", True)),
    }
    if trace is not None and trace_depth is not None and len(trace) >= 2:
        xyz = np.column_stack([trace["x"], trace["y"], trace["z"]]).astype(float)
        depths = np.asarray(trace_depth, dtype=float)
        return Hole(**common, trace=xyz, trace_depth=depths, trace_stored=True)
    deepest = [float(end_of_hole or 0.0)] + [
        _deepest_key(store, g, uid) for g in tables
    ]
    xyz, depths = minimum_curvature(collar, surveys, max(deepest))
    return Hole(**common, trace=xyz, trace_depth=depths, trace_stored=False)


def _surveys(store: _Store, uid: str) -> np.ndarray:
    rows = _slice(store, "Surveys", uid)
    if rows is None:
        return np.empty((0, 3))
    return np.column_stack([rows["Depth"], rows["Azimuth"], rows["Dip"]]).astype(float)


def _parse_collar(value: object) -> np.ndarray:
    """The JSON collar string "{x,y,z}" as a (3,) array."""
    if not value:
        return np.zeros(3)
    return np.array([float(v) for v in str(value).strip("{} ").split(",")])


def _stations(surveys: np.ndarray, end_of_hole: float | None) -> np.ndarray:
    """Stations sorted by depth, from depth 0 to end_of_hole, densified."""
    if surveys.size == 0:
        surveys = np.array([[0.0, 0.0, -90.0]])
    surveys = surveys[np.argsort(surveys[:, 0], kind="stable")]
    if surveys[0, 0] > 0:
        surveys = np.vstack([[0.0, *surveys[0, 1:]], surveys])
    if end_of_hole is not None and end_of_hole > surveys[-1, 0]:
        surveys = np.vstack([surveys, [end_of_hole, *surveys[-1, 1:]]])
    rows = [surveys[:1]]
    for upper, lower in zip(surveys[:-1], surveys[1:], strict=True):
        length = lower[0] - upper[0]
        if length >= SURVEY_SPACING:
            extra = np.arange(SURVEY_SPACING, length, SURVEY_SPACING) / length
            step = lower - upper
            step[1] = (step[1] + 180.0) % 360.0 - 180.0  # azimuth: short way round
            rows.append(upper + extra[:, None] * step)
        rows.append(lower[None, :])
    return np.vstack(rows)


def _arc(
    t1: np.ndarray, t2: np.ndarray, length: float, fractions: np.ndarray
) -> np.ndarray:
    """Offsets along the circular arc of ``length`` from direction t1 to t2."""
    cos_beta = float(np.clip(np.dot(t1, t2), -1.0, 1.0))
    beta = np.arccos(cos_beta)
    if beta < 1e-9:
        return np.outer(fractions * length, t1)
    radius = length / beta
    normal = (t2 - cos_beta * t1) / np.sin(beta)
    angles = fractions * beta
    return radius * (
        np.outer(np.sin(angles), t1) + np.outer(1 - np.cos(angles), normal)
    )


# --- tables -----------------------------------------------------------------------


def _hole_tables(store: _Store, uid: str) -> list[dict]:
    """A hole's interval/depth property-group records that have key columns."""
    ids = _slice(store, "Property Group IDs", uid)
    groups = [store.records.get(norm_uid(i)) for i in (ids if ids is not None else [])]
    return [
        g
        for g in groups
        if g
        and g.get("Property Group Type") in TABLE_KEYS
        and len(g.get("Properties", [])) >= len(TABLE_KEYS[g["Property Group Type"]])
    ]


def _table_keys(store: _Store, group: dict, uid: str) -> list[np.ndarray]:
    """A hole's key columns of one table: [from, to] or [depth]."""
    count = len(TABLE_KEYS[group["Property Group Type"]])
    columns = [_channel_values(store, p, uid) for p in group["Properties"][:count]]
    return [np.zeros(0) if c is None else np.asarray(c, float) for c in columns]


def _deepest_key(store: _Store, group: dict, uid: str) -> float:
    last = _table_keys(store, group, uid)[-1]
    finite = last[np.isfinite(last)]
    return float(finite.max()) if finite.size else 0.0


def _channel_values(store: _Store, data_uid: str, uid: str) -> np.ndarray | None:
    """A hole's stored values of one channel, found by the channel's record."""
    record = store.records.get(norm_uid(data_uid), {})
    name = record.get("Name")
    return _slice(store, name, uid, norm_uid(data_uid)) if name else None


def _stack_table(
    project: h5py.Group,
    store: _Store,
    hole_ids: list[str],
    tables: dict[str, list[dict]],
    table_type: str,
    name: str,
) -> Table | None:
    """Stack one table across holes; channels missing on a hole get no-data."""
    key_names = TABLE_KEYS[table_type]
    rows: list[tuple[int, list[np.ndarray], dict[str, np.ndarray]]] = []
    channel_ids: dict[str, str] = {}  # channel name -> first data UID seen
    for index, uid in enumerate(hole_ids):
        for group in tables[uid]:
            if (group["Property Group Type"], group.get("Group Name", "")) != (
                table_type,
                name,
            ):
                continue
            keys = _table_keys(store, group, uid)
            stored = {}
            for prop in group["Properties"][len(key_names) :]:
                values = _channel_values(store, prop, uid)
                if values is None or len(values) != len(keys[0]):
                    continue
                channel = str(store.records.get(norm_uid(prop), {}).get("Name", prop))
                stored[channel] = values
                channel_ids.setdefault(channel, norm_uid(prop))
            rows.append((index, keys, stored))
    if not rows:
        return None
    channels = tuple(
        _stacked_channel(
            project,
            store.records[data_uid],
            [(len(keys[0]), stored.get(channel)) for _, keys, stored in rows],
        )
        for channel, data_uid in channel_ids.items()
    )
    return Table(
        name=name,
        table_type=table_type,
        hole_index=np.concatenate([np.full(len(keys[0]), i) for i, keys, _ in rows]),
        keys={
            key: np.concatenate([keys[j] for _, keys, _ in rows])
            for j, key in enumerate(key_names)
        },
        channels=channels,
    )


def _stacked_channel(
    project: h5py.Group, record: dict, parts: list[tuple[int, np.ndarray | None]]
) -> Channel:
    """One table channel: each hole's values decoded, missing holes filled."""
    data_type = find_data_type(project, record.get("Type ID", ""))
    primitive = text(data_type.attrs.get("Primitive type", "")) if data_type else ""
    stored = next(p for _, p in parts if p is not None)
    empty = stored[:0]  # keeps the stored dtype for no-data filling
    pieces = [decode_values(empty if p is None else p, primitive, n) for n, p in parts]
    return Channel(
        uid=norm_uid(record.get("ID", "")),
        name=str(record.get("Name", "")),
        association=str(record.get("Association", "")),
        primitive_type=primitive,
        values=np.concatenate(pieces),
        **data_type_hints(data_type),
        visible=bool(record.get("Visible", False)),
    )


# --- concatenated storage --------------------------------------------------------


def _records(data: h5py.Group) -> list[dict]:
    """The JSON records ("Attributes Jsons" in geoh5 2.1, "Attributes" in 2.0)."""
    label = next((n for n in ("Attributes Jsons", "Attributes") if n in data), None)
    if label is None:
        return []
    return [json.loads(text(r)) for r in np.atleast_1d(data[label][()])]


def _slice(
    store: _Store, channel: str, uid: str, data_id: str | None = None
) -> np.ndarray | None:
    """One hole's part of a channel's payload, or None if absent."""
    lookup = _cached(store, ("index", channel), lambda: _read_index(store, channel))
    location = lookup.get((uid, data_id)) if data_id else None
    location = location or lookup.get(uid)
    payload = _cached(
        store, ("payload", channel), lambda: _read_payload(store, channel)
    )
    if location is None or payload is None:
        return None
    start, size = location
    return payload[start : start + size]


def _cached(store: _Store, key: tuple, read):  # noqa: ANN001, ANN202
    if key not in store.cache:
        store.cache[key] = read()
    return store.cache[key]


def _read_index(store: _Store, channel: str) -> dict:
    """(hole, data) and hole -> (start, size) from ``Index/<channel>``."""
    index = store.data.get("Index")
    if index is None or channel not in index:
        return {}
    lookup: dict = {}
    for row in index[channel][()]:
        hole, data_id = norm_uid(row["Object ID"]), norm_uid(row["Data ID"])
        location = (int(row["Start index"]), int(row["Size"]))
        lookup[(hole, data_id)] = location
        lookup.setdefault(hole, location)
    return lookup


def _read_payload(store: _Store, channel: str) -> np.ndarray | None:
    """A channel's whole payload, from ``Concatenated Data/Data`` or its root."""
    holders = [store.data, store.data.get("Data")]
    if channel not in HOLE_LEVEL:
        holders.reverse()
    holder = next((h for h in holders if h is not None and channel in h), None)
    dataset = holder[channel] if holder is not None else None
    return dataset[()] if isinstance(dataset, h5py.Dataset) else None
