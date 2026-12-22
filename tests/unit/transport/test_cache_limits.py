"""Disk-size limit and pruning tests for ``ResponseCache`` (#973)."""

from __future__ import annotations

import base64
import json
import time
from pathlib import Path
from typing import cast

import pytest

from kpubdata.transport.cache import DEFAULT_MAX_CACHE_BYTES, ResponseCache


def _write_raw(cache: ResponseCache, key: str, payload: object) -> Path:
    path = cache.base_dir / f"{key}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _entry(
    *, body: bytes = b"cached", created_at: float = 1_000.0, ttl: float = 60.0
) -> dict[str, object]:
    return {
        "created_at": created_at,
        "ttl_seconds": ttl,
        "body_b64": base64.b64encode(body).decode("ascii"),
    }


def _total_bytes(directory: Path) -> int:
    return sum(path.stat().st_size for path in directory.glob("*.json"))


def test_default_limit_is_positive_and_exposed(tmp_path: Path) -> None:
    cache = ResponseCache(base_dir=tmp_path)
    assert cache.max_bytes == DEFAULT_MAX_CACHE_BYTES
    assert cache.max_bytes > 0


@pytest.mark.parametrize("value", [-1, True, "10", 1.5])
def test_invalid_max_bytes_is_refused(tmp_path: Path, value: object) -> None:
    with pytest.raises(ValueError, match="max_bytes"):
        ResponseCache(base_dir=tmp_path, max_bytes=cast(int, value))


def test_write_prunes_expired_and_malformed_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = ResponseCache(base_dir=tmp_path)
    expired = _write_raw(cache, "expired", _entry(created_at=0.0, ttl=1.0))
    malformed = _write_raw(cache, "malformed", {"nothing": "useful"})
    monkeypatch.setattr("kpubdata.transport.cache.time.time", lambda: 1_000.0)

    cache.set("fresh", b"new", ttl_seconds=600)

    assert not expired.exists()
    assert not malformed.exists()
    assert cache.get("fresh") == (b"new", "")


def test_over_limit_evicts_oldest_entries_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Pin the clock so the JSON size of an entry cannot change between runs.
    monkeypatch.setattr("kpubdata.transport.cache.time.time", lambda: 2_000_000_000.0)
    writer = ResponseCache(base_dir=tmp_path)
    writer.set("old", b"old", ttl_seconds=600)
    old_path = tmp_path / "old.json"
    old_payload = json.loads(old_path.read_text(encoding="utf-8"))
    old_payload["created_at"] = 1.0
    old_path.write_text(json.dumps(old_payload), encoding="utf-8")
    probe = ResponseCache(base_dir=tmp_path / "probe")
    probe.set("new", b"new", ttl_seconds=600)
    new_size = (probe.base_dir / "new.json").stat().st_size
    old_size = old_path.stat().st_size
    # One entry fits, two do not.
    cache = ResponseCache(base_dir=tmp_path, max_bytes=max(old_size, new_size))

    cache.set("new", b"new", ttl_seconds=600)

    assert not old_path.exists()
    assert cache.get("new") == (b"new", "")


def test_entries_stay_within_limit_and_unrelated_files_survive(tmp_path: Path) -> None:
    cache = ResponseCache(base_dir=tmp_path, max_bytes=600)
    stray = tmp_path / "README.txt"
    stray.write_text("not a cache entry", encoding="utf-8")

    for index in range(20):
        cache.set(f"key-{index}", b"x" * 50, ttl_seconds=600)

    assert _total_bytes(tmp_path) <= 600
    assert stray.exists()
    assert cache.get("key-19") == (b"x" * 50, "")


def test_zero_limit_keeps_no_entries(tmp_path: Path) -> None:
    cache = ResponseCache(base_dir=tmp_path, max_bytes=0)
    cache.set("key", b"payload", ttl_seconds=600)
    assert cache.get("key") is None
    assert list(tmp_path.glob("*.json")) == []


def test_repeated_writes_stay_bounded(tmp_path: Path) -> None:
    cache = ResponseCache(base_dir=tmp_path, max_bytes=4096)
    started = time.monotonic()
    for index in range(200):
        cache.set(f"key-{index}", b"x" * 100, ttl_seconds=600)
    elapsed = time.monotonic() - started

    assert _total_bytes(tmp_path) <= 4096
    assert elapsed < 10.0
