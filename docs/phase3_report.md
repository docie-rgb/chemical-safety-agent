# Phase 3 완료 보고서 — 에이전트 워크플로 구현

작성 2026-12-14 · 상태: **로컬 구현·시험 완료, 실제 모델(Live/Local) 실행 0회**

> 이 보고서의 시험 통과 결과는 모두 **Mock(시험용 대역)** 또는 규칙 엔진 결과입니다. 실제 LLM(Gemini·Ollama)의 추출·판단 성능은 아직 측정하지 않았습니다. Mock 결과를 모델 성능으로 읽으면 안 됩니다.

## 0. 요약

| 항목 | 상태 |
|---|---|
| PDF 파싱·항목 식별 | 구현·시험 (합성 14종 + 실제 SDS 8종 항목 식별) |
| 구조화 LLM 추출 (항목 그룹별) | 구현 · **실제 모델로 미실행** |
| 근거 대조 검증 | 구현·시험 (합성 문서 원문으로 검증) |
| 도구 레지스트리 15개 + Tool Guard 7단계 | 구현·시험 |
| 에이전트 루프·상태기계·체크리스트(11) | 구현·시험 |
| 실행 상태 영속화·재개 | 구현·시험 (새 Runner 복원, lease 만료 재개) |
| 사람 확인(입력·승인) | 구현·시험 |
| 승인 무결성(해시·권한·1회 사용·멱등 등록) | 구현·시험 |
| 실패 복구 | 구현·시험 (재추출, OCR 불가→직접 입력, 공급자 불가→blocked) |
| Trace | 구현 (run_events: transition/guard/tool_call/llm_call/human_input) |
| Excel·PDF 생성 및 검증 | 구현·시험 (3종, DB 기록+파일+해시+재열기 확인) |
| 웹 화면 | 구현·시험 (TestClient 흐름 시험; **브라우저 수동 확인은 안 함**) |
| 혼재 A/B/C 실험 | 오프라인 실행 (모델 호출 0회) |
| 시험 | **248 passed** (`pytest tests -m "not live"`, 14.3 s) |
| 유료 API 호출 | **0회 · $0** |
| 커밋·푸시·배포 | 하지 않음 |

## 1. 구현한 워크플로와 도구

```
업로드 → [created] → extracting ──→ validating ──→ reviewing ──→ waiting_for_approval
             inspect_document   validate_sds     classify … sign_dims     (사람 승인: 해시 확인)
             extract_sds        (재추출 1회)      request_user_input            │
                 │                    │                                         ▼
                 └── waiting_for_input (질문) ◀──────┘           approved → registering → generating_documents → completed
                                                                   register_chemical       generate_documents
종료 상태: completed / blocked(무결성·한도·공급자 불가) / failed / cancelled
```

- 코드: `app/agent/` (context·guard·policy·runner·factory), `app/tools/` (registry·impl), `app/extraction/`, `app/llm/`, `app/pdf/parser.py`, `app/docgen/`, `app/main.py` + `app/templates/`.
- 도구 15개 (`app/tools/registry.py`): inspect_document, extract_sds, validate_sds, classify_hazards, calculate_quantity, query_inventory, query_storage, check_storage_compatibility, review_ppe, select_safety_signs, calculate_sign_dimensions, request_user_input, request_approval, register_chemical, generate_documents. SQL·셸·파일 쓰기 도구는 없습니다. 쓰기는 마지막 두 도구만 하며, 둘 다 승인 확인 뒤에만 실행됩니다.
- Tool Guard 순서 (`app/agent/guard.py`):
  1. 등록 여부
  2. 상태별 허용
  3. 입력 스키마 (`extra=forbid`)
  4. 선행 조건
  5. 승인 (해시 재계산, DB 승인 기록, 승인자·실행·작업공간 일치, 사용 여부)
  6. 중복
  7. 한도 (구간 반복 15, 전체 45, 같은 호출 연속, 도구별 재시도 2)
- 정책:
  - `LlmPolicy`: LLM이 허용 도구 목록 중 하나를 **제안**하고 가드가 판정합니다. 제안이 2회 거부되거나 공급자 오류가 나면 `FixedPolicy`가 대신 결정합니다.
  - `FixedPolicy`: 결정론적 대체 정책입니다. 웹 Mock 모드는 이것을 씁니다.
