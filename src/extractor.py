"""Task-1: Extractor.

Loads two CIS benchmark PDFs, builds zero-shot / few-shot / chain-of-thought
prompts, runs them through Gemma-3-1B to identify key data elements (KDEs),
writes one YAML file per document, and dumps every raw LLM interaction to a
text file.

The six functions are
    1. load_documents                - input validation + PDF text extraction
    2. build_zero_shot_prompt        - zero-shot prompt (str)
    3. build_few_shot_prompt         - few-shot prompt (str)
    4. build_chain_of_thought_prompt - chain-of-thought prompt (str)
    5. extract_kdes                  - runs the prompts on Gemma-3-1B, writes YAML
    6. dump_llm_outputs              - writes the LLM log TEXT file
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
from pathlib import Path
from typing import Callable, Iterable

import yaml

MODEL_NAME = "google/gemma-3-1b-it"
PROMPT_TYPES = ("zero-shot", "few-shot", "chain-of-thought")
MAX_FILE_BYTES = 50 * 1024 * 1024  # 50 MB
DEFAULT_CHUNK_SIZE = 10
DEFAULT_MAX_NEW_TOKENS = 512

# A recommendation heading looks like "5.12 Ensure that the container's root
# filesystem is mounted as read only (Automated)", possibly wrapped over
# several lines.
_HEADING_RE = re.compile(r"^(\d+(?:\.\d+)+)\s+(\S.*)$")
_STATUS_RE = re.compile(r"\s*\((Manual|Automated)\)\s*$")
_REQ_ID_RE = re.compile(r"\b\d+(?:\.\d+)+\b")
_NOISE_LINES = {"Internal Only - General"}

Generator = Callable[[str], str]

log = logging.getLogger(__name__)


# Helpers

def parse_requirements(text: str) -> list[dict]:
    """Return the ordered, de-duplicated list of recommendations in a CIS text.

    Each item is ``{"id": "5.12", "title": "Ensure that ..."}``. Table of
    contents entries and the summary-table appendix are skipped because they
    are not followed by a "Profile Applicability" block.
    """
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line in _NOISE_LINES or re.fullmatch(r"Page \d+", line):
            continue
        lines.append(line)

    found: dict[str, str] = {}
    for i, line in enumerate(lines):
        match = _HEADING_RE.match(line)
        if not match or "...." in line:
            continue
        parts = [match.group(2)]
        end = i
        while not _STATUS_RE.search(" ".join(parts)) and end - i < 3 and end + 1 < len(lines):
            end += 1
            parts.append(lines[end])
        title = " ".join(parts)
        if not _STATUS_RE.search(title):
            continue
        lookahead = " ".join(lines[end + 1:end + 4])
        if "Profile Applicability" not in lookahead:
            continue
        req_id = match.group(1)
        if req_id not in found:
            found[req_id] = re.sub(r"\s+", " ", _STATUS_RE.sub("", title)).strip()
    return [{"id": rid, "title": title} for rid, title in found.items()]


def format_requirements(requirements: Iterable[dict]) -> str:
    """Render requirements as the ``ID: title`` lines placed inside a prompt."""
    return "\n".join(f"{r['id']}: {r['title']}" for r in requirements)


def normalize_kde_name(name: str) -> str:
    """Canonical KDE name: lower case, no punctuation, single spaces."""
    name = re.sub(r"[^a-z0-9/\- ]+", " ", str(name).lower())
    return re.sub(r"\s+", " ", name).strip(" -/")


def parse_llm_output(raw: str, valid_ids: Iterable[str]) -> dict[str, set[str]]:
    """Parse a model response into ``{kde_name: {requirement ids}}``"""
    valid = set(valid_ids)
    marker = re.search(r"final answer\s*:?", raw, re.IGNORECASE)
    if marker:
        raw = raw[marker.end():]

    result: dict[str, set[str]] = {}
    # Accept "- name: x", "name: x" and markdown such as "*   **Name:** x".
    blocks = re.split(r"(?im)^[\s\-*•]*name\s*\**\s*:\s*\**\s*", raw)[1:]
    for block in blocks:
        first_line, _, rest = block.partition("\n")
        name = normalize_kde_name(first_line.strip().strip("\"'`*"))
        if not name:
            continue
        ids = {rid for rid in _REQ_ID_RE.findall(_requirements_text(rest)) if rid in valid}
        if ids:
            result.setdefault(name, set()).update(ids)
    return result


def _requirements_text(block: str) -> str:
    """Return only the requirement list that follows ``requirements:``"""
    match = re.search(r"(?i)requirements?\s*\**\s*:\s*\**\s*", block)
    if not match:
        return ""
    rest = block[match.end():]
    if rest.startswith("["):
        return rest[:rest.find("]") + 1] if "]" in rest else rest.split("\n", 1)[0]
    first, _, following = rest.partition("\n")
    lines = [first]
    for line in following.splitlines():
        if re.fullmatch(r"\s*-\s*['\"]?\d+(?:\.\d+)+['\"]?\s*", line):
            lines.append(line)
        else:
            break
    return "\n".join(lines)


def _chunks(items: list, size: int) -> list[list]:
    return [items[i:i + size] for i in range(0, len(items), size)]


def _requirement_sort_key(req: str):
    rid = req.split(" ", 1)[0]
    return [int(p) for p in rid.split(".") if p.isdigit()]


# 1. Input validation / loading

def load_documents(path1: str | os.PathLike, path2: str | os.PathLike) -> list[dict]:
    """Validate and load the two input PDF documents."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    documents = []
    for arg in (path1, path2):
        if not isinstance(arg, (str, os.PathLike)) or not str(arg).strip():
            raise TypeError(f"Document path must be a non-empty string or path, got {arg!r}")
        path = Path(arg).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Input document not found: {path}")
        if not path.is_file():
            raise ValueError(f"Input path is not a file: {path}")
        if path.suffix.lower() != ".pdf":
            raise ValueError(f"Input document must be a .pdf file: {path.name}")
        size = path.stat().st_size
        if size == 0:
            raise ValueError(f"Input document is empty: {path.name}")
        if size > MAX_FILE_BYTES:
            raise ValueError(f"Input document exceeds {MAX_FILE_BYTES} bytes: {path.name}")
        data = path.read_bytes()
        if not data.startswith(b"%PDF-"):
            raise ValueError(f"Input document is not a valid PDF (bad header): {path.name}")

        logging.getLogger("pypdf").setLevel(logging.ERROR)
        try:
            reader = PdfReader(str(path))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except (PdfReadError, OSError, ValueError) as exc:
            raise ValueError(f"Could not parse PDF {path.name}: {exc}") from exc
        if not text.strip():
            raise ValueError(f"No extractable text in {path.name}")

        requirements = parse_requirements(text)
        if not requirements:
            raise ValueError(f"No security requirements found in {path.name}")

        documents.append({
            "path": str(path),
            "name": path.stem,
            "sha256": hashlib.sha256(data).hexdigest(),
            "text": text,
            "requirements": requirements,
        })
    return documents



