"""Offline-only adapter for the pinned required DeBERTa NLI checkpoint."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from .contracts import NLI_MODEL, NLI_REVISION

DEFAULT_MODEL_DIR = "/opt/silo-safe/nli-model"
_LABEL_ALIASES = {
    "entailment": "entailment",
    "entail": "entailment",
    "entails": "entailment",
    "contradiction": "contradiction",
    "contradict": "contradiction",
    "contradicts": "contradiction",
    "neutral": "neutral",
    "not_mentioned": "neutral",
    "not_entailment": "neutral",
}
_ENGINE: "CrossEncoder | None" = None
_ENGINE_PATH: str | None = None


class NliUnavailable(RuntimeError):
    """Raised instead of downloading, guessing labels, or silently falling back."""


class CrossEncoder:
    def __init__(self, model_dir: str) -> None:
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError as exc:
            raise NliUnavailable("pinned torch/transformers runtime is unavailable") from exc

        path = Path(model_dir)
        if not path.is_dir():
            raise NliUnavailable("the baked NLI checkpoint directory is unavailable")
        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
        threads_raw = os.environ.get("SILOSAFE_NLI_THREADS", "2")
        try:
            threads = int(threads_raw)
        except ValueError as exc:
            raise NliUnavailable("SILOSAFE_NLI_THREADS must be an integer") from exc
        torch.set_num_threads(max(1, min(threads, 8)))
        try:
            self.tokenizer = AutoTokenizer.from_pretrained(
                path, local_files_only=True
            )
            self.model = AutoModelForSequenceClassification.from_pretrained(
                path, local_files_only=True, use_safetensors=True
            )
        except Exception as exc:
            raise NliUnavailable("the baked NLI checkpoint failed to load") from exc
        self.model.eval()
        self.torch = torch
        id2label = getattr(self.model.config, "id2label", {}) or {}
        self.labels: dict[int, str] = {}
        for index, name in id2label.items():
            mapped = _LABEL_ALIASES.get(str(name).strip().lower())
            if mapped is not None:
                self.labels[int(index)] = mapped
        if set(self.labels.values()) != {"entailment", "contradiction", "neutral"}:
            raise NliUnavailable("the pinned checkpoint label map is incomplete")

    def score(self, premise: str, hypothesis: str) -> tuple[str, float]:
        if not all(isinstance(item, str) and 1 <= len(item) <= 1000 for item in (premise, hypothesis)):
            raise NliUnavailable("NLI input was invalid or oversized")
        encoded = self.tokenizer(
            [premise],
            [hypothesis],
            return_tensors="pt",
            truncation=True,
            padding=True,
            max_length=256,
        )
        try:
            with self.torch.inference_mode():
                probabilities = self.torch.softmax(
                    self.model(**encoded).logits, dim=-1
                )[0]
        except Exception as exc:
            raise NliUnavailable("required NLI inference failed") from exc
        distribution = {label: 0.0 for label in self.labels.values()}
        for index, label in self.labels.items():
            distribution[label] = max(distribution[label], float(probabilities[index]))
        best = max(distribution, key=distribution.__getitem__)
        return best, distribution[best]


def load_nli_engine(model_dir: str | None = None) -> CrossEncoder:
    global _ENGINE, _ENGINE_PATH
    path = model_dir or os.environ.get("SILOSAFE_NLI_MODEL_DIR", DEFAULT_MODEL_DIR)
    if _ENGINE is None or _ENGINE_PATH != path:
        _ENGINE = CrossEncoder(path)
        _ENGINE_PATH = path
    return _ENGINE


def preflight(model_dir: str | None = None) -> dict[str, Any]:
    engine = load_nli_engine(model_dir)
    label, score = engine.score(
        "Staff must contact the on-call consultant before treatment continues.",
        "Before treatment continues, staff must contact the on-call consultant.",
    )
    if label not in {"entailment", "contradiction", "neutral"} or not 0 <= score <= 1:
        raise NliUnavailable("NLI preflight returned an invalid decision")
    return {
        "model": NLI_MODEL,
        "revision": NLI_REVISION,
        "status": "ready",
        "probe_label": label,
        "probe_score": round(score, 6),
    }


if __name__ == "__main__":
    import json

    print("SILOSAFE_NLI_PREFLIGHT=" + json.dumps(preflight(), sort_keys=True))
