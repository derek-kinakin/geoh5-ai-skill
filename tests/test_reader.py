"""Reader tests: tree layouts, values, padding, display attributes."""

from pathlib import Path

import h5py
import numpy as np
import pytest
from conftest import BOOLS, FLOATS, INTS, KEYS, POINT_XYZ, TEXTS, VALUE_MAP
from geoh5py.workspace import Workspace

from geoh5_ai import (
    decode_argb,
    is_visible,
    open_geoh5,
    read_cells,
    read_channels,
    read_crs,
    read_tree,
    read_vertices,
    walk,
)
from geoh5_ai.constants import INTEGER_NDV


def nodes_by_name(path: Path) -> dict:
    with open_geoh5(path) as project:
        return {n.name: n for n in walk(read_tree(project))}


def find(project: h5py.Group, name: str) -> h5py.Group:
    node = next(n for n in walk(read_tree(project)) if n.name == name)
    return project.file[node.path]


# --- tree --------------------------------------------------------------------------


def test_tree_matches_geoh5py(workspace_file: Path) -> None:
    nodes = nodes_by_name(workspace_file)
    with Workspace(workspace_file, mode="r") as ws:
        # Holes live inside their drillhole group, not as tree nodes.
        expected = {
            e.name: str(e.uid)
            for e in ws.objects + ws.groups
            if e != ws.root and getattr(e.parent, "name", "") != "holes"
        }
    assert {k: v.uid.strip("{}") for k, v in nodes.items()} == expected
    assert nodes["pts"].kind == "Points"
    assert nodes["holes"].kind == "Drillholes"
    assert [c.name for c in nodes["folder"].children] == ["pts"]


def test_kind_comes_from_type_uid_not_type_name(workspace_file: Path) -> None:
    # geoh5py names each object type after the object ("pts"), not "Points".
    with h5py.File(workspace_file, "r") as h5:
        names = {g.attrs["Name"] for g in h5["GEOSCIENCE/Types/Object types"].values()}
    assert "Points" not in names
    assert nodes_by_name(workspace_file)["pts"].kind == "Points"


def test_rootless_file_is_read_as_forest(workspace_file: Path) -> None:
    with h5py.File(workspace_file, "r+") as h5:
        project = h5["GEOSCIENCE"]
        root_uid = project["Root"].attrs["ID"]
        del project["Root"]
        del project["Groups"][root_uid]
    with open_geoh5(workspace_file) as project:
        tops = {n.name for n in read_tree(project)}
    assert "folder" in tops and "srf" in tops
    assert "pts" not in tops  # still under "folder"


def test_indexed_root_wins_over_divergent_root(workspace_file: Path) -> None:
    with h5py.File(workspace_file, "r+") as h5:
        project = h5["GEOSCIENCE"]
        indexed = project["Groups"][project["Root"].attrs["ID"]]
        del project["Root"]
        stale = project.create_group("Root")
        for key, value in indexed.attrs.items():
            stale.attrs[key] = value
        stale.create_group("Objects")
        srf_uid = next(
            k for k, v in project["Objects"].items() if v.attrs["Name"] == "srf"
        )
        stale["Objects"][srf_uid] = project["Objects"][srf_uid]
        del indexed["Objects"][srf_uid]  # "deleted in GA": gone from the indexed root
    names = nodes_by_name(workspace_file)
    assert "srf" not in names
    assert "crv" in names


def test_hierarchy_only_entity_is_found(workspace_file: Path) -> None:
    with h5py.File(workspace_file, "r+") as h5:
        project = h5["GEOSCIENCE"]
        uid = next(k for k, v in project["Objects"].items() if v.attrs["Name"] == "pts")
        del project["Objects"][uid]  # the folder's hard link keeps it alive
    with open_geoh5(workspace_file) as project:
        pts = find(project, "pts")
        np.testing.assert_allclose(read_vertices(pts), POINT_XYZ)


# --- geometry and values -----------------------------------------------------------


def test_vertices_and_cells(workspace_file: Path) -> None:
    with open_geoh5(workspace_file) as project:
        srf = find(project, "srf")
        np.testing.assert_allclose(read_vertices(srf), POINT_XYZ)
        cells = read_cells(srf)
    assert cells.dtype == np.int64 and cells.tolist() == [[0, 1, 2], [0, 2, 3]]


def test_channels_decode_by_primitive_type(workspace_file: Path) -> None:
    with open_geoh5(workspace_file) as project:
        channels = {c.name: c for c in read_channels(project, find(project, "pts"))}
    np.testing.assert_allclose(channels["floats"].values, FLOATS)
    assert channels["ints"].values.tolist() == INTS.tolist()
    assert channels["rock"].values.tolist() == KEYS.tolist()
    assert {k: v for k, v in channels["rock"].value_map.items() if k} == VALUE_MAP
    assert channels["notes"].values.tolist() == TEXTS.tolist()
    assert channels["flags"].values.tolist() == BOOLS.tolist()
    assert channels["floats"].association == "Vertex"


def truncate(path: Path, name: str, keep: int) -> None:
    """Store only the first `keep` values of a channel, as GA does."""
    with h5py.File(path, "r+") as h5:
        data = next(
            g for g in h5["GEOSCIENCE/Data"].values() if g.attrs["Name"] == name
        )
        values = data["Data"][:keep]
        del data["Data"]
        data.create_dataset("Data", data=values)


@pytest.mark.parametrize(
    ("name", "tail"),
    [
        ("floats", [np.nan, np.nan]),
        ("ints", [INTEGER_NDV] * 2),
        ("flags", [False, False]),
        ("notes", ["", ""]),
    ],
)
def test_short_channels_are_padded(workspace_file: Path, name: str, tail) -> None:
    truncate(workspace_file, name, 2)
    with open_geoh5(workspace_file) as project:
        channel = next(
            c for c in read_channels(project, find(project, "pts")) if c.name == name
        )
    assert len(channel.values) == len(POINT_XYZ)
    np.testing.assert_array_equal(
        channel.values[2:], np.array(tail, dtype=object) if name == "notes" else tail
    )


# --- display ----------------------------------------------------------------------


def test_argb_colour_decodes_to_rgba() -> None:
    xml = "<IParameterList><Colour>4291493759</Colour></IParameterList>"
    assert decode_argb(xml) == (202, 255, 127, 255)  # 0xFFCAFF7F
    assert decode_argb("<x/>") is None


def test_visibility_uses_attribute_and_defaults_to_visible(
    workspace_file: Path,
) -> None:
    with h5py.File(workspace_file, "r+") as h5:
        group = next(
            g for g in h5["GEOSCIENCE/Objects"].values() if g.attrs["Name"] == "crv"
        )
        group.attrs["Visible"] = np.int8(0)
        srf = next(
            g for g in h5["GEOSCIENCE/Objects"].values() if g.attrs["Name"] == "srf"
        )
        del srf.attrs["Visible"]
        assert not is_visible(group) and is_visible(srf)


def test_crs_from_metadata(workspace_file: Path) -> None:
    with h5py.File(workspace_file, "r+") as h5:
        srf = next(
            g for g in h5["GEOSCIENCE/Objects"].values() if g.attrs["Name"] == "srf"
        )
        if "Metadata" in srf:
            del srf["Metadata"]
        srf.create_dataset(
            "Metadata",
            data='{"Coordinate Reference System": {"Current": {"Code": "EPSG:26914"}}}',
            dtype=h5py.string_dtype(),
        )
        assert read_crs(srf) == "EPSG:26914"
