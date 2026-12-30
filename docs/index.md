# KPubData SDK

한국 공공데이터를 Python으로 검색하고 조회합니다.
기관별 인증, 응답 형식과 페이지 처리는 SDK가 담당합니다.

## 아파트 거래 자료를 CSV로 만들기

[서울 아파트 거래 데이터](https://huggingface.co/datasets/kpubdata/seoul-apartment-trades)를 보다가 다른 지역이나 기간이 궁금해졌다면
[종로구 실습](quickstart.md)으로 시작하세요.

1. **키 없이 실습하기**  저장된 2024년 1월 신고 내역을 읽고, 해제 표시를 포함한 CSV를 저장합니다.
2. **내 지역 조회하기**  해당 API의 활용신청을 승인받고 내 컴퓨터에서 지역과 월을 바꿉니다.
3. **결과 확인하기**  저장한 행 수와 기관의 전체 건수를 비교합니다.

## 설치해서 다른 데이터 찾기

Python 3.11 이상에서 다음 명령으로 카탈로그를 검색할 수 있습니다.

```bash
pip install kpubdata
kpubdata datasets list --search 아파트
```

- [데이터셋별 검증 상태](status.md) · [CLI](cli.md) · [API 키 설정](environment-variables.md)
- [예제 모음](dataset-examples.md) · [데이터셋 검색](cookbook/discovery.md)

## 함께 개발하기

직접 기여하거나 자신의 AI 도구를 활용해도 됩니다. 초급자 과제는 사람이 맡습니다.

[첫 기여 찾기](https://github.com/kpubdata-lab/kpubdata/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) · [기여 절차](contributing.md) · [기여 연습](tutorial-ai-agent-workflow.md)
