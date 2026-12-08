"""Print the structure of a geoh5 (GEOSCIENCE ANALYST) file as text or JSON.

Needs only h5py and numpy. Opens the file read-only and never writes to it.

Usage:
    python inspect_geoh5.py FILE                 # entity tree with types and data
    python inspect_geoh5.py FILE --json          # same, as JSON
    python inspect_geoh5.py FILE --raw [PATH]    # raw HDF5 walk (groups, datasets,
                                                 # attributes) from PATH, e.g.
                                                 # /GEOSCIENCE/Objects/{uid}
    python inspect_geoh5.py FILE --raw PATH --depth 2 --values 8

The tree view resolves type names from the file's own ``Types`` index, follows
``Root`` (or the indexed root group), and lists each object's geometry sizes,
geometry attributes and data channels. It reads attributes and dataset shapes,
plus only small text datasets (Metadata, Visual Parameters), never full arrays.
"""

import argparse
import json
import sys
from pathlib import Path

import h5py
import numpy as np

GEOMETRY_DATASETS = ("Vertices", "Cells", "Octree Cells", "Layers", "Prisms")
SKIP_ATTRS = {"ID", "Name", "Visible", "Allow delete", "Allow move", "Allow rename"}


def main() -> int:
    """Parse arguments and print the requested view."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path)
    parser.add_argument("--json", action="store_true", help="tree view as JSON")
    parser.add_argument(
        "--raw", nargs="?", const="/", metavar="PATH", help="raw HDF5 walk"
    )
    parser.add_argument("--depth", type=int, default=99, help="raw walk depth")
    parser.add_argument("--values", type=int, default=6, help="values shown per item")
    args = parser.parse_args()
    with h5py.File(args.file, "r") as h5:
        if args.raw is not None:
            for line in raw_lines(h5[args.raw], args.depth, args.values):
                print(line)
            return 0
        summary = summarise(h5)
    if args.json:
        print(json.dumps(summary, indent=1, default=str))
    else:
        for line in summary_lines(summary):
            print(line)
    return 0


# --- geoh5-aware summary ------------------------------------------------------------


def summarise(h5: h5py.File) -> dict:
    """Summarise a geoh5 file: project attributes, type index and entity tree."""
    projects = [k for k in h5 if isinstance(h5[k], h5py.Group)]
    if len(projects) != 1:
        return {"error": f"expected one project group, found {projects}"}
    project = h5[projects[0]]
    type_names = {
        family: {
            uid.lower(): attr_text(group[uid], "Name")
            for uid in group
            if isinstance(group[uid], h5py.Group)
        }
        for family, group in (
            (f, project["Types"][f])
            for f in ("Object types", "Group types", "Data types")
            if "Types" in project and f in project["Types"]
        )
    }
    root_info, tops = find_roots(project)
    seen: set[str] = set()
    tree = [
        entity_node(project, fam, key, ent, type_names, seen) for fam, key, ent in tops
    ]
    unreachable = [
        f"{fam}/{key}"
        for fam in ("Groups", "Objects")
        if fam in project
        for key in project[fam]
        if key.lower() not in seen
    ]
    return {
        "project": project.name,
        "attributes": attrs(project),
        "children": sorted(project.keys()),
        "root": root_info,
        "type_counts": {f: len(v) for f, v in type_names.items()},
        "tree": [n for n in tree if n],
        "unreachable_indexed": unreachable,
    }


def find_roots(project: h5py.Group) -> tuple[dict, list]:
    """Where the tree starts: the indexed root group, /Root, or a forest."""
    if "Root" in project:
        root = project["Root"]
        uid = attr_text(root, "ID")
        indexed = index_get(project, "Groups", uid)
        same = indexed is not None and indexed.id == root.id
        info = {
            "ID": uid,
            "indexed": indexed is not None,
            "hard_link_alias": same,
            "child_links_differ": indexed is not None
            and child_keys(indexed) != child_keys(root),
        }
        return info, [("Groups", uid, indexed if indexed is not None else root)]
    linked = {
        child.lower()
        for key in (project.get("Groups", []))
        for fam in ("Groups", "Objects")
        for child in child_keys(project["Groups"][key]).get(fam, [])
    }
    tops = [
        (fam, key, project[fam][key])
        for fam in ("Groups", "Objects")
        if fam in project
        for key in project[fam]
        if key.lower() not in linked
    ]
    return {"ID": None, "note": "no /Root: forest of unlinked indexed entities"}, tops


def entity_node(
    project: h5py.Group,
    family: str,
    key: str,
    entity: h5py.Group | None,
    type_names: dict,
    seen: set[str],
) -> dict | None:
    """One group or object, with its children (groups) or data (objects)."""
    if entity is None or key.lower() in seen:
        return None
    seen.add(key.lower())
    type_uid = attr_text(entity["Type"], "ID").lower() if "Type" in entity else ""
    names = type_names.get("Group types" if family == "Groups" else "Object types", {})
    node = {
        "kind": family[:-1],
        "uid": key,
        "name": attr_text(entity, "Name"),
        "type": names.get(type_uid, "?"),
        "type_uid": type_uid,
        "visible": attr_value(entity, "Visible"),
        "in_flat_index": index_get(project, family, key) is not None,
        "attributes": {k: v for k, v in attrs(entity).items() if k not in SKIP_ATTRS},
        "datasets": {
            name: dataset_desc(entity[name])
            for name in entity
            if isinstance(entity[name], h5py.Dataset)
        },
    }
    if "Metadata" in entity:
        node["metadata"] = small_text(entity["Metadata"])
    if "Concatenated Data" in entity:
        node["concatenated"] = concatenated_summary(entity)
    node["data"] = [
        data_desc(project, k, entity["Data"][k], type_names)
        for k in (entity.get("Data", []))
    ]
    kids = child_keys(entity)
    node["children"] = [
        n
        for fam in ("Groups", "Objects")
        for k in kids.get(fam, [])
        if (
            n := entity_node(
                project, fam, k, link_target(project, entity, fam, k), type_names, seen
            )
        )
    ]
    return node


def data_desc(
    project: h5py.Group, key: str, data: h5py.Group, type_names: dict
) -> dict:
    """A data channel: name, association, primitive type and stored length."""
    dtype_group = data.get("Type", None)
    type_uid = attr_text(dtype_group, "ID").lower() if dtype_group is not None else ""
    if dtype_group is None:
        dtype_group = index_get(project["Types"], "Data types", type_uid)
    desc = {
        "uid": key,
        "name": attr_text(data, "Name"),
        "association": attr_text(data, "Association"),
        "primitive": attr_text(dtype_group, "Primitive type") if dtype_group else "?",
        "type_name": type_names.get("Data types", {}).get(type_uid, "?"),
        "visible": attr_value(data, "Visible"),
        "stored": dataset_desc(data["Data"]) if "Data" in data else None,
    }
    if dtype_group is not None:
        extras = [n for n in ("Value map", "Color map") if n in dtype_group]
        if extras:
            desc["type_datasets"] = extras
    if desc["name"] == "Visual Parameters" and "Data" in data:
        desc["text"] = small_text(data["Data"], limit=400)
    return desc


def concatenated_summary(group: h5py.Group) -> dict:
    """Shape of a concatenator's shared storage (drillhole groups)."""
    store = group["Concatenated Data"]
    ids = group.get("Concatenated object IDs")
    return {
        "object_count": None if ids is None else len(ids),
        "datasets": sorted(k for k in store if isinstance(store[k], h5py.Dataset)),
        "index": sorted(store["Index"]) if "Index" in store else [],
        "payloads_in_Data": sorted(store["Data"]) if "Data" in store else [],
    }


