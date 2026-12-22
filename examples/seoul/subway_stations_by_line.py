"""seoul.subway_stations_by_line 예제 — 노선별 지하철역 목록 조회.

실행 모드:
- ``KPUBDATA_MODE=replay`` — 기록된 fixture로 결정적 실행(API 키 불필요)
- 미지정 — 실호출(``KPUBDATA_SEOUL_API_KEY`` 필요)

파라미터는 spec의 예제 ``default``(필터 없음, 100행)와 동일하다.
"""

from __future__ import annotations

import os

from kpubdata import Client


def main() -> None:
    """노선별 지하철역 첫 페이지에서 2호선 역을 골라 출력한다."""
    api_key = os.environ.get("KPUBDATA_SEOUL_API_KEY", "replay-mode")
    client = Client(provider_keys={"seoul": api_key}, cache=False)

    dataset = client.dataset("seoul.subway_stations_by_line")
    batch = dataset.list(page=1, page_size=100)

    assert batch.items, "지하철역 데이터가 최소 1건은 있어야 한다"
    assert batch.total_count and batch.total_count > 0, "전체 건수가 보고되어야 한다"
    first = batch.items[0]
    missing = {"STATION_CD", "STATION_NM", "LINE_NUM", "FR_CODE"} - set(first)
    assert not missing, f"필수 필드 누락: {sorted(missing)}"
    assert isinstance(first["STATION_CD"], str), "역코드는 문자열이어야 한다"

    line2 = [row for row in batch.items if row.get("LINE_NUM") == "02호선"]
    assert all(row.get("LINE_NUM") == "02호선" for row in line2)
    print(f"2호선 역 수(첫 페이지): {len(line2)} / 전체 {batch.total_count}건")
    for row in line2[:5]:
        print(f"  {row['STATION_CD']} | {row['FR_CODE']} | {row['STATION_NM']}")


if __name__ == "__main__":
    main()
