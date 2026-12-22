# CLI 가이드

KPubData SDK를 설치하면 `kpubdata` 명령이 함께 등록됩니다. 노트북이나 짧은 탐색 세션에서 데이터셋을 찾고, 파라미터를 시험하고, 원본 응답을 빠르게 확인할 때 유용합니다.

## 설치 후 명령 확인

```bash
pip install kpubdata
kpubdata --help
```

개발 환경에서는 다음처럼 바로 실행할 수도 있습니다.

```bash
uv run kpubdata --help
```

## 전역 옵션

모든 서브커맨드 앞에서 다음 옵션을 사용할 수 있습니다.

| 옵션 | 설명 |
| :--- | :--- |
| `--cache` | 응답 캐시를 명시적으로 활성화합니다. 기본값은 비활성화입니다. |
| `--log-level {warning,info,debug}` | `kpubdata` 로거 레벨을 설정합니다. 기본값은 `warning`입니다. |
| `--provider-key PROVIDER=KEY` | 환경 변수 대신 특정 Provider 키를 직접 덮어씁니다. 여러 번 지정할 수 있습니다. |
| `--version` | 현재 설치된 KPubData SDK 버전을 출력합니다. |

## datasets list

사용 가능한 데이터셋을 나열합니다.

```bash
kpubdata datasets list
```

Provider별로 좁히기:

```bash
kpubdata datasets list --provider bok
```

텍스트 검색과 JSON 출력:

```bash
kpubdata datasets list --search 금리 --format json
```

