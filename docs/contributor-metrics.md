# SDK의 월별 외부 기여자 집계

[기여자 집계 이슈](https://github.com/kpubdata-lab/kpubdata/issues/1190)에서 확인할 질문은
처음 참여한 사람이 몇 명이고, 지난달 참여자 중 몇 명이 이번 달에도 기여했는지입니다.
`scripts/contributor_metrics.py`는 `kpubdata-lab/kpubdata` 저장소에 병합된 PR의
작성 계정을 세고, 월별 합계만 표준 출력에 표시합니다.

## 실행

저장소 루트에서 Python 3.11 이상과 인증된 GitHub CLI로 실행합니다.
`--month`를 반복하면 같은 기록을 한 번만 읽고, 요청한 달마다 JSON 한 줄을 출력합니다.

```bash
python scripts/contributor_metrics.py --month 2026-12
python scripts/contributor_metrics.py --month 2026-10 --month 2026-11 --month 2026-12
```

기본적으로 운영자 `yeongseon`, GitHub가 봇으로 표시한 계정, 이름이 `[bot]`으로 끝나는
계정은 제외합니다. 다른 내부 계정이나 독립 실행 에이전트가 있으면 로그인 이름을
`--exclude-login`으로 하나씩 지정합니다. 아래 두 이름은 가상 예시입니다.

```bash
python scripts/contributor_metrics.py --month 2026-12 \
  --exclude-login example-maintainer --exclude-login example-automation
```

로그인 이름의 대소문자는 구분하지 않습니다. 사람이 에이전트의 도움을 받아 제출한
PR도 해당 사람의 기여로 셉니다. 계정을 여러 사람이 공유하거나, 사람이 쓰는 계정에서
자동화가 별도로 PR을 전송하면 계정 정보만으로 둘을 구분할 수 없습니다.
월별 비교에는 같은 제외 목록을 쓰세요.

## 결과 해석

병합 시각을 한국 시간(UTC+9)으로 바꾸고 매월 1일 0시부터 다음 달 1일 0시 직전까지
집계합니다. PR을 연 시각이나 병합 버튼을 누른 사람은 기준에 넣지 않습니다.
PR 번호로 중복을 제거하고 작성자는 GitHub의 고유 계정 ID로 구분합니다.

| 출력 항목 | 의미 |
|---|---|
| `merged_prs` | 해당 월에 병합된 모든 PR 수 |
| `excluded_prs` | 운영자, 봇, 지정한 제외 계정이 작성한 PR 수 |
| `unknown_author_prs` | 작성자를 확인할 수 없어 외부 기여에서 제외한 PR 수 |
| `external_prs` | 외부 작성자의 병합 PR 수 |
| `external_authors` | 해당 월의 서로 다른 외부 작성자 수 |
| `new_authors` | 이 저장소에서 첫 PR이 해당 월에 병합된 외부 작성자 수 |
| `returning_authors` | 이전 어느 달에든 병합 기록이 있고 이번 달에 다시 참여한 외부 작성자 수 |
| `additional_prs` | 이번 달 각 외부 작성자의 첫 병합을 뺀 나머지 PR 수 |
| `previous_month_authors` | 직전 달의 서로 다른 외부 작성자 수 |
| `retained_authors` | 직전 달과 이번 달에 모두 참여한 외부 작성자 수 |
| `retention_pct` | `retained_authors ÷ previous_month_authors × 100`을 소수점 둘째 자리까지 반올림한 값. 직전 달 참여자가 없으면 `null` |

한 사람이 첫 달에 PR 세 건을 병합하면 신규 한 명, 추가 PR 두 건으로 집계합니다.
한 달을 쉬고 돌아온 사람은 재참여자에 포함되며 직전 달 유지율 계산에서는 빠집니다.
진행 중인 달의 결과는 잠정치입니다. 이 수치로 SDK 사용자 수, 기여의 품질, 이슈 제보나
리뷰 활동을 판단할 수 없습니다.

## 오프라인 검증

`--input`에 GitHub REST 형식의 JSON 배열을 지정하면 네트워크 요청 없이 계산합니다.
다음은 가상 계정으로 만든 입력 예시입니다.

```json
[
  {"number": 1, "merged_at": "2026-11-30T14:59:59Z", "user": {"id": 1, "login": "sample", "type": "User"}},
  {"number": 2, "merged_at": "2026-11-30T15:00:00Z", "user": {"id": 1, "login": "sample", "type": "User"}}
]
```

위 내용을 `history.json`으로 저장하고 다음 명령을 실행하면 한국 시간으로 각각 11월과
12월의 병합이므로 12월 재참여자 한 명, 직전 달 유지율 100%가 나옵니다.

```bash
python scripts/contributor_metrics.py --month 2026-12 --input history.json
uv run pytest -q tests/unit/scripts/test_contributor_metrics.py
```

기본 실행은 GitHub의 닫힌 PR 목록을 `gh api --paginate`로 마지막 페이지까지 읽습니다.
조회에 실패하거나 입력 형식에 오류가 있으면 집계 결과를 내지 않습니다.
오프라인 파일에는 저장소의 첫 병합부터 분석할 마지막 달까지 기록을 포함하세요.
파일에서 빠진 기간은 자동으로 판별할 수 없습니다. 이전 기록이나 삭제된 작성자 정보가
누락되면 신규 기여자가 실제보다 많아 보일 수 있습니다.
실제 계정 정보가 담긴 입력은 커밋하거나 공유하지 마세요. 이 스크립트는 입력을
파일로 보관하거나 결과를 게시하지 않습니다.
