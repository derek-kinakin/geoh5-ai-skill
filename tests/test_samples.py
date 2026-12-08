"""Real GEOSCIENCE ANALYST files (GEOH5_SAMPLES): read everything, cross-check
geometry and values against geoh5py."""

from pathlib import Path
from uuid import UUID

import numpy as np
import pytest
from conftest import SAMPLES, needs_samples
from geoh5py.workspace import Workspace

from geoh5_ai import (
    open_geoh5,
    read_cells,
    read_channels,
    read_tree,
    read_vertices,
    walk,
)
from geoh5_ai.reader import element_count

pytestmark = [
    needs_samples,
    pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.name),
]


def test_every_object_reads_and_channels_fill_their_object(path: Path) -> None:
    with open_geoh5(path) as project:
        objects = [n for n in walk(read_tree(project)) if n.family == "Objects"]
        for node in objects:
            obj = project.file[node.path]
            if "Vertices" in obj:
                assert read_vertices(obj).shape[1] == 3
            if "Cells" in obj:
                read_cells(obj)
            for channel in read_channels(project, obj):
                expected = element_count(obj, channel.association)
                if channel.values is not None and expected is not None:
                    assert len(channel.values) == expected, (node.name, channel.name)


def test_geometry_and_values_match_geoh5py(path: Path) -> None:
    with open_geoh5(path) as project:
        ours = {
            n.uid.strip("{}"): project.file[n.path]
            for n in walk(read_tree(project))
            if n.kind in {"Points", "Curve", "Surface"}
        }
        if not ours:
            pytest.skip("no point/curve/surface objects")
        with Workspace(path, mode="r") as ws:
            for uid, obj in ours.items():
                theirs = ws.get_entity(UUID(uid))[0]  # a str would match by name
                np.testing.assert_allclose(read_vertices(obj), theirs.vertices)
                for channel in read_channels(project, obj):
                    if channel.primitive_type != "Float" or channel.values is None:
                        continue
                    data = ws.get_entity(UUID(channel.uid))[0]
                    np.testing.assert_allclose(
                        channel.values, data.values, rtol=1e-6, equal_nan=True
                    )
