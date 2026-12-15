# Official sources: raw research notes (Chemical Safety Agent)

- Access date for every source: **2026-12-14**
- Method: pages and annex files were fetched directly from law.go.kr (국가법령정보센터), data.go.kr, and pubchem.ncbi.nlm.nih.gov. Each annex (별표) was read from the official PDF that law.go.kr serves (`flDownload.do`), with the text pulled out by a PDF text extractor.
- Status labels:
  - **verified**: read directly on an official page or official file.
  - **partially_verified**: some parts were read directly; other parts are inferred, flagged where they appear.
  - **unverified**: could not be confirmed from an official page; the reason is given.
- `[SEEN]` = text seen directly on the official page or file. `[INFERENCE]` = my own interpretation; not official.
- Reading PDF tables as text: cell order can scramble, and spaces can be lost or added. Quoted wording below has normalized spacing. Where several cells could map to the same row, this is flagged as `[INFERENCE: cell mapping]`. Before reusing any table that is marked this way in production, check it against the PDF page.
- Stable URL notes: `https://www.law.go.kr/법령/<법령명(공백제거)>` always opens the **현행** (in-force) version. The `lsiSeq` value and the `flSeq` file-download IDs change with each amendment, so treat them as snapshot links.

## 0. Version overview: 현행 vs 시행예정

[SEEN] Source: the law.go.kr 연혁 list (`/LSW/lsHstListR.do?lsId=...`). A future version is marked there with the icon "앞으로 시행될 법령".

| 법령 | 현행 시행일 | 공포일 / 번호 (현행) | Scheduled (시행예정) versions on 2026-12-14 |
|---|---|---|---|
| 산업안전보건법 (법률) | 2026. 12. 8. | 법률 제21534호, 2026. 4. 7., 타법개정 | **Yes.** 2027. 1. 1. (법률 제21374호, 2026. 2. 19.); 2027. 1. 8. (제21853호, 2026. 7. 7.); 2027. 1. 28., 2027. 4. 28., 2027. 10. 28. (제22122호, 2026. 10. 27.). The 제110~115조 text is identical in the 2027.1.1, 2027.1.8 and 2027.10.28 versions (checked by whitespace-insensitive comparison). |
| 산업안전보건법 시행규칙 (고용노동부령) | 2026. 12. 8. | 고용노동부령 제490호, 2026. 12. 8., 타법개정 | None listed. |
| 산업안전보건기준에 관한 규칙 (고용노동부령) | 2026. 3. 2. | 고용노동부령 제450호, 2025. 9. 1., 일부개정 | None listed. |
| 화학물질의 분류·표시 및 물질안전보건자료에 관한 기준 (고용노동부고시) | 2026. 4. 24. | 고용노동부고시 제2026-26호, 2026. 4. 24., 일부개정 | Not checked. I did not open the 연혁 list for administrative rules. |
| 위험물안전관리법 (법률) | 2025. 8. 7. | 법률 제20231호, 2024. 2. 6., 타법개정 | None listed. |
| 위험물안전관리법 시행령 (대통령령) | 2026. 7. 1. | 대통령령 제36432호, 2026. 6. 23., 타법개정 | None listed. |
| 위험물안전관리법 시행규칙 (행정안전부령) | 2026. 7. 1. | 행정안전부령 제628호, 2026. 7. 1., 타법개정 | None listed. |
| 위험물안전관리에 관한 세부기준 (소방청고시) | 2026. 9. 18. | 소방청고시 제2026-30호, 2026. 9. 18., 일부개정 | Not checked. |
| 고압가스 안전관리법 (법률) | 2026. 3. 10. | 법률 제21438호, 2026. 3. 10., 타법개정 | None listed. |
| 고압가스 안전관리법 시행규칙 (산업통상부령) | 2026. 6. 11. | 산업통상부령 제15호, 2026. 6. 11., 일부개정 | **Yes.** 2027. 7. 1. (same 부령 제15호). The 별표 24 file served for that version has a different file ID. I did not compare the contents. |
| 저작권법 (법률) | 2026. 10. 29. | 법률 제21595호, 2026. 4. 28., 일부개정 | Not checked. |

---

## 1. 산업안전보건법 시행규칙: 제38조, 제39조, 제40조; 별표 6 and 별표 9

**Status: verified** (articles, annex titles, 시행일). Annex last-amendment dates are **partially_verified**; see below.

- Official title: 산업안전보건법 시행규칙
- Law type: 부령 (고용노동부령)
- 현행: [시행 2026. 12. 8.] [고용노동부령 제490호, 2026. 12. 8., 타법개정] [SEEN]
- Scheduled version: none in the 연혁 list [SEEN]
- URLs opened:
  - https://www.law.go.kr/법령/산업안전보건법시행규칙
  - https://www.law.go.kr/LSW/lsInfoR.do?lsiSeq=292611&efYd=20261208&chrClsCd=010202&ancYnChk=0 (body)
  - https://www.law.go.kr/LSW/lsHstListR.do?lsId=007364&lsiSeq=292611 (연혁)
  - 별표 6 PDF: https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=172344541&bylClsCd=110201
  - 별표 9 PDF: https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=172344567&bylClsCd=110201
  - 별표 viewer (popup): https://www.law.go.kr/LSW/lsBylInfoPLinkR.do?bylSeq=18679603&lsiSeq=292611&viewerPopYn=Y (bylSeq 18679609 for 별표 9)
- Legal basis: 산업안전보건법 제37조(안전보건표지의 설치ㆍ부착) ② "안전보건표지의 종류, 형태, 색채, 용도 및 설치ㆍ부착 장소, 그 밖에 필요한 사항은 고용노동부령으로 정한다." [SEEN]
- 적용 대상 (scope): the 사업주 (employer) under 산업안전보건법 제37조 ①. 제37조 ① also requires a 사업주 who employs 외국인근로자 to write the signs in the worker's 모국어 [SEEN]. Exceptions to the Act's scope come from 산업안전보건법 시행령 제2조 and 별표 1 (partial application by business type). **Unverified**: I did not open those.

### Article text [SEEN]

- **제38조(안전보건표지의 종류ㆍ형태ㆍ색채 및 용도 등)**
  - ① 법 제37조제2항에 따른 안전보건표지의 종류와 형태는 별표 6과 같고, 그 용도, 설치ㆍ부착 장소, 형태 및 색채는 별표 7과 같다.
  - ② 안전보건표지의 표시를 명확히 하기 위하여 필요한 경우에는 그 안전보건표지의 주위에 표시사항을 글자로 덧붙여 적을 수 있다. 이 경우 글자는 흰색 바탕에 검은색 한글고딕체로 표기해야 한다.
  - ③ 안전보건표지에 사용되는 색채의 색도기준 및 용도는 별표 8과 같고, 사업주는 사업장에 설치하거나 부착한 안전보건표지의 색도기준이 유지되도록 관리해야 한다.
  - ④ 안전보건표지에 관하여 법 또는 법에 따른 명령에서 규정하지 않은 사항으로서 다른 법 또는 다른 법에 따른 명령에서 규정한 사항이 있으면 그 부분에 대해서는 그 법 또는 명령을 적용한다.
- **제39조(안전보건표지의 설치 등)**
  - ① 사업주는 법 제37조에 따라 안전보건표지를 설치하거나 부착할 때에는 별표 7의 구분에 따라 근로자가 쉽게 알아볼 수 있는 장소ㆍ시설 또는 물체에 설치하거나 부착해야 한다.
  - ② (흔들리거나 쉽게 파손되지 않도록 견고하게 설치·부착)
  - ③ 안전보건표지의 성질상 설치하거나 부착하는 것이 곤란한 경우에는 해당 물체에 직접 도색할 수 있다.
- **제40조(안전보건표지의 제작)**
  - ① 안전보건표지는 그 종류별로 별표 9에 따른 기본모형에 의하여 별표 7의 구분에 따라 제작해야 한다.
  - ② 근로자가 빠르고 쉽게 알아볼 수 있는 크기로 제작.
  - ③ 안전보건표지 속의 그림 또는 부호의 크기는 안전보건표지의 크기와 비례해야 하며, 안전보건표지 전체 규격의 **30퍼센트 이상**이 되어야 한다.
  - ④ 쉽게 파손되거나 변형되지 않는 재료로 제작.
  - ⑤ 야간에 필요한 안전보건표지는 야광물질을 사용하는 등 쉽게 알아볼 수 있도록 제작해야 한다.