def summary_lines(summary: dict) -> list[str]:
    """Human-readable lines for a summary."""
    if "error" in summary:
        return [summary["error"]]
    lines = [
        f"project {summary['project']}  children={summary['children']}",
        f"  attributes: {summary['attributes']}",
        f"  root: {summary['root']}",
        f"  types: {summary['type_counts']}",
    ]
    for node in summary["tree"]:
        lines += node_lines(node, 0)
    if summary["unreachable_indexed"]:
        lines.append(f"unreachable indexed entities: {summary['unreachable_indexed']}")
    return lines


def node_lines(node: dict, depth: int) -> list[str]:
    """Lines for one tree node and its descendants."""
    pad = "  " * depth
    flags = "" if node["in_flat_index"] else " [not in flat index]"
    lines = [
        f"{pad}{node['kind']} '{node['name']}' {node['uid']} type={node['type']}"
        f" visible={node['visible']}{flags}"
    ]
    if node["attributes"]:
        lines.append(f"{pad}  attrs: {node['attributes']}")
    if node["datasets"]:
        lines.append(f"{pad}  datasets: {node['datasets']}")
    if node.get("metadata"):
        lines.append(f"{pad}  metadata: {node['metadata']}")
    if node.get("concatenated"):
        lines.append(f"{pad}  concatenated: {node['concatenated']}")
    for d in node["data"]:
        extra = f" {d['type_datasets']}" if d.get("type_datasets") else ""
        text = f" text={d['text']!r}" if d.get("text") else ""
        lines.append(
            f"{pad}  data '{d['name']}' {d['association']} {d['primitive']}"
            f" stored={d['stored']} visible={d['visible']}{extra}{text}"
        )
    for child in node["children"]:
        lines += node_lines(child, depth + 1)
    return lines


# --- raw HDF5 walk -----------------------------------------------------------------


