from pathlib import Path

import pytest
import yaml

from src.extractor import (
    build_chain_of_thought_prompt,
    build_few_shot_prompt,
    build_zero_shot_prompt,
    dump_llm_outputs,
    extract_kdes,
    load_documents,
)

ROOT = Path(__file__).resolve().parents[1]
DOC_V0 = ROOT / "docker-cis-v0.pdf"
DOC_V1 = ROOT / "docker-cis-v1.pdf"
SAMPLE = "4.1: Ensure that a user for the container has been created\n4.6: Ensure that HEALTHCHECK instructions have been added to container images"


def test_load_documents(tmp_path):
    docs = load_documents(DOC_V0, DOC_V1)
    assert [d["name"] for d in docs] == ["docker-cis-v0", "docker-cis-v1"]
    assert all(len(d["requirements"]) > 100 for d in docs)
    assert docs[0]["requirements"][0] == {
        "id": "1.1.1", "title": "Ensure a separate partition for containers has been created"}

    fake_pdf = tmp_path / "fake.pdf"
    fake_pdf.write_text("not a pdf")
    with pytest.raises(ValueError):
        load_documents(fake_pdf, DOC_V1)
    with pytest.raises(FileNotFoundError):
        load_documents(tmp_path / "missing.pdf", DOC_V1)
    with pytest.raises(TypeError):
        load_documents(None, DOC_V1)


def test_build_zero_shot_prompt():
    prompt = build_zero_shot_prompt(SAMPLE)
    assert isinstance(prompt, str)
    assert SAMPLE in prompt
    assert "key data elements" in prompt.lower()
    assert "Example" not in prompt


def test_build_few_shot_prompt():
    prompt = build_few_shot_prompt(SAMPLE)
    assert isinstance(prompt, str)
    assert SAMPLE in prompt
    assert prompt.count("Example") >= 2


def test_build_chain_of_thought_prompt():
    prompt = build_chain_of_thought_prompt(SAMPLE)
    assert isinstance(prompt, str)
    assert SAMPLE in prompt
    assert "step by step" in prompt.lower()
    assert "FINAL ANSWER" in prompt


def _doc(name, sha, reqs):
    return {"name": name, "sha256": sha,
            "requirements": [{"id": i, "title": t} for i, t in reqs]}


def test_extract_kdes(tmp_path):
    docs = [
        _doc("cis-r1", "a", [("4.1", "Ensure a container user is created"),
                             ("4.6", "Ensure HEALTHCHECK is added")]),
        _doc("cis-r2", "b", [("4.1", "Ensure a container user is created")]),
    ]

    def fake_llm(prompt):
        # The "**4.6:**" heading must not be attached to "container user".
        answer = "- name: Container User\n  requirements: [4.1, 9.9]\n**4.6:** heading\n"
        if "4.6" in prompt:
            answer += "- name: healthcheck instruction\n  requirements: [4.6]\n"
        return answer

    result = extract_kdes(docs, tmp_path, generator=fake_llm)

    files = [Path(p).name for p in result["yaml_files"]]
    assert files == ["cis-r1-kdes.yaml", "cis-r2-kdes.yaml"]
    first = yaml.safe_load(Path(result["yaml_files"][0]).read_text())
    assert first == {
        "element1": {"name": "container user",
                     "requirements": ["4.1 Ensure a container user is created"]},
        "element2": {"name": "healthcheck instruction",
                     "requirements": ["4.6 Ensure HEALTHCHECK is added"]},
    }
    # 2 documents x 3 prompt types x 1 chunk each; hallucinated 9.9 dropped
    assert len(result["llm_records"]) == 6
    assert {r["prompt_type"] for r in result["llm_records"]} == {
        "zero-shot", "few-shot", "chain-of-thought"}


def test_dump_llm_outputs(tmp_path):
    records = [{"llm_name": "google/gemma-3-1b-it", "prompt": "PROMPT TEXT",
                "prompt_type": "few-shot", "output": "- name: x"}]
    path = dump_llm_outputs(records, tmp_path / "llm_outputs.txt")
    text = Path(path).read_text(encoding="utf-8")
    assert text.index("*LLM Name*") < text.index("*Prompt Used*") \
        < text.index("*Prompt Type*") < text.index("*LLM Output*")
    assert "google/gemma-3-1b-it" in text and "PROMPT TEXT" in text
    assert "few-shot" in text and "- name: x" in text
