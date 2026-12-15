# 모델·하네스 비교 계획 (E0–E3 보존 + 모델 비교 분리)

작성 2026-12-14. 기존 PRD의 E0–E3(하네스 단계 비교)는 그대로 둔다. 여기에 **모델 차이**와 **하네스 개선**을 섞지 않도록 별도의 비교 축을 추가한다.

## 1. 비교 구성 (5개)

| ID | 구성 | 모델 | 하네스 수준 | E 단계 대응 |
|---|---|---|---|---|
| M-C | Cloud model | Gemini (무료 등급, 확인된 모델 1개) | 전체 하네스 | E3 |
| M-L0 | Local model alone | qwen3.5:4b | 단일 프롬프트, 규칙·검증 없음 | E0 |
| M-L2 | Local + deterministic rules | qwen3.5:4b | 구조화 추출 + 규칙 엔진·재고 (가드·재시도·승인검증 없음) | E2 |
| M-L3 | Local + complete harness | qwen3.5:4b | 전체 하네스 (근거 대조, 재시도, 질문, 가드, 승인) | E3 |
| M-LH | Local + selective cloud escalation | qwen3.5:4b + Gemini | E3 + Hybrid 보완 | E3+ |

읽는 법:
- **모델 차이**: M-C vs M-L3 (하네스 동일)
- **하네스 효과**: M-L0 → M-L2 → M-L3 (모델 동일)
- **선택적 외부 보완 효과**: M-L3 vs M-LH. 외부로 보낸 그룹 수와 한도 사용량을 함께 보고한다.

E1(구조화+도구, 규칙 없음)은 E0와 E2 사이의 중간 단계다. 정보가 적어 모델 비교 축에서는 빼고, 하네스 단계 비교(E0–E3)에서만 유지한다.

## 2. 공통 조건

- 문서: 같은 평가 문서 세트 (합성 SDS + 사용자가 허가한 공개 실제 SDS). **Cloud·Hybrid에는 가상·공개·허가 자료만** 보낸다.
- 채점: `answer_key_draft_v2.json` 기준 4범주 (confirmed / acceptable_conditional / missing_info / unresolved) + 필드 단위 추출 정확도·근거 정확도(`eval/local_pilot.py`의 `score`).
- 모든 실행은 trace를 보존한다. Demo(재생) 결과는 실행 성능으로 집계하지 않는다.

## 3. 순서와 한도

1. Local 파일럿 (3문서) — 완료 2026-12-14, 결과 `docs/llm_strategy_report.md`
2. Local 전체: M-L3 → M-L2 → M-L0 (외부 호출 없음, 시간만 소요)
3. 한도 요구량 계산 → 소유자가 AI Studio에서 확인한 한도와 대조
4. 소규모 Cloud 비교 (M-C, 3문서) — **한도 안에서만**
5. Hybrid (M-LH) — 로컬 실패가 실제로 나온 문서만
6. Cloud 전체 비교는 4단계의 실측 사용량으로 일정을 정한 뒤에만 실행한다 (하루 RPD를 넘기지 않도록 날짜를 나눔).

## 4. 피할 것

- Cloud에서 모든 구성을 돌리지 않는다. Cloud는 M-C와 M-LH의 보완 호출에만 쓴다.
- 반복 실행 수(시드)는 Local에서만 늘린다 (temperature 0이어도 Ollama 출력 변동 여부 확인).
