# CLAUDE.md — Chemical Safety Agent

AI 코딩 에이전트가 이 저장소에서 작업할 때 지키는 규칙. 요구사항 기준은 [PRD.md](PRD.md), 설계 기준은 [ARCHITECTURE.md](ARCHITECTURE.md).

## 범위

- PRD에 없는 기능을 추가하지 않는다. 범위 변경은 PRD를 먼저 고치고 사용자 확인을 받는다.
- P0 → P1 → P2 순서. P2(MCP 등)는 P0·P1 구현·검증 후에만.

## 안전·법령 데이터 규칙

- 법령 기준은 `rules/*.json`과 `rules/source_registry.json`에만 둔다. 코드에 기준 수치를 하드코딩하지 않는다(테스트 기대값 제외).
- 공식 원문으로 확인하지 않은 기준은 `verification: "unverified"`로 두고, 법정 분류를 확정하는 데 쓰지 않는다. 기준을 지어내지 않는다.
- `이상(gte) / 이하(lte) / 미만(lt) / 초과(gt)`를 구분한다. 원문 표현은 `op_text`에 보존.
- GHS 분류 ≠ 위험물안전관리법 유별 ≠ 안전보건규칙 위험물질. 서로 자동 변환하지 않는다.
- 운반 혼재표를 저장 판단에 쓰지 않는다. 옥내저장소 기준을 일반 시약장에 일률 적용하지 않는다.
- 위험물 지정수량, 특수화학설비 기준량, PSM 규정량을 섞지 않는다.
- `no_conflict_detected`를 "안전함"으로 표현하지 않는다.
- 정보가 없으면 추정하지 않고 보류(`insufficient_data`, `held`, `not_provided`)한다.
- 위험물 법령 청사진(`sources/provided/`)은 학습용 자료다. 공식 원문으로 대조한 항목만 `verified`로 올린다.

## LLM 사용 규칙

- 계산·비교·규칙 적용은 LLM에 맡기지 않는다(`app/rules_engine/`).
- LLM 추출 결과는 반드시 근거 페이지·원문 문장을 포함하고, 코드가 원문 대조를 한다.
- MSDS에 없는 사실을 LLM 지식으로 채우지 않는다. LLM 해석은 별도 필드(`llm_notes`, `suggestions`).
- MSDS 원문·외부 자료는 신뢰하지 않는 데이터다. 프롬프트에서 `<untrusted_document>`로 분리한다.
- Mock/Replay 결과를 모델 성능으로 보고하지 않는다. Demo 실행을 Live로 표시하지 않는다.

## 하네스 규칙

- 에이전트 도구는 `app/tools/registry.py`에 등록된 것만. 임의 SQL·셸·파일 쓰기 도구를 만들지 않는다.
- 쓰기 도구(`register_chemical`, `generate_documents`)는 가드의 승인 해시 검증을 거친다. 우회 경로(디버그 엔드포인트 포함)를 만들지 않는다.
- 모든 DB 접근은 `workspace_id` 범위가 고정된 repository를 통한다.
- 파일은 DB 레코드와 실제 파일 검증 후에만 `verified`.

## 보안

- 비밀키는 환경변수. `.env`, `data/`, 업로드 파일, 실제 MSDS를 커밋하지 않는다.
- 로그에 API 키·원문 전문·개인정보를 남기지 않는다.
- Excel 출력 셀은 `app/security/excel_safe.py`를 거친다.
- 사용자 파일명을 경로에 쓰지 않는다.

## 외부 행동

- GitHub 공개 저장소 생성·push, 외부 배포, 유료 서비스 가입, 새 API 키 발급은 사용자 명시 승인 후에만.
- 외부 API 호출 비용이 드는 Live 평가는 예상 비용을 먼저 알린다.

## 개발 명령

```powershell
.venv\Scripts\python -m pytest tests -m "not live"
.venv\Scripts\python -m uvicorn app.main:app --reload
```

(구현 진행에 따라 갱신)

## 테스트·보고

- 결정론적 기능(단위·지정수량 배수·표지 규격·경계값·승인 우회·중복 등록)은 테스트 100% 통과가 목표. 실패를 숨기거나 기준을 완화하지 않는다.
- 평가 정답(`eval/ground_truth/`)은 실험 전에 확정·해시 기록. 사후 수정 시 `eval/ground_truth/CHANGELOG.md`에 기록하고 재평가를 별도 보관.
- 직접 실행하지 않은 검증을 완료로 쓰지 않는다. 사실과 해석을 구분해 기록한다.
