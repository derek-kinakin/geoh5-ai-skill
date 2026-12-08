"""The skill's data and scripts stay in step with geoh5py and the library."""

import json
import subprocess
import sys
from pathlib import Path

from geoh5py.shared import FLOAT_NDV, INTEGER_NDV
from geoh5py.workspace.workspace import TYPE_UID_TO_CLASS

from geoh5_ai.constants import FLOAT_NDV as OUR_FLOAT_NDV
from geoh5_ai.constants import GROUP_KINDS, OBJECT_KINDS

SKILL = Path(__file__).parents[1] / "skills" / "geoh5"
TYPES = json.loads((SKILL / "data" / "type_uids.json").read_text(encoding="utf-8"))


def test_type_table_covers_geoh5py_registry() -> None:
    for uid, cls in TYPE_UID_TO_CLASS.items():
        assert TYPES["types"][str(uid)]["geoh5py_class"] == cls.__name__


def test_library_kinds_are_in_type_table() -> None:
    for uid in {**OBJECT_KINDS, **GROUP_KINDS}:
        assert uid.strip("{}") in TYPES["types"]


def test_no_data_constants_agree() -> None:
    assert TYPES["no_data"] == {"float": FLOAT_NDV, "integer": INTEGER_NDV}
    assert OUR_FLOAT_NDV == FLOAT_NDV


def test_inspect_script_runs(workspace_file: Path) -> None:
    script = SKILL / "scripts" / "inspect_geoh5.py"
    tree = subprocess.run(
        [sys.executable, str(script), str(workspace_file)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "Object 'pts'" in tree and "data 'floats' Vertex Float" in tree
    as_json = subprocess.run(
        [sys.executable, str(script), str(workspace_file), "--json"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert json.loads(as_json)["project"] == "/GEOSCIENCE"
    raw = subprocess.run(
        [sys.executable, str(script), str(workspace_file), "--raw", "GEOSCIENCE/Types"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "Data types/" in raw


def test_skill_reference_links_exist() -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    for line in text.splitlines():
        if "](reference/" in line or "](data/" in line or "](scripts/" in line:
            target = line.split("](", 1)[1].split(")", 1)[0]
            assert (SKILL / target).exists(), target
