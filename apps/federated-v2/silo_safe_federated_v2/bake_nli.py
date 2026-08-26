"""Build-time only: download one immutable checkpoint into the image."""

from __future__ import annotations

import json
import os
from pathlib import Path

from transformers import AutoModelForSequenceClassification, AutoTokenizer

from .contracts import NLI_MODEL, NLI_REVISION
from .nli import DEFAULT_MODEL_DIR


def main() -> None:
    target = Path(os.environ.get("SILOSAFE_NLI_MODEL_DIR", DEFAULT_MODEL_DIR))
    target.mkdir(parents=True, exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(NLI_MODEL, revision=NLI_REVISION)
    model = AutoModelForSequenceClassification.from_pretrained(
        NLI_MODEL,
        revision=NLI_REVISION,
        use_safetensors=True,
    )
    tokenizer.save_pretrained(target)
    model.save_pretrained(target, safe_serialization=True)
    (target / "silo-safe-receipt.json").write_text(
        json.dumps(
            {"model": NLI_MODEL, "revision": NLI_REVISION},
            sort_keys=True,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