# 2 - 4. Prompt construction

_OUTPUT_FORMAT = (
    "Output format (YAML list, nothing else):\n"
    "- name: <short key data element name>\n"
    "  requirements: [<requirement id>, <requirement id>]"
)


def build_zero_shot_prompt(document_text: str) -> str:
    """Zero-shot prompt asking the model to identify KDE"""
    return (
        "You are a security requirements analyst.\n"
        "Identify the key data elements (KDEs) in the security requirements below. "
        "A key data element is the specific configuration item, file, setting, "
        "resource or artifact that a requirement constrains (for example a user "
        "account, a file permission, a network port, a daemon flag). One key data "
        "element may map to multiple requirements.\n\n"
        f"{_OUTPUT_FORMAT}\n\n"
        f"Requirements:\n{document_text}\n\n"
        "Key data elements:"
    )


_FEW_SHOT_EXAMPLES = """Example 1
Requirements:
9.1: Ensure that the web server configuration file ownership is set to root:root
9.2: Ensure that the web server configuration file permissions are set to 644
9.3: Ensure TLS 1.2 or higher is enabled on the web server listener

Key data elements:
- name: web server configuration file
  requirements: [9.1, 9.2]
- name: tls version
  requirements: [9.3]

Example 2
Requirements:
8.4: Ensure that the database service account is not root
8.5: Ensure that the database listens only on the loopback interface
8.6: Ensure that the database port is not exposed to the public network
8.7: Ensure that a non-root user is configured for the backup job

Key data elements:
- name: service account user
  requirements: [8.4, 8.7]
- name: network listener
  requirements: [8.5, 8.6]
"""


