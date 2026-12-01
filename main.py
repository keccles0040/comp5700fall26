"""Command-line entry point (also the PyInstaller binary entry point).

Usage:
    main.py DOC1.pdf DOC2.pdf      run Task-1 and Task-2 on one pair
    main.py --all                  runs all 5 pairs

Outputs go to ``outputs/<doc1>_vs_<doc2>/``:
    <doc1>-kdes.yaml, <doc2>-kdes.yaml    Task-1 KDE YAML files
    llm_outputs.txt                       Task-1 LLM log
    element_name_differences.txt          Task-2 name differences
    element_requirement_differences.txt   Task-2 requirement differences
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from src.comparator import compare_element_names, compare_element_requirements, load_yaml_files
from src.extractor import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_MAX_NEW_TOKENS,
    MODEL_NAME,
    PROMPT_TYPES,
    GemmaGenerator,
    dump_llm_outputs,
    extract_kdes,
    load_documents,
)

TA_INPUTS = [
    ("docker-cis-v0.pdf", "docker-cis-v1.pdf"),
    ("docker-cis-v0.pdf", "docker-cis-v2.pdf"),
    ("docker-cis-v1.pdf", "docker-cis-v2.pdf"),
    ("docker-cis-v1.pdf", "docker-cis-v1.pdf"),
    ("docker-cis-v2.pdf", "docker-cis-v2.pdf"),
]


class LazyGemma:
    """Loads Gemma only the first time a prompt actually needs answering."""

    def __init__(self, max_new_tokens: int):
        self.max_new_tokens = max_new_tokens
        self.model_name = MODEL_NAME
        self._model = None

    def __call__(self, prompt: str) -> str:
        if self._model is None:
            logging.info("Loading %s ...", MODEL_NAME)
            self._model = GemmaGenerator(MODEL_NAME, self.max_new_tokens)
        return self._model(prompt)


def run_pair(doc1, doc2, output_root, generator, prompt_types, chunk_size, cache) -> Path:
    documents = load_documents(doc1, doc2)
    out_dir = Path(output_root) / f"{documents[0]['name']}_vs_{documents[1]['name']}"
    logging.info("=== %s vs %s -> %s", documents[0]["name"], documents[1]["name"], out_dir)

    # Task-1
    result = extract_kdes(documents, out_dir, generator=generator, prompt_types=prompt_types,
                          chunk_size=chunk_size, llm_name=MODEL_NAME, cache=cache)
    dump_llm_outputs(result["llm_records"], out_dir / "llm_outputs.txt")

    # Task-2
    yaml_data = load_yaml_files(*result["yaml_files"])
    compare_element_names(yaml_data, out_dir / "element_name_differences.txt")
    compare_element_requirements(yaml_data, out_dir / "element_requirement_differences.txt")
    return out_dir


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="COMP 5700 security requirements change detector")
    parser.add_argument("documents", nargs="*", help="two CIS benchmark PDF files")
    parser.add_argument("--all", action="store_true", help="run the five TA input combinations")
    parser.add_argument("--input-dir", default=".", help="folder holding the PDFs for --all")
    parser.add_argument("--output-dir", default="outputs")
    parser.add_argument("--prompt-types", nargs="+", default=list(PROMPT_TYPES), choices=PROMPT_TYPES)
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE,
                        help="requirements sent to the LLM per prompt")
    parser.add_argument("--max-new-tokens", type=int, default=DEFAULT_MAX_NEW_TOKENS)
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.all:
        pairs = [(Path(args.input_dir) / a, Path(args.input_dir) / b) for a, b in TA_INPUTS]
    elif len(args.documents) == 2:
        pairs = [tuple(args.documents)]
    else:
        parser.error("provide exactly two PDF documents, or use --all")

    generator = LazyGemma(args.max_new_tokens)
    cache: dict = {}
    try:
        for doc1, doc2 in pairs:
            out_dir = run_pair(doc1, doc2, args.output_dir, generator,
                               args.prompt_types, args.chunk_size, cache)
            print(f"Results written to {out_dir}")
    except (FileNotFoundError, ValueError, TypeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
