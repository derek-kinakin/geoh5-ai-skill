# SPDX-FileCopyrightText: 2026-present U.N. Owen <void@some.where>
#
# SPDX-License-Identifier: MIT
"""Reference geoh5 readers (h5py + numpy) backing the geoh5 Claude skill."""

from geoh5_ai.drillholes import (
    DrillholeGroup,
    Hole,
    Table,
    minimum_curvature,
    positions_at,
    read_drillhole_group,
)
from geoh5_ai.geometry import (
    BlockModelFrame,
    Grid2DFrame,
    block_model_array,
    block_model_centroids,
    curve_parts,
    grid2d_centroids,
    grid2d_geotransform,
    is_horizontal,
    read_block_model_frame,
    read_grid2d_frame,
)
from geoh5_ai.reader import (
    Channel,
    Node,
    decode_argb,
    is_visible,
    object_colour,
    open_geoh5,
    read_cells,
    read_channel,
    read_channels,
    read_crs,
    read_tree,
    read_vertices,
    walk,
)

__all__ = [
    "BlockModelFrame",
    "Channel",
    "DrillholeGroup",
    "Grid2DFrame",
    "Hole",
    "Node",
    "Table",
    "block_model_array",
    "block_model_centroids",
    "curve_parts",
    "decode_argb",
    "grid2d_centroids",
    "grid2d_geotransform",
    "is_horizontal",
    "is_visible",
    "minimum_curvature",
    "object_colour",
    "open_geoh5",
    "positions_at",
    "read_block_model_frame",
    "read_cells",
    "read_channel",
    "read_channels",
    "read_crs",
    "read_drillhole_group",
    "read_grid2d_frame",
    "read_tree",
    "read_vertices",
    "walk",
]
