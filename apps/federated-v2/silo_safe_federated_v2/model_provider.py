"""Bounded Open Responses client used inside one V2 ClientApp."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

import httpx

from .extract import response_text, worker_request

MAX_RESPONSE_BYTES = 1_000_000


class ModelProviderError(RuntimeError):
    pass


def model_settings(
    environment: Mapping[str, str] | None = None,
) -> tuple[str, str, str, str, float]:
    env = os.environ if environment is None else environment
    endpoint = env.get("FLWR_MODEL_API_ENDPOINT", "").strip()
    api_key = env.get("FLWR_MODEL_API_KEY", "").strip()
    key_file = env.get("FLWR_MODEL_API_KEY_FILE", "").strip()
    if key_file:
        try:
            path = Path(key_file)
            if path.stat().st_size > 4096:
                raise ModelProviderError("model API key file was too large")
            api_key = path.read_text("utf-8").strip()
        except OSError as exc:
            raise ModelProviderError("model API key file was unavailable") from exc
    model = env.get("SILOSAFE_MODEL", "").strip()
    label = env.get("SILOSAFE_MODEL_LABEL", model).strip()[:120]
    timeout_raw = env.get("SILOSAFE_MODEL_TIMEOUT", "20").strip()
    if not endpoint.endswith("/responses"):
        raise ModelProviderError("endpoint must be a full Open Responses /responses URL")
    if not model or not label:
        raise ModelProviderError("model and public model label are required")
    try:
        timeout = float(timeout_raw)
    except ValueError as exc:
        raise ModelProviderError("model timeout must be numeric") from exc
    if timeout <= 0 or timeout > 25:
        raise ModelProviderError("model timeout must be between 0 and 25 seconds")
    return endpoint, api_key, model, label, timeout


def request_model_output(
    fixture: dict[str, Any],
    *,
    environment: Mapping[str, str] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> tuple[str, str]:
    endpoint, api_key, model, label, timeout = model_settings(environment)
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            response = client.post(
                endpoint, headers=headers, json=worker_request(fixture, model)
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
    return output, label
