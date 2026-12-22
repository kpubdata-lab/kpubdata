"""The owner-approved plaintext HTTP exception for the Seoul Open Data Plaza (#1147)."""

from __future__ import annotations

from unittest.mock import patch

import httpx
import pytest

from kpubdata.exceptions import TransportError
from kpubdata.transport.http import (
    HttpTransport,
    _is_approved_plaintext_origin,
    _require_https_credentials,
    _sending,
)

_CANARY = "canary-seoul-path-key"
_SEOUL_URL = f"http://openapi.seoul.go.kr:8088/{_CANARY}/json/SearchSTNBySubwayLineInfo/1/100"
_SEND = "kpubdata.transport.http.httpx.Client.send"


def test_seoul_plaintext_origin_is_allowed_for_seoul_only() -> None:
    assert _is_approved_plaintext_origin("seoul", _SEOUL_URL) is True
    assert (
        _is_approved_plaintext_origin("seoul", _SEOUL_URL.replace("http://", "https://")) is False
    )
    assert _is_approved_plaintext_origin("datago", _SEOUL_URL) is False
    assert _is_approved_plaintext_origin(None, _SEOUL_URL) is False


@pytest.mark.parametrize(
    "url",
    [
        f"http://openapi.seoul.go.kr/{_CANARY}/json/SearchSTNBySubwayLineInfo/1/100",
        f"http://openapi.seoul.go.kr:8080/{_CANARY}/json/SearchSTNBySubwayLineInfo/1/100",
        f"http://evil.example:8088/{_CANARY}/json/SearchSTNBySubwayLineInfo/1/100",
        f"http://user:pass@openapi.seoul.go.kr:8088/{_CANARY}/json/SearchSTNBySubwayLineInfo/1/100",
    ],
)
def test_other_plaintext_origins_stay_refused(url: str) -> None:
    assert _is_approved_plaintext_origin("seoul", url) is False


def test_transport_allows_the_approved_seoul_origin() -> None:
    response = httpx.Response(200, json={"ok": True}, request=httpx.Request("GET", _SEOUL_URL))
    with HttpTransport() as transport, patch(_SEND, return_value=response) as send:
        result = transport.request(
            "GET",
            _SEOUL_URL,
            provider="seoul",
            dataset_id="seoul.subway_stations_by_line",
            secret_values=(_CANARY,),
        )
    assert result.status_code == 200
    send.assert_called_once()


def test_transport_refuses_the_same_url_for_another_provider() -> None:
    with HttpTransport() as transport, pytest.raises(TransportError, match="require HTTPS") as exc:
        transport.request(
            "GET",
            _SEOUL_URL,
            provider="datago",
            dataset_id="datago.apt_trade",
            secret_values=(_CANARY,),
        )
    assert _CANARY not in str(exc.value)


def test_prepared_request_hook_allows_seoul_and_refuses_other_providers() -> None:
    request = httpx.Request("GET", _SEOUL_URL)
    with _sending((_CANARY,), provider="seoul", dataset_id="seoul.subway_stations_by_line"):
        _require_https_credentials(request)
    with (
        _sending((_CANARY,), provider="datago", dataset_id="datago.apt_trade"),
        pytest.raises(TransportError, match="require HTTPS"),
    ):
        _require_https_credentials(request)
