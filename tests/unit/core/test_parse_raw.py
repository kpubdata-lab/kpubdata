"""Dataset.parse_raw() builds a RecordBatch from a saved payload with no request (#914)."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping
from pathlib import Path
from typing import cast

import pytest

from kpubdata import Client
from kpubdata.core.dataset import Dataset
from kpubdata.core.executor import SpecDatasetAdapter
from kpubdata.core.models import DatasetRef, Query, RecordBatch, SchemaDescriptor
from kpubdata.core.representation import Representation
from kpubdata.core.spec import load_spec_file
from kpubdata.exceptions import (
    AuthError,
    ParseError,
    ProviderResponseError,
    RateLimitError,
    UnsupportedCapabilityError,
)
from tests.unit.core.test_executor import (
    FakeResponse,
    FakeTransport,
    _make_executor,
    _ref,
)

SPECS_DIR = Path(__file__).resolve().parents[3] / "src" / "kpubdata" / "specs"
FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures"


def _load_json(*parts: str) -> dict[str, object]:
    path = FIXTURES_DIR.joinpath(*parts)
    return cast(dict[str, object], json.loads(path.read_text(encoding="utf-8")))


def _envelope(code: str, message: str = "ERROR") -> dict[str, object]:
    return {
        "response": {
            "header": {"resultCode": code, "resultMsg": message},
            "body": {"items": {"item": []}, "totalCount": 0},
        }
    }


@pytest.fixture()
def hospital_dataset() -> Dataset:
    client = Client(provider_keys={"datago": "test-key"}, env_keys=False, cache=False)
    return client.dataset("datago.hospital_info")


def test_parse_raw_returns_the_expected_items_and_total_count(
    hospital_dataset: Dataset,
) -> None:
    payload = _load_json("datago", "hospital_info", "default.raw.json")
    expected = _load_json("datago", "hospital_info", "default.expected.json")

    batch = hospital_dataset.parse_raw(payload)

    assert isinstance(batch, RecordBatch)
    assert len(batch.items) == len(cast(list[object], expected["items"]))
    assert (
        batch.items[0]["XPos"]
        == cast(dict[str, object], cast(list[object], expected["items"])[0])["XPos"]
    )
    assert batch.total_count == expected["total_count"]
    assert batch.dataset.id == hospital_dataset.id
    assert batch.raw == payload
    assert batch.next_page is None
    assert batch.meta == {}


def test_parse_raw_makes_no_request_and_needs_no_key() -> None:
    client = Client(env_keys=False, cache=False)
    dataset = client.dataset("datago.hospital_info")
    payload = _load_json("datago", "hospital_info", "default.raw.json")

    batch = dataset.parse_raw(payload)

    assert len(batch.items) == 10


def test_parse_raw_does_not_mutate_the_payload(hospital_dataset: Dataset) -> None:
    payload = _load_json("datago", "hospital_info", "default.raw.json")
    before = copy.deepcopy(payload)

    hospital_dataset.parse_raw(payload)

    assert payload == before


def test_parse_raw_matches_list_for_the_same_payload() -> None:
    spec = load_spec_file(SPECS_DIR / "datago" / "hospital_info.yaml")
    raw = (FIXTURES_DIR / "datago" / "hospital_info" / "default.raw.json").read_bytes()
    transport = FakeTransport([FakeResponse(raw)])
    adapter = SpecDatasetAdapter("datago", [spec], _make_executor(transport))

    listed = adapter.query_records(_ref(spec), Query(page=1, page_size=10))
    parsed = adapter.parse_raw(_ref(spec), cast(dict[str, object], json.loads(raw.decode("utf-8"))))

    assert parsed.items == listed.items
    assert parsed.total_count == listed.total_count
    assert parsed.validation == listed.validation
    assert len(transport.calls) == 1


def test_parse_raw_maps_provider_error_codes_like_list(hospital_dataset: Dataset) -> None:
    with pytest.raises(AuthError) as auth:
        hospital_dataset.parse_raw(_envelope("30", "SERVICE_KEY_IS_NOT_REGISTERED_ERROR"))
    assert auth.value.provider_code == "30"

    with pytest.raises(RateLimitError) as limited:
        hospital_dataset.parse_raw(
            _envelope("22", "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR")
        )
    assert limited.value.provider_code == "22"

    with pytest.raises(ProviderResponseError) as other:
        hospital_dataset.parse_raw(_envelope("99", "UNKNOWN_ERROR"))
    assert other.value.provider_code == "99"


def test_parse_raw_maps_a_gateway_rejection(hospital_dataset: Dataset) -> None:
    payload: dict[str, object] = {
        "OpenAPI_ServiceResponse": {
            "cmmMsgHeader": {
                "returnReasonCode": "30",
                "returnAuthMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR",
            }
        }
    }

    with pytest.raises(AuthError) as excinfo:
        hospital_dataset.parse_raw(payload)

    assert excinfo.value.provider_code == "30"


def test_parse_raw_returns_an_empty_batch_for_no_data(hospital_dataset: Dataset) -> None:
    payload: dict[str, object] = {
        "response": {
            "header": {"resultCode": "03", "resultMsg": "NODATA_ERROR"},
            "body": {"totalCount": 0},
        }
    }

    batch = hospital_dataset.parse_raw(payload)

    assert batch.items == []
    assert batch.total_count == 0


def test_parse_raw_rejects_a_non_mapping_payload(hospital_dataset: Dataset) -> None:
    payload = cast("Mapping[str, object]", ["not", "a", "mapping"])

    with pytest.raises(ParseError) as excinfo:
        hospital_dataset.parse_raw(payload)

    assert excinfo.value.provider_code is None


def test_parse_raw_rejects_a_payload_without_the_declared_envelope(
    hospital_dataset: Dataset,
) -> None:
    with pytest.raises(ParseError) as excinfo:
        hospital_dataset.parse_raw({"unexpected": "shape"})

    assert excinfo.value.code == "parse_error"
    assert excinfo.value.provider == "datago"
    assert excinfo.value.dataset_id == "datago.hospital_info"


def test_parse_raw_rejects_a_catalogue_only_dataset() -> None:
    client = Client(provider_keys={"datago": "test-key"}, env_keys=False, cache=False)
    dataset = client.dataset("datago.generic")

    with pytest.raises(UnsupportedCapabilityError) as excinfo:
        dataset.parse_raw({})

    assert excinfo.value.code == "unsupported_capability"
    assert excinfo.value.operation == "parse_raw"


class _BareAdapter:
    """Adapter without parse_raw, to check the Dataset capability guard."""

    name = "bare"
    requires_api_key = False

    def list_datasets(self) -> list[DatasetRef]:
        return []

    def search_datasets(self, text: str) -> list[DatasetRef]:
        _ = text
        return []

    def get_dataset(self, dataset_key: str) -> DatasetRef:
        _ = dataset_key
        ref = DatasetRef(
            id="bare.test",
            provider="bare",
            dataset_key="test",
            name="Test",
            representation=Representation.API_JSON,
        )
        return ref

    def query_records(self, dataset: DatasetRef, query: Query) -> RecordBatch:
        _ = dataset, query
        raise AssertionError("not called")

    def get_schema(self, dataset: DatasetRef) -> SchemaDescriptor | None:
        _ = dataset
        return None

    def call_raw(self, dataset: DatasetRef, operation: str, params: dict[str, object]) -> object:
        _ = dataset, operation, params
        raise AssertionError("not called")


def test_dataset_parse_raw_rejects_an_adapter_without_it() -> None:
    adapter = _BareAdapter()
    dataset = Dataset(adapter.get_dataset("test"), adapter)

    with pytest.raises(UnsupportedCapabilityError):
        dataset.parse_raw({})