### Annex titles in the current version [SEEN]

- [별표 6] 안전보건표지의 종류와 형태(제38조제1항 관련)
- [별표 7] 안전보건표지의 종류별 용도, 설치ㆍ부착 장소, 형태 및 색채(제38조제1항, 제39조제1항 및 제40조제1항 관련)
- [별표 8] 안전보건표지의 색도기준 및 용도(제38조제3항 관련)
- [별표 9] 안전보건표지의 기본모형(제40조제1항 관련)

### Annex last-amendment dates: partially_verified

- [SEEN] The current PDFs of 별표 6, 7, 8 and 9 have **no `<개정 …>` or `<신설 …>` marker** in the header line. Each header reads only "■ 산업안전보건법 시행규칙 [별표 N]".
- [SEEN] Annexes of the same 규칙 that were amended do carry a marker. Example: "[별표 21의2] <신설 2022. 8. 18.>".
- [INFERENCE] 별표 6–9 have probably not been amended since the 2019 전부개정 of the 규칙 (고용노동부령 제272호, 2019. 12. 26.). **I did not confirm this date or number from an official page.** To confirm it, compare annexes over the 연혁 list or use the 3단비교 view on law.go.kr.

### 별표 6: sign numbers and names [SEEN]

- 1. 금지표지: 101 출입금지, 102 보행금지, 103 차량통행금지, 104 사용금지, 105 탑승금지, 106 금연, 107 화기금지, 108 물체이동금지
- 2. 경고표지: 201 인화성물질 경고, 202 산화성물질 경고, 203 폭발성물질 경고, 204 급성독성물질 경고, 205 부식성물질 경고, 206 방사성물질 경고, 207 고압전기 경고, 208 매달린 물체 경고, 209 낙하물 경고, 210 고온 경고, 211 저온 경고, 212 몸균형 상실 경고, 213 레이저광선 경고, 214 발암성·변이원성·생식독성·전신독성·호흡기과민성 물질 경고, 215 위험장소 경고
- 3. 지시표지: 301 보안경 착용, 302 방독마스크 착용, 303 방진마스크 착용, 304 보안면 착용, 305 안전모 착용, 306 귀마개 착용, 307 안전화 착용, 308 안전장갑 착용, 309 안전복 착용
- 4. 안내표지: 401 녹십자표지, 402 응급구호표지, 403 들것, 404 세안장치, 405 비상용기구, 406 비상구, 407 좌측비상구, 408 우측비상구
- 5. 출입금지표지: 501 허가대상물질 작업장, 502 석면취급/해체 작업장, 503 금지대상물질의 취급 실험실 등
- Note: 별표 6 labels sign 209 "낙하물 경고". 별표 7 names the same sign "낙하물체 경고". [SEEN]
- The pictogram images in 별표 6 are graphics; their text cannot be extracted.

### 별표 9: 기본모형 [SEEN, summary]

| 번호 | 표시사항 | 규격 비율 |
|---|---|---|
| 1 | 금지 | d≧0.025L, d1=0.8d, 0.7d<d2<0.8d, d3=0.1d |
| 2 | 경고 | a≧0.034L, a1=0.8a, 0.7a<a2<0.8a. A second set is also given: a≧0.025L … |
| 3 | 지시 | d≧0.025L, d1=0.8d |
| 4 | 안내 | b≧0.0224L, b2=0.8b |
| 5 | 안내 | h<ℓ, h2=0.8h, ℓ×h≧0.0005L², h−h2=ℓ−ℓ2=2e2, ℓ/h=1, 2, 4, 8 (4종류) |
| 6, 7 | 출입금지 | A/B/C text zones. 6: 모형크기 가로 40㎝, 세로 25㎝ 이상. 7: 가로 70㎝, 세로 50㎝ 이상 |

- (참고) 1. "L은 안전ㆍ보건표지를 인식할 수 있거나 인식해야 할 안전거리를 말한다". 2. "점선 안쪽에는 표시사항과 관련된 부호 또는 그림을 그린다." [SEEN]
- [INFERENCE] Model 2 has two sets of ratios (0.034L and 0.025L). The PDF layout shows two triangle drawings, which probably correspond to the two variants (e.g., yellow-ground vs. red-border diamond). Check this visually on the PDF.

---

## 2. 산업안전보건법 시행규칙 별표 7: requested signs

**Status: partially_verified.** All wording below was seen in the official PDF. The mapping of each 설치·부착 장소 예시 cell to its sign is inferred from cell order where the PDF text extraction loses table structure; each such case is flagged.

- URL (PDF): https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=172344549&bylClsCd=110201
- Viewer: https://www.law.go.kr/LSW/lsBylInfoPLinkR.do?bylSeq=18679605&lsiSeq=292611&viewerPopYn=Y
- Header: "■ 산업안전보건법 시행규칙 [별표 7]", with no amendment marker. [SEEN]
- Columns: 분류 | 종류 | 용도 및 설치ㆍ부착 장소 | 설치ㆍ부착 장소 예시 | 형태(기본모형 번호 / 안전ㆍ보건표지 일람표 번호) | 색채

### Colour by category [SEEN]

| 분류 | 형태 (기본모형 번호, from 별표 9) | 색채 (official wording, spacing normalized) |
|---|---|---|
| 금지표지 | 1 | 바탕은 흰색, 기본모형은 빨간색, 관련 부호 및 그림은 검은색 |
| 경고표지 | 2 | 바탕은 노란색, 기본모형, 관련 부호 및 그림은 검은색. 다만, 인화성물질 경고, 산화성물질 경고, 폭발성물질 경고, 급성독성물질 경고, 부식성물질 경고 및 발암성ㆍ변이원성ㆍ생식독성ㆍ전신독성ㆍ호흡기과민성물질 경고의 경우 바탕은 무색, 기본모형은 빨간색(검은색도 가능) |
| 지시표지 | 3 | 바탕은 파란색, 관련 그림은 흰색 |

[INFERENCE] Under the 다만 clause, signs 201, 202, 203, 204, 205 and 214 use a 무색 (colourless) background with a red border (black also allowed). Signs 215 and 206–213 use the yellow background.

### Sign-by-sign table

| 번호 | 종류 | 용도 및 설치ㆍ부착 장소 [SEEN] | 설치ㆍ부착 장소 예시 | 형태 |
|---|---|---|---|---|
| 106 | 금연 | 담배를 피워서는 안 될 장소 | [INFERENCE: cell mapping] The 금지 column lists 7 examples for 8 signs (조립ㆍ해체 작업장 입구, 중장비 운전 작업장, 집단보행장소, 고장난 기계, 고장난 엘리베이터, 화학물질취급 장소, 절전스위치 옆). The 106 cell appears to be **blank**. Check visually. | 기본모형 1 |
| 107 | 화기금지 | 화재가 발생할 염려가 있는 장소로서 화기 취급을 금지하는 장소 | 화학물질취급 장소 [INFERENCE: cell mapping] | 1 |
| 201 | 인화성물질 경고 | 휘발유 등 화기의 취급을 극히 주의해야 하는 물질이 있는 장소 | 휘발유 저장탱크 | 2 |
| 202 | 산화성물질 경고 | 가열ㆍ압축하거나 강산ㆍ알칼리 등을 첨가하면 강한 산화성을 띠는 물질이 있는 장소 | 질산 저장탱크 | 2 |
| 203 | 폭발성물질 경고 | 폭발성 물질이 있는 장소 | 폭발물 저장실 | 2 |
| 204 | 급성독성물질 경고 | 급성독성 물질이 있는 장소 | 농약 제조ㆍ보관소 | 2 |
| 205 | 부식성물질 경고 | 신체나 물체를 부식시키는 물질이 있는 장소 | 황산 저장소 | 2 |
| 214 | 발암성ㆍ변이원성ㆍ생식독성ㆍ전신독성ㆍ호흡기과민성 물질 경고 | 발암성ㆍ변이원성ㆍ생식독성ㆍ전신독성ㆍ호흡기과민성 물질이 있는 장소 | 납 분진 발생장소 | 2 |
| 215 | 위험장소 경고 | 그 밖에 위험한 물체 또는 그 물체가 있는 장소 | "맨홀 앞 고열 금속찌꺼기 폐기장소" (extracted as one run; probably two examples, 맨홀 앞 / 고열 금속찌꺼기 폐기장소) [INFERENCE] | 2 |
| 301 | 보안경 착용 | 보안경을 착용해야만 작업 또는 출입을 할 수 있는 장소 | 그라인더작업장 입구 | 3 |
| 302 | 방독마스크 착용 | 방독마스크를 착용해야만 작업 또는 출입을 할 수 있는 장소 | 유해물질작업장 입구 | 3 |
| 303 | 방진마스크 착용 | 방진마스크를 착용해야만 작업 또는 출입을 할 수 있는 장소 | 분진이 많은 곳 | 3 |
| 304 | 보안면 착용 | 보안면을 착용해야만 작업 또는 출입을 할 수 있는 장소 | 용접실 입구 | 3 |
| 308 | 안전장갑 착용 | 안전장갑을 착용해야 작업 또는 출입을 할 수 있는 장소 (no "만" in the official text) | 고온 및 저온물 취급작업장 입구 [INFERENCE: cell mapping; 307 → 채탄작업장 입구] | 3 |
| 309 | 안전복 착용 | 방열복 및 방한복 등의 안전복을 착용해야만 작업 또는 출입을 할 수 있는 장소 | 단조작업장 입구 [INFERENCE: cell mapping] | 3 |

