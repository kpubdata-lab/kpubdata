# KPubData 기여 가이드 (CONTRIBUTING.md)

> **프로젝트 관리·리뷰 정책의 정본은 [POLICY.md](./docs/governance/POLICY.md) 하나다.**
> Epic · Issue · Priority · Review Level · Verification · Release 규칙은 그 문서를 따른다.
> 이 문서에는 이 저장소 고유의 절차(빌드 명령, 디렉터리 규칙)만 남긴다.
> 충돌하면 POLICY.md 가 우선한다.

직접 기여하거나 원하는 AI 도구와 함께 참여할 수 있습니다. 코드 변경 없이도
[사용 중 막힌 점](https://github.com/kpubdata-lab/kpubdata/issues)이나
[문서 개선 제안](https://github.com/kpubdata-lab/kpubdata/issues/new?template=docs.yml)을 남길 수 있습니다.
같은 이슈가 있는지 먼저 검색하고, 키나 개인정보를 뺀 재현 방법과 기대한 결과를 알려 주세요.
보안 문제는 [비공개 신고 절차](SECURITY.md)를 따릅니다.

**첫 기여를 준비한다면** [키 없이 테스트 읽기](docs/tutorial-ai-agent-workflow.md)부터 시작하세요.
`good first issue`, `difficulty:beginner`, 제목·본문·댓글에서 초급자용으로 지정한 일은 사람이 전담합니다.
운영·자율 에이전트는 발굴과 최초 등록 이후 관련 이슈, 브랜치, PR과 후속 작업에 일절 관여하지 않습니다.
담당자 지정, 댓글, 독촉, 편집, 구현, 리뷰 요청·검토, 승인, 병합, 종료와 재개까지 사람이 맡습니다.
일반 CI는 유지하며 기여자가 직접 고른 개인 AI 도구는 사용할 수 있습니다.

[사람과 에이전트의 협업 원칙 · English summary](docs/governance/HUMAN_AGENT_COLLABORATION.md)

## 1. 환영 인사 및 프로젝트 소개

KPubData는 공공데이터를 더 쉽고 표준화된 방식으로 다루기 위한 프로젝트 패밀리입니다.
- **kpubdata**: 핵심 라이브러리 (공공데이터 어댑터 엔진)
- **kpubdata-builder**: 데이터를 가공하고 내보내는 도구
- **kpubdata-studio**: 데이터를 시각화하고 관리하는 웹 대시보드

이 레포지토리(`kpubdata`)는 다양한 공공데이터 API를 하나의 표준 인터페이스로 연결하는 역할을 합니다.

## 1-1. 어떤 언어로 쓰면 되나요 (Language)

**이슈와 PR 본문은 한국어로 쓰셔도 됩니다.** 제목만 영어로 부탁드립니다. 기여자 대부분이
한국인이고, 활용신청·법정동코드·기관별 특이사항 같은 논의는 한국어가 더 정확합니다.

영어로 고정된 것은 **밖으로 나가거나 오래 남는 것**뿐입니다.

| | |
|---|---|
| 코드 주석·docstring, **커밋 제목(= PR 제목)**, **이슈·PR 제목**, CHANGELOG | 영어 |
| README | 한국어 `README.md`와 영어 `README.en.md` |
| 이슈 본문, PR 본문(= 커밋 본문), 리뷰 코멘트 | 한국어 또는 영어 |

제목만 영어인 이유는 그것이 목록·검색·교차 참조에 나타나는 유일한 텍스트이기
때문입니다. 이슈 목록을 훑는 사람은 제목만 읽습니다. PR 제목은 squash merge 에서
그대로 커밋 메시지가 되어 CHANGELOG 로 이어집니다.

**영어로 쓰기 어렵다고 기여를 망설이지 마세요.** 제목을 영어로 쓰기 어려우면
한국어로 올리고 그렇게 말씀해 주세요 — triage 나 리뷰에서 함께 정리합니다.
제목 하나 때문에 이슈를 안 올리시면 이 정책은 실패한 것입니다.

> Issue and PR **titles** are in English; **bodies** may be Korean or English.
> A title is the only text that shows up in lists, search and cross-references, and
> a PR title becomes the commit message on squash merge. If writing English is a
> barrier, open it in Korean and say so — we will sort the title out during triage
> or review.

자세한 근거는 [ADR 0003](docs/adrs/0003-language-policy.md) 에 있습니다.

## 2. 개발 환경 설정 (처음부터 끝까지)

Python 코드를 수정하고 테스트하기 위한 환경을 만들어 봅시다.

**Step 1: 필수 도구 설치**
*   **Git 설치**: [git-scm.com](https://git-scm.com)에서 설치하세요. — 설치 확인: `git --version`
*   **Python 3.11+ 설치**: [Python 공식 홈페이지](https://www.python.org/downloads/)에서 설치하세요. — 설치 확인: `python --version`
*   **uv 설치**: `uv`는 Python 패키지를 아주 빠르게 관리해 주는 도구입니다. — 설치 확인: `uv --version`
    ```bash
    curl -LsSf https://astral.sh/uv/install.sh | sh
    ```
*   **GitHub 계정**은 포크나 PR 제출에 필요합니다. 아래 예시는 HTTPS를 사용합니다.

**Step 2: 프로젝트 Fork & Clone**
```bash
# 1. GitHub 웹에서 오른쪽 상단의 'Fork' 버튼을 클릭해 내 계정으로 복사합니다.

# 2. 내 컴퓨터로 가져오기 (YOUR_USERNAME 부분을 본인 아이디로 바꾸세요)
git clone https://github.com/YOUR_USERNAME/kpubdata.git
cd kpubdata

# 3. 원본 저장소를 upstream으로 등록 (나중에 최신 코드를 받기 위해)
git remote add upstream https://github.com/kpubdata-lab/kpubdata.git
```

**Step 3: 개발 환경 구축**
터미널에서 아래 명령어를 순서대로 입력하세요.
```bash
uv sync --extra dev    # 필요한 패키지 모두 설치
uv run pytest          # 모든 테스트 통과 확인
uv run ruff check .    # 코드 스타일 확인
uv run mypy src        # 타입 체크
```
> 이 4개 명령어가 모두 성공하면 개발 준비 끝!

## 3. 브랜치 전략과 협업 규칙

규칙은 적지만, 반드시 지킵니다. 모르는 것이 있다면 언제든 물어보세요.

### 3-1. 브랜치(Branch)란?
브랜치는 원본 코드의 안전한 복사본에서 작업하는 것입니다. 내가 마음껏 코드를 수정해도 다른 사람의 작업이나 원본 코드에는 아무런 영향을 주지 않습니다. 작업이 완료되면 '합쳐달라'고 요청(Pull Request)하면 됩니다.

### 3-2. 브랜치 전략 (Git Graph)

```mermaid
gitgraph
    commit id: "initial"
    branch feat/issue-1-add-adapter
    checkout feat/issue-1-add-adapter
    commit id: "feat: add skeleton"
    commit id: "feat: implement parser"
    checkout main
    merge feat/issue-1-add-adapter id: "PR #1 merged"
    branch fix/issue-2-typo
    checkout fix/issue-2-typo
    commit id: "fix: typo in docs"
    checkout main
    merge fix/issue-2-typo id: "PR #2 merged"
```

### 3-3. 브랜치 이름 규칙
항상 목적에 맞는 접두사를 사용하세요.

| 접두사 | 용도 | 예시 |
| :--- | :--- | :--- |
| `feat/issue-<번호>-<설명>` | 새로운 기능 추가 | `feat/issue-12-add-bus-adapter` |
| `fix/issue-<번호>-<설명>` | 버그 수정 | `fix/issue-5-fix-xml-parse` |
| `docs/<설명>` | 문서 수정 (이슈 번호 생략 가능) | `docs/update-readme` |

### 3-4. 전체 작업 흐름 (Workflow)

```mermaid
flowchart TD
    A[1. GitHub에서 Fork] --> B[2. git clone]
    B --> C[3. git checkout -b feat/issue-번호-설명]
    C --> D[4. 코드 수정]
    D --> E[5. git add + git commit]
    E --> F{더 수정할 것?}
    F -->|Yes| D
    F -->|No| G[6. git push origin 브랜치이름]
    G --> H[7. GitHub에서 PR 생성]
    H --> I[8. 리뷰 & 머지]
```

**실제 터미널 명령어 순서:**

```bash
# 1. 원본 저장소에서 최신 코드를 받아옵니다
git checkout main
git pull upstream main

# 2. 새로운 작업 브랜치를 만듭니다
git checkout -b feat/issue-12-add-bus-adapter

# 3. 코드를 수정하고 변경 사항을 기록(커밋)합니다
git status --short
git add -p  # 새 파일은 git add <path> 로 따로 추가하세요
git diff --cached
git commit -m "feat: add bus arrival adapter skeleton"

# 4. 내 GitHub 저장소로 올립니다
git push origin feat/issue-12-add-bus-adapter

# 5. GitHub 웹사이트에서 'Compare & pull request' 버튼을 눌러 PR을 생성합니다.
```

### 3-5. 제목과 커밋 메시지 규칙
이슈·PR·최종 커밋 제목의 **정본은 [POLICY 2.1.3](docs/governance/POLICY.md)** 입니다 — 형식,
허용 type 11개, 금지 접두사, 이슈 번호 위치가 모두 거기 있습니다. 요약하면:

- `type: description` 또는 `type(scope): description`, 영어, 끝에 마침표 없음
  (예: `fix: handle empty XML response`, `feat(datasets): add air quality spec`)
- PR 제목이 squash 병합의 커밋 제목이, **PR 본문이 커밋 본문**이 되므로 **PR 제목만** 규칙을
  지키면 됩니다. PR 제목은 영어·100자 이하이고, 제목 어디에도 이슈 번호를 쓰지 않습니다 —
  `PR title` 체크가 병합을 막습니다. 브랜치 안의 개별 커밋 메시지는 기본 브랜치에 남지 않으므로
  자유지만 '무엇을 왜 바꿨는지' 쓰기를 권합니다. 공동 작성자는 PR 본문에 `Co-authored-by:` 로.
- 이슈 번호는 본문에 `Refs #N`으로 연결합니다. 완료 조건과 필요한 검증을 충족하면 `Closes #N`을 사용합니다.

### 3-6. 절대 금지 사항
- **`main` 브랜치에 직접 push 금지**: 모든 작업은 브랜치에서 진행하세요.
- **`git push --force` 금지**: 특히 `main` 브랜치나 공유 브랜치에는 절대 사용하지 마세요.
- **타인의 브랜치 건드리지 않기**: 내가 만들지 않은 브랜치를 삭제하거나 이름을 바꾸지 마세요.
- **모르면 물어보기**: 추측해서 실행하지 말고, 이슈나 채팅방에 질문하세요.

### 3-7. PR 올리기 전 최종 체크리스트
이 4가지 명령어가 모두 성공해야 PR이 승인될 수 있습니다.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
```


## 4. 코딩 규칙 (Coding Convention)

우리는 깨끗한 코드를 유지하기 위해 몇 가지 규칙을 지킵니다.

- **타입 힌트**: 모든 함수에는 타입을 명시해야 합니다. `Any` 타입은 사용하지 않습니다.
- **문서화 (Docstring)**: 함수나 클래스가 무엇을 하는지 간단한 설명을 적어주세요.
- **포맷팅**: `uv run ruff format .` 명령어로 코드 스타일을 자동으로 맞출 수 있습니다.
- **Import**: 파일 맨 위에 `from __future__ import annotations`를 추가해 주세요.

## 5. 내가 할 일에 따라 수정할 파일 찾기

### 프로젝트 파일 구조 한눈에 보기

```text
kpubdata/
├── src/kpubdata/
│   ├── providers/          ← ⭐ 어댑터 코드 (가장 자주 수정)
│   │   ├── seoul/           ← 서울 열린데이터광장 어댑터
│   │   │   ├── __init__.py
│   │   │   ├── adapter.py   ← 핵심 로직 (API 호출, 파싱)
│   │   │   └── catalogue.json ← 데이터셋 목록 정의
│   │   ├── datago/          ← 공공데이터포털 어댑터
│   │   ├── bok/             ← 한국은행 어댑터
│   │   └── ...              ← 기관별 폴더
│   ├── core/               ← 핵심 추상 클래스 (수정 드묾)
│   ├── transport/           ← HTTP 통신 (수정 드묾)
│   ├── client.py            ← 사용자 진입점
│   └── exceptions.py        ← 공통 에러
├── tests/
│   ├── fixtures/            ← ⭐ API 응답 샘플 (JSON 파일)
│   │   └── seoul/           ← 기관별 폴더
│   ├── unit/providers/      ← ⭐ 유닛 테스트
│   │   └── seoul/
│   │       └── test_adapter.py
│   └── contract/            ← ⭐ 계약 테스트 (표준 인터페이스 검증)
│       └── test_seoul.py
├── docs/providers/          ← ⭐ 기관별 사용 문서
│   └── seoul.md
├── SUPPORTED_DATA.md        ← 데이터셋별 지원 현황
├── CONTRIBUTING.md          ← 이 파일!
└── README.md
```

### 시나리오별 "어디를 수정해야 하나요?"

#### 📝 시나리오 A: 문서만 수정하고 싶어요 (가장 쉬움)

| 하고 싶은 일 | 수정할 파일 |
|---|---|
| README 오타 수정 | `README.md` |
| 사용 예제 추가 | `docs/providers/<기관>.md` |
| 지원 현황 확인 | `SUPPORTED_DATA.md`의 상태·검증·날짜는 자동으로 생성합니다. 변경 절차는 [AGENTS.md](AGENTS.md)를 참고하세요. |

#### 🔧 시나리오 B: 기존 어댑터에 새 데이터셋 추가

[지원 목록](SUPPORTED_DATA.md)과 기존 이슈에서 같은 데이터셋을 먼저 확인합니다.
이미 있는 데이터셋이면 기존 테스트를 재현하고 문제가 발생한 조건을 기록해 주세요.
새 데이터셋을 요청하려면 [공식 문서와 필요한 조회 조건](https://github.com/kpubdata-lab/kpubdata/issues/new?template=dataset-request.yml)을 알려 주세요.

#### 🚀 시나리오 C: 완전히 새로운 기관 어댑터 추가

같은 기관의 기존 어댑터와 [어댑터 계약](PROVIDER_ADAPTER_CONTRACT.md)을 먼저 확인합니다.
기존 방식으로 표현할 수 없는 인증, 응답 구조, 페이지 처리와 이용 조건을 이슈에서 논의합니다.

## 6. 첫 번째 어댑터(Adapter) 추가하기 — 상세 가이드

1. 기존 기관의 데이터셋은 [AGENTS.md의 데이터셋 절차](AGENTS.md)에 따라
   `src/kpubdata/specs/`의 기존 정의와 비교합니다. 별도 어댑터가 필요한 경우
   `src/kpubdata/providers/`의 구현, 단위 테스트와 계약 테스트를 함께 확인합니다.
2. API 키 없이 [저장된 예제로 실습](docs/tutorial-ai-agent-workflow.md)하거나 기존 어댑터의 검사를 실행합니다.

   ```bash
   uv run pytest tests/unit/providers/seoul/ tests/contract/test_seoul.py
   ```

3. 새 실응답이 필요하면 [실제 API 검증 절차](docs/manual-live-smoke.md)를 따릅니다.
   기록용 샘플을 직접 만들거나 수정하지 않습니다. 기관 승인이나 안전한 호출 경로를 확인할 수 없으면
   검증하지 못한 범위를 기록하고 유지관리자에게 문의합니다.
4. 지원 범위가 달라질 때는 [AGENTS.md](AGENTS.md)의 생성 명령에 따라 목록과 메타데이터를 갱신합니다.
   사양 기반 데이터셋은 `make verify DATASET=datago.apt_trade`처럼 해당 데이터셋 ID로 검증합니다.
   샘플 재생과 실제 API 검증 결과는 따로 기록합니다.

## 7. PR 가이드 및 체크리스트

PR 제목은 `docs: clarify the apartment data example`처럼 영어 Conventional Commits 형식으로 씁니다.
이슈 번호는 본문에 넣습니다. [PR 양식](.github/PULL_REQUEST_TEMPLATE.md)에 맞춰 다음을 확인하세요.

- [ ] 어떤 문제를 해결하는지, 어느 범위까지 변경했는지 적었습니다.
- [ ] 마지막 커밋에서 돌린 검사와 결과, 생략한 검사와 이유, 남은 위험을 구분했습니다.
- [ ] AI가 실질적으로 참여했다면 맡긴 일과 사람이 확인한 범위를 적었습니다.
- [ ] 키, 인증 URL, 개인정보, 비공개 응답이 포함되지 않았습니다.
- [ ] 지원 범위가 달라졌다면 관련 문서와 생성 결과를 갱신했습니다.

## 8. 자주 하는 실수와 해결법

| 실수 | 원인 | 해결 |
|---|---|---|
| `ModuleNotFoundError` | 환경 설정 안 됨 | `uv sync --extra dev` 다시 실행 |
| `ruff` 오류 | 코드 스타일 불일치 | `uv run ruff format .`으로 자동 수정 |
| `mypy` 타입 오류 | 타입 힌트 누락 | 함수 인자/반환값에 타입 추가 |
| 테스트 실패 | fixture 파일 경로 오류 | `tests/fixtures/<기관>/` 경로 확인 |
| `git push` 거부 | main에 직접 push 시도 | 브랜치 만들어서 push |

## 9. AI 에이전트를 활용한 기여 워크플로우

개인 도구 사용은 선택 사항입니다. 도구 없이 기여할 때도 동일한 품질 기준을 적용합니다.

1. 담당자, 먼저 참여 의사를 남긴 사람, 겹치는 PR을 확인합니다.
2. 직접 해결할 범위와 기대 결과를 정합니다. 개인 도구를 쓴다면 먼저 변경 계획을 설명해 달라고 요청하세요.
3. 변경 내용을 직접 읽고 검사를 실행합니다. 결과를 설명할 수 있는 범위만 제출합니다.
4. 리뷰 의견에 따라 수정했다면 최신 커밋을 다시 확인합니다. 자체 점검은 독립 리뷰와 구분합니다.

운영·자율 에이전트는 [정책 13.1절](docs/governance/POLICY.md)에 따라 명시적으로 허가된 일반 이슈에서만
책임자와 작업 범위를 확인한 뒤 활동합니다. 라벨이나 일괄 지시로 허가를 추정하지 않습니다.
보호 여부나 권한이 불분명하면 아무 조치 없이 중단합니다. 작업 허가만으로 워크플로 승인,
비밀정보 접근, 병합, 배포·게시 권한을 얻지 않습니다.

[실습과 개인 도구 활용 예시](docs/tutorial-ai-agent-workflow.md)

## 10. 도움 요청하기

모르는 것이 있다면 언제든 GitHub Issues에 질문을 남기세요. "이게 뭐죠?", "설치가 안 돼요" 같은 질문도 환영합니다. 누구나 처음은 어렵습니다. 함께 해결해 나가요!

---

## 관련 문서

### 이 저장소 내 문서
| 문서 | 설명 |
| :--- | :--- |
| [AGENTS.md](./AGENTS.md) | 에이전트 및 개발 규칙 가이드 |
| [ARCHITECTURE.md](./ARCHITECTURE.md) | 시스템 아키텍처 설계 |
| [PROVIDER_ADAPTER_CONTRACT.md](./PROVIDER_ADAPTER_CONTRACT.md) | 어댑터 구현 규약 (필독!) |
| [ROADMAP.md](./ROADMAP.md) | 프로젝트 로드맵 및 단계별 계획 |
| [API_SPEC.md](./API_SPEC.md) | 파이썬 API 명세 |

### KPubData Product Family
| 저장소 | 문서 | 설명 |
| :--- | :--- | :--- |
| [kpubdata-builder](https://github.com/kpubdata-lab/kpubdata-builder) | [CONTRIBUTING.md](https://github.com/kpubdata-lab/kpubdata-builder/blob/main/CONTRIBUTING.md) | Builder 기여 가이드 |
| [kpubdata-studio](https://github.com/kpubdata-lab/kpubdata-studio) | [CONTRIBUTING.md](https://github.com/kpubdata-lab/kpubdata-studio/blob/main/CONTRIBUTING.md) | Studio 기여 가이드 |

## SDK merge verification

Routine pull requests run the full test suite with coverage and a clean wheel
install on Python 3.12. Pushes to `main` and release PRs from `release/` or
`release-please--branches--main` prefixes run both checks on Python 3.11–3.14.
Security checks keep their own schedule and version matrix.

Opening, reopening or pushing to a PR targeting `main` starts CI. Editing the
title or description runs the title check without restarting CI. Labels do
not trigger CI. If you retarget a PR to `main`, reopen it or push a new commit
and verify the checks against the new base before merging.

[POLICY §14.1](docs/governance/POLICY.md) retains the required `CI gate` and
`PR title` checks. The SDK does not require a separate human approval for
`review:R3`. Record tests on the latest commit, independent risk-review evidence
for substantive changes and known limitations. Never present self-review or automation as human approval.
Release, publication and deployment require separate authority.
