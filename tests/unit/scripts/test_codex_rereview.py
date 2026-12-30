"""Run the actual re-review shell with synthetic GitHub responses and no network."""

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parents[3] / ".github/workflows/codex-review.yml"


@pytest.mark.parametrize(
    ("body", "label", "allowed"),
    [
        ("Refs #42", "", True),
        ("Refs #42", "good first issue", False),
        ("Closes #42", "difficulty:beginner", False),
        ("https://github.com/owner/project/issues/42", "Good First Issue", False),
        ("초급자 전용", "", False),
        ("Refs #42", "lookup-failed", False),
    ],
)
def test_review_request(tmp_path: Path, body: str, label: str, allowed: bool) -> None:
    script = yaml.safe_load(WORKFLOW.read_text())["jobs"]["request"]["steps"][0]["run"]
    pull = {
        "title": "docs: update guide",
        "body": body,
        "labels": [],
        "headRefName": "docs/guide",
        "headRefOid": "a" * 40,
        "closingIssuesReferences": [],
    }
    issue = {"title": "guide", "body": None, "labels": [{"name": label}]}
    gh = tmp_path / "gh"
    gh.write_text(
        """#!/bin/bash
case "$1 $2" in
    "api repos/owner/project/pulls/7/reviews") echo 'Reviewed commit: `bbbbbbb`' ;;
    "api repos/owner/project/issues/7/comments") exit 0 ;;
    "pr view") echo "$PULL" ;;
    "api repos/owner/project/issues/42")
        [[ "$ISSUE" == *lookup-failed* ]] && exit 1
        echo "$ISSUE" ;;
    "pr comment") cat > posted ;;
    *) exit 2 ;;
esac
"""
    )
    gh.chmod(0o700)
    script = "sleep() { :; }\n" + script
    subprocess.run(
        ["bash", "-c", script],
        env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "PULL": json.dumps(pull),
            "ISSUE": json.dumps(issue),
            "REPO": "owner/project",
            "PR": "7",
            "HEAD_SHA": "a" * 40,
        },
        check=True,
        cwd=tmp_path,
    )
    assert (tmp_path / "posted").exists() is allowed