Other rows seen, for context: 안내표지 colours read "바탕은 흰색, 기본모형 및 관련 부호는 녹색, 바탕은 녹색, 관련 부호 및 그림은 흰색". 출입금지표지 (501–503) colours read "글자는 흰색 바탕에 흑색. 다음 글자는 적색 - ○○○제조/사용/보관 중, - 석면취급/해체 중, - 발암물질 취급 중". [SEEN]

---

## 3. 산업안전보건법 시행규칙 별표 8: 색도기준 및 용도

**Status: verified.**

- URL (PDF): https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=172344561&bylClsCd=110201 (viewer bylSeq=18679607)
- Header: "■ 산업안전보건법 시행규칙 [별표 8]" with no amendment marker. Title: 안전보건표지의 색도기준 및 용도(제38조제3항 관련). [SEEN]

| 색채 | 색도기준 | 용도 | 사용례 |
|---|---|---|---|
| 빨간색 | 7.5R 4/14 | 금지 | 정지신호, 소화설비 및 그 장소, 유해행위의 금지 |
| 빨간색 | 7.5R 4/14 | 경고 | 화학물질 취급장소에서의 유해ㆍ위험 경고 |
| 노란색 | 5Y 8.5/12 | 경고 | 화학물질 취급장소에서의 유해ㆍ위험경고 이외의 위험경고, 주의표지 또는 기계방호물 |
| 파란색 | 2.5PB 4/10 | 지시 | 특정행위의 지시 및 사실의 고지 |
| 녹색 | 2.5G 4/10 | 안내 | 비상구 및 피난소, 사람 또는 차량의 통행표지 |
| 흰색 | N9.5 | – | 파란색 또는 녹색에 대한 보조색 |
| 검은색 | N0.5 | – | 문자 및 빨간색 또는 노란색에 대한 보조색 |

(참고) [SEEN]
1. 허용오차 범위 H=±2, V=±0.3, C=±1 (H는 색상, V는 명도, C는 채도를 말한다)
2. 위의 색도기준은 한국산업규격(KS)에 따른 색의 3속성에 의한 표시방법(KSA 0062 기술표준원고시 제2008-0759)에 따른다.

[INFERENCE] Munsell-to-sRGB hex values are **not** given in the law. Any hex value an application uses is a conversion, not an official value.

---

## 4. 위험물안전관리법 시행령 별표 1: 위험물 및 지정수량

**Status: verified.**

- Official title: 위험물안전관리법 시행령. Law type: 대통령령.
- 현행: [시행 2026. 7. 1.] [대통령령 제36432호, 2026. 6. 23., 타법개정]. No scheduled version listed. [SEEN]
- Annex header: "■ 위험물안전관리법 시행령 [별표 1] **<개정 2024. 4. 30.>** 위험물 및 지정수량(제2조 및 제3조관련)" [SEEN]
- URLs: https://www.law.go.kr/법령/위험물안전관리법시행령 ; body https://www.law.go.kr/LSW/lsInfoR.do?lsiSeq=287381&efYd=20260701&chrClsCd=010202&ancYnChk=0 ; 별표 1 PDF https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=166025439&bylClsCd=110201 (bylSeq 18211635)
- Scope and exceptions: the Act applies to 위험물 storage, handling and transport. [INFERENCE] 위험물안전관리법 제3조 excludes 항공기·선박·철도 및 궤도에 의한 위험물 transport. **Unverified**: I did not read 제3조 in this session.

### Table [SEEN]

| 유별 | 성질 | 품명 | 지정수량 |
|---|---|---|---|
| 제1류 | 산화성 고체 | 1. 아염소산염류 / 2. 염소산염류 / 3. 과염소산염류 / 4. 무기과산화물 | 50킬로그램 each |
| | | 5. 브로민산염류 / 6. 질산염류 / 7. 아이오딘산염류 | 300킬로그램 |
| | | 8. 과망가니즈산염류 / 9. 다이크로뮴산염류 | 1,000킬로그램 |
| | | 10. 그 밖에 행정안전부령으로 정하는 것 / 11. 제1호부터 제10호까지의 어느 하나에 해당하는 위험물을 하나 이상 함유한 것 | 50킬로그램, 300킬로그램 또는 1,000킬로그램 |
| 제2류 | 가연성 고체 | 1. 황화인 / 2. 적린 / 3. 황 | 100킬로그램 |
| | | 4. 철분 / 5. 금속분 / 6. 마그네슘 | 500킬로그램 |
| | | 7. 그 밖에 행정안전부령으로 정하는 것 / 8. 제1호부터 제7호까지의 어느 하나에 해당하는 위험물을 하나 이상 함유한 것 | 100킬로그램 또는 500킬로그램 |
| | | 9. 인화성고체 | 1,000킬로그램 |
| 제3류 | 자연발화성 물질 및 금수성 물질 | 1. 칼륨 / 2. 나트륨 / 3. 알킬알루미늄 / 4. 알킬리튬 | 10킬로그램 |
| | | 5. 황린 | 20킬로그램 |
| | | 6. 알칼리금속(칼륨 및 나트륨을 제외한다) 및 알칼리토금속 / 7. 유기금속화합물(알킬알루미늄 및 알킬리튬을 제외한다) | 50킬로그램 |
| | | 8. 금속의 수소화물 / 9. 금속의 인화물 / 10. 칼슘 또는 알루미늄의 탄화물 | 300킬로그램 |
| | | 11. 그 밖에 행정안전부령으로 정하는 것 / 12. 제1호 내지 제11호의 1에 해당하는 어느 하나 이상을 함유한 것 | 10킬로그램, 20킬로그램, 50킬로그램 또는 300킬로그램 |
| 제4류 | 인화성 액체 | 1. 특수인화물 | 50리터 |
| | | 2. 제1석유류 | 비수용성액체 200리터 / 수용성액체 400리터 |
| | | 3. 알코올류 | 400리터 |
| | | 4. 제2석유류 | 비수용성액체 1,000리터 / 수용성액체 2,000리터 |
| | | 5. 제3석유류 | 비수용성액체 2,000리터 / 수용성액체 4,000리터 |
| | | 6. 제4석유류 | 6,000리터 |
| | | 7. 동식물유류 | 10,000리터 |
| 제5류 | 자기반응성 물질 | 1. 유기과산화물 / 2. 질산에스터류 / 3. 나이트로화합물 / 4. 나이트로소화합물 / 5. 아조화합물 / 6. 다이아조화합물 / 7. 하이드라진 유도체 / 8. 하이드록실아민 / 9. 하이드록실아민염류 / 10. 그 밖에 행정안전부령으로 정하는 것 / 11. 제1호부터 제10호까지의 어느 하나에 해당하는 위험물을 하나 이상 함유한 것 | **제1종: 10킬로그램, 제2종: 100킬로그램** (one quantity column for the whole 류, by 종 classification) |
| 제6류 | 산화성 액체 | 1. 과염소산 / 2. 과산화수소 / 3. 질산 / 4. 그 밖에 행정안전부령으로 정하는 것 / 5. 제1호 내지 제4호의 1에 해당하는 어느 하나 이상을 함유한 것 | 300킬로그램 each |

### 비고: exact wording and operators [SEEN]

