"""SDK usage example for Issue #1147: Seoul subway station list and coordinates."""

from __future__ import annotations

from kpubdata import Client


def fetch_line2_stations_and_coords() -> None:
    """Fetch line 2 subway stations and station master coordinates."""
    client = Client()

    stations = list(client.dataset("seoul.subway_stations_by_line").list_all(page_size=200))
    line2 = [row for row in stations if row.get("LINE_NUM") == "02호선"]
    print(f"2호선 역 수: {len(line2)}")
    for row in line2[:5]:
        print(f"  {row['STATION_CD']} | {row['FR_CODE']} | {row['STATION_NM']}")

    masters = list(client.dataset("seoul.subway_station_master").list_all(page_size=200))
    with_coords = [
        row for row in masters if row.get("LAT") is not None and row.get("LOT") is not None
    ]
    print(f"좌표가 있는 역사 수: {len(with_coords)} / {len(masters)}")
    for row in with_coords[:5]:
        bldn_id = row["BLDN_ID"]
        name = row["BLDN_NM"]
        route = row["ROUTE"]
        lat = row["LAT"]
        lot = row["LOT"]
        print(f"  {bldn_id} | {name} ({route}): ({lat}, {lot})")


if __name__ == "__main__":
    fetch_line2_stations_and_coords()
