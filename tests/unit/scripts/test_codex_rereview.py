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
        ("Refs #42", "comment-on-issue", False),
        ("Refs #42", "comment-on-pr", False),
        ("Refs #42", "existing-request", False),
        ("Refs #42", "comment-error", False),
    ],
)
def test_review_request(tmp_path: Path, body: str, label: str, allowed: bool) -> None:
    script = yaml.safe_load(WORKFLOW.read_text())["jobs"]["request"]["steps"][0]["run"]
    template = (WORKFLOW.parents[1] / "PULL_REQUEST_TEMPLATE.md").read_text()
    pull = {
        "title": "docs: update guide",
        "body": template + "\n" + body,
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
    "api repos/owner/project/issues/7/comments?per_page=100")
        echo "$PR_PAGES" ;;
    "api repos/owner/project/issues/42/comments?per_page=100")
        [[ "$ISSUE" == *comment-error* ]] && exit 1
        echo "$ISSUE_PAGES" ;;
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
    reserved = [[], [{"body": "초급자 전용"}]]
    pages = reserved if label == "comment-on-pr" else [[]]
    if label == "existing-request":
        pages = [[{"body": "<!-- codex-rereview:" + "a" * 40 + " -->"}]]
    script = "sleep() { :; }\n" + script
    subprocess.run(
        ["bash", "-c", script],
        env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "PULL": json.dumps(pull),
            "ISSUE": json.dumps(issue),
            "PR_PAGES": json.dumps(pages),
            "ISSUE_PAGES": json.dumps(reserved if label == "comment-on-issue" else [[]]),
            "REPO": "owner/project",
            "PR": "7",
            "HEAD_SHA": "a" * 40,
        },
        check=True,
        cwd=tmp_path,
    )
    assert (tmp_path / "posted").exists() is allowed