| 비고 | Subject | Key wording (operator in bold) |
|---|---|---|
| 1 | 산화성고체 | Defines "액체" as 1기압 및 섭씨 20도에서 액상인 것 또는 섭씨 20도 **초과** 섭씨 40도 **이하**에서 액상인 것. Defines "기체" as 1기압 및 섭씨 20도에서 기상인 것. The rest is by 소방청 고시 test. |
| 3 | 황 | 황은 순도가 60중량퍼센트 **이상**인 것을 말하며, 순도측정을 하는 경우 불순물은 활석 등 불연성물질과 수분으로 한정한다. |
| 4 | 철분 | 53마이크로미터의 표준체를 통과하는 것이 50중량퍼센트 **미만**인 것은 제외 |
| 5 | 금속분 | 구리분·니켈분 및 150마이크로미터의 체를 통과하는 것이 50중량퍼센트 **미만**인 것은 제외 |
| 6 | 마그네슘 | Excludes 2밀리미터의 체를 통과하지 아니하는 덩어리 상태의 것, and 지름 2밀리미터 **이상**의 막대 모양의 것 |
| 8 | 인화성고체 | 고형알코올 그 밖에 1기압에서 인화점이 섭씨 40도 **미만**인 고체 |
| 11 | 인화성액체 | 액체(제3석유류, 제4석유류 및 동식물유류의 경우 1기압과 섭씨 20도에서 액체인 것만 해당)로서 인화의 위험성이 있는 것. Exceptions 가–마, when transported or stored in containers that meet 법 제20조제1항 standards: 화장품 containing 인화성액체; 의약품; 의약외품(알코올류 제외) containing 수용성 인화성액체 50부피퍼센트 **이하**; 체외진단용 의료기기; 안전확인대상생활화학제품(알코올류 제외) containing 수용성 인화성액체 50부피퍼센트 **이하** |
| 12 | 특수인화물 | 이황화탄소, 디에틸에테르 그 밖에 1기압에서 발화점이 섭씨 100도 **이하**인 것 또는 인화점이 섭씨 영하 20도 **이하**이고 비점이 섭씨 40도 **이하**인 것 |
| 13 | 제1석유류 | 아세톤, 휘발유 그 밖에 1기압에서 인화점이 섭씨 21도 **미만**인 것 |
| 14 | 알코올류 | 탄소원자의 수가 1개부터 3개까지인 포화1가 알코올(변성알코올 포함). Excluded: 가. 그 함유량이 60중량퍼센트 **미만**인 수용액. 나. 가연성액체량이 60중량퍼센트 **미만**이고 인화점 및 연소점이 에틸알코올 60중량퍼센트 수용액의 인화점 및 연소점을 **초과**하는 것 |
| 15 | 제2석유류 | 등유, 경유 그 밖에 1기압에서 인화점이 섭씨 21도 **이상** 70도 **미만**. Excluded: 도료류 그 밖의 물품 with 가연성 액체량 40중량퍼센트 **이하**, 인화점 섭씨 40도 **이상**, and 연소점 섭씨 60도 **이상** |
| 16 | 제3석유류 | 중유, 크레오소트유, 그 밖에 1기압에서 인화점이 섭씨 70도 **이상** 섭씨 200도 **미만**. Excluded: 도료류 그 밖의 물품 with 가연성 액체량 40중량퍼센트 **이하** |
| 17 | 제4석유류 | 기어유, 실린더유 그 밖에 1기압에서 인화점이 섭씨 200도 **이상** 섭씨 250도 **미만**. Same 40중량퍼센트 **이하** exclusion |
| 18 | 동식물유류 | 동물의 지육 등 또는 식물의 종자나 과육으로부터 추출한 것으로서 1기압에서 인화점이 섭씨 250도 **미만**. Excluded: stored in containers per 법 제20조제1항 standards with 통칭명, 수량 및 화기엄금 표시 on the outside |
| 19 | 자기반응성물질 | Defined by 고시 test; classified as 제1종 or 제2종 by hazard level |
| 20 | 제5류 제11호 exclusions | e.g., 과산화벤조일 35.5중량퍼센트 **미만** mixed with 전분가루, 황산칼슘2수화물 or 인산수소칼슘2수화물; others at 30–40중량퍼센트 **미만** with 불활성고체 |
| 21 | 산화성액체 | By 고시 test |
| 22 | 과산화수소 | 그 농도가 36중량퍼센트 **이상**인 것에 한하며, 제21호의 성상이 있는 것으로 본다 |
| 23 | 질산 | 그 비중이 1.49 **이상**인 것에 한하며, 제21호의 성상이 있는 것으로 본다 |
| 24 | 복수성상물품 | 가: 산화성고체+가연성고체 → 제2류 제8호. 나: 산화성고체+자기반응성 → 제5류 제11호. 다: 가연성고체+자연발화성+금수성 → 제3류 제12호. 라: 자연발화성+금수성+인화성액체 → 제3류 제12호. 마: 인화성액체+자기반응성 → 제5류 제11호 |
| 25 | Multiple 지정수량 | Use the 지정수량 of the most similar 품명 in the same 류 |
| 26 | Testing bodies | Accredited testing bodies, 기술원, 국립소방연구원, or bodies designated by 소방청장 |

Corrections to the numbering assumed in the task brief: the 인화성액체 definitions run 비고 **11–18**, so 제1석유류 is 비고 **13** and 인화성고체 is 비고 **8**. The 과산화수소 rule is 비고 **22**, 질산 is 비고 **23**, and 황 is 비고 **3**.

### 수용성 (water-soluble) definition

- [SEEN] Neither 시행령 별표 1 nor the 시행규칙 body defines "수용성". The 시행령 table uses the term ("수용성액체/비수용성액체"), and so does 시행규칙 별표 19 Ⅱ.8.가.
- [SEEN] The test that decides it is in **위험물안전관리에 관한 세부기준 (소방청고시 제2026-30호, 시행 2026. 9. 18.) 제13조 ②**: "영 별표 1의 인화성액체 중 수용성액체를 판단하기 위한 시험". The steps: at 온도 20℃, 1기압, put 증류수 25㎖ and then 시험물품 25㎖ in a 50㎖ 메스실린더; mix at 1분에 90회 for 5분; let stand 5분. "층분리가 되는 경우 비수용성 그렇지 않은 경우 수용성으로 판단할 것. 다만, 증류수와 시험물품이 균일하게 혼합되어 혼탁하게 분포하는 경우에도 수용성으로 판단한다."
- URL: https://www.law.go.kr/행정규칙/위험물안전관리에관한세부기준 (admRulSeq=2100000285200)
- [SEEN] 제13조 ① sets the flash-point method selection: measured result **미만** 0℃ → use it; 0℃ **이상** 80℃ **이하** → check 동점도 (10㎟/s threshold); **초과** 80℃ → re-measure by the 제16조 method.

---

## 5. 위험물안전관리법 시행규칙: 별표 18, 별표 19 (부표 2), 별표 4 게시판, 제3조; 법 제5조

**Status: verified.**

- 현행: [시행 2026. 7. 1.] [행정안전부령 제628호, 2026. 7. 1., 타법개정]. No scheduled version listed. [SEEN]
- URLs: https://www.law.go.kr/법령/위험물안전관리법시행규칙 ; body https://www.law.go.kr/LSW/lsInfoR.do?lsiSeq=287841&efYd=20260701&chrClsCd=010202&ancYnChk=0
  - 별표 18 PDF: https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=172230389&bylClsCd=110201
  - 별표 19 PDF: https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=172230425&bylClsCd=110201
  - 별표 4 PDF: https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=172230071&bylClsCd=110201
- Scope: 제조소등 (licensed facilities). [INFERENCE] 별표 18 applies only inside 제조소등, i.e. when 지정수량 or more is stored or handled. Quantities below 지정수량 fall under 시·도 조례 (법 제4조). **Unverified**: I did not read 법 제4조 this session.

### 별표 18: 제조소등에서의 위험물의 저장 및 취급에 관한 기준(제49조관련) <개정 2024. 5. 20.> [SEEN]