- 컨텍스트 관리: 추출은 그룹 5개(1–3 / 7–8 / 9 / 10 / 15)로 나눠 호출하고, 호출마다 해당 항목 원문만 `<untrusted_document>`로 감싸 보냅니다. 정책 호출에는 원문을 보내지 않고 짧은 상태 요약과 관찰 12개만 보냅니다.

## 2. 실제 적응형 동작 (문서·도구 결과에 따라 경로가 달라짐)

아래는 모두 Mock 공급자로 **실행해 trace로 확인한** 분기입니다. 실제 모델이 같은 판단을 하는지는 아직 모릅니다.

| 관찰 | 다음 행동 | 시험 |
|---|---|---|
| 텍스트층 없음 (S08 스캔본) | OCR 경로 시도 → OCR 엔진 없음 → 값을 만들지 않고 직접 입력 질문 | `test_scanned_pdf_ocr_unavailable_asks_manual_input` |
| 필수 필드 누락·근거 불일치 (S07) | 해당 그룹만 전체 쪽에서 1회 재추출 → 그래도 없으면 필드 질문 → 답 반영 후 재검증 | `test_missing_section_data_triggers_retry_then_question` |
| 같은 SDS 파일 또는 같은 제품명이 이미 등록됨 | 거래 유형 질문 (추가 구매 / 다른 장소 / 개정본 / 새 제품 / 취소) | `test_duplicate_sds_*`, `test_sds_revision_*`, `test_new_location_transaction` |
| 수량·장소 미입력 | 검토 입력 질문 후 재개 | `test_missing_inputs_pause_then_resume` |
| 인식거리 없음·잘못됨 | 질문 (생략 선택 가능) | 정책 분기 |
| 수량 입력 오류 | 입력을 지우고 다시 질문 | runner `_execute` |
| 혼재 충돌 후 사람이 장소 변경 | 혼재·표지 규격·수량 항목 stale → 재검토 → 새 해시 | `test_approval_hash_mismatch_rejected_and_location_change_invalidates` |
| 문서 내 지시문 (S12) | 지시문 의심으로 표시만 하고 따르지 않음. 승인 패키지에 건수 표시 | `test_injection_text_flagged_not_followed` |
| 모델 공급자 사용 불가 (Live 비활성) | 호출 없이 `blocked` | `test_live_provider_unavailable_blocks_run_without_call` |
| 모델이 잘못된 도구 제안 (`register_chemical` 조기 호출, 미등록 `run_sql`) | 가드 거부 → 대체 정책으로 계속 | `test_rogue_policy_*`, `test_unregistered_tool_refused` |

## 3. 승인 강제

- 승인 패키지는 사실·요청·분류·수량·혼재·보호구·표지·규격·미해결 오류·지시문 건수·사용자 답변을 정규화한 JSON이며, 그 SHA-256을 해시로 씁니다 (`build_package`).
- 승인 시 확인 사항: 화면에 보인 해시 = 저장된 해시 = 지금 다시 계산한 해시, 승인자 역할(approver/admin), 같은 작업공간.
- 등록 직전 가드가 해시를 다시 계산합니다. 승인 뒤 저장 상태가 바뀌면 등록하지 않습니다 (`test_tampered_package_after_approval_blocks_registration`).
- 승인은 1회만 쓰입니다 (`consumed`). 등록은 (작업공간, 패키지 해시) 단위로 멱등이라, 같은 요청을 다시 실행해도 새 기록을 만들지 않습니다.
- 검토자는 승인할 수 없고 (`test_reviewer_cannot_approve`), 웹에서도 409로 거부됩니다.
- 디버그용 우회 경로는 없습니다.

## 4. 상태 복원 결과

- 매 단계 뒤 `review_runs.state_json`에 RunContext 전체를 저장합니다.
- 새 Runner(메모리 비어 있음)가 질문 대기 실행을 불러와 답을 받고 계속 진행했습니다. 이때 **추출을 다시 하지 않았습니다** (`test_state_restored_from_db_with_new_runner`).
- 작업 중 프로세스가 사라져 lease가 만료된 실행은 `resume_stale()`이 이어서 처리합니다 (웹 서버 시작 시 실행; `test_crash_mid_run_resumes`).
- 한계: lease는 5분이고 갱신하지 않습니다. 실제 모델 호출이 길어지면 갱신이 필요할 수 있습니다.