def raw_lines(item: h5py.Group | h5py.Dataset, depth: int, n_values: int) -> list[str]:
    """Every group, dataset and attribute below ``item``, indented."""
    lines: list[str] = []

    def visit(obj: h5py.Group | h5py.Dataset, level: int) -> None:
        pad = "  " * level
        name = obj.name.rsplit("/", 1)[-1] or "/"
        if isinstance(obj, h5py.Dataset):
            lines.append(f"{pad}{name}  [dataset {dataset_desc(obj)}]")
            lines.append(f"{pad}    = {preview(obj, n_values)}")
        else:
            lines.append(f"{pad}{name}/")
        for key, value in obj.attrs.items():
            dtype = obj.attrs.get_id(key).dtype
            lines.append(
                f"{pad}  @{key} ({dtype_text(dtype)}) = {short(value, n_values)}"
            )
        if isinstance(obj, h5py.Group) and level < depth:
            for key in obj:
                link = obj.get(key, getlink=True)
                if isinstance(link, h5py.SoftLink | h5py.ExternalLink):
                    lines.append(f"{pad}  {key} -> {link}")
                    continue
                visit(obj[key], level + 1)

    visit(item, 0)
    return lines


def preview(ds: h5py.Dataset, n: int) -> str:
    """The first n values of a dataset, decoded where possible."""
    if ds.dtype.kind == "V" and not ds.dtype.names:
        return f"<opaque {ds.size} x {ds.dtype.itemsize} bytes>"
    if ds.shape == ():
        return short(ds[()], n)
    values = ds[: min(n, ds.shape[0])]
    return short(values, n) + (" ..." if ds.shape[0] > n else "")


# --- helpers -----------------------------------------------------------------------


def child_keys(group: h5py.Group) -> dict[str, list[str]]:
    """Child link names under a group's ``Groups`` and ``Objects`` subgroups."""
    return {
        fam: sorted(group[fam].keys())
        for fam in ("Groups", "Objects")
        if fam in group and isinstance(group[fam], h5py.Group)
    }


def link_target(
    project: h5py.Group, parent: h5py.Group, family: str, key: str
) -> h5py.Group | None:
    """The indexed entity for a child link, else the linked group itself."""
    indexed = index_get(project, family, key)
    if indexed is not None:
        return indexed
    return parent[family].get(key)


def index_get(parent: h5py.Group, family: str, key: str) -> h5py.Group | None:
    """A member of ``parent[family]`` by UID, ignoring case and braces."""
    if family not in parent or not key:
        return None
    wanted = key.strip("{}").lower()
    match = next((k for k in parent[family] if k.strip("{}").lower() == wanted), None)
    return parent[family][match] if match else None


def attrs(item: h5py.HLObject) -> dict:
    """All attributes of an item as plain Python values."""
    return {k: plain(v) for k, v in item.attrs.items()}


def attr_text(item: h5py.HLObject | None, name: str) -> str:
    """A text attribute as str ('' if absent)."""
    if item is None or name not in item.attrs:
        return ""
    return str(plain(item.attrs[name]))


def attr_value(item: h5py.HLObject, name: str) -> object:
    """An attribute as a plain value, or None if absent."""
    return plain(item.attrs[name]) if name in item.attrs else None


def dataset_desc(ds: h5py.Dataset) -> str:
    """Shape and dtype of a dataset, e.g. '(120,) {x:<f8,y:<f8,z:<f8}'."""
    return f"{ds.shape} {dtype_text(ds.dtype)}"


def dtype_text(dtype: np.dtype) -> str:
    """Compact dtype text; compounds list their fields; vlen strings say 'str'."""
    if dtype.names:
        return "{" + ",".join(f"{n}:{dtype_text(dtype[n])}" for n in dtype.names) + "}"
    if h5py.check_string_dtype(dtype):
        return "str"
    if dtype.kind == "V":
        return f"opaque[{dtype.itemsize}]"
    return dtype.str


def small_text(ds: h5py.Dataset, limit: int = 300) -> str:
    """A text dataset's first value, decoded and truncated."""
    value = ds[()] if ds.shape == () else (ds[0] if ds.shape[0] else "")
    text = str(plain(value))
    return text if len(text) <= limit else text[:limit] + "..."


def plain(value: object) -> object:
    """Decode bytes, unwrap numpy scalars and small arrays to Python values."""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, np.void) and value.dtype.names:
        return {n: plain(value[n]) for n in value.dtype.names}
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return [plain(v) for v in value.tolist()] if value.size <= 16 else value
    return value


def short(value: object, n: int) -> str:
    """A value as text, with long arrays truncated to n items."""
    if isinstance(value, np.ndarray) and value.ndim and value.shape[0] > n:
        value = value[:n]
    if isinstance(value, np.ndarray):
        value = [plain(v) for v in value]
    text = repr(plain(value))
    return text if len(text) <= 400 else text[:400] + "..."


if __name__ == "__main__":
    sys.exit(main())
