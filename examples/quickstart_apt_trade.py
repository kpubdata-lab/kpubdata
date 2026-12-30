"""Read one recorded apartment-sales response from this checkout, entirely offline."""

import argparse
import csv
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from kpubdata import Client, PublicDataError

# The historical fixture name says Gangnam, but the request and rows use Jongno (11110).
SAMPLE = (
    Path(__file__).resolve().parents[1]
    / "tests/fixtures/datago/apt_trade/seoul_gangnam_2024_01.raw.json"
)


class Trade(NamedTuple):
    day: date
    neighborhood: str
    apartment: str
    amount: int
    cancelled: str


def label(value: object) -> str:
    """Accept plain labels only, including when opened in a spreadsheet."""
    if not isinstance(value, str) or not value.isprintable():
        raise ValueError
    value = value.strip()
    if not value or value[0] in "=+-@":
        raise ValueError
    return value


def read_sample() -> list[Trade]:
    payload = json.loads(SAMPLE.read_text(encoding="utf-8"))
    dataset = Client(env_keys=False).dataset("datago.apt_trade")
    batch = dataset.parse_raw(payload)
    if not batch.items or len(batch.items) != batch.total_count:
        raise ValueError

    rows = []
    for item in batch.items:
        if (item["sggCd"], item["dealYear"], item["dealMonth"]) != (11110, 2024, 1):
            raise ValueError
        day, amount = item["dealDay"], item["dealAmount"]
        if not isinstance(day, int) or not isinstance(amount, int) or amount <= 0:
            raise ValueError
        rows.append(
            Trade(
                date(2024, 1, day),
                label(item["umdNm"]),
                label(item["aptNm"]),
                amount,
                "있음" if item.get("cdealType") or item.get("cdealDay") else "없음",
            )
        )
    return rows


def save_csv(path: Path, rows: list[Trade]) -> None:
    # Publish only a finished file, without replacing an existing destination.
    with TemporaryDirectory(dir=path.parent) as directory:
        staged = Path(directory) / "sample.csv"
        with staged.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["계약일", "법정동", "아파트", "거래금액(만원)", "해제 표시"])
            writer.writerows(rows)
        path.hardlink_to(staged)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="API 키 없이 저장된 아파트 신고 내역을 봅니다.")
    parser.add_argument("--csv", type=Path, help="모든 신고 내역을 저장할 새 CSV 파일")
    args = parser.parse_args(argv)
    try:
        rows = read_sample()
    except (OSError, ValueError, KeyError, TypeError, PublicDataError):
        parser.error("샘플을 읽을 수 없습니다. 저장소의 원본 예제와 데이터 파일을 확인하세요.")
    if args.csv:
        try:
            save_csv(args.csv, rows)
        except FileExistsError:
            parser.error("이미 있는 파일입니다. 새 파일 이름을 지정하세요.")
        except OSError:
            parser.error("CSV를 저장할 수 없습니다. 저장 경로와 권한을 확인하세요.")

    cancelled = sum(row.cancelled == "있음" for row in rows)
    print("저장된 샘플 · 서울 종로구(11110) · 2024년 1월 · 국토교통부 아파트 매매 실거래가")
    preview = rows[:5]
    print(f"신고 내역 {len(rows)}건(계약 해제 표시 {cancelled}건 포함) 중 처음 {len(preview)}건")
    print("계약일       거래금액(만원)  해제 표시  아파트(법정동)")
    for row in preview:
        place = f"{row.apartment}({row.neighborhood})"
        print(f"{row.day}   {row.amount:14,}  {row.cancelled}       {place}")
    if args.csv:
        print(f"신고 내역 {len(rows)}건을 CSV로 저장했습니다.")


if __name__ == "__main__":
    main()
