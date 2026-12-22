"""Contract tests for Dataset.parse_raw() on a recorded fixture (#914)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest

from kpubdata import Client
from kpubdata.exceptions import AuthError, ParseError

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "datago"


def _load(name: str) -> dict[str, object]:
    return cast(dict[str, object], json.loads((_FIXTURES / name).read_text(encoding="utf-8")))


class TestParseRawContract:
    """Dataset.parse_raw returns the same records as list() with no request."""

    def test_parse_raw_returns_a_record_batch_for_the_recorded_fixture(self) -> None:
        client = Client(provider_keys={"datago": "test-key"}, env_keys=False, cache=False)
        dataset = client.dataset("datago.hospital_info")
        raw = _load("hospital_info/default.raw.json")

        batch = dataset.parse_raw(raw)

        assert isinstance(batch.items, list)
        assert len(batch.items) == 10
        assert all(isinstance(item, dict) for item in batch.items)
        assert batch.total_count == 79854
        assert batch.raw == raw

    def test_parse_raw_raises_the_canonical_error_for_a_recorded_provider_error(self) -> None:
        client = Client(provider_keys={"datago": "test-key"}, env_keys=False, cache=False)
        dataset = client.dataset("datago.hospital_info")

        with pytest.raises(AuthError) as excinfo:
            dataset.parse_raw(_load("error_auth_30.json"))

        assert excinfo.value.code == "auth_error"
        assert excinfo.value.provider_code == "30"
        assert excinfo.value.dataset_id == "datago.hospital_info"

    def test_parse_raw_rejects_a_payload_that_is_not_an_envelope(self) -> None:
        client = Client(provider_keys={"datago": "test-key"}, env_keys=False, cache=False)
        dataset = client.dataset("datago.hospital_info")

        with pytest.raises(ParseError):
            dataset.parse_raw({"not": "an envelope"})
