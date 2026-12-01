"""Regenerate PROMPT.md from the prompt builder functions in src/extractor.py."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.extractor import (  # noqa: E402
    DEFAULT_CHUNK_SIZE,
    MODEL_NAME,
    build_chain_of_thought_prompt,
    build_few_shot_prompt,
    build_zero_shot_prompt,
)

FENCE = "`" * 3
lines = [
    "# PROMPT.md",
    "",
    f"Prompts used with `{MODEL_NAME}` to identify key data elements (KDEs).",
    f"Each CIS document is split into chunks of {DEFAULT_CHUNK_SIZE} recommendations. "
    "`{requirements}` is replaced by one chunk, one `<id>: <title>` line per recommendation, e.g.:",
    "",
    f"{FENCE}text",
    "4.1: Ensure that a user for the container has been created",
    "4.2: Ensure that containers use only trusted base images",
    FENCE,
    "",
]
for title, builder in [("zero-shot", build_zero_shot_prompt),
                       ("few-shot", build_few_shot_prompt),
                       ("chain-of-thought", build_chain_of_thought_prompt)]:
    lines += [f"## {title}", "", f"{FENCE}text", builder("{requirements}"), FENCE, ""]

(ROOT / "PROMPT.md").write_text("\n".join(lines), encoding="utf-8")
print("PROMPT.md written")
