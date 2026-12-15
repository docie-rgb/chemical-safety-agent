# Phase 2 완료 보고 (2026-12-14)

범위: 규칙 DB, 표지 라이브러리, DB 스키마·사용량 장부, 가상 사업장 시드, 결정론적 함수, 단위 테스트, 정답 초안, 실제 SDS 목록. 저장소는 로컬에만 있다(`git init`만 함, 커밋·push·배포 없음).

## 1. 구현한 파일·모듈

| 영역 | 파일 |
|---|---|
| 규칙 DB | `rules/source_registry.json`, `dangerous_goods.json`, `osh_hazards.json`, `transport_compatibility.json`, `storage_compatibility.json`, `safety_signs.json`, `sign_selection.json`, `sign_dimensions.json`, `ppe_review.json`, `hazmat_markings.json` |
| 규칙 엔진 | `app/rules_engine/` — `values.py`(Decimal·범위·3값 비교), `cas.py`, `units.py`, `facts.py`, `loader.py`(규칙 데이터 불변조건 검증), `quantity.py`, `classify.py`, `compatibility.py`, `sign_dimensions.py`, `signs.py`, `ppe.py` |
| DB | `app/db/models.py`(13개 테이블), `session.py`(SQLite WAL), `repository.py`(workspace 고정), `seed.py` |
| 비용 | `app/config.py`(한도), `app/llm/pricing.py`(시행일별 가격표), `app/llm/budget.py`(예약·정산·장부) |
| PDF | `app/pdf/ocr.py`(Tesseract 없으면 `manual_review_required`) |
| 시드 | `seed/fictional_workplace.json` (가상 표시) |
| 스크립트 | `scripts/build_blueprint_staging.py`(청사진 → 비공개 staging), `scripts/import_annex6_assets.py`(별표 6 이미지 → 비공개 폴더) |
| 자산 | `assets/sign_asset_manifest.json` (이미지는 `assets/private/`) |
| 평가 | `eval/ground_truth/answer_key_draft.json`, `ANSWER_KEY_REVIEW.md`, `CHANGELOG.md`; `eval/datasets/real/MANIFEST.md` |
| 테스트 | `tests/unit/` 7개 파일, 199개 |

## 2. 확인한 공식 출처

L1 산업안전보건법 시행규칙(별표 6·7·9, 제38·40조), L3 산업안전보건기준에 관한 규칙 별표 1·9, L4 위험물안전관리법 시행령 별표 1, L5 위험물안전관리법 제5조, L7 위험물안전관리법 시행규칙 별표 4·18·19, L8 위험물안전관리에 관한 세부기준 제13조, L10 MSDS 고시. L9 고압가스 안전관리법 시행규칙은 일부만 확인(partially_verified). 시행일과 URL은 `rules/source_registry.json`과 `docs/source_inventory.md`에 있다. 별표 7은 공식 PDF 4쪽을, 별표 9는 400 dpi 도식을, 별표 6은 2쪽을 각각 육안으로 확인했다.

## 3. 규칙 수 (분류별)

| 분류 | 개수 |
|---|---|
| 위험물 품목(지정수량 포함) | 41 |
| 위험물 실행 규칙 | 10 (+ 합산 규칙 DG-AGG-01) |
| 안전보건규칙 범주 / 실행 규칙 | 7 / 12 |
| 안전보건규칙 참고 항목 | 2 (별표 9 기준량, 고압가스 정의) |
| 운반 혼재표 | 1 (6×6 대칭 행렬, 허용쌍 5) |
| 저장 법정 규칙 / 선별 규칙 | 2 / 7 |
| 안전보건표지 | 43 (금지 8, 경고 15, 지시 9, 안내 8, 출입금지 3) |
| 표지 선정 규칙 | 9 |
| 표지 기본모형 | 8 (1, 2T, 2D, 3, 4, 5, 6, 7) |
| 보호구 범주 | 9 |
| 위험물 게시판 / 운반용기 표시 | 3 / 10 |

## 4. 검증 상태 집계

| 상태 | 대상 |
|---|---|
| verified | 출처 L1~L8·L10, 위험물 품목 41·실행 규칙 10, 안전보건규칙 실행 규칙 12, 운반 혼재표, 저장 법정 규칙 2, 표지 43, 기본모형 8, 게시판·용기 표시 13 |
| partially_verified | L9 고압가스, 별표 9 기준량(실행 안 함), 고압가스 용기 도색(실행 안 함) |
| unverified | 영 별표 13 가스 정의, 별표 7의 403~408 장소 예시(칸 정렬 불명). 106 예시는 원문이 공란(blank_in_source) |
| reference_only | P1 청사진, CHEM 선별 규칙 7개 |
| implementation_assumption | H-code → 위험군 매핑, SDS 제10항 키워드 사전, 시설 유형별 의도 용도, 표지 선정 매핑, 보호구 키워드, CAS로 물질 식별, 그리기용 중앙값 0.75 |

