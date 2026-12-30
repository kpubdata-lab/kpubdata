# 첫 기여 연습 — 아파트 코드 앞의 0 확인하기

아파트 거래 자료의 본번이 `0012`로 기록돼 있는데, 한쪽 자료에서만 `12`로 바뀌면
다른 표와 연결할 때 같은 필지를 놓칠 수 있습니다. SDK가 코드와 숫자를 어떻게 구분하는지
저장된 응답과 기존 테스트로 확인해 봅니다.

**이 실습은 로컬에서 끝납니다.** 이미 구현된 동작을 살펴보므로 이슈 등록이나 PR 제출이 필요 없습니다.
공공데이터 API 키와 AI 도구 없이 진행할 수 있습니다.

## 1. 테스트 실행하기

Git, Python 3.11 이상, uv를 준비합니다. 이미 저장소가 있다면 해당 폴더에서 설치 단계부터 시작하세요.

```bash
git clone https://github.com/kpubdata-lab/kpubdata.git
cd kpubdata
uv sync --extra dev
uv run pytest -q tests/unit/core/test_leading_zero_codes.py
```

초기 설치에는 인터넷이 필요합니다. 테스트는 저장소의 샘플로 실행됩니다.
실패할 경우 첫 실패의 테스트 이름과 기대값, 실제 값을 확인하세요. 샘플을 직접 고치거나 검사를 건너뛰지 마세요.

## 2. 결과 읽기

[테스트 파일](https://github.com/kpubdata-lab/kpubdata/blob/main/tests/unit/core/test_leading_zero_codes.py)에서
`test_fixture_codes_survive_normalization`을 찾습니다.

1. `CODE_FIELDS`에서 `datago.apt_trade`의 `bonbun`을 찾으세요.
2. [데이터셋 정의](https://github.com/kpubdata-lab/kpubdata/blob/main/src/kpubdata/specs/datago/apt_trade.yaml)의 해당 필드 타입과 비교하세요.
3. 이 테스트가 먼저 0으로 시작하는 원본 값의 존재를 확인하는 이유를 설명해 보세요.

앞에 0이 있는 샘플이 하나도 없다면, 변환 과정에서 0이 사라지는 버그를 놓칠 수 있습니다.
같은 파일의 `test_ordinary_numbers_still_cast`는 일반 숫자를 계속 숫자로 변환하는지도 확인합니다.
이 결과가 보장하는 범위는 저장된 샘플과 검사한 변환 로직입니다. 오늘 기관 API가 응답하는지는 별도 확인이 필요합니다.

## 3. 개인 AI 도구를 선택한 경우

같은 실습에서 아래처럼 설명을 요청할 수 있습니다. 답은 직접 테스트 코드와 대조합니다.

> tests/unit/core/test_leading_zero_codes.py에서 코드 앞의 0을 보존하는 검사와 숫자 변환 검사를 찾아 줘.
> 두 검사가 각자 어떤 오류를 잡는지 설명해 줘. 파일 수정, 실시간 API 요청, GitHub 작업은 하지 마.

키, 인증 URL, 비공개 응답, 개인정보는 도구에 보내지 않습니다. 도구가 제안한 테스트도 직접 실행해 결과를 확인합니다.

## 4. 실제로 참여하기

[첫 기여 모집 목록](https://github.com/kpubdata-lab/kpubdata/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)과 [열린 이슈](https://github.com/kpubdata-lab/kpubdata/issues)에서 관심 있는 과제를 고릅니다.
기존 담당자와 댓글, [진행 중인 PR](https://github.com/kpubdata-lab/kpubdata/pulls)을 확인합니다.
다른 사람이 작업 중이라면 중복 PR을 만들지 않습니다. 직접 참여할 때는 어떤 부분을 재현하거나 고칠지 알려 주세요.

**초급자 과제는 사람이 전담합니다.** `good first issue`, `difficulty:beginner` 또는 글로 지정한 초급자 과제와
연결된 작업에서 운영 에이전트는 최초 등록 후 빠집니다. 댓글, 배정, 구현, 리뷰, 병합, 종료까지 사람이 진행합니다.
일반 CI와 본인이 선택한 개인 도구는 사용할 수 있습니다. [협업 원칙](governance/HUMAN_AGENT_COLLABORATION.md)을 확인하세요.

실제 변경은 [기여 가이드](contributing.md)에 따라 자신의 포크에서 별도 브랜치로 진행합니다.
코드 변경은 관련 테스트와 전체 검사를 실행한 뒤 `git diff`로 의도한 부분만 바뀌었는지 확인합니다.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
git diff --check
git diff
```

문서를 수정했다면 `uv run --extra docs mkdocs build --strict`도 실행합니다.
PR 제목은 `test: cover leading zeros in apartment lot codes`처럼 영어로 씁니다.
이슈 번호는 본문에 `Refs #N`으로 연결하고, 완료 조건까지 충족한 경우에만 `Closes #N`을 사용합니다.
`N`은 실제 이슈 번호로 바꾸세요. 제목 예시는 연습용입니다.

PR에서는 재현 방법과 달라진 결과, 실행한 검사, 생략한 검사와 이유를 알려 주세요.
AI가 구현이나 문서 작성에 참여했다면 그 역할과 직접 확인한 부분도 적습니다.
리뷰에 따라 바꾼 부분은 새 커밋에서 다시 확인하세요. CI 결과와 실제 API 검증 결과는 구분해 기록합니다.
