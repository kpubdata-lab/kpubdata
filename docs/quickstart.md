# 종로구 아파트 신고 내역으로 시작하기

[Hugging Face의 서울 아파트 매매 자료](https://huggingface.co/datasets/kpubdata/seoul-apartment-trades)에서 다른 지역이나 기간이 필요하신가요?
먼저 공공데이터포털에서 받아 둔 **서울 종로구(11110) 2024년 1월** 샘플을 읽어 보세요.
키 없이 표와 CSV를 확인한 뒤, 본인 키가 준비되면 원하는 지역과 월을 조회할 수 있습니다.

## 1. 샘플을 열고 CSV 저장하기

Git, Python 3.11 이상과 [uv](https://docs.astral.sh/uv/getting-started/installation/)를 준비합니다.
저장소가 이미 있으면 해당 폴더에서 마지막 명령만 실행하세요.

```bash
git clone --depth 1 https://github.com/kpubdata-lab/kpubdata.git
cd kpubdata
uv run --frozen python examples/quickstart_apt_trade.py --csv sample.csv
```

초기 다운로드와 의존성 설치에는 인터넷이 필요합니다. [실습 스크립트](https://github.com/kpubdata-lab/kpubdata/blob/main/examples/quickstart_apt_trade.py)는
체크아웃의 저장된 응답을 SDK의 `parse_raw()`로 읽습니다. 이 단계에서 외부 API를 호출하거나 키를 전달하지 않습니다.
`pip install kpubdata`만 한 환경에는 예제 파일과 녹화본이 들어 있지 않습니다.

화면에는 처음 5건이 보입니다. 아래는 그중 일부입니다.

| 계약일 | 법정동 | 아파트 | 거래금액(만원) | 해제 표시 |
|---|---|---|---:|---|
| 2024-01-19 | 숭인동 | 종로청계힐스테이트 | 101,300 | 없음 |
| 2024-01-29 | 무악동 | 인왕산아이파크 | 101,000 | 없음 |

현재 샘플에는 **신고 내역 20건 중 계약 해제 표시 1건**이 있습니다. `sample.csv`에는 해제 표시를 포함한 20건이 저장됩니다.
이 파일은 첫 실습용으로, Hugging Face 전체 자료와 범위와 열 구성이 다릅니다. 원자료는 국토교통부 아파트 매매 실거래가 상세 자료입니다.

다시 실행할 때는 다른 파일명을 쓰거나 `--csv sample.csv`를 빼고 화면에서만 확인하세요.
샘플 저장은 기존 파일을 덮어쓰지 않습니다. 하드 링크를 지원하지 않는 폴더에서는 다른 로컬 폴더를 쓰세요.

## 2. 데이터셋 검색하기

```bash
uv run --frozen kpubdata datasets list --search 아파트
uv run --frozen kpubdata datasets show datago.apt_trade
```

설치된 SDK만 사용할 때는 명령 앞의 `uv run --frozen`을 뺍니다.
`datago.apt_trade`는 매매, `datago.apt_rent`는 전월세입니다. 각 데이터셋의 승인과 [검증 상태](status.md)를 따로 확인하세요.

## 3. 내 지역과 월을 직접 조회하기

여기부터는 실제 API 요청이 발생합니다. [국토교통부 아파트 매매 실거래가 상세 자료](https://www.data.go.kr/data/15126468/openapi.do)의
**활용신청 승인**을 확인하고 [인증키 설정 안내](environment-variables.md)에 따라 본인 컴퓨터의
`KPUBDATA_DATAGO_API_KEY`를 설정하세요. 키를 코드, 커밋, 채팅이나 이슈에 붙여넣지 마세요.
`KPUBDATA_MODE=replay`를 사용한 적이 있다면 해제하세요.

지역은 `LAWD_CD`에 법정동 코드 앞 5자리, 계약연월은 `DEAL_YMD`에 연월 6자리를 넣습니다.
예를 들어 종로구의 2024년 2월을 조회하려면 다음 명령을 실행합니다.
**실조회 CLI는 같은 이름의 파일을 덮어쓰므로** 새 파일명을 고르세요.

```bash
uv run --frozen kpubdata fetch datago.apt_trade -p LAWD_CD=11110 -p DEAL_YMD=202402 --all --format csv --output jongno-202402.csv
```

`--all`은 페이지를 순서대로 읽습니다. 명령이 성공한 뒤에만 파일을 확인하세요.
실조회 파일은 SDK의 전체 응답 열을 사용합니다. 아래 명령은 헤더를 제외한 데이터 행 수를 셉니다.

```bash
uv run --frozen python -c "import csv; f=open('jongno-202402.csv', encoding='utf-8-sig', newline=''); print(sum(1 for row in csv.DictReader(f))); f.close()"
```

Python에서 같은 조건으로 전체 건수와 대조할 수도 있습니다. 아래 코드는 실제 API를 다시 호출합니다.

```python
from kpubdata import Client

dataset = Client.from_env().dataset("datago.apt_trade")
count = 0
total = None
for batch in dataset.list_all(LAWD_CD="11110", DEAL_YMD="202402"):
    count += len(batch.items)
    if total is None:
        total = batch.total_count
print("읽은 행", count, "기관이 알린 전체 건수", total)
```

| 확인한 결과 | 다음에 할 일 |
|---|---|
| 정상 종료했지만 0건 | 지역코드와 기준월을 다시 확인합니다. 거래가 없는 달도 있습니다. |
| 인증 오류 또는 403 | 해당 상세 자료의 활용신청 상태와 키 설정을 각각 확인합니다. |
| 통신 오류 또는 페이지 제한 | 파일 사용을 멈추고 [CLI 가이드](cli.md)에서 오류와 조회 상한을 확인합니다. |
| 전체 건수가 없거나 행 수가 다름 | 완전한 자료로 간주하기 전에 조회 시점, 조건과 응답을 대조합니다. |

## 다음 단계

- [공공데이터포털 이용 안내](providers/datago.md) · [다른 기관을 다루는 예제](cookbook/getting-started.md)
- [API 명세](https://github.com/kpubdata-lab/kpubdata/blob/main/API_SPEC.md) · [데이터셋 예제](dataset-examples.md)
- [기여 가이드](contributing.md) · [이슈 검색](https://github.com/kpubdata-lab/kpubdata/issues)

재현이 어려운 경우 사용한 버전과 중단된 단계, 기대한 결과를 알려 주세요. 키가 포함된 URL, 원본 응답과 개인정보는 제외하세요.