기본 출력은 `id`, `name`, `provider`, `operations` 열을 가진 간단한 표입니다. `--format json` 은 데이터셋마다 `DatasetRef.to_dict()` 를 그대로 냅니다 (#784) — 키 목록은 [compatibility.md](./compatibility.md) 3절.

## datasets show

특정 데이터셋의 메타데이터를 확인합니다.

```bash
kpubdata datasets show bok.base_rate
```

JSON으로 보면 자동화에 더 편리합니다.

```bash
kpubdata datasets show bok.base_rate --format json
```

출력에는 다음 정보가 포함됩니다.

- `id`
- `name`
- `provider`
- `operations`
- `capabilities`
- `raw_metadata_keys`

## fetch

정규화된 `dataset.list(...)`를 호출합니다.

```bash
kpubdata fetch bok.base_rate -p start_date=202401 -p end_date=202412
```

CSV 저장:

```bash
kpubdata fetch bok.base_rate \
  -p start_date=202401 \
  -p end_date=202403 \
  --format csv \
  --output base_rate.csv
```

JSON 출력:

```bash
kpubdata fetch datago.air_quality -p sidoName=서울 --page-size 5 --format json
```

페이지 옵션:

```bash
kpubdata fetch localdata.general_restaurant --page 1 --page-size 20
```

모든 페이지 순회:

```bash
kpubdata fetch lofin.expenditure_budget -p fyr=2024 --all --format table
```

`--all` 은 `dataset.list_all()` 을 사용하며, 기본 안전 상한은 1,000페이지입니다. 상한까지 읽은 뒤에도 다음 페이지가 있으면 명령은 잘린 결과를 성공으로 출력하지 않고 오류로 끝납니다. 다른 양의 정수 상한을 지정하려면 `--max-pages N` 을 사용합니다.

```bash
kpubdata fetch lofin.expenditure_budget -p fyr=2024 --all --max-pages 250 --format table
```

`-p max_pages=N` 도 계속 동작합니다. `--max-pages` 와 `-p max_pages=` 를 함께 주면 오류로 끝나며, `--max-pages` 는 `--all` 없이 쓸 수 없습니다. `--all` 에서 `max_pages` 는 SDK 페이지네이션 옵션으로 예약되어 Provider 필터로 전달되지 않습니다. 나머지 `-p` 값은 `list_all()` 조회 인자로 전달되며, `partial` 은 이 CLI 명령에서 지원하지 않습니다. `--all` 이 없으면 `-p` 값은 단일 페이지 `dataset.list()` 호출 인자로 전달됩니다.

출력 형식은 다음을 지원합니다.

- `table`: 첫 행의 키를 기준으로 최대 20개 열을 정렬해 출력
- `json`: 사람이 읽기 쉬운 들여쓰기된 JSON 배열
- `csv`: 헤더 포함 CSV

## raw

원본 비상구인 `dataset.call_raw(...)`를 호출합니다.

```bash
kpubdata raw datago.air_quality getCtprvnRltmMesureDnsty -p sidoName=서울 -p numOfRows=5
```

파일로 저장:

```bash
kpubdata raw datago.air_quality getCtprvnRltmMesureDnsty \
  -p sidoName=서울 \
  -p numOfRows=5 \
  --output raw-air-quality.json
```

`raw`는 항상 사람이 읽기 쉬운 JSON으로 출력합니다.

> 스펙 기반 데이터셋은 요청이 하나뿐이라 `raw`의 오퍼레이션 이름 인자를 무시하고 스펙의 요청을 그대로 보냅니다. 스펙 기반 데이터셋은 `src/kpubdata/specs/` 아래 YAML 로 정의된 데이터셋이고, 그 밖의 데이터셋에서는 어댑터가 오퍼레이션 이름의 뜻을 정합니다. CLI 에서는 어느 경우든 위치 인자로 이름을 넘겨야 합니다.

## 캐시와 로그 예시

응답 캐시를 켜고 기준금리를 조회하기:

```bash
kpubdata --cache fetch bok.base_rate -p start_date=202401 -p end_date=202401
```

디버그 로그를 켜고 원인 추적하기:

```bash
kpubdata --log-level debug fetch bok.base_rate -p start_date=202401 -p end_date=202401
```

기본 동작은 캐시 비활성화 + `warning` 로그 레벨입니다.

## probe — 실제 API 도달 가능성 확인

```bash
# 현재 작업 디렉터리에 key-scope.json을 저장합니다.
kpubdata probe --provider datago

# 자동화·기존 상태 문서에는 출력 경로를 명시하세요.
kpubdata probe --provider datago --output docs/status/key-scope.json
```

기본 경로는 패키지 설치 위치가 아닌 **실행한 현재 작업 디렉터리의 `key-scope.json`**입니다. 기관 API 신청과 안전한 HTTPS 호출이 선행되어야 하며, 키가 없으면 결과가 `auth_unknown`일 수 있습니다. [실API 검사 안내](LIVE_PROBE.md)를 참고하세요.

## 환경 변수와의 관계

CLI도 `Client.from_env()`와 동일한 환경 변수 규칙을 따릅니다. 인증키 발급처, 공통 키 범위 및 설정 우선순위는 [환경변수 안내](./environment-variables.md)를 참고하세요.

| 환경 변수 | 설명 |
| :--- | :--- |
| `KPUBDATA_<PROVIDER>_API_KEY` | Provider API 키를 읽습니다. |
| `<PROVIDER>_API_KEY` | Provider API 키의 fallback 이름입니다. |
| `KPUBDATA_CACHE_ENABLED=1` | CLI에서 `--cache`를 주지 않아도 캐시를 활성화합니다. 예전 이름 `KPUBDATA_CACHE=1`도 계속 동작합니다. |
| `KPUBDATA_CACHE_DIR` | 캐시 디렉터리를 지정합니다. |
| `KPUBDATA_CACHE_TTL_SECONDS` | 캐시 TTL(초)을 지정합니다. 예전 이름 `KPUBDATA_CACHE_TTL`도 계속 동작합니다. |

`--provider-key PROVIDER=KEY`는 같은 Provider에 대해 환경 변수보다 우선합니다. `kpubdata probe`도 이 옵션을 따릅니다 (`Client.probe`/`Client.probe_all` 위에서 동작, #694). `--cache`를 주면 캐시를 명시적으로 켠 것으로 간주합니다.

## 종료 코드

| 코드 | 의미 |
| :--- | :--- |
| `0` | 성공 |
| `1` | 일반 오류 |
| `2` | `InvalidRequestError`, `DatasetNotFoundError` |
| `3` | `AuthError` (HTTP 401 포함, #786) |
| `4` | `TransportError`, `ProviderResponseError` |

오류 메시지는 표준 에러로 `error: <type>: <message>` 형식으로 출력됩니다. `--log-level debug`가 아닐 때는 스택 트레이스를 보여주지 않습니다.

## 관련 문서

- [README.md](https://github.com/kpubdata-lab/kpubdata/blob/main/README.md) — 설치와 빠른 시작
- [docs/caching.md](./caching.md) — 캐시 세부 동작
- [docs/logging.md](./logging.md) — 로거 이름과 디버깅 방법
