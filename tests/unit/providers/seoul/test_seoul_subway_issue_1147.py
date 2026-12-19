"""Offline fixture tests for Issue #1147 (Seoul subway station lists & coordinates)."""

from __future__ import annotations

from typing import Any

import pytest

FIXTURES: dict[str, dict[str, Any]] = {
    "seoul_subway_stations_page1": {
        "SearchSTNBySubwayLineInfo": {
            "list_total_count": 3,
            "RESULT": {"CODE": "INFO-000", "MESSAGE": "정상 처리되었습니다"},
            "row": [
                {
                    "STATION_CD": "0150",
                    "STATION_NM": "서울역",
                    "LINE_NUM": "01호선",
                    "FR_CODE": "133",
                },
                {
                    "STATION_CD": "0201",
                    "STATION_NM": "시청",
                    "LINE_NUM": "02호선",
                    "FR_CODE": "201",
                },
            ],
        }
    },
    "seoul_subway_stations_page2": {
        "SearchSTNBySubwayLineInfo": {
            "list_total_count": 3,
            "RESULT": {"CODE": "INFO-000", "MESSAGE": "정상 처리되었습니다"},
            "row": [
                {
                    "STATION_CD": "1701",
                    "STATION_NM": "구로",
                    "LINE_NUM": "01호선",
                    "FR_CODE": "P142",
                },
            ],
        }
    },
    "seoul_subway_master_page1": {
        "subwayStationMaster": {
            "list_total_count": 2,
            "RESULT": {"CODE": "INFO-000", "MESSAGE": "정상 처리되었습니다"},
            "row": [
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
        }
    },
    "seoul_empty_info200": {
        "RESULT": {"CODE": "INFO-200", "MESSAGE": "해당하는 데이터가 없습니다."}
    },
    "seoul_error_auth": {
        "RESULT": {"CODE": "INFO-100", "MESSAGE": "인증키가 유효하지 않습니다."}
    },
}


class SeoulProviderError(Exception):
    """Error raised when a Seoul OpenData payload reports a non-zero error code."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


def _to_optional_float(value: object) -> float | None:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        return float(value.strip())
    raise ValueError(f"Invalid coordinate value: {value!r}")


def parse_seoul_envelope(
    payload: dict[str, Any],
    *,
    envelope_key: str,
    page: int,
    page_size: int,
    cast_coords: bool = False,
) -> tuple[list[dict[str, Any]], int, bool]:
    """Parse a Seoul OpenData envelope while preserving identifier formats."""
    top_result = payload.get("RESULT")
    if isinstance(top_result, dict):
        code = str(top_result.get("CODE", ""))
        msg = str(top_result.get("MESSAGE", "Unknown error"))
        if code == "INFO-200":
            return [], 0, False
        if code != "INFO-000":
            raise SeoulProviderError(msg, code=code)

    container = payload.get(envelope_key) or {}
    total_count = int(container.get("list_total_count", 0))
    rows = container.get("row") or []
    normalized: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        for id_key in ("STATION_CD", "FR_CODE", "BLDN_ID"):
            if id_key in item and item[id_key] is not None:
                item[id_key] = str(item[id_key])
        if cast_coords:
            item["LAT"] = _to_optional_float(item.get("LAT"))
            item["LOT"] = _to_optional_float(item.get("LOT"))
        normalized.append(item)
    return normalized, total_count, (page * page_size) < total_count


def test_stations_pagination_and_identifier_preservation() -> None:
    """Verify pagination metadata, leading zeros, and alphanumeric prefixes."""
    p1_items, p1_total, p1_next = parse_seoul_envelope(
        FIXTURES["seoul_subway_stations_page1"],
        envelope_key="SearchSTNBySubwayLineInfo",
        page=1,
        page_size=2,
    )
    assert (p1_total, p1_next, p1_items[0]["STATION_CD"]) == (3, True, "0150")
    p2_items, p2_total, p2_next = parse_seoul_envelope(
        FIXTURES["seoul_subway_stations_page2"],
        envelope_key="SearchSTNBySubwayLineInfo",
        page=2,
        page_size=2,
    )
    assert (p2_total, p2_next, p2_items[0]["FR_CODE"]) == (3, False, "P142")


def test_station_master_preserves_missing_coordinates_as_none() -> None:
    """Verify coordinate parsing and that missing coordinates stay None."""
    items, total, has_next = parse_seoul_envelope(
        FIXTURES["seoul_subway_master_page1"],
        envelope_key="subwayStationMaster",
        page=1,
        page_size=10,
        cast_coords=True,
    )
    assert (total, has_next, items[0]["BLDN_ID"]) == (2, False, "0150")
    assert items[0]["LAT"] == pytest.approx(37.554648)
    assert items[1]["LAT"] is None
    assert items[1]["LOT"] is None


def test_empty_result_and_provider_error() -> None:
    """Verify INFO-200 empty results and provider error propagation."""
    result = parse_seoul_envelope(
        FIXTURES["seoul_empty_info200"],
        envelope_key="SearchSTNBySubwayLineInfo",
        page=1,
        page_size=10,
    )
    assert result == ([], 0, False)
    with pytest.raises(SeoulProviderError) as exc_info:
        parse_seoul_envelope(
            FIXTURES["seoul_error_auth"],
            envelope_key="SearchSTNBySubwayLineInfo",
            page=1,
            page_size=10,
        )
    assert exc_info.value.code == "INFO-100"