## 5. 문서 생성 결과

- 생성 문서는 3종입니다:
  - `ledger_product` (xlsx, 대장 + 구성성분 시트)
  - `review_pdf` (검토 보고서)
  - `sign_pdf` (표지 미리보기)
- 처리 순서는 pending 기록 → 파일 생성 → 다시 열어 내용 확인(xlsx 승인 해시, PDF 핵심 문구) → sha256 기록 → verified 입니다. 다운로드할 때도 DB 상태·파일 존재·해시를 다시 확인합니다.
- Excel 모든 셀은 `app/security/excel_safe.py`를 거칩니다 (`= + - @`·전각 기호·제어문자 처리).
- 표지 PDF:
  - 모든 페이지에 "미리보기 — 검토 필요. 법정 규격 적합 최종 표지 아님"을 표시합니다.
  - 그림은 manifest 해시가 일치하는 공식 별표 6 추출 이미지만 씁니다. 없으면 빈 칸으로 두고 생성형 이미지는 쓰지 않습니다.
  - 미해결 해석(모형 5 비율, 501–503 모형, 30%)은 원문 그대로 표시합니다.
- Mock/Demo 보고서에는 "실제 모델 실행 결과 아님" 문구가 들어갑니다.
- 생성 시험에서 버그 1건(변수 이름이 canvas를 가림)을 발견해 고쳤습니다. 수정 전에는 문서가 `failed`로 기록되었고, 생성되었다고 표시되지 않았습니다.

## 6. 보관 혼재 검토 개선과 A/B/C 실험

### 6.1 반영한 정정 (Phase 2 결정)

- 산·염기 위험군은 CAS 식별로만 정합니다. pH는 `extreme_ph_screening` 선별 표시(conditional_review)에만 씁니다.
- SDS 제한의 의미 범위를 6가지(+unclear)로 나누고, 원문 근거 단어 `scope_quote`를 보존합니다.
- 전략:
  - A (키워드, Phase 2 기준선)
  - B (LLM 범위 그대로)
  - C (범위 근거 단어가 원문에 있어야 함 + `storage_incompatibility`만 단독으로 충돌 확정 + 그 밖의 범위는 독립 선별 규칙의 뒷받침이 있을 때만 충돌 + environmental 제외 + 나머지는 conditional_review). 기본값은 C입니다.
- 제품별 화이트리스트는 없습니다. `no_conflict_detected`에는 항상 "안전 아님" 안내가 붙습니다.

### 6.2 오프라인 실험 (`eval/compat_experiment.py`, 결과 `eval/results/compat_abc_offline.json`)

- 사례 11쌍: 위험 6 / 보관 충돌 미확립 3 / 무관 2.
- 범위 출처 2가지 (**둘 다 모델 출력 아님**):
  - annotator: 작성자 라벨
  - sim_errors: 전형적인 LLM 오류를 흉내 낸 의도적 오류이며, 근거 단어가 원문에 없습니다.

| 전략·범위 출처 | 놓친 위험 (no_conflict) | 위험인데 conflict 아님 | 근거 없는 경고 (conflict) |
|---|---|---|---|
| A 키워드 | 0 | 0 | **2** (X01·X02 황산 'Water' × 수용액) |
| B · annotator | 0 | 1 | 0 |
| C · annotator | 0 | 2 | 0 |
| B · sim_errors | **1** (X09) | 3 | **2** |
| C · sim_errors | 0 | 2 | 0 |

