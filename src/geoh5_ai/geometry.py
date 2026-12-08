"""Grid2D, block model and curve geometry.

Matches geoh5py 0.13.1 (``GridObject.uvw_to_xyz``, ``Grid2D.centroids``,
``BlockModel.centroids``); the tests check against it.
"""

from dataclasses import dataclass

import h5py
import numpy as np


@dataclass(frozen=True)
class Grid2DFrame:
    """Placement of a Grid2D. ``origin`` is the grid corner, not a cell centre."""

    origin: tuple[float, float, float]
    u_size: float
    v_size: float
    u_count: int
    v_count: int
    rotation: float  # degrees, counter-clockwise about Z
    dip: float  # degrees about the U axis
    vertical: bool


@dataclass(frozen=True)
class BlockModelFrame:
    """Placement of a block model: origin, Z rotation and cell delimiters."""

    origin: tuple[float, float, float]
    rotation: float  # degrees, counter-clockwise about Z
    u_delimiters: np.ndarray
    v_delimiters: np.ndarray
    z_delimiters: np.ndarray

    @property
    def shape(self) -> tuple[int, int, int]:
        """Cell counts (nu, nv, nz)."""
        return (
            len(self.u_delimiters) - 1,
            len(self.v_delimiters) - 1,
            len(self.z_delimiters) - 1,
        )


def read_grid2d_frame(obj: h5py.Group) -> Grid2DFrame:
    """Read a Grid2D's placement attributes.

    Args:
        obj: Grid2D object group.

    Returns:
        The frame.
    """
    attrs = obj.attrs
    return Grid2DFrame(
        origin=_xyz(attrs["Origin"]),
        u_size=float(attrs["U Size"]),
        v_size=float(attrs["V Size"]),
        u_count=int(attrs["U Count"]),
        v_count=int(attrs["V Count"]),
        rotation=float(attrs.get("Rotation", 0.0)),
        dip=float(attrs.get("Dip", 0.0)) + 0.0,  # + 0.0 turns -0.0 into 0.0
        vertical=bool(int(attrs.get("Vertical", 0))),
    )


def grid2d_centroids(frame: Grid2DFrame) -> np.ndarray:
    """World coordinates of Grid2D cell centres, in stored (U-fastest) order.

    Args:
        frame: The grid's frame.

    Returns:
        (u_count * v_count, 3) float64 array.
    """
    u = (np.arange(frame.u_count) + 0.5) * frame.u_size
    v = (np.arange(frame.v_count) + 0.5) * frame.v_size
    uu, vv = np.meshgrid(u, v)  # (nv, nu): ravel gives U fastest
    local = np.column_stack([uu.ravel(), vv.ravel(), np.zeros(uu.size)])
    dip = 90.0 if frame.vertical else frame.dip
    rotation = rotation_z(frame.rotation) @ rotation_x(dip)
    return local @ rotation.T + np.asarray(frame.origin)


def grid2d_geotransform(frame: Grid2DFrame) -> tuple[float, ...]:
    """GDAL geotransform for a horizontal Grid2D, row 0 at the far-V edge.

    Use with ``values.reshape(v_count, u_count)[::-1]``.

    Args:
        frame: The grid's frame; must be horizontal (see is_horizontal).

    Returns:
        The six geotransform coefficients.

    Raises:
        ValueError: If the grid is dipping or vertical.
    """
    if not is_horizontal(frame):
        raise ValueError("only horizontal grids have a map geotransform")
    angle = np.deg2rad(frame.rotation)
    cos, sin = float(np.cos(angle)), float(np.sin(angle))
    x0, y0, _ = frame.origin
    v_extent = frame.v_count * frame.v_size
    return (
        x0 - v_extent * sin,
        frame.u_size * cos,
        frame.v_size * sin,
        y0 + v_extent * cos,
        frame.u_size * sin,
        -frame.v_size * cos,
    )


def is_horizontal(frame: Grid2DFrame, tolerance: float = 1e-6) -> bool:
    """Whether a Grid2D lies flat (not vertical, |dip| below tolerance degrees).

    Args:
        frame: The grid's frame.
        tolerance: Largest |dip| in degrees counted as flat.

    Returns:
        True for map-view grids.
    """
    return not frame.vertical and abs(frame.dip) < tolerance


def read_block_model_frame(obj: h5py.Group) -> BlockModelFrame:
    """Read a block model's origin, rotation and delimiters.

    Args:
        obj: Block model object group.

    Returns:
        The frame.
    """
    return BlockModelFrame(
        origin=_xyz(obj.attrs["Origin"]),
        rotation=float(obj.attrs.get("Rotation", 0.0)),
        u_delimiters=np.asarray(obj["U cell delimiters"][()], dtype=np.float64),
        v_delimiters=np.asarray(obj["V cell delimiters"][()], dtype=np.float64),
        z_delimiters=np.asarray(obj["Z cell delimiters"][()], dtype=np.float64),
    )


def block_model_centroids(frame: BlockModelFrame) -> np.ndarray:
    """World coordinates of block centres, in stored order (Z, then U, then V).

    Args:
        frame: The block model's frame.

    Returns:
        (nu * nv * nz, 3) float64 array.
    """
    centres = [
        (d[:-1] + d[1:]) / 2
        for d in (frame.u_delimiters, frame.v_delimiters, frame.z_delimiters)
    ]
    uu, vv, zz = np.meshgrid(*centres)  # (nv, nu, nz): ravel gives Z fastest
    local = np.column_stack([uu.ravel(), vv.ravel(), zz.ravel()])
    return local @ rotation_z(frame.rotation).T + np.asarray(frame.origin)


def block_model_array(values: np.ndarray, frame: BlockModelFrame) -> np.ndarray:
    """Reshape stored block values to a (nu, nv, nz) array.

    Args:
        values: One value per block, in stored order.
        frame: The block model's frame.

    Returns:
        ``array[iu, iv, iz]``.
    """
    nu, nv, nz = frame.shape
    return np.asarray(values).reshape(nv, nu, nz).transpose(1, 0, 2)


def curve_parts(cells: np.ndarray) -> np.ndarray:
    """Number each curve segment by the connected polyline it belongs to.

    Args:
        cells: (m, 2) vertex indices of the segments.

    Returns:
        (m,) part numbers 0, 1, … in order of first appearance.
    """
    cells = np.asarray(cells, dtype=np.int64)
    if cells.size == 0:
        return np.zeros(0, dtype=np.int64)
    parent = np.arange(int(cells.max()) + 1)

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in cells:
        parent[find(a)] = find(b)
    roots = np.array([find(a) for a in cells[:, 0]])
    _, first, inverse = np.unique(roots, return_index=True, return_inverse=True)
    order = np.argsort(np.argsort(first))
    return order[inverse]


def rotation_z(degrees: float) -> np.ndarray:
    """Counter-clockwise rotation about Z (geoh5py ``xy_rotation_matrix``)."""
    c, s = np.cos(np.deg2rad(degrees)), np.sin(np.deg2rad(degrees))
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def rotation_x(degrees: float) -> np.ndarray:
    """Rotation about X (geoh5py ``yz_rotation_matrix``), used for Grid2D dip."""
    c, s = np.cos(np.deg2rad(degrees)), np.sin(np.deg2rad(degrees))
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])


def _xyz(value: object) -> tuple[float, float, float]:
    """A compound (x, y, z) attribute as three floats."""
    record = np.asarray(value)
    if record.dtype.names:
        return tuple(float(record[n]) for n in ("x", "y", "z"))
    x, y, z = (float(v) for v in record.ravel()[:3])
    return x, y, z
