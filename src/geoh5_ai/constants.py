"""geoh5 constants: no-data sentinels and the type UIDs readers need most.

The full UID table (70+ types) is skills/geoh5/data/type_uids.json.
"""

from typing import Final

# No-data sentinels used by GEOSCIENCE ANALYST and geoh5py (geoh5py.shared).
FLOAT_NDV: Final = 1.17549435e-38
INTEGER_NDV: Final = -2147483648

NULL_UID: Final = "{00000000-0000-0000-0000-000000000000}"

# Object kinds by type UID (braced, lower case, as stored in Type/@ID).
OBJECT_KINDS: Final[dict[str, str]] = {
    "{202c5db1-a56d-4004-9cad-baafd8899406}": "Points",
    "{6a057fdc-b355-11e3-95be-fd84a7ffcb88}": "Curve",
    "{f26feba3-aded-494b-b9e9-b2bbcbe298e1}": "Surface",
    "{48f5054a-1c5c-4ca4-9048-80f36dc60a06}": "Grid2D",
    "{b020a277-90e2-4cd7-84d6-612ee3f25051}": "BlockModel",
    "{77ac043c-fe8d-4d14-8167-75e300fb835a}": "GeoImage",
    "{4ea87376-3ece-438b-bf12-3479733ded46}": "Octree",
    "{c94968ea-cf7d-11eb-b8bc-0242ac130003}": "DrapeModel",
    "{e79f449d-74e3-4598-9c9c-351a28b8b69e}": "Label",
    "{238f961d-ae63-43de-ab64-e1a079271cf5}": "Slicer",
    "{7caebf0e-d16e-11e3-bc69-e4632694aa37}": "Drillhole",
}

# Group kinds by type UID.
GROUP_KINDS: Final[dict[str, str]] = {
    "{dd99b610-be92-48c0-873c-5b5946ea2840}": "Root",  # GA "NoType"
    "{61fbb4e8-a480-11e3-8d5a-2776bdf4f982}": "Container",
    "{825424fb-c2c6-4fea-9f2b-6cd00023d393}": "Drillholes",
}

ROOT_GROUP_UID: Final = "{dd99b610-be92-48c0-873c-5b5946ea2840}"

# Dataset that marks a group holding holes in concatenated storage.
CONCATENATED_IDS: Final = "Concatenated object IDs"

# Object-level Text channel holding GA's display settings (XML).
VISUAL_PARAMETERS: Final = "Visual Parameters"

TEXT_PRIMITIVES: Final = frozenset({"Text", "DateTime", "Filename", "Multi-Text"})
