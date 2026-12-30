# 사람과 AI 에이전트가 함께 만드는 KPubData SDK

공공데이터를 다루다 막힌 경험도 기여의 출발점입니다. 같은 지역의 자료를 연결할 때 코드 앞의 0이 사라졌다면,
어떤 데이터셋에서 어떤 값을 기대했는지 알려 주세요. API 키나 실데이터를 공유하지 않고도
[저장된 샘플로 문제를 확인](../tutorial-ai-agent-workflow.md)할 수 있습니다.

## 참여 방법

| 참여 방식 | 누가 무엇을 책임지나요? |
| --- | --- |
| 직접 기여 | 기여자가 문제를 고르고 변경 내용을 설명하고 결과를 확인합니다. AI 도구는 선택 사항입니다. |
| 개인 AI 도구 활용 | 기여자가 자신의 도구에 맡길 부분을 정하고 결과를 검토합니다. PR과 후속 수정도 기여자가 맡습니다. |
| 운영·자율 에이전트 | 책임자를 밝히고 저장소에서 명시적으로 허가한 일반 이슈의 범위 안에서만 작업합니다. |

참여 방식과 관계없이 정확성, 검증 결과, 호환성, 보안, 유지보수성을 함께 봅니다.
특정 모델이나 유료 도구를 요구하지 않습니다. 에이전트가 코드나 문서 작성에 실질적으로 참여했다면
맡긴 일과 사람이 확인한 범위를 PR에 적어 주세요. 기여자를 집계할 때는 실제 참여한 사람과 자동화 활동을 구분합니다.

## 첫 기여는 사람이 맡습니다

[열린 이슈](https://github.com/kpubdata-lab/kpubdata/issues)에서 `good first issue`, `difficulty:beginner` 또는
제목·본문·댓글에 초급자용이라고 표시된 과제를 찾아보세요. 담당자와 진행 중인 PR을 확인한 뒤
직접 참여 의사를 남겨 주세요. 도움이 필요하면 사람 메인테이너에게 질문해 주세요.

운영 에이전트의 역할은 초급자 과제를 발굴하고 최초 등록하는 데서 끝납니다.
그 뒤에는 해당 이슈와 연결된 PR·브랜치·후속 작업에 관여하지 않습니다.
담당자 지정, 라벨·본문 수정, 댓글·독촉, 구현, 리뷰·승인, 병합, 종료와 재개는 사람이 맡습니다.
일반 CI 검사는 계속 실행할 수 있습니다. 참여자가 자기 학습과 검증에 개인 도구를 쓰는 것도 자유입니다.

수동 데이터셋 실행 전에는 메인테이너가 댓글, 연결된 PR, 담당자를 직접 확인합니다.
실행 검사에서는 라벨·제목·본문에 있는 대표적인 보호 문구만 감지할 수 있습니다.
같은 저장소 PR의 Codex 재리뷰 요청 전에는 PR과 식별된 이슈의 라벨·제목·본문·일반 댓글을 확인합니다.
보호 문구가 있거나 조회에 실패하면 요청을 건너뜁니다. 별도 앱의 첫 리뷰, 인라인 대화, 링크 없는 작업은 이 검사 범위 밖입니다.
문구가 감지되지 않더라도 사람이 맡은 작업을 자동화에 넘길 수 없습니다.

## 일반 이슈를 에이전트에 맡길 때

- 책임자, 이슈별 허가, 작업 범위와 검증 방법을 확인합니다. 기존 담당자와 논의, 겹치는 PR을 먼저 살핍니다.
  라벨이나 일괄 처리 요청만으로 착수할 수 없습니다. 보호 여부나 권한이 불명확하면 아무 조치 없이 멈춥니다.
- API 키, 인증 정보가 든 URL, 개인정보, 비공개 응답을 입력하거나 게시하지 않습니다.
  기관별 이용 조건과 [실제 API 검증 절차](../manual-live-smoke.md)를 따릅니다.
- PR에는 실행한 검사와 관측 결과, 생략한 검사와 이유, 남은 위험을 기록합니다.
  작성자의 자체 점검과 독립 검토를 구분합니다. 자동 검토를 사람의 승인으로 기록하지 않습니다.
  이슈 작업 허가로 워크플로 실행 승인, 키 접근, 병합, 배포·게시 권한이 생기지 않습니다.

이 안내는 SDK에 적용됩니다. [운영 정책](POLICY.md)과 [기여 가이드](../contributing.md)에서 검증 및 병합 절차를 확인하세요.
다른 저장소는 각자의 기여 규칙을 따릅니다.

## English summary

Contribute directly or with optional tools you control. Explain what you changed, how you verified it and any material AI involvement.
The same quality standards apply to everyone. No paid tool or particular model is required.

After initial discovery and filing, project-operated and autonomous agents must leave newcomer issues and all linked work entirely to people.
Look for `good first issue`, `difficulty:beginner` or an explicit newcomer reservation in the discussion or issue text.
No automated assignment, edits, comments, reminders, implementation, review, approval, merge or closure. Ordinary CI may run.

For other SDK work, autonomous agents need issue-specific permission, an accountable operator and a bounded scope.
Check existing ownership and overlapping PRs first. Stop if unsure. Respect provider terms and keep secrets and private data out of prompts and reports.
Record real checks, gaps and risks. Never claim independent approval for your own work.
Existing CI, review and release controls still apply.
