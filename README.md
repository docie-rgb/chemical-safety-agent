# Chemical Safety Agent — MSDS 기반 신규 화학제품 반입 검토 에이전트

> **교육용 개념 증명(PoC)** · 모두의연구소 AI 에이전트 과정 3기 Main Quest 5.
> 법정 판정이나 안전 확인을 대신하지 않는다. 모든 결과는 담당자 검토가 필요하다.

MSDS(SDS) PDF를 받아 다음 순서로 처리한다:
1. 항목을 근거(쪽·원문 인용)와 함께 추출한다.
2. 코드가 원문과 대조한다.
3. 결정론적 규칙으로 분류·수량·보관 혼재·보호구·표지 후보를 만든다.
4. 사람이 검토·승인한 뒤에만 DB에 등록하고 Excel 대장과 PDF(검토서·표지)를 생성한다.

요구사항은 [PRD.md](PRD.md), 설계는 [ARCHITECTURE.md](ARCHITECTURE.md)에 있다.

| 공개 데모 (가상 예제만) | 검토 패키지 (Local 실행) |
|---|---|
| ![](docs/screenshots/01_public_mode_home.jpg) | ![](docs/screenshots/02_review_package_local.jpg) |
| **승인 후 생성 문서·실행 기록** | **Recorded Demo (기록 재생, 원 공급자 표시)** |
| ![](docs/screenshots/03_completed_documents_trace.jpg) | ![](docs/screenshots/04_recorded_demo_trace.jpg) |

## 구조

- `app/extraction`: LLM 추출 (근거 필수, SDS는 `<untrusted_document>`로 분리)과 코드 검증 (인용 대조, 항목명, 성분표 완전성)
- `app/rules_engine`: 규칙 판정. 기준은 `rules/*.json`에만 둔다. GHS, 위험물안전관리법, 안전보건규칙은 서로 변환하지 않는다
- `app/agent`: 상태 기계 실행기와 정책
  - 정책 `gated`(기본): LLM은 근거 불일치 처리에서만 판단한다
  - 도구는 `app/tools/registry.py`에 등록된 것만 쓴다
  - 쓰기 도구는 승인 해시 검증을 거친다
- `app/llm`: 공급자 Local(Ollama), Cloud(Gemini 무료 등급), Recorded Demo(기록 재생), Mock(시험 대역)
  - 무료 등급 한도 가드는 fail-closed로 동작한다
- `app/web` (`app/main.py`): FastAPI + Jinja2 웹 화면
  - 가상 사용자 검토자·승인자, 작업공간 격리, CSRF, 실행 기록(trace) 화면을 제공한다

## 실행 모드

| 모드 | 의미 | 외부 전송 |
|---|---|---|
| Local | 로컬 Ollama `qwen3.5:4b` 실제 호출 | 없음 |
| Cloud | Gemini 무료 등급 실제 호출 (한도 확인·허용 전에는 차단) | 있음 (가상·허가 자료만) |
| Recorded Demo | 기록된 실제 실행 재생. 이번 실행에서 모델 호출 없음. 원 실행 공급자·모델·시각을 실행 기록에 표시 | 없음 |
| Mock | 결정론적 시험 대역. 모델이 아님 | 없음 |

공개 배포(`CSA_PUBLIC=1`)에서는 다음이 적용된다:
- 파일 업로드가 꺼지고 번들된 가상 예제(`config/public_samples.json`)만 받는다.
- Local·Hybrid 모드가 꺼진다. 소유자 PC의 Ollama를 노출하지 않는다.

Recorded Demo 기록(`demo/replay/`)은 S01의 로컬 실행(qwen3.5:4b, 2026-12-14) 1건이다. 다른 예제는 Demo로 재생할 수 없고, Cloud가 켜졌을 때만 실제로 실행된다.

## 공개 데모

- 주소: https://chemical-safety-agent-production.up.railway.app (Railway, 계정 등록 없이 가상 사용자로 접속)
- 2026-12-15 공개 URL 인수 시험 통과:
  - 업로드·Local 거부, Cloud 차단, CSRF 거부
  - S01 Recorded Demo: 질문 → 검토자 승인 거부·잘못된 해시 거부 → 승인자 승인 → 등록 → xlsx·PDF 생성 (한글 글꼴 NanumGothic 포함)
  - 메모리 약 90 MiB

