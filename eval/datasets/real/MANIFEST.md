# Real SDS/MSDS evaluation set (local only)

Purpose: local evaluation of SDS/MSDS extraction robustness for the Chemical Safety Agent (educational project).
Access date for all files: **2026-12-14**. All files were downloaded with `curl` from the manufacturer's/supplier's own
official site. No login, CAPTCHA, account or form submission was involved.

**Do not commit the PDFs.** None of the 8 documents has explicit permission for redistribution (7 are `not_permitted`,
1 is `unresolved`). Commit only this manifest, and add `eval/datasets/real/R*/` to `.gitignore`.

Every file was checked to start with `%PDF`. SHA-256 and page counts come from pypdfium2 (run in the project `.venv`
with `python -I`).

## Documents

| ID | Product | Manufacturer / supplier | Lang | SDS revision date (page 1) | Hazard / layout features | File | Pages | Size (bytes) |
|---|---|---|---|---|---|---|---|---|
| R01 | KZ-A-S004 황산 (Sulfuric Acid), 93~98 % | 고려아연(주) 온산제련소 (Korea Zinc) | ko | Revision date 2022-06-29 (issue 2010-03-11, v1.2) | corrosive (금속부식성 1, 피부부식성 1); 2 components with ranges (93~98 / 2~7 %); 16항목 Korean format; multi-page; **the text layer is out of reading order** (section 2 text is extracted before section 1, and section 3 is mixed with P-statements), so this is a hard case for extraction | `R01/KZ-A-S004_sulfuric_acid_ko.pdf` | 10 | 360844 |
| R02 | Mixed-Xylene | 지에스칼텍스(주) (GS Caltex) | ko | 최종 개정일자 2025-12-31 (최초 2008-07-25) | flammable liquid (구분 3); mixture of 3 components with ranges (80~90, 10~20, 0.1~0.2 %); 16항목 format; multi-page tables (15 pp) | `R02/gscaltex_980_mixed_xylene_ko.pdf` | 15 | 526119 |
| R03 | Propylene | 지에스칼텍스(주) (GS Caltex) | ko | 최종 개정일자 2025-12-31 (최초 2008-07-25) | gas (고압가스: 액화가스, H280); flammable gas 구분 1 (H220); 16항목 format | `R03/gscaltex_945_propylene_ko.pdf` | 10 | 411040 |
| R04 | Acetone (Cat. A18-4 family) | Fisher Scientific Company | en | Revision Date 18-Dec-2025 (Rev. 9; created 28-Apr-2009) | flammable liquid Cat. 2; US OSHA HCS 2024 layout; multi-page | `R04/fisher_A18P4_acetone_en.pdf` | 10 | 121965 |
| R05 | Hydrogen peroxide, 30 % (Cat. H325-500) | Fisher Scientific Company | en | Revision Date 18-Dec-2025 (Rev. 14; created 22-Sep-2009) | oxidizer (Oxidizing liquids Cat. 2); corrosive (Skin Corr. 1A); ranges (H2O2 20-35 %, water 65-80 %) | `R05/fisher_H325500_hydrogen_peroxide_30_en.pdf` | 10 | 130798 |
| R06 | Nitrogen (compressed gas), SDS # 001040 | Airgas USA, LLC | en | Date of issue/revision 3/28/2025 (v21.06; previous issue 9/13/2024) | gas (Gases under pressure, compressed gas; simple asphyxiant); key-value layout with labels separated from values; contains generic "range ... to protect confidentiality" wording; multi-page | `R06/airgas_001040_nitrogen_en.pdf` | 11 | 231204 |
| R07 | WD-40 Multi-Use Product Aerosol (Low VOC / CARB-compliant, US GHS) | WD-40 Company | en | SDS Date of Preparation: November 13, 2024 | consumer mixture; flammable aerosol Cat. 1; gas (CO2 propellant, 2-3 %); ranges (45-50 %, <35 %, 10 - <25 %); **confidential**: the ingredient table notes "The specific chemical identity and exact percentages are a trade secret."; ingredient listed with several CAS numbers | `R07/wd40_mup_aerosol_low_voc_us_en.pdf` | 5 | 230619 |
| R08 | EM-6432 (catalyst) | Nippon Ketjen Co Ltd (manufacturer); 지에스칼텍스(주) (supplier) | ko | 최종 개정일자 2024-04-05; MSDS번호 field reads "정부제출유예 (2026-01-16)" | solid mixture of 4 components with ranges (45~50, 25~30, 25~30, 1~5 %); carcinogen 1A, skin sensitizer; component cell with 2 KE numbers; MSDS number deferred (unusual field value); 16 pp | `R08/gscaltex_850_EM-6432_ko.pdf` | 16 | 466888 |

