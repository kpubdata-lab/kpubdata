"""Report monthly external PR authors for the SDK without publishing account data (#1190)."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

KST = timezone(timedelta(hours=9))
REPO = "kpubdata-lab/kpubdata"


class Merge(NamedTuple):
    month: str
    author: int | None


def _github_pages() -> list[object]:
    # One compact array per page, without PR text or links. Avoid the search API's result cap.
    result = subprocess.run(
        [
            "gh",
            "api",
            "--paginate",
            f"repos/{REPO}/pulls?state=closed&sort=created&direction=asc&per_page=100",
            "--jq",
            "map({number, merged_at, user: (.user | if . then {id,login,type} else null end)})"
            " | @json",
        ],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    if not result.stdout.strip():
        raise ValueError("Empty GitHub response")
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def _positive_id(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError("Invalid ID")
    return value


def _author(user: object, logins: set[str]) -> tuple[int | None, bool]:
    if user is None:
        return None, False
    if not isinstance(user, dict):
        raise ValueError("Invalid author")
    login = user.get("login")
    kind = user.get("type")
    if not isinstance(login, str) or not login or login.casefold() == "ghost":
        return None, False
    if kind not in ("User", "Bot") or user.get("id") is None:
        return None, False
    name = login.casefold()
    excluded = kind == "Bot" or name.endswith("[bot]") or name in logins
    return _positive_id(user["id"]), excluded


def history(pages: list[object], exclusions: list[str]) -> tuple[list[Merge], set[int]]:
    """Read the entire history before counting so aliases and out-of-order pages are safe."""
    logins = {"yeongseon", *(name.strip().casefold() for name in exclusions)}
    excluded: set[int] = set()
    merged: dict[int, Merge] = {}
    for page in pages:
        if not isinstance(page, list):
            raise ValueError("Expected a list of PRs")
        for item in page:
            if not isinstance(item, dict) or "merged_at" not in item:
                raise ValueError("Invalid PR")
            number = _positive_id(item.get("number"))
            timestamp = item["merged_at"]
            if timestamp is None:
                continue
            if not isinstance(timestamp, str):
                raise ValueError("Invalid merge time")
            instant = datetime.fromisoformat(timestamp)
            if instant.tzinfo is None:
                raise ValueError("Missing time zone")
            author, omit = _author(item.get("user"), logins)
            if omit and author is not None:
                excluded.add(author)
            merge = Merge(instant.astimezone(KST).date().isoformat()[:7], author)
            if merged.setdefault(number, merge) != merge:
                raise ValueError("Conflicting PR records")
    return list(merged.values()), excluded


def report(month: date, merges: list[Merge], excluded: set[int]) -> dict[str, object]:
    """Compare unique authors against both the preceding month and all prior months."""
    current = month.isoformat()[:7]
    previous = (month - timedelta(days=1)).isoformat()[:7]
    prior: set[int] = set()
    last: set[int] = set()
    active: Counter[int] = Counter()
    unknown = omitted = 0
    for when, author in merges:
        if author is None:
            unknown += when == current
        elif author in excluded:
            omitted += when == current
        elif when == current:
            active[author] += 1
        elif when < current:
            prior.add(author)
            if when == previous:
                last.add(author)

    retained = len(last.intersection(active))
    return {
        "repository": REPO,
        "month": current,
        "timezone": "KST",
        "merged_prs": active.total() + unknown + omitted,
        "excluded_prs": omitted,
        "unknown_author_prs": unknown,
        "external_prs": active.total(),
        "external_authors": len(active),
        "new_authors": len(active.keys() - prior),
        "returning_authors": len(active.keys() & prior),
        "additional_prs": active.total() - len(active),
        "previous_month_authors": len(last),
        "retained_authors": retained,
        "retention_pct": round(100 * retained / len(last), 2) if last else None,
    }


def _month(value: str) -> date:
    first = date.fromisoformat(value + "-01")
    if first.isoformat()[:7] != value or first == date.min:
        raise argparse.ArgumentTypeError("Expected YYYY-MM")
    return first


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--month", action="append", required=True, type=_month, metavar="YYYY-MM")
    parser.add_argument("--exclude-login", action="append", default=[], metavar="LOGIN")
    parser.add_argument(
        "--input", type=Path, help="Complete SDK pull request history as a JSON array"
    )
    args = parser.parse_args(argv)
    try:
        pages = [json.loads(args.input.read_text("utf-8"))] if args.input else _github_pages()
        merges, excluded = history(pages, args.exclude_login)
    except (OSError, ValueError, OverflowError, subprocess.SubprocessError):
        # Never echo the response, CLI stderr, local path or untrusted account data.
        print("Could not read valid SDK pull request history.", file=sys.stderr)
        return 1

    for month in args.month:
        print(json.dumps(report(month, merges, excluded)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