`loader.validate_rules`가 "실행 규칙은 verified여야 함", "연산자는 gte/lte/lt/gt/eq/in만", "선별 규칙은 최대 conditional_review", "운반표는 저장 판단 금지 표시 필수"를 매번 검사한다.

## 5. 청사진 대비 수정·차이

1. 지정수량 합산의 근거를 위험물안전관리법 **제5조제5항**(같은 장소 한정)으로 바로잡았다. 안전보건규칙 별표 9의 합산(R=ΣC/T)과 구분한다.
2. 안전보건규칙 별표 9 기준량은 제273조 특수화학설비용이다. 위험물 지정수량과 섞지 않고 실행하지 않는 참고값으로만 둔다.
3. 제5류 지정수량은 품명이 아니라 **종**(1종 10 kg / 2종 100 kg)으로 정한다. 종을 모르면 두 값을 제시하고 보류한다.
4. 수용성 판정은 세부기준 제13조② 시험 기준이다. SDS 용해도 문구로 확정하지 않는다.
5. 별표 18 Ⅲ.2(유별이 다른 위험물의 동일 저장 금지)는 허가된 제조소등에만 적용한다. 일반 시약장에는 참고 문구로만 표시한다.
6. 운반 혼재표(별표 19 부표 2)는 운반 전용이다. 저장 판단 경로에서 호출하지 않는다.
7. 청사진의 위험물↔안전보건규칙 대응표(`AtoB`/`BtoA`)는 공개 규칙에서 뺐다(자동 변환 금지 원칙, D9 조건 4).
8. 청사진 원문 HTML과 staging JSON은 `sources/`(git-ignored)에만 있다. 공개 규칙은 공식 원문에서 다시 작성했다.

## 6. 표지 자산 상태

- 별표 6 그림 40종: 공식 PDF에서 추출했고, 격자 위치를 육안으로 확인해 표지 번호에 대응시켰다. 이미지는 `assets/private/annex6/`(git-ignored)에만 있다. `usage_status = pending_user_review`. 근거로 저작권법 제7조제1호와 국가법령정보센터 이용안내를 기록했으나, 별표 그림에 대한 개별 판단 근거가 없어 사용자 확인 전에는 공개하지 않는다. 해상도가 낮아(약 80~280 px) 인쇄 품질이 부족할 수 있다.
- 501~503: 그림이 없는 문자 표지이므로 앱에서 규정 문구로 직접 조판한다.
- GHS 그림문자: UNECE 이용조건을 확인하지 못해 포함하지 않았다. 코드와 명칭을 텍스트로만 표시한다.
- KS S ISO 7010: 포함하지 않는다(표준 저작물).
- 생성형 AI로 만든 그림문자: 없음.

## 7. DB 구조와 시드

테이블: `workspaces`, `users`, `locations`, `products`, `product_components`, `inventory_items`, `review_runs`, `run_events`, `approvals`, `registrations`(UNIQUE workspace_id+package_sha256), `generated_documents`, `api_usage_ledger`, `budget_reservations`. 업무 테이블은 모두 `workspace_id`를 갖고 `WorkspaceRepository`로만 조회한다. 장부·예약 테이블은 배포 전체 예산이라 전역이다.

가상 사업장: 장소 7곳(일반 시약장, 인화성·산·염기·산화성 캐비닛, 가스 실린더 구역, 가상 허가 옥내저장소)과 제품 14종(정상 10, 의도적 문제 4).

| 의도적 문제 | 엔진 결과(테스트로 확인) |
|---|---|
| 인화성 캐비닛 안의 과산화수소 35% | 기존 3개 제품 모두 `conflict_detected` (양방향 SDS 근거) |
| 산화성 캐비닛 안의 빙초산 | 시설 불일치, 선별 SCR-07 |
| SDS 제10항 '자료 없음' 제품 | `insufficient_data` |
| 허가 옥내저장소의 제4류 등유와 제6류 질산 | 별표 18 Ⅲ.2 `conflict_detected` |

## 8. 단위 테스트 결과

실행 명령과 결과(2026-12-14):

```
.venv\Scripts\python -m pytest tests -m "not live" -q
199 passed in 1.24s
```

| 파일 | 개수 | 다루는 내용 |
|---|---|---|
| test_values_cas_units.py | 36 | 이상·이하·미만·초과 경계, 범위가 경계에 걸치는 경우, CAS 체크숫자·형식, 단위·밀도 환산 |
| test_quantity.py | 17 | 총량, 지정수량 배수, 밀도 없음·기체 보류, 합산(부분 합산 포함), 수용성·종 미확정 |
| test_classify.py | 42 | 제4류 경계(21/70/200/250), 특수인화물 두 조건, 알코올 60 wt%, H₂O₂ 36 wt%, HNO₃ 비중 1.49, 안전보건규칙 인화성 23/35/60, 부식성, 급성독성, '해당 없음'과 '자료 없음' 구분 |
| test_compatibility.py | 24 | 양방향 SDS 근거, 선별 상한, 자료 없음, 안전 증명 아님 문구, 허가시설 한정 법정 규칙과 예외, 허가 여부 미상, 시설 불일치, 영업비밀, 운반표 분리 |
| test_sign_dimensions.py | 47 | 거리 단위 환산, 잘못된 L, 모형 1~7, 삼각형 밑변과 마름모 대각선 구분, 모형 5 비율, 모형 6·7 미해결, 최소값 경계, 그림 30%(길이·면적) |
| test_signs_ppe_rules.py | 16 | 표지 선정, 보호구, 규칙 데이터 불변조건(변조 시 거부), 청사진 대조 |
| test_db_budget_seed.py | 17 | 시드·workspace 범위, 의도적 문제 사례, 가격 시행일, 예약·정산, 일·월·사용자 한도, 재시작 후 장부 유지, 12개 스레드 동시 예약, OCR 부재 |