### SHA-256

| ID | sha256 |
|---|---|
| R01 | `99a389b0bd901feea7848af38150048213a737ebec3fa050b4fdf93704b70e55` |
| R02 | `9fd372b605845b371f6f323c03e3e791e95db5619e63f5480795ad23806b87df` |
| R03 | `e3e6b6ed0c5a51d38482604f88f1b808d60a702092cbabee8ca5ddf12eb7aff3` |
| R04 | `08b3b20730e03106b7867f2376c5bfbee388bcecccb19d61468b70289f1e59bb` |
| R05 | `6ae05f4d8513184325494d8a1584eb6811b3113a73b83a4aba9837ab87d7acbd` |
| R06 | `c7045e3c1078439c23495fa618bc196a38279e1d82268967ed272b391dc77de0` |
| R07 | `128bd0613f62a9c4ffd12363ebc986cbca434e4fb7afbd395feeb734f6e3b4e8` |
| R08 | `610136011f593d67cd78b79f3e8a179600aa6c7738989dc7b30067a373e4f76d` |

### Sources

| ID | Source URL (exact PDF URL) | Landing page |
|---|---|---|
| R01 | https://koreazinc.co.kr/wp-content/themes/koreazinc/assets/files/customer/KZ-A-S004_%ED%99%A9%EC%82%B0(Sulfuric%20Acid).pdf | https://www.koreazinc.co.kr/customer/msds/ |
| R02 | https://www.gscaltex.com/downloadMsds/980 (served as `RELEASE_2025-12-31_AR0003_Mixed-Xylene_ko_13.0.pdf`) | https://www.gscaltex.com/kr/CustomerSupport/MSDS |
| R03 | https://www.gscaltex.com/downloadMsds/945 (served as `RELEASE_2025-12-31_PD1072_Propylene_ko_9.0.pdf`) | https://www.gscaltex.com/kr/CustomerSupport/MSDS |
| R04 | https://www.fishersci.com/store/msds?partNumber=A18P4&productDescription=ACETONE+ACS+4L&vendorId=VN00033897&countryCode=US&language=en | https://www.fishersci.com/us/en/catalog/search/sdshome.html |
| R05 | https://www.fishersci.com/store/msds?partNumber=H325500&productDescription=HYDROGEN+PEROXIDE&vendorId=VN00033897&countryCode=US&language=en | https://www.fishersci.com/us/en/catalog/search/sdshome.html |
| R06 | https://www.airgas.com/msds/001040.pdf | https://www.airgas.com/sds-search |
| R07 | https://files.wd40.com/pdf/sds/mup/wd-40-multi-use-product-aerosol-low-voc-sds-us-ghs.pdf | https://www.wd40company.com/partners-suppliers/safety-data-sheets/ |
| R08 | https://www.gscaltex.com/downloadMsds/850 (served as `RELEASE_2024-04-05_CAT1508_EM-6432_ko_1.0.pdf`) | https://www.gscaltex.com/kr/CustomerSupport/MSDS |

### Redistribution status

