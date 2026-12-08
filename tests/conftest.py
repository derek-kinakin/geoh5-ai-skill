"""Fixtures: geoh5py-built files in tmp_path, and optional real GA sample files.

Real GEOSCIENCE ANALYST files are not shipped. Point ``GEOH5_SAMPLES`` at one
or more folders (separated by os.pathsep) holding .geoh5 files to run the
sample tests; they are skipped otherwise.
"""

import os
from pathlib import Path

import numpy as np
import pytest
from geoh5py.groups import ContainerGroup, DrillholeGroup
from geoh5py.objects import BlockModel, Curve, Drillhole, Grid2D, Points, Surface
from geoh5py.workspace import Workspace

POINT_XYZ = np.array(
    [
        [315000.25, 6065000.5, 300.0],
        [315010.0, 6065005.0, 301.5],
        [315020.0, 6065010.0, 299.0],
        [315030.0, 6065020.0, 298.0],
    ]
)
FLOATS = np.array([1.5, np.nan, 3.25, 4.0])
INTS = np.array([1, 2, 3, 4], dtype=np.int32)
KEYS = np.array([0, 1, 2, 1], dtype=np.uint32)
VALUE_MAP = {1: "granite", 2: "basalt"}
TEXTS = np.array(["a", "b", "c", "d"])
BOOLS = np.array([True, False, True, False])

GRID_CASES = [  # rotation, dip, vertical, u_size, v_size
    (0.0, 0.0, False, 10.0, 20.0),
    (20.0, 0.0, False, 30.0, 30.0),
    (325.0, -35.0, False, 10.0, 10.0),
    (-35.0, -90.0, False, 10.0, 5.0),
    (45.0, 0.0, True, 10.0, 10.0),
    (10.0, 0.0, False, -10.0, 10.0),
]

# Two survey intervals >= 50 m, so geoh5py densifies them (see test_drillholes).
SURVEYS = np.array([[0.0, 45.0, -60.0], [60.0, 50.0, -62.0], [160.0, 70.0, -70.0]])


def build_workspace(path: Path) -> Path:
    """Write a geoh5 file with one of each object kind the tests need."""
    with Workspace.create(path) as ws:
        folder = ContainerGroup.create(ws, name="folder")
        points = Points.create(ws, name="pts", vertices=POINT_XYZ, parent=folder)
        points.add_data(
            {
                "floats": {"values": FLOATS.astype(np.float32)},
                "ints": {"values": INTS},
                "rock": {
                    "type": "referenced",
                    "values": KEYS,
                    "value_map": VALUE_MAP,
                },
                "notes": {"values": TEXTS, "association": "VERTEX"},
                "flags": {"values": BOOLS},
            }
        )
        Curve.create(
            ws,
            name="crv",
            vertices=np.random.default_rng(0).random((6, 3)),
            cells=np.array([[0, 1], [1, 2], [3, 4], [4, 5]]),
        )
        Surface.create(
            ws,
            name="srf",
            vertices=POINT_XYZ,
            cells=np.array([[0, 1, 2], [0, 2, 3]], dtype=np.uint32),
        )
        for i, (rotation, dip, vertical, du, dv) in enumerate(GRID_CASES):
            Grid2D.create(
                ws,
                name=f"grid{i}",
                origin=np.r_[1000.0, 2000.0, 50.0],
                u_cell_size=du,
                v_cell_size=dv,
                u_count=4,
                v_count=3,
                rotation=rotation,
                dip=dip,
                vertical=vertical,
            )
        BlockModel.create(
            ws,
            name="bm",
            origin=np.r_[500.0, 600.0, 700.0],
            u_cell_delimiters=np.array([0.0, 10.0, 25.0, 30.0]),
            v_cell_delimiters=np.array([0.0, 5.0, 10.0]),
            z_cell_delimiters=np.array([0.0, -10.0, -30.0, -35.0, -40.0]),
            rotation=-50.0,
        )
        group = DrillholeGroup.create(ws, name="holes")
        hole = Drillhole.create(
            ws,
            name="DH1",
            collar=np.r_[100.0, 200.0, 300.0],
            surveys=SURVEYS,
            end_of_hole=200.0,
            parent=group,
        )
        hole.add_data(
            {
                "lith": {
                    "values": np.array([1, 2, 3], dtype=np.int32),
                    "from-to": np.array([[0.0, 10.0], [10.0, 40.0], [40.0, 90.0]]),
                },
                "au": {
                    "values": np.array([0.1, 0.5, 0.3]),
                    "depth": np.array([5.0, 15.0, 25.0]),
                },
            }
        )
        Drillhole.create(
            ws,
            name="DH2",
            collar=np.r_[150.0, 250.0, 310.0],
            surveys=SURVEYS,
            end_of_hole=120.0,
            parent=group,
        )
    return path


@pytest.fixture
def workspace_file(tmp_path: Path) -> Path:
    """A fresh geoh5py-written file (safe to modify with h5py)."""
    return build_workspace(tmp_path / "built.geoh5")


def sample_files() -> list[Path]:
    """Real geoh5 files under the GEOH5_SAMPLES folders, if set."""
    roots = [
        Path(p) for p in os.environ.get("GEOH5_SAMPLES", "").split(os.pathsep) if p
    ]
    return sorted({f for root in roots for f in root.rglob("*.geoh5")})


SAMPLES = sample_files()
needs_samples = pytest.mark.skipif(not SAMPLES, reason="GEOH5_SAMPLES not set")
