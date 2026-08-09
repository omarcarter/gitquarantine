# gitquarantine

<p align="left">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python" />
  <img src="https://img.shields.io/badge/status-stable-green" alt="Status" />
  <img src="https://img.shields.io/badge/cli-quarantine-green" alt="CLI" />
</p>

**gitquarantine** gives contributors a safer way to manage partial Git changes. It can save a patch quarantine, inspect the current change state, and restore patches without blindly restoring everything.

The CLI avoids broad stash operations when you only need one part of a working tree. It can create local patch archives, inspect status by category, restore individual patches, and pop stashes.

## About / description

Contributors and maintainers often need to set aside one change without losing the rest of a working tree. `gitquarantine` captures Git diff state into readable patch files, classifies changes, and restores selected patches.

It focuses on local Git repositories and supports untracked, modified, and staged files.

## Features

- `status` — report changed-file counts by category.
- `quarantine` — save diffs to patch files and stash current changes.
- `restore` — apply a saved patch for one file.
- `pop` — pop the most recent stash.
- `inspect` — inspect repository change state or show patch contents.

## Installation

```bash
git clone https://github.com/omarcarter/gitquarantine.git
cd gitquarantine
python -m pip install -e '.[dev]'
```

## Usage

```bash
# inspect the current repository
gitquarantine status --repo .

# quarantine all changes and stash the current state
gitquarantine quarantine --repo . --dir ./patches

# restore one saved patch
gitquarantine restore --repo . ./patches/quarantine-20260726-101530/app.py.patch

# pop the last stash
gitquarantine pop --repo .
```

## Project structure

```
gitquarantine/
  pyproject.toml
  gitquarantine/
    __init__.py
    cli.py
    core.py
  tests/
    test_cli.py
```

## Tags / keywords

`git`, `cli`, `quarantine`, `patch`, `workflow`, `python`
