# geoh5-ai

Knowledge base for the geoh5 (GEOSCIENCE ANALYST) file format, for AI agents:
a Claude skill (`skills/geoh5/`) plus a tested h5py reference reader
(`src/geoh5_ai/`). Read `skills/geoh5/SKILL.md` first.

## Rules for changing the knowledge

- Every fact in `skills/geoh5/reference/` carries an evidence tag: [GA] seen in
  GA-written files, [gpy] geoh5py-written, [src] geoh5py source, [gv] found in
  geoh5vista, [inferred]. Never upgrade a tag without checking a file.
- Check claims with `skills/geoh5/scripts/inspect_geoh5.py` on real files
  before writing them down; record new evidence files in
  `reference/sources.md`.
- Point to evidence by sample file and version, not by `file.py:line` (lines
  rot).
- If a rule is encoded in `src/geoh5_ai`, add or update a test that checks it
  against geoh5py or a GA sample file.
- Keep `SKILL.md` short (rules + map). Detail goes in `reference/`.
- Do not commit sample `.geoh5` files without checking their licence; tests
  read real files from `GEOH5_SAMPLES`.

## Environment and commands

- Env: `geoh5-ai` (conda-forge Python 3.12, h5py 3.15, numpy 2.4, pytest;
  geoh5py 0.13.1 pip-installed with `--no-deps` as a test-only oracle).
- Always run through `mamba run -n geoh5-ai …` (mamba.bat is in
  `%LOCALAPPDATA%\miniforge3\condabin`). Running the env's `python.exe`
  directly from Git Bash crashes numpy's BLAS (`0xc06d007f`).
- Tests: `mamba run -n geoh5-ai python -m pytest`
- With real files: set `GEOH5_SAMPLES=C:\Users\dkinakin\Dev\geoh5vista\assets;C:\Users\dkinakin\Dev\geoh5-qgis\assets`
- Regenerate the type table: `mamba run -n geoh5-ai python tools/build_type_uids.py`
- Lint: `ruff check --fix . ; ruff format .`
- Validate the plugin: `claude plugin validate .`

## Code style

Functions and frozen dataclasses (no other classes), Google-style docstrings,
type hints, h5py + numpy only in `src/`. geoh5py is test-only.