## 실행 방법 (설치형, Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest tests -m "not live"
.venv\Scripts\python -m uvicorn app.main:app --reload
```

- Local 모드를 쓰려면 Ollama와 `ollama pull qwen3.5:4b`가 필요하다. `num_ctx` 8192, thinking 끔이 권장값이다.
- 환경변수 예시는 [.env.example](.env.example)에 있다. 실제 키는 넣지 않는다.
- 비공개 MSDS는 Local 모드로만 검토한다.

## 실제 결과 (요약)

상세 보고서는 [docs/local_evaluation_report.md](docs/local_evaluation_report.md)에 있다.

**시험**
- 자동 시험 316개 통과 (`pytest -m "not live"`)
- 브라우저 확인: S01 Local 실행에서 검토자 질문, 승인자만 승인, 등록, xlsx·PDF 생성까지 동작했다. 같은 흐름을 공개 설정의 Recorded Demo로 재생했다.

**로컬 모델 독립 평가 L1** (qwen3.5:4b, 실행 전 설정 동결)
- 합성 hold-out 12건: 필드 정밀도 79/79, 재현율 79/79
  - 합성 문서는 개발 세트와 같은 생성기로 만들었다. 실제보다 낙관적인 결과다.
- 실제 제조사 SDS 8건 (로컬만, 비공개): 정밀도 64/68, 재현율 63/91, 성분 재현율 16/18
- 8192 컨텍스트가 충분했다 (최대 3,654 토큰). 잘라내기는 없다.

**L1 이후 수정 (L2, L2.1)**
- 실제 SDS 정밀도 74/75, 재현율 73/91, 오수용 0
- 같은 문서로 결함을 찾고 고친 결과다. 독립 성능이 아니다.

**F4·F5 (보관 혼재 범위 검증, 국문 부분일치)**
- 수정했고 회귀 시험을 추가했다.
- 문서 데이터셋으로 재평가하지는 않았다.

**Gemini Cloud 검증**
- 아직 하지 않았다. 소유자가 무료 등급 한도를 확인한 뒤 가상 문서 최대 2건으로 확인한다.
- 유료 결제는 쓰지 않는다.

## 알려진 한계

- 실제 SDS 정답과 저장 제한 범위 라벨은 초안이다 (Claude 작성, 사람 독립 검토 없음).
- 평가의 사람 응답은 정답표로 만든 시뮬레이션이다. 사람 검토 성능이 아니다.
- 로컬 모델은 실제 SDS에서 다음을 자주 놓친다:
  - 개정일자 (4/8)
  - 다단 표의 H-code
  - 영업비밀 혼합물 성분
- 사용자 답변 검사는 형식·물리 범위만 본다. 그럴듯하게 틀린 값은 검출하지 못한다.
- 안전표지 그림문자 이미지는 재배포 허가가 확인되지 않아 저장소에 포함하지 않는다(`assets/private/`, git 제외). 공개 배포의 표지 PDF에는 그림 없이 텍스트로 표시된다.
- 스캔 PDF는 OCR이 없어 수동 입력으로 처리한다.
- 공개 데모의 방문자는 하나의 가상 작업공간과 가상 검토자·승인자 계정을 함께 쓴다. 다른 방문자의 데모 실행을 보고 승인할 수 있다. 가상 자료만 다루는 교육용 PoC이므로 방문자별 격리는 구현하지 않았다. 작업공간 간 격리는 구현·시험되어 있다.

## 데이터·보안 규칙

- `.env`, `data/`, 업로드 파일, 실제 MSDS, 실제 SDS 정답·결과는 커밋하지 않는다 (`.gitignore`).
- 시험 문서(`eval/datasets/synthetic/`)는 모두 가상이며 문서에 "FICTIONAL TEST DOCUMENT"가 표시되어 있다.
- 배포 방법은 [docs/deployment.md](docs/deployment.md)에 있다.