**Clause Ⅲ(저장의 기준) 제2호 (중요기준)**:
> 영 별표 1의 유별을 달리하는 위험물은 동일한 저장소(내화구조의 격벽으로 완전히 구획된 실이 2 이상 있는 저장소에 있어서는 동일한 실. 이하 제3호에서 같다)에 저장하지 아니하여야 한다. 다만, 옥내저장소 또는 옥외저장소에 있어서 다음의 각목의 규정에 의한 위험물을 저장하는 경우로서 위험물을 유별로 정리하여 저장하는 한편, 서로 1m 이상의 간격을 두는 경우에는 그러하지 아니하다(중요기준).
> - 가. 제1류 위험물(알칼리금속의 과산화물 또는 이를 함유한 것을 제외한다)과 제5류 위험물을 저장하는 경우
> - 나. 제1류 위험물과 제6류 위험물을 저장하는 경우
> - 다. 제1류 위험물과 제3류 위험물 중 자연발화성물질(황린 또는 이를 함유한 것에 한한다)을 저장하는 경우
> - 라. 제2류 위험물 중 인화성고체와 제4류 위험물을 저장하는 경우
> - 마. 제3류 위험물 중 알킬알루미늄등과 제4류 위험물(알킬알루미늄 또는 알킬리튬을 함유한 것에 한한다)을 저장하는 경우
> - 바. 제4류 위험물 중 유기과산화물 또는 이를 함유하는 것과 제5류 위험물 중 유기과산화물 또는 이를 함유한 것을 저장하는 경우

Other parts of 별표 18 Ⅲ [SEEN]:
- **Ⅲ.3 (중요기준)**: 제3류 위험물 중 황린 그 밖에 물속에 저장하는 물품과 금수성물질은 동일한 저장소에서 저장하지 아니하여야 한다.
- **Ⅲ.1**: 저장소에는 위험물 외의 물품을 저장하지 아니하여야 한다. 가목 allows listed non-위험물 in 옥내/옥외저장소 if "각각 모아서 저장하고 상호간에는 1m 이상의 간격".
- **Ⅲ.5**: same 품명, 자연발화 우려 등 → 지정수량의 10배 이하마다 구분, 상호간 0.3m 이상.
- **Ⅲ.6**: 옥내저장소 stacking height limits: 6m for 기계하역 용기; 4m for 제3석유류, 제4석유류 and 동식물유류 용기; 3m otherwise.
- **Ⅲ.7 (중요기준)**: 옥내저장소 container contents must not exceed 55℃.
- **Ⅱ (유별 저장·취급의 공통기준)**: per-class avoidance rules for 제1류–제6류. Examples: 제4류 "불티·불꽃·고온체와의 접근 또는 과열을 피하고, 함부로 증기를 발생시키지 아니하여야 한다".

### 별표 19: 위험물의 운반에 관한 기준(제50조관련) <개정 2024. 5. 20.> [SEEN]

- **Ⅱ.6 (중요기준)**: 위험물은 … 함께 적재하지 아니하여야 한다: 가. 부표 2의 규정에서 혼재가 금지되고 있는 위험물. 나. 「고압가스 안전관리법」에 의한 고압가스(소방청장이 정하여 고시하는 것을 제외한다).
- **부표 2: 유별을 달리하는 위험물의 혼재기준(별표 19관련)**

| 위험물의 구분 | 제1류 | 제2류 | 제3류 | 제4류 | 제5류 | 제6류 |
|---|---|---|---|---|---|---|
| 제1류 | | × | × | × | × | ○ |
| 제2류 | × | | × | ○ | ○ | × |
| 제3류 | × | × | | ○ | × | × |
| 제4류 | × | ○ | ○ | | ○ | × |
| 제5류 | × | ○ | × | ○ | | × |
| 제6류 | ○ | × | × | × | × | |

  - 비고: 1. "×"표시는 혼재할 수 없음을 표시한다. 2. "○"표시는 혼재할 수 있음을 표시한다. 3. 이 표는 **지정수량의 1/10 이하**의 위험물에 대하여는 적용하지 아니한다.
  - [INFERENCE: cell mapping] The extracted text has 5 symbols per row; the diagonal cells are empty. The matrix is symmetric, which supports the reconstruction. The "1/10" appears as a stacked fraction in the PDF.

- **Ⅱ.8: 운반용기 외부 표시** (exception: containers marked per UN RTDG or a 소방청 고시 standard):
  - 가. 위험물의 품명·위험등급·화학명 및 수용성("수용성" 표시는 제4류 위험물로서 수용성인 것에 한한다)
  - 나. 위험물의 수량
  - 다. 주의사항:
    - 1) 제1류: 알칼리금속의 과산화물 또는 이를 함유한 것 → "화기·충격주의", "물기엄금" 및 "가연물접촉주의". 그 밖의 것 → "화기·충격주의" 및 "가연물접촉주의"
    - 2) 제2류: 철분·금속분·마그네슘 또는 이들 중 어느 하나 이상을 함유한 것 → "화기주의" 및 "물기엄금". 인화성고체 → "화기엄금". 그 밖의 것 → "화기주의"
    - 3) 제3류: 자연발화성물질 → "화기엄금" 및 "공기접촉엄금". 금수성물질 → "물기엄금"
    - 4) 제4류 → "화기엄금"
    - 5) 제5류 → "화기엄금" 및 "충격주의"
    - 6) 제6류 → "가연물접촉주의"
  - Ⅱ.9–12: small-container relaxations: 최대용적 1ℓ 이하 (제1·2·4류, 위험등급Ⅰ 제외); 화장품 150㎖ 이하 and 150㎖ 초과 300㎖ 이하; 에어졸 300㎖ 이하; 동식물유류 3ℓ 이하.

### 별표 4: 제조소의 위치·구조 및 설비의 기준(제28조관련) <개정 2024. 12. 31.>, Ⅲ. 표지 및 게시판 [SEEN]

- Ⅲ.1: "위험물 제조소" 표지, 한 변 0.3m 이상 × 다른 한 변 0.6m 이상 직사각형, 바탕 백색, 문자 흑색.
- Ⅲ.2.나: 게시판 content: 유별·품명, 저장최대수량 또는 취급최대수량, 지정수량의 배수, 안전관리자의 성명 또는 직명. 바탕 백색, 문자 흑색.
- Ⅲ.2.라 주의사항 게시판:
  - 1) 제1류 위험물 중 알칼리금속의 과산화물과 이를 함유한 것 또는 제3류 위험물 중 금수성물질 → "물기엄금"
  - 2) 제2류 위험물(인화성고체를 제외한다) → "화기주의"
  - 3) 제2류 위험물 중 인화성고체, 제3류 위험물 중 자연발화성물질, 제4류 위험물 또는 제5류 위험물 → "화기엄금"
- Ⅲ.2.마 색: "물기엄금" → 청색바탕에 백색문자. "화기주의" 또는 "화기엄금" → 적색바탕에 백색문자.
- [INFERENCE] Other 제조소등 annexes (옥내저장소 별표 5, etc.) usually point back to 별표 4 Ⅲ for 표지·게시판. I did not verify this.
- Note: 제1류 (other than alkali-metal peroxides) and 제6류 have no 주의사항 게시판 under 별표 4 Ⅲ.2.라. This differs from the 운반용기 labels in 별표 19. [SEEN by absence in the list]

### 시행규칙 제3조(위험물 품명의 지정) [SEEN]

- ① 영 별표 1 제1류 제10호 "행정안전부령으로 정하는 것": 1. 과아이오딘산염류, 2. 과아이오딘산, 3. 크로뮴, 납 또는 아이오딘의 산화물, 4. 아질산염류, 5. 차아염소산염류, 6. 염소화아이소사이아누르산, 7. 퍼옥소이황산염류, 8. 퍼옥소붕산염류
- ② 제3류 제11호: 염소화규소화합물
- ③ 제5류 제10호: 1. 금속의 아지화합물, 2. 질산구아니딘
- ④ 제6류 제4호: 할로젠간화합물
- 제4조: the items in 제3조 ① and ③ are each a separate 품명. Mixtures containing different 품명 are also separate 품명.

### 지정수량 배수 합산 rule: 법 **제5조 제5항** (not 제2항) [SEEN]

- 위험물안전관리법 (현행 시행 2025. 8. 7., 법률 제20231호), URL https://www.law.go.kr/법령/위험물안전관리법
- 제5조(위험물의 저장 및 취급의 제한) ⑤: "둘 이상의 위험물을 같은 장소에서 저장 또는 취급하는 경우에 있어서 당해 장소에서 저장 또는 취급하는 각 위험물의 수량을 그 위험물의 지정수량으로 각각 나누어 얻은 수의 합계가 1 이상인 경우 당해 위험물은 지정수량 이상의 위험물로 본다."
- 제5조 ①: 지정수량 이상의 위험물을 저장소가 아닌 장소에서 저장하거나 제조소등이 아닌 장소에서 취급하여서는 아니된다. ② sets exceptions: 관할소방서장 승인 하 90일 이내 임시 저장·취급, and 군부대 임시 저장·취급.

