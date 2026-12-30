"""The apartment quickstart reads only the checkout and exports complete samples."""

import csv
import importlib.util
import json
from pathlib import Path

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "examples/quickstart_apt_trade.py"
spec = importlib.util.spec_from_file_location("quickstart_apt_trade", SCRIPT)
assert spec is not None and spec.loader is not None
example = importlib.util.module_from_spec(spec)
spec.loader.exec_module(example)


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def deny(*args: object, **kwargs: object) -> None:
        pytest.fail("The sample must not send an HTTP request")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(httpx.Client, "send", deny)
    monkeypatch.setenv("KPUBDATA_DATAGO_API_KEY", "unused-test-value")
    monkeypatch.delenv("KPUBDATA_MODE", raising=False)


def test_preview_only(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    example.main([])
    output = capsys.readouterr()
    assert "저장된 샘플 · 서울 종로구(11110) · 2024년 1월" in output.out
    assert "20건(계약 해제 표시 1건 포함) 중 처음 5건" in output.out
    assert "거래금액(만원)" in output.out and "101,300" in output.out
    assert output.out.count("2024-01-") == 5
    assert "unused-test-value" not in output.out + output.err
    assert not list(tmp_path.iterdir())


def test_export_includes_all_rows_and_preserves_existing_files(tmp_path: Path) -> None:
    path = tmp_path / "sample.csv"
    example.main(["--csv", str(path)])
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 20
    assert rows[0]["계약일"] == "2024-01-19"
    assert rows[0]["거래금액(만원)"] == "101300"
    assert sum(row["해제 표시"] == "있음" for row in rows) == 1
    path.write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit, match="2"):
        example.main(["--csv", str(path)])
    assert path.read_text(encoding="utf-8") == "keep"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("problem", ["missing", "incomplete", "wrong_area", "formula"])
def test_invalid_sample_never_falls_back_to_live_or_exports_partial_rows(
    problem: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    sample = tmp_path / "sample.json"
    if problem != "missing":
        payload = json.loads(example.SAMPLE.read_text(encoding="utf-8"))
        rows = payload["response"]["body"]["items"]["item"]
        if problem == "incomplete":
            rows.pop()
        elif problem == "wrong_area":
            rows[-1]["sggCd"] = "11680"
        else:
            rows[-1]["aptNm"] = " =1+1"
        sample.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(example, "SAMPLE", sample)
    with pytest.raises(SystemExit, match="2"):
        example.main(["--csv", "partial.csv"])
    output = capsys.readouterr()
    assert not output.out and "샘플" in output.err
    assert "unused-test-value" not in output.err
    assert not (tmp_path / "partial.csv").exists()
