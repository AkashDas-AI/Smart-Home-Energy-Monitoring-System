"""Broker-independent JSON serialization and deserialization for sensor measurements.

Reuses the Phase 2 measurement schema and ``validate_measurement()`` rules without
duplicating validation logic or introducing any MQTT/network dependency.

Unexpected-field policy:
    Both serialization and deserialization strictly reject keys not present in
    ``REQUIRED_FIELDS`` by raising ``SerializationError`` so schema drift is never
    silently forwarded or discarded.

Author: Akash Das
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import json
from typing import Any

from python_simulation.sensors.measurement_validator import (
    REQUIRED_FIELDS,
    ValidationLimits,
    validate_measurement,
)


class SerializationError(ValueError):
    """Raised when a measurement or JSON payload fails serialization rules."""


def _reject_json_constant(token: str) -> Any:
    raise SerializationError(f"non-standard JSON numeric constant rejected: {token}")


def _validate_and_order(
    measurement: Mapping[str, Any],
    limits: ValidationLimits | None = None,
    expected_source: str | None = None,
) -> dict[str, Any]:
    if not isinstance(measurement, Mapping):
        raise SerializationError("measurement must be a mapping")

    # Reject unexpected fields explicitly rather than silently dropping them.
    extra_keys = sorted(k for k in measurement.keys() if k not in REQUIRED_FIELDS)
    if extra_keys:
        raise SerializationError(
            f"unexpected measurement fields: {', '.join(str(k) for k in extra_keys)}"
        )

    # Copy into a plain dict so callers' input mappings are never mutated.
    candidate = dict(measurement)
    result = validate_measurement(
        candidate,
        limits=limits,
        expected_source=expected_source,
    )
    if not result.is_valid:
        raise SerializationError(
            f"invalid measurement: {'; '.join(result.errors)}"
        )

    return {key: candidate[key] for key in REQUIRED_FIELDS}


def serialize_measurement(
    measurement: Mapping[str, Any],
    limits: ValidationLimits | None = None,
    expected_source: str | None = None,
) -> str:
    """Validate and serialize one measurement mapping to a compact UTF-8 JSON string.

    Args:
        measurement: Standardized electrical measurement mapping.
        limits: Optional validation limits override.
        expected_source: Optional source identifier that must match ``source``.

    Returns:
        Deterministic JSON object string containing fields in canonical schema order.

    Raises:
        SerializationError: If the input is invalid, has unexpected keys, or contains
            non-finite numeric values.
    """
    ordered = _validate_and_order(
        measurement,
        limits=limits,
        expected_source=expected_source,
    )
    try:
        return json.dumps(
            ordered,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise SerializationError(f"failed to serialize measurement: {exc}") from exc


def serialize_measurements(
    measurements: Iterable[Mapping[str, Any]],
    limits: ValidationLimits | None = None,
    expected_source: str | None = None,
) -> str:
    """Validate and serialize multiple measurements as a JSON array preserving order.

    If any entry is invalid, ``SerializationError`` is raised and no partial JSON
    payload is returned.
    """
    ordered_batch: list[dict[str, Any]] = []
    for index, measurement in enumerate(measurements):
        try:
            ordered = _validate_and_order(
                measurement,
                limits=limits,
                expected_source=expected_source,
            )
        except SerializationError as exc:
            raise SerializationError(f"batch item {index} invalid: {exc}") from exc
        ordered_batch.append(ordered)

    try:
        return json.dumps(
            ordered_batch,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise SerializationError(f"failed to serialize measurement batch: {exc}") from exc


def deserialize_measurement(
    payload: str | bytes,
    limits: ValidationLimits | None = None,
    expected_source: str | None = None,
) -> dict[str, Any]:
    """Safely decode, parse, and validate a single JSON measurement object.

    Args:
        payload: JSON string or UTF-8 encoded bytes representing one measurement object.
        limits: Optional validation limits override.
        expected_source: Optional source identifier that must match ``source``.

    Returns:
        Validated measurement dictionary with keys in canonical schema order.

    Raises:
        SerializationError: On invalid UTF-8, malformed JSON, non-standard numeric
            constants (``NaN``/``Infinity``), non-object JSON, unexpected keys, or
            failed measurement validation.
    """
    if isinstance(payload, bytes):
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SerializationError(f"payload is not valid UTF-8: {exc}") from exc
    elif isinstance(payload, str):
        text = payload
    else:
        raise SerializationError("payload must be a JSON string or UTF-8 bytes")

    try:
        parsed = json.loads(text, parse_constant=_reject_json_constant)
    except SerializationError:
        raise
    except json.JSONDecodeError as exc:
        raise SerializationError(f"malformed JSON payload: {exc}") from exc

    if not isinstance(parsed, dict):
        raise SerializationError("JSON payload must decode to an object")

    return _validate_and_order(
        parsed,
        limits=limits,
        expected_source=expected_source,
    )
