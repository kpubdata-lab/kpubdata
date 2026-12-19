"""Tests for the explicit cache environment variable names and legacy aliases (#988).

``KPUBDATA_CACHE_ENABLED`` and ``KPUBDATA_CACHE_TTL_SECONDS`` are the preferred
names. ``KPUBDATA_CACHE`` and ``KPUBDATA_CACHE_TTL`` remain supported for
existing setups; conflicting values are refused instead of silently ignored.
"""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest

from kpubdata.client import Client
from kpubdata.exceptions import ConfigError
from kpubdata.transport.cache import ResponseCache
from kpubdata.transport.http import TransportConfig

_CACHE_ENV_NAMES = (
    "KPUBDATA_CACHE",
    "KPUBDATA_CACHE_ENABLED",
    "KPUBDATA_CACHE_TTL",
    "KPUBDATA_CACHE_TTL_SECONDS",
    "KPUBDATA_CACHE_DIR",
)


@pytest.fixture(autouse=True)
def _clear_cache_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the host environment from affecting cache-setting tests."""
    for name in _CACHE_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def _transport_config(client: Client) -> TransportConfig:
    """Return the transport configuration built by the client."""
    return cast(TransportConfig, client.__dict__["_transport_config"])


def test_new_names_enable_cache_and_set_ttl(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_ENABLED", "1")
    monkeypatch.setenv("KPUBDATA_CACHE_TTL_SECONDS", "42")
    monkeypatch.setenv("KPUBDATA_CACHE_DIR", str(tmp_path))

    config = _transport_config(Client.from_env())

    assert isinstance(config.cache, ResponseCache)
    assert config.cache.base_dir == tmp_path
    assert config.cache_ttl_seconds == 42


def test_legacy_names_still_enable_cache_and_set_ttl(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE", "1")
    monkeypatch.setenv("KPUBDATA_CACHE_TTL", "12")
    monkeypatch.setenv("KPUBDATA_CACHE_DIR", str(tmp_path))

    config = _transport_config(Client.from_env())

    assert isinstance(config.cache, ResponseCache)
    assert config.cache.base_dir == tmp_path
    assert config.cache_ttl_seconds == 12


def test_new_cache_switch_only_accepts_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_ENABLED", "true")

    assert _transport_config(Client.from_env()).cache is None


def test_both_enabled_names_with_the_same_value_are_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_ENABLED", "1")
    monkeypatch.setenv("KPUBDATA_CACHE", "1")

    assert isinstance(_transport_config(Client.from_env()).cache, ResponseCache)


def test_disagreeing_enabled_names_raise_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_ENABLED", "1")
    monkeypatch.setenv("KPUBDATA_CACHE", "0")

    with pytest.raises(ConfigError) as exc_info:
        Client.from_env()

    message = str(exc_info.value)
    assert "KPUBDATA_CACHE_ENABLED" in message
    assert "KPUBDATA_CACHE" in message
    assert "disagree" in message


def test_both_ttl_names_with_the_same_value_are_accepted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_TTL_SECONDS", "42")
    monkeypatch.setenv("KPUBDATA_CACHE_TTL", "42")

    assert _transport_config(Client.from_env()).cache_ttl_seconds == 42


def test_disagreeing_ttl_names_raise_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_TTL_SECONDS", "42")
    monkeypatch.setenv("KPUBDATA_CACHE_TTL", "12")

    with pytest.raises(ConfigError) as exc_info:
        Client.from_env()

    message = str(exc_info.value)
    assert "KPUBDATA_CACHE_TTL_SECONDS" in message
    assert "KPUBDATA_CACHE_TTL" in message
    assert "disagree" in message


def test_empty_new_names_fall_back_to_legacy_names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_ENABLED", "")
    monkeypatch.setenv("KPUBDATA_CACHE", "1")
    monkeypatch.setenv("KPUBDATA_CACHE_TTL_SECONDS", "")
    monkeypatch.setenv("KPUBDATA_CACHE_TTL", "12")

    config = _transport_config(Client.from_env())

    assert isinstance(config.cache, ResponseCache)
    assert config.cache_ttl_seconds == 12


def test_invalid_new_ttl_names_the_new_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_TTL_SECONDS", "abc")

    with pytest.raises(ConfigError) as exc_info:
        Client.from_env()

    error = exc_info.value
    assert "KPUBDATA_CACHE_TTL_SECONDS" in str(error)
    assert "integer" in str(error)
    assert isinstance(error.__cause__, ValueError)


def test_negative_new_ttl_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_TTL_SECONDS", "-1")

    with pytest.raises(ConfigError, match="KPUBDATA_CACHE_TTL_SECONDS"):
        Client.from_env()


def test_explicit_values_win_over_conflicting_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("KPUBDATA_CACHE_ENABLED", "1")
    monkeypatch.setenv("KPUBDATA_CACHE", "0")
    monkeypatch.setenv("KPUBDATA_CACHE_TTL_SECONDS", "42")
    monkeypatch.setenv("KPUBDATA_CACHE_TTL", "12")

    config = _transport_config(Client.from_env(cache=False, cache_ttl_seconds=30))

    assert config.cache is None
    assert config.cache_ttl_seconds == 30