def build_few_shot_prompt(document_text: str) -> str:
    """Few-shot prompt to identify KDE"""
    return (
        "You are a security requirements analyst.\n"
        "Identify the key data elements (KDEs) in security requirements. A key data "
        "element is the configuration item, file, setting, resource or artifact that "
        "a requirement constrains. One key data element may map to multiple "
        "requirements. Follow the examples exactly.\n\n"
        f"{_FEW_SHOT_EXAMPLES}\n"
        "Now do the same for these requirements.\n"
        f"Requirements:\n{document_text}\n\n"
        "Key data elements:"
    )


def build_chain_of_thought_prompt(document_text: str) -> str:
    """Chain-of-thought prompt to identify KDE"""
    return (
        "You are a security requirements analyst.\n"
        "Your task is to identify the key data elements (KDEs) in the security "
        "requirements below. A key data element is the configuration item, file, "
        "setting, resource or artifact that a requirement constrains. One key data "
        "element may map to multiple requirements.\n\n"
        "Think step by step:\n"
        "Step 1: For each requirement, write one line '<requirement id> -> <item it constrains>'.\n"
        "Step 2: Requirements whose items are the same belong to one key data element.\n"
        "Step 3: Give each key data element a short name.\n"
        "Step 4: Write the line 'FINAL ANSWER:' followed by the YAML list. List under each "
        "key data element ONLY the requirement ids from Step 1 that point to it; do not "
        "copy the same ids to every element.\n\n"
        f"{_OUTPUT_FORMAT}\n\n"
        f"Requirements:\n{document_text}\n\n"
        "Let's think step by step."
    )


PROMPT_BUILDERS: dict[str, Callable[[str], str]] = {
    "zero-shot": build_zero_shot_prompt,
    "few-shot": build_few_shot_prompt,
    "chain-of-thought": build_chain_of_thought_prompt,
}


# 5. LLM extraction

class GemmaGenerator:

    def __init__(self, model_name: str = MODEL_NAME, max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.model_name = model_name
        self.max_new_tokens = max_new_tokens
        self._torch = torch
        device = "cuda" if torch.cuda.is_available() else "cpu"
        dtype = torch.bfloat16 if device == "cuda" else torch.float32
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForCausalLM.from_pretrained(model_name, dtype=dtype).to(device).eval()
        self.device = device

    def __call__(self, prompt: str) -> str:
        messages = [{"role": "user", "content": [{"type": "text", "text": prompt}]}]
        inputs = self.tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, tokenize=True,
            return_dict=True, return_tensors="pt",
        ).to(self.device)
        with self._torch.inference_mode():
            output = self.model.generate(
                **inputs, max_new_tokens=self.max_new_tokens, do_sample=False,
            )
        new_tokens = output[0][inputs["input_ids"].shape[-1]:]
        return self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()


def _yaml_filenames(documents: list[dict]) -> list[str]:
    names = [doc["name"] for doc in documents]
    if len(set(names)) == len(names):
        return [f"{name}-kdes.yaml" for name in names]
    return [f"{name}-{i}-kdes.yaml" for i, name in enumerate(names, start=1)]