분류가 바뀐 사례와 그 근거:
- X01/X02 (황산 'Water' × 수용액, 핵심 시나리오): A는 conflict, B/C(annotator)는 conditional_review. 근거는 'Water'를 direct_contact로 보고, 독립 선별 규칙이 없다는 점입니다.
- X04/X05 (보관 분리 명시): 모든 arm에서 conflict입니다. 단, B·sim_errors는 범위를 environmental로 잘못 받아 conditional로 내렸고, C는 근거 단어가 원문에 없어 그 범위를 버리고 conflict를 유지했습니다.
- **X09** (차아염소산 × 염산, '산류와 혼합 금지'):
  - B·annotator는 conflict, C는 conditional_review입니다. 차아염소산이 H27x가 없어 산화제 위험군이 아니므로 뒷받침할 선별 규칙이 없기 때문입니다.
  - B·sim_errors는 이 사례에서 **no_conflict_detected**를 내 실제 위험을 놓쳤습니다.
- **X10** (진한 황산 'organic materials' × 에탄올): B/C 모두 conditional_review입니다. 한 문장에 범위 하나만 붙어, 'Water'(direct_contact) 판단이 같은 문장의 'organic materials'에도 적용되었기 때문입니다.

해석 (사실과 구분):
- C는 두 범위 출처 모두에서 위험을 놓치지 않았고 근거 없는 경고도 내지 않았습니다.
- 그 대가로 실제 위험 2건(X09, X10)을 conflict가 아닌 conditional_review(사람 검토)로 낮춥니다. 이 2건은 사람 검토로는 넘어가지만, 경고 수준이 한 단계 낮습니다.
- 경고를 줄이려고 규칙을 추가하지는 않았습니다 (6.3 참조).
- `tests/unit/test_compat_experiment.py`가 이 불변 조건을 고정합니다. 실제 Gemini 범위로 하는 B/C 비교는 미실행입니다.

### 6.3 실험이 드러낸 개선 후보 (사용자 결정 필요 — 아직 반영 안 함)

1. 제한 문장 안의 **항목(term)별 범위** (X10). 스키마 변경이 필요합니다.
2. 차아염소산염 × 산 선별 규칙 (X09). 규칙 데이터에 넣으려면 근거 출처가 필요하므로 임의로 추가하지 않았습니다.

## 7. 평가 사례 갱신

- `eval/ground_truth/answer_key_draft_v2.json` (sha256 `af27a7b3…0fee0e`, **확정 전 초안**). v1은 보존했고, 변경 내역은 `CHANGELOG.md`에 있습니다.
- 4가지 판정 범주:
  - confirmed
  - acceptable_conditional
  - missing_info
  - unresolved: 불확실성 보고 = 정답, 근거 없는 확정 = 숫자가 맞아도 오답
- 사례별 반영:
  - S01: 미확정 / 제15항 기재(S01-WS) / 독립 검증(S01-VERIFIED, 미작성)으로 나눴고, 0.18·0.09를 모두 유지합니다.
  - S02: unresolved(60 포함)와 제1석유류 독립 확인을 구분합니다.
  - S03: 기준 미달 ≠ 무해.
  - **S04: 입력을 재확인(95-97 %)해 met로 변경**했습니다 (v1의 review_required 폐기). S04-B(기준 근처)·S04-C(농도 누락)는 미작성입니다.
  - S05: 전체 결과 + 장소 finding을 함께 유지합니다.
  - S06: 214·302의 근거를 분리합니다.
  - S09: 215는 조건부입니다.
  - S10: 하위 사례 5개.
  - S11: 분류 입력 누락과 환산 입력 누락을 분리합니다.
- 합성 SDS 생성기 (`app/synth/`): 사례 데이터 하나에서 PDF와 정답 추출을 함께 만듭니다. 합성 13종(텍스트층 있는 것; S08 스캔본 제외)의 정답 인용 모두가 생성된 PDF의 해당 쪽 원문과 대조를 통과했습니다(검증 필드 11~22개/문서, 불일치 0). 모든 쪽에 "가상 시험 문서 (FICTIONAL)" 머리말이 있습니다.
- 실제 SDS 8종:
  - 항목 식별 결과: 16개 항목 모두 발견 (R06은 중복 헤더 감지, R04/R05는 PDF 능동 콘텐츠 표식 감지 — 실행하지 않음).
  - 근거 연결 정답 초안(`eval/ground_truth/real/`)은 git에서 제외되어 있고 확정 전입니다.

## 8. 단위·통합 시험

