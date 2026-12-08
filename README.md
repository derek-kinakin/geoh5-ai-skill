# geoh5-ai

What we have learned about the **geoh5** file format (Mira Geoscience's
GEOSCIENCE ANALYST / geoh5py, HDF5-based), packaged so AI agents can use it:
a Claude Code skill plus a small, tested Python reference reader.

It collects the lessons from the geoh5-qgis plugin, the geoh5vista library and
a review of geoh5py 0.13.1. Each fact is checked against real GEOSCIENCE
ANALYST files (GA 4.3–4.9) and tagged with its evidence.

## What's here

```
skills/geoh5/                 the Claude skill (loads automatically on geoh5 tasks)
  SKILL.md                    entry point: key rules and a map of the references
  reference/*.md              layout, object types, data, drillholes, display,
                              backends, writing, gotchas, integrations, sources
  data/type_uids.json         every known type UID (from geoh5py + GA-only types)
  scripts/inspect_geoh5.py    dump any .geoh5 file as a text/JSON tree (h5py only)
src/geoh5_ai/                 reference reader: h5py + numpy, Python >= 3.12
tests/                        checks the reader against geoh5py and real GA files
tools/build_type_uids.py      regenerates type_uids.json from geoh5py
.claude-plugin/               plugin + marketplace manifests
```

## Use the skill

Install as a Claude Code plugin from GitHub (or from a local clone's path):

```
/plugin marketplace add derek-kinakin/geoh5-ai-skill
/plugin install geoh5@geoh5-ai
```

Or copy `skills/geoh5/` into a project's `.claude/skills/` (or
`~/.claude/skills/` for all projects). Keep the whole repo if you want the
reference code next to it: `SKILL.md` points at `../../src/geoh5_ai/`.

Other agents and people can read `skills/geoh5/SKILL.md` and the reference
files as plain Markdown.

## Use the reference reader

```python
from geoh5_ai import open_geoh5, read_tree, walk, read_vertices, read_channels

with open_geoh5("project.geoh5") as project:
    for node in walk(read_tree(project)):
        print(node.kind, node.name, node.visible)
```

Inspect a file from the command line:

```
python skills/geoh5/scripts/inspect_geoh5.py project.geoh5
```

## Develop

```powershell
mamba create -n geoh5-ai -c conda-forge python=3.12 "h5py>=3.15" "numpy>=2" pytest
mamba run -n geoh5-ai pip install --no-deps geoh5py==0.13.1
mamba run -n geoh5-ai pip install -e . --no-deps
mamba run -n geoh5-ai python -m pytest
```

Tests build their own files with geoh5py. To also run them against real GA
files, set `GEOH5_SAMPLES` to one or more folders (separated by `;` on
Windows) holding `.geoh5` files. Sample files are not committed: check their
licence before adding any.

## License

MIT. See `LICENSE.txt`.