---

## 6. 산업안전보건기준에 관한 규칙: 별표 1, 별표 9, and articles

**Status: verified** (별표 1 and articles). 별표 9 is **partially_verified** (see cell-mapping note).

- Official title: 산업안전보건기준에 관한 규칙 (약칭: 안전보건규칙). Type: 고용노동부령.
- 현행: [시행 2026. 3. 2.] [고용노동부령 제450호, 2025. 9. 1., 일부개정]. No scheduled version listed. [SEEN]
- URLs: https://www.law.go.kr/법령/산업안전보건기준에관한규칙 ; body https://www.law.go.kr/LSW/lsInfoR.do?lsiSeq=273603&efYd=20260302&chrClsCd=010202&ancYnChk=0 ; 별표 1 PDF https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=164209637&bylClsCd=110201 ; 별표 9 PDF https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=164209705&bylClsCd=110201

### Articles [SEEN]

- 제16조(위험물 등의 보관): 별표 1 위험물질을 작업장 외의 별도의 장소에 보관; 작업장 내부에는 작업에 필요한 양만.
- 제17조(비상구의 설치): applies to 작업장 that manufacture or handle 별표 1 위험물질. Requires 비상구 1개 이상: 출입구로부터 3미터 이상; 수평거리 50미터 이하; 너비 0.75미터 이상, 높이 1.5미터 이상; opens in the evacuation direction. Exception: 작업장 바닥면의 가로 및 세로가 각 3미터 미만인 경우. <개정 2019. 12. 26., 2023. 11. 14.>
- 제225조(위험물질 등의 제조 등 작업 시의 조치): 별표 1 위험물질 = "위험물". Lists the prohibited acts 1–7 by category.
- 제226조(물과의 접촉 금지): 별표 1 제2호 물반응성 물질·인화성 고체 → 완전 밀폐된 용기 or rain-proof building.
- 제236조(화재 위험이 있는 작업의 장소 등): ① 인화성이 있는 액체 is defined here as "1기압에서 인화점이 섭씨 250도 미만의 액체". ② 화재위험작업 → store those materials in a place without fire risk; only the needed amount in the work area. <신설 2019. 12. 26.>
- Note: 별표 9 is linked to **제273조(계측장치 등의 설치)**, not to 제16/17/225조. 제273조 covers 특수화학설비 that handle 별표 9 substances at or above the 기준량.

### 별표 1: 위험물질의 종류(제16조·제17조 및 제225조 관련) <개정 2019. 12. 26.> [SEEN]

1. 폭발성 물질 및 유기과산화물: 가. 질산에스테르류, 나. 니트로화합물, 다. 니트로소화합물, 라. 아조화합물, 마. 디아조화합물, 바. 하이드라진 유도체, 사. 유기과산화물, 아. 같은 정도의 폭발위험 물질, 자. 함유 물질
2. 물반응성 물질 및 인화성 고체: 가. 리튬, 나. 칼륨·나트륨, 다. 황, 라. 황린, 마. 황화인·적린, 바. 셀룰로이드류, 사. 알킬알루미늄·알킬리튬, 아. 마그네슘 분말, 자. 금속 분말(마그네슘 분말 제외), 차. 알칼리금속(리튬·칼륨 및 나트륨 제외), 카. 유기 금속화합물(알킬알루미늄 및 알킬리튬 제외), 타. 금속의 수소화물, 파. 금속의 인화물, 하. 칼슘 탄화물·알루미늄 탄화물, 거. 같은 정도의 물질, 너. 함유 물질
3. 산화성 액체 및 산화성 고체: 가. 차아염소산 및 그 염류, 나. 아염소산 및 그 염류, 다. 염소산 및 그 염류, 라. 과염소산 및 그 염류, 마. 브롬산 및 그 염류, 바. 요오드산 및 그 염류, 사. 과산화수소 및 무기과산화물, 아. 질산 및 그 염류, 자. 과망간산 및 그 염류, 차. 중크롬산 및 그 염류, 카. 같은 정도의 물질, 타. 함유 물질
4. 인화성 액체:
   - 가. 에틸에테르, 가솔린, 아세트알데히드, 산화프로필렌, 그 밖에 인화점이 섭씨 23도 **미만**이고 초기끓는점이 섭씨 35도 **이하**인 물질
   - 나. 노르말헥산, 아세톤, 메틸에틸케톤, 메틸알코올, 에틸알코올, 이황화탄소, 그 밖에 인화점이 섭씨 23도 **미만**이고 초기끓는점이 섭씨 35도를 **초과**하는 물질
   - 다. 크실렌, 아세트산아밀, 등유, 경유, 테레핀유, 이소아밀알코올, 아세트산, 하이드라진, 그 밖에 인화점이 섭씨 23도 **이상** 섭씨 60도 **이하**인 물질
5. 인화성 가스: 가. 수소, 나. 아세틸렌, 다. 에틸렌, 라. 메탄, 마. 에탄, 바. 프로판, 사. 부탄, 아. 영 별표 13에 따른 인화성 가스
6. 부식성 물질:
   - 가. 부식성 산류: (1) 농도가 20퍼센트 **이상**인 염산, 황산, 질산, 그 밖에 이와 같은 정도 이상의 부식성을 가지는 물질. (2) 농도가 60퍼센트 **이상**인 인산, 아세트산, 불산, 그 밖에 이와 같은 정도 이상의 부식성을 가지는 물질
   - 나. 부식성 염기류: 농도가 40퍼센트 **이상**인 수산화나트륨, 수산화칼륨, 그 밖에 이와 같은 정도 이상의 부식성을 가지는 염기류
7. 급성 독성 물질:
   - 가. LD50(경구, 쥐)이 킬로그램당 300밀리그램-(체중) **이하**
   - 나. LD50(경피, 토끼 또는 쥐)이 킬로그램당 1000밀리그램-(체중) **이하**
   - 다. 가스 LC50(쥐, 4시간 흡입)이 2500ppm **이하**; 증기 LC50(쥐, 4시간 흡입)이 10mg/ℓ **이하**; 분진 또는 미스트 1mg/ℓ **이하**

Not specified in 별표 1: "퍼센트" for 부식성 does not say whether it is wt% or vol%. [SEEN by absence]

### 별표 9: 위험물질의 기준량(제273조 관련) <개정 2019. 12. 26.>

[INFERENCE: cell mapping] The PDF prints the 기준량 values as a separate column. I paired values with items in reading order. The per-group counts match exactly (7 + 14 + 8 + 7 + 3 + 1 + 2 + 9 values), but verify against the PDF before reusing.

| 위험물질 | 기준량 |
|---|---|
| 1. 폭발성: 가. 질산에스테르류 (니트로글리콜·니트로글리세린·니트로셀룰로오스 등) | 10 kg |
| 나. 니트로화합물 (트리니트로벤젠·트리니트로톨루엔·피크린산 등) / 다. 니트로소화합물 / 라. 아조화합물 / 마. 디아조화합물 / 바. 하이드라진 유도체 | 200 kg each |
| 사. 유기과산화물 (과초산, 메틸에틸케톤 과산화물, 과산화벤조일 등) | 50 kg |
| 2. 가. 리튬 5 / 나. 칼륨·나트륨 10 / 다. 황 100 / 라. 황린 20 / 마. 황화인·적린 50 / 바. 셀룰로이드류 150 / 사. 알킬알루미늄·알킬리튬 10 / 아. 마그네슘 분말 500 / 자. 금속분말 1,000 / 차. 알칼리금속 50 / 카. 유기금속화합물 50 / 타. 금속의 수소화물 300 / 파. 금속의 인화물 300 / 하. 칼슘탄화물·알루미늄 탄화물 300 | kg |
| 3. 가–라: (1) acid itself 300 kg; (2) salts 50 kg (차아염소산, 아염소산, 염소산, 과염소산) | |
| 마. 브롬산염류 100 / 바. 요오드산염류 300 / 사. (1) 과산화수소 300, (2) 무기과산화물 50 / 아. 질산염류 1,000 / 자. 과망간산 및 그 염류 1,000 / 차. 중크롬산 및 그 염류 3,000 | kg |
| 4. 인화성 액체: 가 (인화점 23℃ 미만 & 초기끓는점 35℃ 이하) 200 L / 나 (23℃ 미만 & 35℃ 초과) 400 L / 다 (23℃ 이상 60℃ 이하) 1,000 L | |
| 5. 인화성 가스 (all items) | 50 m³ |
| 6. 부식성: 가. 산류 300 kg; 나. 염기류 300 kg | [INFERENCE: cell mapping] two values for 가(1), 가(2), 나 |
| 7. 급성 독성: 가 (LD50 경구 ≤5 mg/kg) 5 / 나 (경피 ≤50) 5 / 다 (가스 LC50 ≤100ppm, 증기 ≤0.5mg/ℓ, 분진·미스트 ≤0.05mg/ℓ) 5 / 라 (경구 5~50) 20 / 마 (경피 50~200) 20 / 바 (가스 100~500ppm, 증기 0.5~2.0, 분진 0.05~0.5) 20 / 사 (경구 50~300) 100 / 아 (경피 200~1,000) 100 / 자 (가스 500~2,500ppm, 증기 2.0~10, 분진 0.5~1.0) 100 | kg |