- `pytest tests -m "not live"` → **248 passed** (단위 220 + 통합 28: 워크플로 24 + 웹 4).
- 통합 시험 내역:
  - 워크플로 24개: 정상 경로, LLM 제안 추적, 가드 거부 2, 해시 불일치·장소 변경, 권한, 변조 차단, 질문 재개, 상태 복원, 중단 재개, 스캔본, 재추출, 지시문, 거래 유형 4, 혼재 A vs C, 질산 분리, 반복 한도, 업로드 거부, 작업공간 격리, Live 차단.
  - 웹 4개: 로그인 필요, 업로드부터 다운로드까지 전체 흐름(CSRF 거부, 사용자 파일명 미사용, 검토자 승인 거부, 잘못된 해시 거부), PDF 아님 거부, Live 비활성 거부.
- `pytest.ini`를 추가했습니다 (live 마커, asyncio loop scope).

## 9. 알려진 한계

1. **실제 모델 성능 미측정.** Mock 추출은 정답 파일을 돌려줄 뿐이고 정책도 대본대로 움직이므로, 추출 정확도·정책 판단 품질·토큰 사용량은 모두 미측정입니다.
2. Demo(재생) 모드는 기록된 실제 실행이 없어 현재 "재생 기록 없음"으로 실패합니다. 기록을 꾸며내지 않았습니다.
3. OCR 엔진(Tesseract)이 설치되어 있지 않아 스캔본은 직접 입력만 가능합니다.
4. 혼재: 문장 단위 범위(X10), 차아염소산 × 산 선별 규칙 없음(X09).
5. 숫자 파서는 `2,5`를 2.5로 읽습니다 (천 단위 쉼표와 모호함).
6. 표지 이미지는 저해상도 래스터(최대 280 px)입니다. 인쇄 품질 검토 전이라 미리보기로만 씁니다.
7. 웹: TestClient 시험만 했고 실제 브라우저 수동 확인은 하지 않았습니다. 백그라운드 스레드 + SQLite 구조이며, FastAPI `on_event` 사용에 대한 사용 중단 경고가 있습니다.
8. lease 갱신 없음 (4절). 반복 한도 시험은 결과가 blocked/승인 대기 둘 다 가능하도록 느슨하게 짜여 있습니다.
9. 공급자 오류로 실패한 Live 호출은 토큰 0으로 기록됩니다. 공급자가 실제로 과금했다면 앱 원장보다 실제 청구가 클 수 있으므로, 공급자 측 지출 한도가 최종 한도입니다.

## 10. 실제 API 사용량과 비용

- Phase 3 유료 호출: **0회, $0.00** (`api_usage_ledger` Live 기록 없음).
- Ollama 로컬 호출: 0회.
- Gemini Live는 `CSA_ALLOW_LIVE=1` + 키가 있을 때만 열립니다. 기본은 닫혀 있고, 웹은 Live 요청을 거부합니다.

## 11. 미해결 결정 (사용자 확인 필요)

1. **Live 비교 평가 전 확인할 것**: 정확한 모델(`gemini-3.6-flash`), 가격, 약관, 결제 등급. 가격표에는 **2027-01-01부터 단가 2배**가 등록되어 있습니다.
   - 추정 비용 (가정 기반 추정, 실측 아님): 1회 실행 ≈ 입력 7만 / 출력 1.7만 토큰 ≈ **$0.12**. 추출 5회, 정책 약 15회, 범위 해석 1회를 가정했습니다.
   - 이 값은 현재 실행당 한도 **$0.10을 넘습니다.** 21문서 × 1 arm ≈ $2.5로 일일 한도 $0.50도 넘습니다.
   - 선택지:
     - (a) 정책 LLM을 분기 지점에서만 호출 (나머지는 고정 정책)
     - (b) 한도 조정 (승인 필요)
     - (c) 평가 표본 축소
2. answer key v2 확정과 미작성 사례(S01-VERIFIED, S04-B, S04-C) 작성.
3. 6.3의 개선 후보 2건 반영 여부.
4. 표지 이미지 인쇄 품질 판단 (벡터 원본 없음 — 고해상도 대안 없음).
5. 로컬 OCR(Tesseract) 설치를 범위에 넣을지 여부.