법정 기대값은 공식 원문 수치로 직접 썼다(각 테스트 파일 머리에 근거 기록). LLM이 만든 기대값은 쓰지 않았다.

## 9. 실패한 테스트와 미해결 문제

개발 중 실패 4건을 모두 원인을 찾아 해결했다. 기준을 낮추지는 않았다.
- 테스트 쪽 잘못 2건: 범주 이름 오기, Decimal 반올림을 정확 비교한 것.
- 키워드 사전 누락 1건: "ventilated" 추가.
- 시드 저장 순서 오류 1건: 제품을 먼저 flush하도록 수정.
- 정답 초안을 엔진과 대조하다가 '해당 없음'을 다루지 못하는 부족 1건을 발견했다. 필드를 추가하고 테스트를 붙였다.

미해결:
1. 별표 9 모형 5의 `h < ℓ`과 `ℓ/h = 1`이 서로 모순된다. 비율 1이면 `review_required`를 반환한다.
2. 별표 7은 501~503을 기본모형 5로 적었는데 별표 9는 관계자외 출입금지에 모형 6·7을 두고 있고, 6·7 중 어느 것을 쓸지 기준도 없다. `review_required`를 반환한다.
3. 제40조③ "규격의 30%"가 길이 기준인지 면적 기준인지 정해져 있지 않다. 둘 다 계산하고, 결과가 엇갈리면 `review_required`로 둔다.
4. 별표 7의 106 장소 예시는 원문이 공란이다. 403~408 예시는 칸 정렬이 불명확해 `unverified`로 두었다.
5. **과잉 경고**: 진한 황산 SDS 제10항의 '물'이 물이 든 모든 제품과 일치한다. 시드의 염산 35%와 황산을 산 캐비닛에 함께 두면 `conflict_detected`가 나온다. 근거 문장을 함께 보여주지만, 키워드 규칙을 조정할지 사용자 판단이 필요하다.
6. 특수인화물 판정에 필요한 발화점·비점이 없으면 제1~4석유류 후보도 `review_required`가 된다. 보수적으로 처리한 것이다.
7. 별표 6 원본 PDF는 사용자가 제공한 사본이다. law.go.kr에서 다시 받아 해시를 대조해야 한다.
8. 실제 SDS 8건 중 7건은 재배포가 금지되어 있고 1건은 확인되지 않았다. 로컬 평가에만 쓴다.

## 10. 사용자 검토가 필요한 규제 가정

1. 일반 시약장·캐비닛에는 별표 18을 적용하지 않고 참고로만 표시한다. 허가 여부를 모르면 `conditional_review`로 둔다.
2. CAS 번호로 물질을 식별하는 것(알코올류·과산화수소·질산·황·고압가스 명칭 물질)은 구현 가정이다.
3. 안전보건규칙 부식성 농도 "%"를 중량 기준으로 확정하지 않고 `review_required`로 둔다.
4. 표지 선정 매핑(H-code → 201~215)과 질소 등 가압가스에 215를 후보로 내는 방식.
5. pH 2 이하는 산, 11.5 이상은 염기로 보는 경계값(구현 가정).
6. 별표 6 그림의 공개 이용 가능 여부(D8).
7. 정답 초안 검토표의 6개 판단 항목(`eval/ground_truth/ANSWER_KEY_REVIEW.md`).
8. 실행 한도 중 업로드 20 MB는 잠정값이다.

## 11. Phase 3 준비 상태

준비된 것: 결정론적 엔진(분류 후보, 수량, 혼재, 표지, 규격, 보호구), DB 스키마와 시드, 예산 장부, OCR 대체 경로, 규칙 데이터 검증, 테스트 199개 통과.

Phase 3 전에 필요한 것:
- 사용자 결정: §10 항목, 정답 초안 확정과 해시 기록, 별표 6 그림 공개 여부, Gemini 결제 등급 확인(AI Studio Projects의 Billing Tier).
- Phase 3에서 만들 것: PDF 파서와 항목 분할, LLM 추출(원문 문장 대조 포함), 도구 레지스트리·Tool Guard·승인 해시, 상태 기계와 재개, Excel·PDF 생성, 웹 UI.

아직 하지 않은 것: Live LLM 호출(Phase 1에서 연결 확인용 1회만 했다), 평가 실행, 커밋·push·배포.
