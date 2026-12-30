<!--
PR 제목은 Conventional Commits 형식이어야 합니다 — `PR title` 체크가 검사합니다(POLICY 2.1.3).
type: feat fix docs test perf refactor ci build chore style revert — 규칙 정본: docs/governance/POLICY.md 2.1.3
이슈 번호는 제목이 아니라 본문에 적습니다 (Closes #123). squash 병합이 PR 번호를 붙입니다.
예) feat: add KOSIS provider adapter
-->

<!-- 완료 조건과 필요한 검증을 모두 충족하면 Closes #N, 진행 중이면 Refs #N. -->

## 문제
<!-- 무엇이 잘못됐거나 무엇이 필요한지 — 대부분의 PR은 한두 문장이면 충분하다. -->

## 변경 내용
<!-- 무엇을 어떻게 바꿨는지 -->

## 검증
<!-- 실행한 검사와 관측 결과, 생략한 검사와 이유, 남은 위험을 기록하세요. -->
<!-- 저장된 샘플 재생과 실제 API 확인을 구분하세요. 키·인증 URL·개인정보·비공개 응답은 제외하세요. -->
<!-- 검증 수준은 뜻을 먼저 씁니다. 단위 테스트(V1), 재생·계약 테스트(V2). docs/governance/POLICY.md#codes -->

<!-- AI가 실질적으로 참여한 경우에만 맡긴 역할과 사람이 직접 확인한 범위를 적어 주세요. 도구명은 선택 사항입니다. -->
<!-- 운영·자율 에이전트 작업이면 책임자와 해당 일반 이슈의 허가 범위도 적어 주세요. -->

## SDK review evidence

<!-- SDK owner decision: mandatory `review:R3` human approval is retired. CI gate and
PR title still apply; do not fabricate human APPROVED reviews or test results. -->
- Reviewed head / independent reviewer:
- Findings, resolutions and verification gaps:
<!-- Merge authority does not authorize release, publication or deployment. -->
