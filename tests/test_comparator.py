from pathlib import Path

import pytest
import yaml

from src.comparator import (
    NO_NAME_DIFF,
    NO_REQ_DIFF,
    compare_element_names,
    compare_element_requirements,
    load_yaml_files,
)

YAML_1 = {
    "element1": {"name": "container user", "requirements": ["4.1 Ensure a user, for the container"]},
    "element2": {"name": "healthcheck", "requirements": ["4.6 Ensure HEALTHCHECK"]},
}
YAML_2 = {
    "element1": {"name": "container user",
                 "requirements": ["4.1 Ensure a user, for the container", "5.5 Ensure sshd is not run"]},
    "element2": {"name": "image tag", "requirements": ["4.2 Use trusted base images"]},
}


def _write(tmp_path, name, data):
    path = tmp_path / name
    path.write_text(yaml.safe_dump(data))
    return path


def test_load_yaml_files(tmp_path):
    p1 = _write(tmp_path, "a-kdes.yaml", YAML_1)
    p2 = _write(tmp_path, "b-kdes.yaml", YAML_2)
    data = load_yaml_files(p1, p2)
    assert data[0]["kdes"]["healthcheck"] == {"4.6 Ensure HEALTHCHECK"}
    assert set(data[1]["kdes"]) == {"container user", "image tag"}

    bad = tmp_path / "bad.yaml"
    bad.write_text("- just\n- a list\n")
    with pytest.raises(ValueError):
        load_yaml_files(bad, p2)
    with pytest.raises(FileNotFoundError):
        load_yaml_files(tmp_path / "missing.yaml", p2)


def test_compare_element_names(tmp_path):
    p1 = _write(tmp_path, "a-kdes.yaml", YAML_1)
    p2 = _write(tmp_path, "b-kdes.yaml", YAML_2)
    out = compare_element_names(load_yaml_files(p1, p2), tmp_path / "names.txt")
    assert Path(out).read_text().splitlines() == ["healthcheck", "image tag"]

    same = compare_element_names(load_yaml_files(p1, p1), tmp_path / "same.txt")
    assert Path(same).read_text().strip() == NO_NAME_DIFF


def test_compare_element_requirements(tmp_path):
    p1 = _write(tmp_path, "a-kdes.yaml", YAML_1)
    p2 = _write(tmp_path, "b-kdes.yaml", YAML_2)
    out = compare_element_requirements(load_yaml_files(p1, p2), tmp_path / "reqs.txt")
    assert Path(out).read_text().splitlines() == [
        "container user,5.5 Ensure sshd is not run",
        "healthcheck,4.6 Ensure HEALTHCHECK",
        "image tag,4.2 Use trusted base images",
    ]

    same = compare_element_requirements(load_yaml_files(p2, p2), tmp_path / "same.txt")
    assert Path(same).read_text().strip() == NO_REQ_DIFF