def extract_kdes(
    documents: list[dict],
    output_dir: str | os.PathLike = "outputs",
    generator: Generator | None = None,
    prompt_types: Iterable[str] = PROMPT_TYPES,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    llm_name: str = MODEL_NAME,
    cache: dict | None = None,
) -> dict:
    """Identify KDEs in both documents with every prompt type and save YAML.

    Each document's requirements are split into chunks of ``chunk_size`` so
    they fit the small model's context; every chunk is sent once per prompt
    type. KDEs found by all prompt types are merged (union of requirements).

    The KDE dictionary per document has the shape required by the spec::

        element1:
          name: <kde name>
          requirements: [<req>, <req>]

    Returns ``{"kdes": [dict, dict], "yaml_files": [path, path],
    "llm_records": [...]}``; ``llm_records`` feeds :func:`dump_llm_outputs`.

    ``cache`` (optional dict) lets callers reuse results for documents with
    the same SHA-256 across several calls; identical documents always reuse
    the first result within one call.
    """
    if len(documents) != 2:
        raise ValueError("extract_kdes expects exactly two documents")
    prompt_types = list(prompt_types)
    unknown = [p for p in prompt_types if p not in PROMPT_BUILDERS]
    if unknown or not prompt_types:
        raise ValueError(f"Unknown or empty prompt types: {unknown or prompt_types}")
    if chunk_size < 1:
        raise ValueError("chunk_size must be >= 1")
    if cache is None:
        cache = {}
    key = lambda doc: (doc["sha256"], tuple(prompt_types), chunk_size)  # noqa: E731
    if generator is None and not all(key(d) in cache for d in documents):
        generator = GemmaGenerator()
        llm_name = generator.model_name

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    records: list[dict] = []
    all_kdes: list[dict] = []

    for doc in documents:
        if key(doc) in cache:  # identical document: identical answer
            kdes, doc_records = cache[key(doc)]
            records.extend({**r, "document": doc["name"]} for r in doc_records)
            all_kdes.append(kdes)
            continue

        titles = {r["id"]: f"{r['id']} {r['title']}" for r in doc["requirements"]}
        merged: dict[str, set[str]] = {}
        doc_records = []
        for prompt_type in prompt_types:
            for chunk in _chunks(doc["requirements"], chunk_size):
                prompt = PROMPT_BUILDERS[prompt_type](format_requirements(chunk))
                log.info("%s | %s | requirements %s-%s", doc["name"], prompt_type,
                         chunk[0]["id"], chunk[-1]["id"])
                response = generator(prompt)
                doc_records.append({
                    "llm_name": llm_name, "prompt": prompt, "prompt_type": prompt_type,
                    "output": response, "document": doc["name"],
                })
                for name, ids in parse_llm_output(response, [r["id"] for r in chunk]).items():
                    merged.setdefault(name, set()).update(ids)

        kdes = {}
        for index, name in enumerate(sorted(merged), start=1):
            reqs = sorted((titles[i] for i in merged[name]), key=_requirement_sort_key)
            kdes[f"element{index}"] = {"name": name, "requirements": reqs}
        cache[key(doc)] = (kdes, doc_records)
        records.extend(doc_records)
        all_kdes.append(kdes)

    yaml_files = []
    for kdes, filename in zip(all_kdes, _yaml_filenames(documents)):
        path = out / filename
        with open(path, "w", encoding="utf-8") as fh:
            yaml.safe_dump(kdes, fh, sort_keys=False, allow_unicode=True, width=1000)
        yaml_files.append(str(path))

    return {"kdes": all_kdes, "yaml_files": yaml_files, "llm_records": records}


# 6. Output log

def dump_llm_outputs(records: Iterable[dict], output_path: str | os.PathLike) -> str:
    """Write every LLM interaction to a TEXT file in the required format::"""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    blocks = []
    for rec in records:
        blocks.append(
            "*LLM Name*\n"
            f"{rec['llm_name']}\n"
            "*Prompt Used*\n"
            f"{rec['prompt']}\n"
            "*Prompt Type*\n"
            f"{rec['prompt_type']}\n"
            "*LLM Output*\n"
            f"{rec['output']}\n"
        )
    path.write_text(("\n" + "=" * 80 + "\n\n").join(blocks), encoding="utf-8")
    return str(path)
