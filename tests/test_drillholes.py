"""Drillhole storage and desurveying against geoh5py and GA's stored traces."""

from pathlib import Path

import numpy as np
import pytest
from conftest import SAMPLES, SURVEYS, needs_samples
from geoh5py.objects.drillhole import Drillhole
from geoh5py.workspace import Workspace

from geoh5_ai import (
    minimum_curvature,
    open_geoh5,
    positions_at,
    read_drillhole_group,
    read_tree,
    walk,
)


def read_group(path: Path, name: str = "holes"):
    with open_geoh5(path) as project:
        node = next(n for n in walk(read_tree(project)) if n.name == name)
        return read_drillhole_group(project, project.file[node.path])


def test_holes_and_tables_match_geoh5py(workspace_file: Path) -> None:
    group = read_group(workspace_file)
    assert [h.name for h in group.holes] == ["DH1", "DH2"]
    hole = group.holes[0]
    np.testing.assert_allclose(hole.collar, [100.0, 200.0, 300.0])
    np.testing.assert_allclose(hole.surveys, SURVEYS, atol=1e-4)
    assert not hole.trace_stored  # geoh5py writes no Trace
    tables = {t.table_type: t for t in group.tables}
    intervals = tables["Interval table"]
    assert intervals.keys["from"].tolist() == [0.0, 10.0, 40.0]
    assert intervals.keys["to"].tolist() == [10.0, 40.0, 90.0]
    lith = next(c for c in intervals.channels if c.name == "lith")
    assert lith.values.tolist() == [1, 2, 3]
    depths = tables["Depth table"]
    au = next(c for c in depths.channels if c.name == "au")
    np.testing.assert_allclose(au.values, [0.1, 0.5, 0.3])
    assert depths.hole_index.tolist() == [0, 0, 0]


def test_desurvey_matches_geoh5py(workspace_file: Path) -> None:
    with Workspace(workspace_file, mode="r") as ws:
        hole = ws.get_entity("DH1")[0]
        depths = np.linspace(0.0, 200.0, 41)
        expected = hole.desurvey(depths)
    xyz, trace_depth = minimum_curvature(
        np.r_[100.0, 200.0, 300.0], SURVEYS, end_of_hole=200.0, max_step=1.0
    )
    np.testing.assert_allclose(
        positions_at(xyz, trace_depth, depths), expected, atol=0.05
    )


def test_geoh5py_skips_densifying_a_single_long_interval() -> None:
    # geoh5py 0.13.1 only adds 50 m stations when two or more intervals need them
    # (`if len(new_points) > 1`). Pin that quirk so a geoh5py change is noticed.
    surveys = np.array([[0.0, 45.0, -60.0], [30.0, 50.0, -62.0], [160.0, 70.0, -70.0]])
    stations = Drillhole.densify_survey_values(surveys, 200.0)
    assert stations[:, 0].tolist() == [0.0, 30.0, 160.0, 200.0]
    xyz, depth = minimum_curvature(np.zeros(3), surveys, 200.0, max_step=1.0)
    intervals = Drillhole.compute_intervals(surveys, [0.0, 0.0, 0.0], 200.0)
    gap = positions_at(xyz, depth, [160.0]) - Drillhole.depths_to_xyz(
        intervals, [160.0]
    )
    assert np.linalg.norm(gap) > 0.1  # we densify; geoh5py does not


def test_azimuth_interpolation_takes_the_short_way_round() -> None:
    surveys = np.array([[0.0, 350.0, -60.0], [100.0, 10.0, -60.0]])
    xyz, depth = minimum_curvature(np.zeros(3), surveys, 100.0, max_step=1.0)
    mid = positions_at(xyz, depth, [50.0])[0]
    assert mid[1] > 0  # heading stays near north, never swings through south


def test_no_surveys_means_vertical_down() -> None:
    xyz, depth = minimum_curvature(np.zeros(3), np.empty((0, 3)), end_of_hole=25.0)
    np.testing.assert_allclose(xyz[-1], [0.0, 0.0, -25.0], atol=1e-9)
    assert depth[-1] == 25.0


@needs_samples
@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.name)
def test_desurvey_reproduces_ga_traces(path: Path) -> None:
    with open_geoh5(path) as project:
        groups = [
            project.file[n.path]
            for n in walk(read_tree(project))
            if n.kind == "Drillholes"
        ]
        if not groups:
            pytest.skip("no drillhole groups")
        holes = [h for g in groups for h in read_drillhole_group(project, g).holes]
    stored = [h for h in holes if h.trace_stored and len(h.surveys)]
    assert stored
    errors = []
    for hole in stored:
        xyz, depth = minimum_curvature(
            hole.collar, hole.surveys, hole.trace_depth.max(), max_step=1.0
        )
        ours = positions_at(xyz, depth, hole.trace_depth)
        errors.append(np.linalg.norm(ours - hole.trace, axis=1).max())
    assert max(errors) < 0.5, f"worst hole off by {max(errors):.3f}"
