"""seoul.subway_station_master 예제 — 역사 좌표 조회.

실행 모드:
- ``KPUBDATA_MODE=replay`` — 기록된 fixture로 결정적 실행(API 키 불필요)
- 미지정 — 실호출(``KPUBDATA_SEOUL_API_KEY`` 필요)

파라미터는 spec의 예제 ``default``(필터 없음, 100행)와 동일하다.
"""

from __future__ import annotations

import os

from kpubdata import Client


def main() -> None:
    """역사 첫 페이지에서 좌표가 있는 행을 골라 출력한다."""
    api_key = os.environ.get("KPUBDATA_SEOUL_API_KEY", "replay-mode")
    client = Client(provider_keys={"seoul": api_key}, cache=False)

    dataset = client.dataset("seoul.subway_station_master")
    batch = dataset.list(page=1, page_size=100)

    assert batch.items, "역사 데이터가 최소 1건은 있어야 한다"
    assert batch.total_count and batch.total_count > 0, "전체 건수가 보고되어야 한다"
    first = batch.items[0]
    missing = {"BLDN_ID", "BLDN_NM", "ROUTE", "LAT", "LOT"} - set(first)
    assert not missing, f"필수 필드 누락: {sorted(missing)}"
    assert isinstance(first["BLDN_ID"], str), "역사 ID는 문자열이어야 한다"

    with_coords = [
        row for row in batch.items if row.get("LAT") is not None and row.get("LOT") is not None
    ]
    assert with_coords, "좌표가 있는 역사가 최소 1건은 있어야 한다"
    print(f"좌표가 있는 역사(첫 페이지): {len(with_coords)} / 전체 {batch.total_count}건")
    for row in with_coords[:5]:
        print(
            f"  {row['BLDN_ID']} | {row['BLDN_NM']} ({row['ROUTE']}): ({row['LAT']}, {row['LOT']})"
        )


if __name__ == "__main__":
    main()
