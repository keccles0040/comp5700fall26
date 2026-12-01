"""Task-2: Comparator.

Compares the two KDE YAML files produced by Task-1.

The three required functions are:
    1. load_yaml_files               -validates and loads both YAML files
    2. compare_element_names         -TEXT file of KDE names that differ
    3. compare_element_requirements  -EXT file of NAME,REQU tuples that differ
"""

from __future__ import annotations

import csv
import io
import os
from pathlib import Path

import yaml

NO_NAME_DIFF = "NO DIFFERENCES IN REGARDS TO ELEMENT NAMES"
NO_REQ_DIFF = "NO DIFFERENCES IN REGARDS TO ELEMENT REQUIREMENTS"


def _to_kde_map(data: dict, source: str) -> dict[str, set[str]]:
    kdes: dict[str, set[str]] = {}
    for key, element in data.items():
        if not isinstance(element, dict) or "name" not in element:
            raise ValueError(f"{source}: element {key!r} must be a mapping with a 'name' field")
        reqs = element.get("requirements") or []
        if not isinstance(reqs, list):
            raise ValueError(f"{source}: requirements of {key!r} must be a list")
        kdes.setdefault(str(element["name"]).strip(), set()).update(str(r).strip() for r in reqs)
    return kdes


# 1. Load

def load_yaml_files(path1: str | os.PathLike, path2: str | os.PathLike) -> list[dict]:
    """An empty YAML file is treated as a document with no KDEs"""
    loaded = []
    for arg in (path1, path2):
        if not isinstance(arg, (str, os.PathLike)) or not str(arg).strip():
            raise TypeError(f"YAML path must be a non-empty string or path, got {arg!r}")
        path = Path(arg)
        if not path.is_file():
            raise FileNotFoundError(f"YAML file not found: {path}")
        if path.suffix.lower() not in (".yaml", ".yml"):
            raise ValueError(f"Expected a .yaml/.yml file: {path.name}")
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid YAML in {path.name}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"{path.name}: top level must be a mapping of elements")
        loaded.append({"path": str(path), "name": path.name, "kdes": _to_kde_map(data, path.name)})
    return loaded


# 2. Name differences

def compare_element_names(yaml_data: list[dict], output_path: str | os.PathLike) -> str:
    """If the name sets are identical the filecontains ``NO DIFFERENCES IN REGARDS TO ELEMENT NAMES``"""
    first, second = (set(d["kdes"]) for d in yaml_data)
    diff = sorted(first ^ second)
    content = "\n".join(diff) if diff else NO_NAME_DIFF
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content + "\n", encoding="utf-8")
    return str(path)


# 3. Requirement differences

def compare_element_requirements(yaml_data: list[dict], output_path: str | os.PathLike) -> str:
    """If nothing differs the file contains ``NO DIFFERENCES IN REGARDS TO ELEMENT REQUIREMENTS``"""
    first, second = (d["kdes"] for d in yaml_data)
    rows = []
    for name in sorted(set(first) | set(second)):
        for req in sorted(first.get(name, set()) ^ second.get(name, set())):
            rows.append((name, req))

    if rows:
        buffer = io.StringIO()
        csv.writer(buffer, lineterminator="\n").writerows(rows)
        content = buffer.getvalue()
    else:
        content = NO_REQ_DIFF + "\n"
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return str(path)