| ID(s) | Status | Relevant wording (short quote) | Terms URL |
|---|---|---|---|
| R01 | **unresolved** | No terms-of-use or legal-notice page was found. The only notice is the footer "Copyright 2025 KOREAZINC. All Rights Reserved." The MSDS page has no reuse statement. | https://www.koreazinc.co.kr/customer/msds/ (footer) |
| R02, R03, R08 | **not_permitted** | 법적고지 §1: "비상업적이고 개인적인 용도로만 사용할 수 있습니다" and the information may not be "상업적이거나 공공의 목적으로 내려 받거나 수정, 변경, 유통, 배포" | https://www.gscaltex.com/kr/LegalNotice |
| R04, R05 | **not_permitted** | "authorizes you to view and download the materials ... only for your personal, non-commercial use"; "You may not ... distribute or otherwise use them for any public or commercial purpose." | https://www.fishersci.com/us/en/footer/website_terms_and_conditions.html |
| R06 | **not_permitted** | §13: a single copy may be made "for your use in learning about, evaluating, or acquiring Company services or products"; "No other permission is granted to you to print, copy, reproduce, distribute ..." | https://airgas.com/terms |
| R07 | **not_permitted** | §3(a): "You have no right to use, copy, display, perform, publish, create derivative works from" the site content, except as the Agreement expressly allows. SDS are not specifically mentioned. | https://wd40company.com/terms-of-use/ |

Notes:
- None of these terms gives an SDS-specific exception. Local evaluation by the project falls within "personal / non-commercial / learning" use at most. Fisher's terms also say that use "on any other Web site or networked computer environment for any purpose is prohibited", so keep these copies on the local machine and do not put them on shared drives or in CI artifacts.
- Laws that require SDS to be made available to downstream users (OSHA HCS, 산업안전보건법) do not grant a public redistribution licence.

## Coverage against the selection criteria

- Manufacturers/suppliers: 5 sites (Korea Zinc, GS Caltex, Fisher Scientific, Airgas, WD-40 Company), plus Nippon Ketjen as a 6th manufacturer named in R08. There are 5 distinct layouts: KZ/KOSHA-style Korean, GS Caltex Korean, Fisher US, Airgas US, and WD-40 US.
- Korean 16항목: R01, R02, R03, R08 (4 documents). English: R04, R05, R06, R07 (4 documents).
- Flammable liquid: R04 (acetone), R02 (xylene). Oxidizer: R05 (H2O2 30 %). Corrosive: R01 (H2SO4), R05. Mixture with ranges: R02, R07, R08 (R01/R05 are 2-component ranges). Confidential/trade secret: R07, and partly R06 (generic range-confidentiality wording). Gas: R06 (compressed N2), R03 (liquefied propylene), R07 (CO2 propellant aerosol). Multi-page tables: R02 (15 pp), R08 (16 pp), R01, R04-R06.

## Acquisition procedure

