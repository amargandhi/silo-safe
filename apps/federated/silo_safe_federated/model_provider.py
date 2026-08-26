"""Bounded Open Responses client used inside one dataset-local ClientApp."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

import httpx

from .extract import response_text, worker_request

MAX_RESPONSE_BYTES = 1_000_000


class ModelProviderError(RuntimeError):
    """Raised when the dataset-local model request cannot be trusted."""


def model_settings(
    environment: Mapping[str, str] | None = None,
) -> tuple[str, str, str, float]:
    """Load provider settings without ever returning or logging the key."""
    env = os.environ if environment is None else environment
    endpoint = env.get("FLWR_MODEL_API_ENDPOINT", "").strip()
    api_key = env.get("FLWR_MODEL_API_KEY", "").strip()
    key_file = env.get("FLWR_MODEL_API_KEY_FILE", "").strip()
    if key_file:
        try:
            if Path(key_file).stat().st_size > 4096:
                raise ModelProviderError("model API key file was too large")
            api_key = Path(key_file).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise ModelProviderError("model API key file was unavailable") from exc
    model = env.get("SILOSAFE_MODEL", "").strip()
    timeout_raw = env.get("SILOSAFE_MODEL_TIMEOUT", "20").strip()
    if not endpoint.endswith("/responses"):
        raise ModelProviderError(
            "FLWR_MODEL_API_ENDPOINT must be a full Open Responses /responses URL"
        )
    if not model:
        raise ModelProviderError("SILOSAFE_MODEL is required in model mode")
    try:
        timeout = float(timeout_raw)
    except ValueError as exc:
        raise ModelProviderError("SILOSAFE_MODEL_TIMEOUT must be numeric") from exc
    if timeout <= 0 or timeout > 25:
        raise ModelProviderError("SILOSAFE_MODEL_TIMEOUT must be between 0 and 25")
    return endpoint, api_key, model, timeout


def request_model_output(
    fixture: dict[str, Any],
    *,
    environment: Mapping[str, str] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> tuple[str, str]:
    """Call the node's provider and return text plus a non-secret model label."""
    endpoint, api_key, model, timeout = model_settings(environment)
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            response = client.post(
                endpoint,
                headers=headers,
                json=worker_request(fixture, model),
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise ModelProviderError("dataset-local model request failed") from exc
    if len(response.content) > MAX_RESPONSE_BYTES:
        raise ModelProviderError("dataset-local model response was too large")
    try:
        payload = response.json()
    except ValueError as exc:
        raise ModelProviderError("dataset-local model response was not JSON") from exc
    if not isinstance(payload, dict):
        raise ModelProviderError("dataset-local model response had the wrong shape")
    output = response_text(payload)
    if not output:
        raise ModelProviderError("dataset-local model response contained no text")
    env = os.environ if environment is None else environment
    public_label = env.get("SILOSAFE_MODEL_LABEL", model).strip() or model
    return output, public_label[:120]