비고 [SEEN]:
1. 기준량은 제조 또는 취급하는 설비에서 하루 동안 최대로 제조하거나 취급할 수 있는 수량.
2. 순도 100퍼센트 기준.
3. 2종 이상: R = C1/T1 + C2/T2 + … + Cn/Tn. If R ≥ 1 ("1 이상"), the 기준량 is treated as exceeded.
4. A substance in two categories takes the smallest 기준량.
5. 인화성가스 기준량 is the value at operating temperature and pressure.

Operators: the official ranges use "A 이상 B 이하" (both inclusive). For example, 라 reads "킬로그램당 5밀리그램(체중) 이상 50밀리그램(체중) 이하". The boundaries therefore overlap between tiers (5 mg/kg appears in both 가 and 라). [SEEN; the overlap is an observation]

---

## 7. 화학물질의 분류·표시 및 물질안전보건자료에 관한 기준 (고용노동부고시); 산업안전보건법 제110~115조

**Status: verified.**

- Official title: 화학물질의 분류·표시 및 물질안전보건자료에 관한 기준. Type: 고용노동부고시 (행정규칙).
- 현행: [시행 2026. 4. 24.] [고용노동부고시 제2026-26호, 2026. 4. 24., 일부개정]. 부칙: "이 고시는 발령한 날부터 시행한다." [SEEN]
- Scheduled version: not checked (unverified).
- URLs: https://www.law.go.kr/행정규칙/화학물질의분류ㆍ표시및물질안전보건자료에관한기준 ; body https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000278320
- 제1조 basis: 산업안전보건법 제104조, 제110조부터 제116조까지; 시행령 제86조; 시행규칙 제141조, 제156조부터 제171조까지; 시행규칙 별표 18.
- 제3조 has the 적용제외 물질 list. I did not extract it this session.

### Annex list [SEEN]

- [별표 1] 화학물질 등의 분류(제4조 관련)
- **[별표 2] 경고표지의 기재항목(제6조 관련)**. 제6조 ① says: "규칙 제170조에 따른 경고표지의 그림문자, 신호어, 유해ㆍ위험 문구, 예방조치 문구는 별표 2와 같다." **GHS pictograms, signal words, and H/P statements are therefore in 별표 2.**
- [별표 3] 경고표지의 양식 및 규격(제7조 관련). Layout and size only.
- **[별표 4] 물질안전보건자료(MSDS)의 작성항목 및 기재사항(제10조제1항 관련)**
- [별표 5] 용도분류체계(제11조 관련)
- [별표 6] 건강 및 환경 유해성 분류에 대한 한계농도 기준(제11조 관련)
- [별표 7] 영업비밀에 해당함을 입증하는 자료 및 대체 필요성에 대한 판단기준

Related rules [SEEN]:
- 제6조의2 ⑥: "유해ㆍ위험문구 및 예방조치 문구는 해당 문구를 표시하되 코드 번호를 함께 표시할 수 있다." The H/P code numbers are optional extras next to the wording.
- 제6조의2 ② precedence rules: "해골과 Ⅹ자형 뼈" takes precedence over "감탄부호(!)". 부식성 takes precedence over 피부/눈 자극성. 호흡기 과민성 takes precedence over 피부 과민성, 피부 자극성 or 눈 자극성. With 5 or more pictograms, showing 4 is allowed.
- 제6조의2 ③: if both "위험" and "경고" apply, show "위험" only.
- 제6조의2 ⑤: 7 or more P statements → 6 may be shown, including at least one each of 예방, 대응, 저장 and 폐기.
- 제6조 ②: contents of 100 g or 100 ㎖ **이하** → 명칭, 그림문자, 신호어, 공급자 정보 only.
- 제8조: label background white, text and border black. GHS pictogram: black symbol, red border in principle, white background.

### MSDS 16 items: 제10조 ① (order fixed) [SEEN]

1. 화학제품과 회사에 관한 정보
2. 유해성ㆍ위험성
3. 구성성분의 명칭 및 함유량
4. 응급조치요령
5. 폭발ㆍ화재시 대처방법
6. 누출사고시 대처방법
7. 취급 및 저장방법
8. 노출방지 및 개인보호구
9. 물리화학적 특성
10. 안정성 및 반응성
11. 독성에 관한 정보
12. 환경에 미치는 영향
13. 폐기 시 주의사항
14. 운송에 필요한 정보
15. 법적규제 현황
16. 그 밖의 참고사항

- 제10조 ②: 세부작성 항목 및 기재사항은 별표 4.
- 제11조 ⑦: if information cannot be obtained, write "자료 없음". If not applicable, write "해당 없음".
- 제11조 ⑨: components below the 한계농도 (1% for 규칙 별표 18 제1호가목; 별표 6 values for 나목) may be omitted.
- [SEEN] A 부칙 transitional rule says MSDS "2026년 6월 30일까지 작성하는" may use the former 별표 4. That date has passed as of 2026-12-14.

### 산업안전보건법 제110~115조 subject lines [SEEN]

Identical in the 현행 version (2026. 12. 8.) and in the scheduled versions of 2027. 1. 1., 2027. 1. 8. and 2027. 10. 28.

- 제110조(물질안전보건자료의 작성 및 제출)
- 제111조(물질안전보건자료의 제공)
- 제112조(물질안전보건자료의 일부 비공개 승인 등)
- 제113조(국외제조자가 선임한 자에 의한 정보 제출 등)
- 제114조(물질안전보건자료의 게시 및 교육)
- 제115조(물질안전보건자료대상물질 용기 등의 경고표시)

URLs: https://www.law.go.kr/법령/산업안전보건법 (lsiSeq=285379). Future versions: lsInfoR.do?lsiSeq=283449&efYd=20270101, lsiSeq=287805&efYd=20270108, lsiSeq=291447&efYd=20271028.

---

## 8. 고압가스 안전관리법

**Status: partially_verified.** The governing law and its 시행일 are verified. Detailed colour-coding content is unverified (see below).

- Official title: 고압가스 안전관리법 (약칭: 고압가스법). Type: 법률. 현행: [시행 2026. 3. 10.] [법률 제21438호, 2026. 3. 10., 타법개정]. Ministry: 산업통상부 (자원안전팀). [SEEN]
  - URL: https://www.law.go.kr/법령/고압가스안전관리법
- 시행규칙 현행: [시행 2026. 6. 11.] [산업통상부령 제15호, 2026. 6. 11., 일부개정]. **Scheduled: [시행 2027. 7. 1.]**, same 부령 제15호. [SEEN]
  - URL: https://www.law.go.kr/법령/고압가스안전관리법시행규칙
- Container marking rules are in 시행규칙 **제41조(용기등의 표시 및 각인)** and these annexes:
  - **[별표 24] 용기등의 표시(제41조제1항 관련) <개정 2026. 6. 11.>** [SEEN]
    - 1.가 용기의 각인: manufacturer, gas name, serial number, V, W, TW, test date, TP, FP, etc.
    - 1.나 "용기의 도색 및 표시": "용기제조자 또는 수입자는 … 용기의 외면에 도색을 하고 충전하는 가스의 명칭을 표시할 것". There is a colour table for 1) 가연성가스 및 독성가스의 용기 and for other gases. Colours seen in the PDF include 밝은 회색, 주황색, 황색, 백색, 갈색 and 회색. 항목 7: "용기의 도색 색상은 「산업표준화법」에 따른 한국산업표준을 기준으로 …".
    - PDF: https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=164930325&bylClsCd=110201
  - [별표 25] 합격 용기등에 대한 각인 또는 표시(제41조제2항 관련)
