"""Spec-driven tests for Issue #1147 (Seoul subway stations and station coordinates)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kpubdata.config import KPubDataConfig
from kpubdata.core.executor import SpecExecutor, build_spec_dataset_ref
from kpubdata.core.models import Query
from kpubdata.core.spec import SpecDefinition, load_spec_file
from kpubdata.exceptions import AuthError, InvalidRequestError, ProviderResponseError

SPECS_DIR = Path(__file__).resolve().parents[4] / "src" / "kpubdata" / "specs"


class FakeResponse:
    """Minimal response interface used by the spec executor."""

    def __init__(self, content: bytes, content_type: str = "application/json") -> None:
        self.content = content
        self.headers = {"content-type": content_type}


class FakeTransport:
    """Capture requests and return prepared responses."""

    def __init__(self, responses: list[FakeResponse]) -> None:
        self.calls: list[dict[str, object]] = []
        self._responses = list(responses)

    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        content: bytes | None = None,
        json_body: object = None,
        dataset_id: str | None = None,
        provider: str | None = None,
        secret_values: tuple[str, ...] = (),
    ) -> FakeResponse:
        self.calls.append(
            {
                "method": method,
                "url": url,
                "params": dict(params or {}),
                "dataset_id": dataset_id,
                "provider": provider,
                "secret_values": secret_values,
            }
        )
        if not self._responses:
            raise AssertionError("No prepared response")
        return self._responses.pop(0)


class FakeConfig(KPubDataConfig):
    """Config with a fixed provider key."""

    def get_provider_key(self, provider: str) -> str | None:
        return f"test-key-{provider}"

    def require_provider_key(self, provider: str) -> str:
        return f"test-key-{provider}"


def _spec(dataset_key: str) -> SpecDefinition:
    return load_spec_file(SPECS_DIR / "seoul" / f"{dataset_key}.yaml")


def _payload(
    operation: str,
    rows: list[dict[str, object]] | None,
    total: int,
    code: str = "INFO-000",
    message: str = "정상 처리되었습니다.",
) -> FakeResponse:
    body: dict[str, object] = {
        "list_total_count": total,
        "RESULT": {"CODE": code, "MESSAGE": message},
    }
    if rows is not None:
        body["row"] = rows
    payload = {operation: body}
    return FakeResponse(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def _executor(transport: FakeTransport) -> SpecExecutor:
    return SpecExecutor(transport, FakeConfig())


def test_stations_request_preserves_identifiers_and_pagination() -> None:
    """The URL uses the index range and codes keep leading zeros and prefixes."""
    spec = _spec("subway_stations_by_line")
    transport = FakeTransport(
        [
            _payload(
                "SearchSTNBySubwayLineInfo",
                [
                    {
                        "STATION_CD": "0150",
                        "STATION_NM": "서울역",
                        "LINE_NUM": "01호선",
                        "FR_CODE": "P142",
                    }
                ],
                total=250,
            )
        ]
    )
    batch = _executor(transport).query(
        spec, build_spec_dataset_ref(spec), Query(page=1, page_size=100)
    )

    call = transport.calls[0]
    assert call["url"] == (
        "http://openapi.seoul.go.kr:8088/test-key-seoul/json/SearchSTNBySubwayLineInfo/1/100"
    )
    assert call["provider"] == "seoul"
    assert call["params"] == {}
    assert call["secret_values"] == ("test-key-seoul",)
    assert batch.items[0]["STATION_CD"] == "0150"
    assert batch.items[0]["FR_CODE"] == "P142"
    assert batch.total_count == 250
    assert batch.next_page == 2


def test_index_range_moves_the_start_and_end_columns() -> None:
    """A later page sends its own start and end index in the URL path."""
    spec = _spec("subway_stations_by_line")
    transport = FakeTransport([_payload("SearchSTNBySubwayLineInfo", [], total=250)])
    _executor(transport).query(spec, build_spec_dataset_ref(spec), Query(page=3, page_size=100))
    assert transport.calls[0]["url"].endswith("/SearchSTNBySubwayLineInfo/201/300")


def test_station_master_casts_coordinates_and_keeps_missing_as_none() -> None:
    """Numeric coordinates cast to float; blank or null coordinates stay None."""
    spec = _spec("subway_station_master")
    transport = FakeTransport(
        [
            _payload(
                "subwayStationMaster",
                [
                    {
                        "BLDN_ID": "0150",
                        "BLDN_NM": "서울역",
                        "ROUTE": "1호선",
                        "LAT": "37.554648",
                        "LOT": "126.972559",
                    },
                    {
                        "BLDN_ID": "0999",
                        "BLDN_NM": "미개통역샘플",
                        "ROUTE": "9호선",
                        "LAT": "",
                        "LOT": None,
                    },
                ],
                total=2,
            )
        ]
    )
    batch = _executor(transport).query(
        spec, build_spec_dataset_ref(spec), Query(page=1, page_size=100)
    )

    assert batch.total_count == 2
    assert batch.next_page is None
    assert batch.items[0]["BLDN_ID"] == "0150"
    assert batch.items[0]["LAT"] == pytest.approx(37.554648)
    assert batch.items[0]["LOT"] == pytest.approx(126.972559)
    assert batch.items[1]["LAT"] is None
    assert batch.items[1]["LOT"] is None


def test_info_200_returns_an_empty_page() -> None:
    """INFO-200 is an empty result, not a failure."""
    spec = _spec("subway_stations_by_line")
    transport = FakeTransport(
        [_payload("SearchSTNBySubwayLineInfo", [], 0, code="INFO-200", message="데이터 없음")]
    )
    batch = _executor(transport).query(
        spec, build_spec_dataset_ref(spec), Query(page=1, page_size=100)
    )
    assert batch.items == []
    assert batch.total_count == 0
    assert batch.next_page is None


@pytest.mark.parametrize(
    ("code", "error_type"),
    [
        ("INFO-100", AuthError),
        ("INFO-300", AuthError),
        ("INFO-400", InvalidRequestError),
        ("ERROR-300", InvalidRequestError),
        ("ERROR-500", ProviderResponseError),
    ],
)
def test_seoul_error_codes_map_to_canonical_errors(code: str, error_type: type[Exception]) -> None:
    """Seoul envelope codes raise the same canonical errors as the adapter."""
    spec = _spec("subway_stations_by_line")
    transport = FakeTransport(
        [_payload("SearchSTNBySubwayLineInfo", [], 0, code=code, message="서울 오류")]
    )
    with pytest.raises(error_type) as exc_info:
        _executor(transport).query(spec, build_spec_dataset_ref(spec), Query(page=1, page_size=100))
    assert getattr(exc_info.value, "provider_code", None) == code
    assert "서울 오류" in str(exc_info.value)


def test_fetch_omits_the_path_segment_key_from_recorded_params() -> None:
    """Recording metadata must not carry the path-segment credential as a query param."""
    spec = _spec("subway_stations_by_line")
    transport = FakeTransport([_payload("SearchSTNBySubwayLineInfo", [], 0)])
    params, _payload_out = _executor(transport).fetch(spec, Query(page=1, page_size=100))
    assert params == {}
    assert "test-key-seoul" in str(transport.calls[0]["url"])
