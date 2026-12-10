"""Shared titles for the live-probe and smoke issue reporters (not public API)."""

from __future__ import annotations

import re

_ACTIONS = {
    "SCHEMA_CHANGED": "investigate API response schema change",
    "PARAMETER_CHANGED": "investigate API parameter change",
    "ENDPOINT_CHANGED": "investigate API endpoint change",
    "RATE_LIMIT": "investigate API rate limiting",
    "SERVICE_DOWN": "investigate API service availability",
    "UNKNOWN": "investigate repeated live API failures",
    "AUTH": "investigate API authentication failure",
    "APPLICATION_REQUIRED": "verify API access application requirement",
    "NO_DATA": "investigate missing API data",
    "RETIRED": "verify API retirement",
}
_SMOKE_ACTION = "investigate repeated live API failures"
_ACTION_VALUES = frozenset(_ACTIONS.values()) | {_SMOKE_ACTION}
_DATASET_ID = re.compile(r"[a-zA-Z0-9_-]+\.[a-zA-Z0-9_.-]+")


def live_api_issue_title(dataset: str, classification: str = "UNKNOWN") -> str:
    """Use an actionable English title; keep status and classification in the body."""
    return f"fix({dataset}): {_ACTIONS.get(classification, _SMOKE_ACTION)}"


def drift_title_dataset(title: str) -> str | None:
    """Recognize historical and current reporter titles, matching the whole dataset ID."""
    if title.startswith("[drift] "):
        dataset, separator, _ = title.removeprefix("[drift] ").partition(":")
        dataset = dataset.strip()
    elif title.startswith("fix("):
        dataset, separator, action = title.removeprefix("fix(").partition("): ")
        if action not in _ACTION_VALUES:
            return None
    else:
        return None
    return dataset if separator and _DATASET_ID.fullmatch(dataset) else None