1. From PowerShell or Git Bash, create `eval/datasets/real/R01` … `R08`.
2. Download each file with curl. A browser-like User-Agent is enough; no cookies or login are needed. For example:
   ```bash
   cd "eval/datasets/real"
   curl -sS -L -A "Mozilla/5.0" -o R01/KZ-A-S004_sulfuric_acid_ko.pdf "https://koreazinc.co.kr/wp-content/themes/koreazinc/assets/files/customer/KZ-A-S004_%ED%99%A9%EC%82%B0(Sulfuric%20Acid).pdf"
   curl -sS -L -A "Mozilla/5.0" -o R02/gscaltex_980_mixed_xylene_ko.pdf "https://www.gscaltex.com/downloadMsds/980"
   curl -sS -L -A "Mozilla/5.0" -o R03/gscaltex_945_propylene_ko.pdf "https://www.gscaltex.com/downloadMsds/945"
   curl -sS -L -A "Mozilla/5.0" -o R04/fisher_A18P4_acetone_en.pdf "https://www.fishersci.com/store/msds?partNumber=A18P4&productDescription=ACETONE+ACS+4L&vendorId=VN00033897&countryCode=US&language=en"
   curl -sS -L -A "Mozilla/5.0" -o R05/fisher_H325500_hydrogen_peroxide_30_en.pdf "https://www.fishersci.com/store/msds?partNumber=H325500&productDescription=HYDROGEN+PEROXIDE&vendorId=VN00033897&countryCode=US&language=en"
   curl -sS -L -A "Mozilla/5.0" -o R06/airgas_001040_nitrogen_en.pdf "https://www.airgas.com/msds/001040.pdf"
   curl -sS -L -A "Mozilla/5.0" -o R07/wd40_mup_aerosol_low_voc_us_en.pdf "https://files.wd40.com/pdf/sds/mup/wd-40-multi-use-product-aerosol-low-voc-sds-us-ghs.pdf"
   curl -sS -L -A "Mozilla/5.0" -o R08/gscaltex_850_EM-6432_ko.pdf "https://www.gscaltex.com/downloadMsds/850"
   ```
3. Check each file: the first 5 bytes must be `%PDF-`, and the SHA-256 should match the table (`sha256sum R0*/*.pdf`). A different hash usually means the supplier has published a new revision. Record the new revision date and hash instead of treating it as an error. GS Caltex download IDs are tied to a specific release, while Fisher, Airgas and WD-40 URLs always serve the current revision.
4. If a URL stops working, search the landing page for the product (GS Caltex: product name; Fisher: catalog number A18-4 / H325-500; Airgas: SDS # 001040; Korea Zinc: 관리번호 KZ-A-S004).

## Candidates skipped

| Candidate | Reason |
|---|---|
| 덕산약품공업 / Duksan Pure Chemicals (duksan.kr) | The product/MSDS search returns "비정상 자동화 요청이 제한되었습니다" (automated requests blocked). This is bot detection, so I did not work around it. A direct English acetone PDF (`/uploads/msds_eng/59e_Acetone.pdf`) responded, but I did not use it because the site explicitly restricts automated access. |
| 삼전순약 / Samchun (samchun.com) | The MSDS page says the files are intended for the purchasing company's use only (not_permitted), and the listing page uses JS. I skipped it in favour of sources with clearer access. |
| 대정화금 / Daejung (daejungchem.co.kr) | No public MSDS PDF links were found by search. Not pursued further. |
| Sigma-Aldrich / Merck (sigmaaldrich.com/.../sds/...) | The request timed out with 0 bytes (bot protection likely). Skipped. |
| Klean-Strip / W.M. Barr (kleanstrip.com) paint thinner (trade-secret mixture) | The official site returned HTTP 403 to curl. Copies on retailer or university sites (Lowe's, Home Depot, etc.) are not the manufacturer's own site, so they were excluded. WD-40 (R07) is used for the trade-secret mixture case instead. |
| WD-40 standard (non-Low-VOC) US aerosol SDS | The guessed URL on files.wd40.com returned 403. The landing page only linked the Low VOC aerosol for the US, which is used as R07. |
| Hanwha (hcc.hanwha.co.kr) NaOH SDS | Available, but in English. A corrosive is already covered by R01/R05, so it was not needed. |
| KOSHA MSDS system (msds.kosha.or.kr) | Not attempted. KOSHA generates sheets on demand through a query form, and these are not manufacturer documents. It could be a future source for a public-agency Korean sample. |

## Gaps

- No Korean MSDS in this set has an explicit 영업비밀 (confidential business information) or 대체자료 entry. R08 only shows the "정부제출유예" MSDS-number field. The confidential case is covered only in English (R07).
- No document has explicit redistribution permission. For a committable public fixture, synthetic SDS are still needed.
- Two documents share one layout family each: Fisher (R04/R05) and GS Caltex (R02/R03/R08).
