"""Public serialization and export decisions (#841)."""

from __future__ import annotations

import warnings

import pytest

import kpubdata
from kpubdata.config import KPubDataConfig
from kpubdata.core.models import FieldIssue, ValidationReport
from kpubdata.transport.cache import ResponseCache


def test_validation_report_is_importable_from_its_model_module() -> None:
    report = ValidationReport(
        issues=(
            FieldIssue(
                field="value",
                kind="uncastable",
                declared_type="integer",
                failed_count=1,
                sample_values=("x",),
                non_null_count=1,
                null_count=0,
            ),
        )
    )

    assert "ValidationReport" not in kpubdata.__all__
    assert "FieldIssue" not in kpubdata.__all__
    assert report.ok is False
    assert report.to_dict() == {
        "ok": False,
        "issues": [
            {
                "field": "value",
                "kind": "uncastable",
                "declared_type": "integer",
                "failed_count": 1,
                "sample_values": ["x"],
                "non_null_count": 1,
                "null_count": 0,
            }
        ],
    }


def test_response_cache_is_importable_from_the_transport_module(tmp_path) -> None:
    cache = ResponseCache(base_dir=tmp_path, max_bytes=10)

    assert cache.base_dir == tmp_path
    assert cache.max_bytes == 10
    assert "ResponseCache" not in kpubdata.__all__


def test_config_extra_warns_and_stays_usable() -> None:
    with pytest.warns(DeprecationWarning, match="extra"):
        config = KPubDataConfig(extra={"unused": True})

    assert config.extra == {"unused": True}


def test_config_extra_empty_does_not_warn() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        KPubDataConfig()

    assert [item for item in caught if issubclass(item.category, DeprecationWarning)] == []
