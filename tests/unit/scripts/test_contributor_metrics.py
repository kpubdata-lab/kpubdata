"""Check SDK author cohorts without GitHub credentials or network access."""

from __future__ import annotations

import json
import subprocess
from datetime import date
from pathlib import Path

import pytest

from scripts import contributor_metrics as metrics

JAN = "2026-01-03T03:00:00Z"


def pr(
    number: int, author: int, merged: str | None = JAN, *, login: str = "", kind: str = "User"
) -> dict[str, object]:
    return {
        "number": number,
        "merged_at": merged,
        "user": {"id": author, "login": login or f"sample-{author}", "type": kind},
    }


def test_distinguish_first_returned_retained_and_additional_prs() -> None:
    rows = [
        pr(1, 1, "2025-11-20T00:00:00Z"),
        pr(2, 2, "2025-12-31T14:59:59Z", login="old-handle"),
        pr(3, 2, "2025-12-30T00:00:00Z"),
        pr(4, 3, "2025-12-05T00:00:00Z"),
        pr(5, 4, "2025-12-04T09:00:00+09:00"),
        pr(6, 2, "2025-12-31T15:00:00Z", login="renamed"),
        pr(7, 1),
        pr(8, 5),
        pr(9, 5, "2026-01-31T14:59:59Z"),
        pr(10, 3, "2026-01-31T15:00:00Z"),
        pr(11, 4, None),
    ]
    merges, excluded = metrics.history([rows[::-1], [rows[7]]], [])
    result = metrics.report(date(2026, 1, 1), merges, excluded)
    assert result == {
        "repository": "kpubdata-lab/kpubdata",
        "month": "2026-01",
        "timezone": "KST",
        "merged_prs": 4,
        "excluded_prs": 0,
        "unknown_author_prs": 0,
        "external_prs": 4,
        "external_authors": 3,
        "new_authors": 1,
        "returning_authors": 2,
        "additional_prs": 1,
        "previous_month_authors": 3,
        "retained_authors": 1,
        "retention_pct": 33.33,
    }


def test_local_replay_skips_unknown_bot_and_internal_accounts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(metrics, "_github_pages", lambda: pytest.fail("Unexpected network call"))
    rows = [
        pr(1, 1, login="YeongSeon"),
        pr(2, 2, kind="Bot"),
        pr(3, 3, login="example[bot]"),
        pr(4, 4, login="Operator"),
        pr(5, 5, login="AUTOMATION"),
        {**pr(6, 6), "user": None},
        pr(7, 7, login="ghost"),
        {**pr(8, 8), "user": {}},
        {**pr(9, 9), "title": "AI-assisted", "body": "private-canary"},
    ]
    path = tmp_path / "history.json"
    path.write_text(json.dumps(rows), encoding="utf-8")
    assert (
        metrics.main(
            [
                "--input",
                str(path),
                "--month",
                "2026-01",
                "--month",
                "2026-02",
                "--exclude-login",
                "operator",
                "--exclude-login",
                "automation",
            ]
        )
        == 0
    )
    output = capsys.readouterr()
    assert not output.err
    assert "private-canary" not in output.out and "sample-" not in output.out
    jan, feb = map(json.loads, output.out.splitlines())
    assert jan["merged_prs"] == 9
    assert jan["excluded_prs"] == 5
    assert jan["unknown_author_prs"] == 3
    assert jan["external_authors"] == jan["new_authors"] == jan["external_prs"] == 1
    assert jan["retention_pct"] is None
    assert feb["external_prs"] == feb["retained_authors"] == feb["retention_pct"] == 0
    assert feb["previous_month_authors"] == 1


def test_paginated_history_is_not_a_capped_search(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = [pr(n, 1, "2025-12-01T00:00:00Z") for n in range(1, 1001)] + [pr(1001, 1)]
    calls = []

    def run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        assert cmd[:3] == ["gh", "api", "--paginate"]
        assert cmd[3].startswith("repos/kpubdata-lab/kpubdata/pulls?state=closed")
        pages = (json.dumps(rows[n : n + 100]) for n in range(0, len(rows), 100))
        return subprocess.CompletedProcess(cmd, 0, "\n".join(pages), "")

    monkeypatch.setattr(subprocess, "run", run)
    assert metrics.main(["--month", "2025-12", "--month", "2026-01"]) == 0
    assert len(calls) == 1
    dec, jan = map(json.loads, capsys.readouterr().out.splitlines())
    assert dec["external_prs"] == 1000
    assert jan["external_prs"] == jan["retained_authors"] == 1
    assert jan["retention_pct"] == 100


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "bad-json",
        "{}",
        "[{}]",
        '[{"number": true, "merged_at": null}]',
        json.dumps([pr(1, 1, "2026-01-10T15:00:00")]),
        json.dumps([pr(1, 1), pr(1, 2)]),
        json.dumps([pr(1, 1)]) + "\nprivate-canary",
    ],
)
def test_invalid_page_never_means_no_contributors(
    payload: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    result = subprocess.CompletedProcess(["gh"], 0, payload)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: result)
    assert metrics.main(["--month", "2026-01"]) == 1
    output = capsys.readouterr()
    assert not output.out and output.err and "private-canary" not in output.err


def test_github_failure_does_not_print_partial_data_or_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        assert kwargs.get("check") and kwargs.get("capture_output")
        raise subprocess.CalledProcessError(1, "gh", output="[{}]", stderr="private-canary")

    monkeypatch.setattr(subprocess, "run", fail)
    assert metrics.main(["--month", "2026-01"]) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert output.err and "private-canary" not in output.err


@pytest.mark.parametrize("month", ["2026-1", "2026-13", "2026-02-04"])
def test_bad_month_rejected_before_reading_history(month: str) -> None:
    with pytest.raises(SystemExit) as error:
        metrics.main(["--month", month])
    assert error.value.code == 2
