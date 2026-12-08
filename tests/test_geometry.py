"""Grid2D, block model and curve geometry against geoh5py."""

from pathlib import Path

import numpy as np
import pytest
from conftest import GRID_CASES
from geoh5py.workspace import Workspace

from geoh5_ai import (
    block_model_array,
    block_model_centroids,
    curve_parts,
    grid2d_centroids,
    grid2d_geotransform,
    is_horizontal,
    open_geoh5,
    read_block_model_frame,
    read_grid2d_frame,
)


def geoh5py_entity(path: Path, name: str):
    ws = Workspace(path, mode="r")
    return ws, ws.get_entity(name)[0]


@pytest.mark.parametrize("case", range(len(GRID_CASES)))
def test_grid2d_centroids_match_geoh5py(workspace_file: Path, case: int) -> None:
    ws, grid = geoh5py_entity(workspace_file, f"grid{case}")
    expected = grid.centroids.copy()
    ws.close()
    with open_geoh5(workspace_file) as project:
        frame = read_grid2d_frame(project["Objects"][f"{{{grid.uid}}}"])
    np.testing.assert_allclose(grid2d_centroids(frame), expected, atol=1e-9)


def test_rotation_is_counter_clockwise(workspace_file: Path) -> None:
    with open_geoh5(workspace_file) as project:
        obj = next(o for o in project["Objects"].values() if o.attrs["Name"] == "grid1")
        frame = read_grid2d_frame(obj)  # rotation 20
    centres = grid2d_centroids(frame).reshape(frame.v_count, frame.u_count, 3)
    u_step = centres[0, 1] - centres[0, 0]
    assert np.degrees(np.arctan2(u_step[1], u_step[0])) == pytest.approx(20.0)


def test_geotransform_puts_cells_on_their_pixels(workspace_file: Path) -> None:
    with open_geoh5(workspace_file) as project:
        obj = next(o for o in project["Objects"].values() if o.attrs["Name"] == "grid1")
        frame = read_grid2d_frame(obj)
    assert is_horizontal(frame)
    gt = grid2d_geotransform(frame)
    rows, cols = np.mgrid[0 : frame.v_count, 0 : frame.u_count]
    px, py = cols + 0.5, rows + 0.5
    x = gt[0] + px * gt[1] + py * gt[2]
    y = gt[3] + px * gt[4] + py * gt[5]
    pixel_centres = np.stack([x, y], axis=-1)[::-1].reshape(-1, 2)  # undo the V flip
    np.testing.assert_allclose(pixel_centres, grid2d_centroids(frame)[:, :2])


def test_geotransform_rejects_dipping_grid(workspace_file: Path) -> None:
    with open_geoh5(workspace_file) as project:
        obj = next(o for o in project["Objects"].values() if o.attrs["Name"] == "grid2")
        with pytest.raises(ValueError):
            grid2d_geotransform(read_grid2d_frame(obj))


def test_block_model_centroids_and_order_match_geoh5py(workspace_file: Path) -> None:
    ws, bm = geoh5py_entity(workspace_file, "bm")
    expected = bm.centroids.copy()
    ws.close()
    with open_geoh5(workspace_file) as project:
        frame = read_block_model_frame(project["Objects"][f"{{{bm.uid}}}"])
    centroids = block_model_centroids(frame)
    np.testing.assert_allclose(centroids, expected, atol=1e-9)
    nu, nv, nz = frame.shape
    grid = block_model_array(np.arange(nu * nv * nz), frame)
    assert grid.shape == (nu, nv, nz)
    assert grid[0, 0, 1] == 1  # Z fastest
    assert grid[1, 0, 0] == nz  # then U
    assert grid[0, 1, 0] == nz * nu  # then V


def test_curve_parts_are_connected_components() -> None:
    cells = np.array([[0, 1], [3, 4], [1, 2], [4, 5], [7, 8]])
    assert curve_parts(cells).tolist() == [0, 1, 0, 1, 2]