- **Unverified**: the exact gas-to-colour pairs. The PDF text extraction separated the table cells, so I did not reconstruct the mapping (e.g., which gas is 주황색). Also unverified: whether the 2027. 7. 1. scheduled version changes 별표 24. That version is served from a different file ID (flSeq 164932873), and I did not compare the contents.
- Scope: [INFERENCE] 고압가스 is defined in 고압가스 안전관리법 시행령 제2조 by pressure and temperature thresholds. I did not read it this session. Separately, 위험물안전관리법 시행규칙 별표 19 Ⅱ.6.나 [SEEN] forbids loading 위험물 together with 고압가스, except gases a 소방청 고시 exempts.

---

## 9. External chemical lookup APIs

### 9a. PubChem PUG REST: **verified** (reachable, with official usage policy)

- [SEEN] `GET https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/acetone/property/MolecularFormula,MolecularWeight/JSON` → HTTP 200, `{"PropertyTable":{"Properties":[{"CID":180,"MolecularFormula":"C3H6O","MolecularWeight":"58.08"}]}}`. Note that MolecularWeight comes back as a **string**.
- [SEEN] `GET https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/67-64-1/cids/JSON` → HTTP 200, `{"IdentifierList":{"CID":[180]}}`. A CAS number works through the `name` namespace.
- [SEEN] Response header: `X-Throttling-Control: Request Count status: Green (0%), Request Time status: Green (0%), Service status: Green (37%)`. Also `Access-Control-Allow-Origin: *`.
- Official policy, from https://pubchem.ncbi.nlm.nih.gov/docs/programmatic-access (source markdown: https://pubchem.ncbi.nlm.nih.gov/pcfe/docs/markdown/programmatic-access.md) [SEEN]:
  - "We ask that any user, application, or organization not make more than **5 requests per second**". Also: "We cannot offer API keys or whitelists to exceed these limits."
  - "PubChem has a standard time limit of **30 seconds per web service request**". A timeout error is returned after that.
- From https://pubchem.ncbi.nlm.nih.gov/docs/dynamic-request-throttling (source: …/pcfe/docs/markdown/dynamic-request-throttling.md) [SEEN]:
  - Requests that exceed limits are rejected with **HTTP 503**. Users who keep exceeding them are blocked for a period of time.
  - The Request Count and Request Time statuses are Green (<50%), Yellow (50–75%), Red (>75%) and Black (limit exceeded; requests blocked). Service status runs Idle, Moderate, Busy, Overloaded.
  - Limits "may be dynamically changed" during excessive demand.
- **Unverified**: the commonly cited "400 requests per minute" and "300 seconds running time per minute". These figures appear only in third-party sources (e.g., Towards Data Science and skill reference files). The current official pages I opened do not state them.
- PubChem data licensing and citation terms: not checked this session (unverified).

### 9b. KOSHA MSDS Open API on data.go.kr: **verified** (exists). Not registered.

- [SEEN] Name: 한국산업안전보건공단_물질안전보건자료 조회 서비스. Dataset ID 15157612. Provider: 한국산업안전보건공단 (디지털계획부).
  - Page: https://www.data.go.kr/data/15157612/openapi.do ; catalog JSON: https://www.data.go.kr/catalog/15157612/openapi.json
- [SEEN] Endpoint base: `https://apis.data.go.kr/B552468/msdschem1`. Type: REST. Format: **XML**. Update cycle: 실시간. License: "이용허락범위 제한 없음". Cost: 무료. Registered 2026-03-13, modified 2026-09-17.
- [SEEN, via page summary] There are 17 operations: 화학물질목록 search (searchWrd, searchCnd, numOfRows, pageNo), then one operation per MSDS section 1–16, keyed by chemId.
- [SEEN] `serviceKey` is **required**: an authentication key issued by data.go.kr after a 활용신청 (usage application) with a data.go.kr account.
- [SEEN] Disclaimer: "공단에서 제공하는 화학물질정보는 MSDS 작성과 검토 시 참고용으로만 활용이 가능하며 산업안전보건법 110조 및 11조에 의거하여 MSDS 작성과 제공은 화학물질 제조·수입자의 의무입니다". "11조" is as written on the page; it is probably a typo for 111조.
- **Unverified**: whether approval is automatic, and the 개발계정/운영계정 daily traffic limits. The page content I retrieved did not state them.

---

## 10. Image licensing

**Status: partially_verified.** Statutory text was seen directly; how it applies to the images is my inference.

- 저작권법 (현행 [시행 2026. 10. 29.] [법률 제21595호, 2026. 4. 28., 일부개정]), https://www.law.go.kr/법령/저작권법 [SEEN]:
  - **제7조(보호받지 못하는 저작물)**: "다음 각 호의 어느 하나에 해당하는 것은 이 법에 의한 보호를 받지 못한다." 1. 헌법ㆍ법률ㆍ조약ㆍ명령ㆍ조례 및 규칙. 2. 국가 또는 지방자치단체의 고시ㆍ공고ㆍ훈령 그 밖에 이와 유사한 것. … 4. 국가 또는 지방자치단체가 작성한 것으로서 제1호부터 제3호까지에 규정된 것의 편집물 또는 번역물.
  - **제24조의2(공공저작물의 자유이용)** ①: works that the 국가 또는 지방자치단체 created in the course of duty and published may be used without permission. Exceptions include 국가안전보장, 사생활/사업상 비밀, information restricted by other laws, and works registered with the 한국저작권위원회 and managed as 국유/공유재산.
- [INFERENCE] 산업안전보건법 시행규칙 is a 부령, which counts as a "명령" under 제7조 1호. Its 별표 are part of the 부령 text, so the 별표 6 sign images, as published in the 부령, are very likely unprotected under 제7조. Even if not, 제24조의2 ① would permit free use of a 국가 work. **This is uncertain.** I found no official statement or court ruling that pictograms embedded in a 별표 are covered. The underlying pictograms may also derive from ISO 7010 / KS designs, and the law.go.kr rendering does not settle their status. Treat this as "likely free to reproduce for educational use, cite the source", not as a confirmed licence.
- KOSHA official sign-image download page with terms: **unverified (not found)**. Web search found no official KOSHA page that offers 안전보건표지 image files with stated terms. A related data.go.kr KOSHA media dataset (15143819, a 신규입사자 safety guide) is licensed under **공공누리 제4유형** (출처표시, 상업적 이용금지, 변경금지). That shows KOSHA sometimes applies KOGL Type 4. It does not apply to sign images automatically.
- UNECE GHS pictograms: **unverified**. unece.org returned HTTP 403 to automated fetches (`https://unece.org/transport/dangerous-goods/ghs-pictograms`). A Swiss federal notification-office page says the official pictograms can be downloaded from UNECE (GIF/RGB, EPS; "label" files for CMYK). I could not read UNECE's terms of use or copyright notice. Check them manually in a browser.
- [INFERENCE] Safer path for the project: draw signs from the official geometry and colour specifications (별표 7, 8 and 9 and 고시 제8조), or embed the law.go.kr 별표 images with a citation. Keep a licence note per asset.

---

## Summary of corrections to assumptions in the task brief

1. 지정수량 배수 합산: **위험물안전관리법 제5조 제5항**, not 제2항.
2. 시행령 별표 1 비고 numbers: 황 = 비고 3, 인화성고체 = 비고 8, 인화성액체 = 11, 특수인화물 = 12, 제1석유류 = 13, 알코올류 = 14, 제2석유류 = 15, 제3석유류 = 16, 제4석유류 = 17, 동식물유류 = 18, 과산화수소 = 22, 질산 = 23.
3. "수용성" is not defined in 시행령 or 시행규칙. Its test is in 소방청고시 「위험물안전관리에 관한 세부기준」 제13조 ②.
4. 안전보건규칙 별표 9 belongs to **제273조** (특수화학설비 계측장치), not to 제16/17/225조.
5. In the MSDS 고시, the GHS pictograms, signal words and H/P statements are in **별표 2**. 별표 3 is the label layout and size.
6. 제5류 지정수량 is set by 종 (제1종 10 kg, 제2종 100 kg), not by 품명.
