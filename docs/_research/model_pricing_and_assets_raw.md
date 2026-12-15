# Model pricing & asset licensing — raw research notes

- Compiled: 2026-12-14. All "accessed" dates below are 2026-12-14 unless stated.
- Tags: **[SEEN]** = read on the cited official page (through WebFetch summarisation; short quotes are as returned). **[SEEN-SNIPPET]** = seen only in search-engine result summaries of an official URL, page itself not fetched. **[INFERENCE]** = my reasoning, not stated by a source. **UNVERIFIED** = could not confirm; reason given.
- Note on method: WebFetch returns a model-summarised view of each page. Treat the quoted figures as high-confidence, but re-check prices by eye before committing them to code or docs.

---

## PART A — Gemini API

### A0. Documentation URL changes [SEEN]
- `https://ai.google.dev/gemini-api/docs/pricing` → 301 → `https://aistudio.google.com/docs/pricing`
- `https://ai.google.dev/gemini-api/docs/models` → 301 → `https://aistudio.google.com/docs/models`
- `https://ai.google.dev/gemini-api/docs/rate-limits` → 301 → `https://aistudio.google.com/docs/rate-limits`
- `https://ai.google.dev/gemini-api/terms` → 301 → `https://aistudio.google.com/docs/terms`

### A1. Flash-class models: status, price, capabilities

Sources:
- Pricing: https://aistudio.google.com/docs/pricing (accessed 2026-12-14). The page shows no "last updated" date.
- Models overview: https://aistudio.google.com/docs/models (accessed 2026-12-14)
- Per-model pages: https://aistudio.google.com/docs/models/<model-id> (accessed 2026-12-14)
- Deprecations: https://aistudio.google.com/docs/deprecations (accessed 2026-12-14)

Prices are USD per 1M tokens, paid tier, Standard inference tier. Batch, Flex and Priority rates also exist but were not collected.

| Model ID | Status [SEEN] | Paid input | Paid output | Context cache | >200k tier? | Free tier [SEEN] | Structured output / Function calling [SEEN] | Release / shutdown [SEEN, deprecations page] |
|---|---|---|---|---|---|---|---|---|
| `gemini-3.8-flash` | Stable ("Stable: `gemini-3.8-flash`"); latest update "September 2026" | **$0.75 through Dec 31, 2026; $1.50 from Jan 1, 2027** (no audio split listed) | **$3.75 through Dec 31, 2026; $7.50 from Jan 1, 2027** | $0.075 → $0.15 (Jan 1, 2027); storage $0.50/1M tok/hr | None listed | Yes: input, output and caching "Free of charge" | Yes / Yes. Thinking "Supported (low, medium, high)"; "`minimal` is not supported and returns an error" | Released Sep 2, 2026; no shutdown announced |
| `gemini-3.6-flash` | Stable; latest update "July 2026"; described as "a previous-generation Flash model that remains available for production use" | **$0.75 through Dec 31, 2026; $1.50 from Jan 1, 2027** | **$3.75 through Dec 31, 2026; $7.50 from Jan 1, 2027** | $0.075 → $0.15; storage $0.50/1M tok/hr | None listed | Yes | Yes / Yes | Released Jul 21, 2026; no shutdown announced |
| `gemini-3.5-flash-lite` | Stable; latest update "July 2026" | $0.30 (text/image/video/audio) | $2.50 | $0.03; storage $1.00/1M tok/hr | None listed | Yes (input/output); caching "Not available" on free tier | Yes / Yes | Released Jul 21, 2026; no shutdown announced |
| `gemini-3.1-flash-lite` | Stable | $0.25 text/image/video; $0.50 audio | $1.50 | $0.025 / $0.05 audio | None listed | Yes (no free caching) | UNVERIFIED (model page not fetched) | Released May 7, 2026; **shutdown May 7, 2027** → `gemini-3.5-flash-lite` |
| `gemini-3-flash-preview` | **Preview**; pricing page calls it "Our legacy Flash model" | $0.50 text/image/video; $1.00 audio | $3.00 | $0.05 / $0.10 audio | None listed | Yes | UNVERIFIED (model page not fetched) | Released Dec 17, 2025; no shutdown date; replacement `gemini-3.6-flash` |
| `gemini-2.5-flash-lite` | Stable; "is not deprecated and will continue to be served until further notice"; access "limited to users who have actively used" 2.5 models | $0.10 text/image/video; $0.30 audio | $0.40 | $0.01 / $0.03 audio | None listed | Yes (no free caching) | Yes / Yes. Knowledge cutoff "January 2025" | Released Jul 22, 2025; no shutdown announced |
| `gemini-3.5-flash` | **Deprecated**: "deprecated and has been replaced by Gemini 3.6 Flash"; "API requests to `gemini-3.5-flash` are automatically routed to `gemini-3.6-flash`" | Not on pricing page | — | — | — | — | Yes / Yes (per its page) | Released May 19, 2026; endpoint "is not shutting down" (routes to 3.6) |
| `gemini-3.7-flash` | **Deprecated/routed**: endpoint "is not shutting down and automatically routes API requests" to `gemini-3.8-flash` | Not on pricing page | — | — | — | — | UNVERIFIED | Released Aug 13, 2026 |
| `gemini-2.5-flash` | **Deprecated**: "is deprecated and is no longer available to select in Google AI Studio"; models page says requests route to `gemini-3.5-flash-lite` | UNVERIFIED: the pricing page text was cut off before this section | — | — | — | — | — | **Shutdown date listed: December 1, 2026 (already passed)**, replacement `gemini-3.5-flash-lite` |
| `gemini-flash-latest` | Alias. Docs: "Latest" aliases "will get hot-swapped with every new release", with a "2-week notice" before the target changes | Billed as the target model [INFERENCE] | | | | | | UNVERIFIED which model it currently points to (not stated on the fetched pages) |

Other notes:
- [SEEN] The models page also lists `gemini-4-hydrogen` (Gemini 4, no stability label; 1M context, 64K output). Its pricing was not seen in the parts of the pricing page that were read. UNVERIFIED.
- [SEEN] Models page version definitions: Stable "Points to a specific stable model. Stable models usually don't change." Preview "Points to a preview model which may be used for production." Experimental "will typically not be suitable for production use."
- [SEEN] Every model in the pricing table shows "Used to improve our products": **Free tier "Yes"; Paid tier "No"**.
- [SEEN] Google Search grounding on the free tier: "500 RPD free (limit shared for Flash and Flash-Lite)" (pricing page, offset 100000+).
- [INFERENCE] The model-listing endpoint still returns deprecated, routed IDs (`gemini-3.5-flash`, `gemini-3.7-flash`, `gemini-2.5-flash`). Being listed does **not** mean the model is current. Do not hard-code any of those three.

### A1b. Free-tier rate limits — UNVERIFIED (numbers not published on the page)
Source: https://aistudio.google.com/docs/rate-limits (accessed 2026-12-14)
- [SEEN] The page has **no** RPM/TPM/RPD table for the Flash / Flash-Lite text models. The only Flash RPM/RPD table is for `gemini-omni-1.2-flash`: Free "Not supported"; Tier 1 8 RPM / 40 RPD.
- [SEEN] Limits "can be viewed in Google AI Studio" (it links to the AI Studio rate-limit page), and "Specified rate limits are not guaranteed and actual capacity may vary."
- [SEEN] Tier qualification:
  - Free: active project or free trial
  - Tier 1: billing set up plus at least $5 Prepay, or a linked Postpay billing account
  - Tier 2: $100 total, plus 3 days on Postpay
  - Tier 3: $1,000 total, plus 30 days on Postpay
- **UNVERIFIED**: the per-model free-tier RPM/RPD/TPM numbers. Reason: they are not in the public docs; they are shown only per project inside AI Studio, which needs a login. The user should read them from AI Studio → Rate limits.

### A1c. Terms: data use [SEEN]
Source: https://aistudio.google.com/docs/terms (accessed 2026-12-14). The page shows "Effective March 23, 2026".
- Unpaid Services: Google "uses the content you submit to the Services and any generated responses to provide, improve, and develop" products. "human reviewers may read, annotate, and process your API input and output." "Do not submit sensitive, confidential, or personal information to the Unpaid Services."
- Paid Services: Google "doesn't use your prompts" or responses to improve products. It logs them for a limited time for abuse detection and legal requirements.
- What counts as paid for the Gemini API: only when "accessing the API through a Cloud Project associated with an active billing account."
- Users must be "18 years of age or older to use the APIs". The API may not be used in an API client directed to, or likely to be used by, people under 18.
- EEA, Switzerland and the UK: "only Paid Services" may be used when making API clients available to users there.
- [INFERENCE] This matters for an educational project. If the tool is for minors or students under 18, or is offered to EU/UK users, the free tier is not allowed or not appropriate. Do not send personal or confidential data on the free tier.

### A2. Tier check of the existing key

**One** minimal call was made. The second allowed call was not needed.
- Request: `POST https://generativelanguage.googleapis.com/v1beta/models/gemini-3.6-flash:generateContent`, header `x-goog-api-key`. The key was not printed. Prompt "Reply OK", maxOutputTokens 256. Time: 2026-12-14 04:07:56 GMT.
- Result [SEEN]: HTTP 200. Response text "OK", `finishReason: STOP`, `modelVersion: "gemini-3.6-flash"`.
- `usageMetadata` [SEEN]:
  - `promptTokenCount: 2`
  - `candidatesTokenCount: 1`
  - `thoughtsTokenCount: 64`
  - `totalTokenCount: 67`
  - `promptTokensDetails: [{modality: TEXT, tokenCount: 2}]`
  - `serviceTier: "standard"`
- Response headers of interest [SEEN]: `X-Gemini-Service-Tier: standard`. No header names a billing tier, plan, quota or remaining limit. Set-cookie headers were filtered out of the output.
- [SEEN-SNIPPET] `serviceTier` / `X-Gemini-Service-Tier` is the **inference service tier** (standard / flex / priority), not free vs paid billing. Sources: https://aistudio.google.com/api-reference/generate-content and https://aistudio.google.com/docs/flex-inference (search-result summaries, accessed 2026-12-14).
- **Conclusion: the key works for generateContent. Whether it is on the free or paid tier CANNOT be determined from API responses.**
- [INFERENCE] Cost of this call if billed: about 2 input and 65 output-plus-thinking tokens, roughly $0.00025. Thinking tokens are counted. Thinking was on by default and used 64 tokens for a one-word answer, so cost estimates for the project must include thinking tokens.
- How the user can check [SEEN]. Source: https://aistudio.google.com/docs/billing (accessed 2026-12-14):
  - "On the Projects page, you'll be able to see your project's tier and billing plan under the Billing Tier column."
  - The API keys page marks paid projects as "Paid" under "Plan".
  - "Tiers, rate limits, and billing account caps are all determined at the billing account level."
  - To return a project to the free tier, "unlink a project from its billing account".
  - On Prepay, the API "will only serve requests if you have a positive Prepay credit balance."

### A2b. Spending caps / budget alerts [SEEN]
- AI Studio project spend cap. Source: https://aistudio.google.com/docs/billing (accessed 2026-12-14):
  - Labelled "Experimental: The feature is experimental and limited in scope."
  - Where to set it: the Spend page, "Monthly spend cap > Edit spend cap". Needs the project editor, owner or admin role.
  - Caveats: "Billing data processing times can be delayed in AI Studio, up to around 10 minutes." "You may experience overages beyond your project cap..." Batch jobs and agent sessions may also overrun the cap.
- Tier spend caps (set by Google, per billing account): Tier 1 $250 per month; Tier 2 $2,000; Tier 3 $20,000 to $100,000. Free tier "N/A". When a cap is hit, "service is paused for all projects linked to that billing account until the start of the next billing cycle".
- Cloud Billing spend-cap budgets. Source: https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps (accessed 2026-12-14):
  - The Gemini API is an eligible service: "In this release, the eligible services include Gemini API".
  - The cap is enforced when estimated costs "exceed 100% of your budget amount". Alert emails go out at 50%, 80% and 100%.
  - "Alerts-only budgets that don't trigger a spend cap" are a separate option.
  - GA vs preview status is not stated (UNVERIFIED).
- [SEEN-SNIPPET] If caps are set both in AI Studio and in Cloud Billing, whichever is reached first blocks Gemini API usage for the project. Source: search summary of the ai.google.dev billing page.

### A3. Recommendation [INFERENCE]
**Primary model: `gemini-3.6-flash`.** Paid Standard price: $0.75 input / $3.75 output per 1M tokens through Dec 31, 2026, rising to **$1.50 / $7.50 from Jan 1, 2027**. Free tier available.

Reasons:
1. It is labelled Stable, and no shutdown date has been announced.
2. It is the Flash that Google names as the replacement for both `gemini-3.5-flash` and `gemini-3-flash-preview`.
3. It has been out since Jul 21, 2026, longer than 3.8 (Sep 2, 2026).
4. It supports structured outputs and function calling.
5. It has a 1,048,576-token input and 65,536-token output limit.
6. The live test call above succeeded on it.

Alternatives:
- `gemini-3.8-flash`: same price and also stable. Choose it if you want the newest model. Watch the note that "`minimal` thinking is not supported".
- `gemini-3.5-flash-lite`: the cheapest current stable option at $0.30 / $2.50, with no Jan 2027 increase listed.

Risks:
- Pattern risk [INFERENCE]: 3.5 Flash and 3.7 Flash were each re-routed within about 2 months of their successor's release. The 3.6 Flash page already calls it "previous-generation". Pin the model ID in config, and re-check the deprecations page before releases.
- Budget against the 2027 prices, not the current ones.
- Do **not** use `gemini-2.5-flash` (shutdown date Dec 1, 2026), `gemini-3.5-flash` or `gemini-3.7-flash` (both routed), or `gemini-flash-latest` (target is hot-swapped).

---

## PART B — Asset licensing

### B4. UNECE GHS pictograms — terms UNVERIFIED (site blocked automated access)
- [SEEN] HTTP 403 from WebFetch (accessed 2026-12-14) for each of these:
  - https://unece.org/transport/dangerous-goods/ghs-pictograms
  - https://unece.org/labels-ghs
  - https://unece.org/copyright-notice
  - https://unece.org/terms-and-conditions-use-united-nations-websites
  - https://www.unece.org/trans/danger/publi/ghs/pictograms.html
  - https://www.un.org/en/about-us/terms-of-use
- web.archive.org cannot be reached by the fetch tool. A direct curl check of the pages was blocked by the session's permission policy and was not pursued further.
- [SEEN-SNIPPET] From a search summary of https://unece.org/transport/dangerous-goods/ghs-pictograms:
  - The page tells users to right-click the format under each picture and "Save Target As".
  - GIF files are RGB. A "label" TIF rotated 45° is offered for CMYK label printing.
  - The page covers the red-border pictograms for sectors other than transport.
  - **No licence or usage statement was surfaced** in the snippet.
- [SEEN-SNIPPET] https://unece.org/copyright-notice: none of the materials on the site may be reproduced without written permission from the publisher, except as the UN Terms and Conditions allow.
- [SEEN-SNIPPET] https://unece.org/terms-and-conditions-use-united-nations-websites: downloading and copying are allowed for personal, non-commercial use, with no right to resell, redistribute or create derivative works. Permission requests go to the UN Publications Board. (Search summary only; exact wording UNVERIFIED.)
- [SEEN-SNIPPET] GHS publication PDFs carry "Copyright@United Nations, 2017. All rights reserved". Example: https://unece.org/DAM/trans/danger/publi/ghs/ghs_rev07/English/01e_part1.pdf
- Pictogram file URLs: **UNVERIFIED / not recorded**, because the page could not be read.
- [INFERENCE] Governments widely redistribute the pictograms; Safe Work Australia and the Swiss notification office point users to UNECE for downloads. The pictogram designs are also mandated by GHS-based regulation. Even so, the UN site terms as summarised are restrictive ("personal, non-commercial", no redistribution). Until the user reads the pictogram page and terms in a normal browser, treat the right to redistribute the UNECE **files** inside the project as **unconfirmed**. Two safer options:
  - (a) Link to the UNECE page instead of bundling the files.
  - (b) Use the Korean statutory versions (B5) or draw your own rendering of the regulated symbols. Re-drawing still needs checking.
- Action for the user: open https://unece.org/transport/dangerous-goods/ghs-pictograms and https://unece.org/copyright-notice in a browser, and copy the exact wording into this file.

### B5. Korean sources

**5a. law.go.kr (국가법령정보센터) usage policy [SEEN]**
Source: https://open.law.go.kr/LSO/information/guide.do (accessed 2026-12-14)
- "국가법령정보센터를 비롯한 법제처에서 제공하는 모든 법령정보에 대한 저작권은 「저작권법」의 보호를 받는 범위 내에서 법제처에 있습니다."
- "...제공된 법령정보는 영리 목적의 이용을 포함하여 자유로운 활용이 보장됩니다."
- Prohibited or punishable acts include "...자료의 출처를 표기하지 않거나 법제처 이외의 기관으로 명기하여 제공하는 행위". In short: always credit the source as 법제처 / 국가법령정보센터.
- Use may be restricted when "법령정보의 이용이 제3자의 권리를 현저하게 침해하는 경우".
- 공공누리 marking: **not present** on that page [SEEN]. The 별표·서식 page https://www.law.go.kr/법령별표서식/(산업안전보건법시행규칙,6) shows HWP and PDF download options, with no copyright or 공공누리 mark visible [SEEN]. The specific 별표 6 file could not be rendered in the fetch, so its file URL is UNVERIFIED.
- [SEEN-SNIPPET] A search summary of the law.go.kr policy adds that information under 저작권법 제7조, and works wholly owned by 법제처, can be used freely "별도의 이용허락 없이" (without separate permission). This exact sentence was not seen on the fetched guide page.

**5b. 저작권법 제7조 (works not protected) [SEEN]**
Source: https://www.easylaw.go.kr/CSA/template/hwp/csm/695/1-1-1-7/parsed/content.view.html (법제처 찾기쉬운 생활법령, accessed 2026-12-14)
- Item 1: "헌법·법률·조약·명령·조례 및 규칙"
- Item 2: "국가 또는 지방자치단체의 고시·공고·훈령 그 밖에 이와 유사한 것"
- Item 4: "...편집물 또는 번역물"
- Caveat: law.go.kr shows 저작권법 "시행 2026. 10. 29., 법률 제21595호". The easylaw text may predate that amendment, so re-check 제7조 on law.go.kr. UNVERIFIED that the current text is unchanged.
- [INFERENCE] 산업안전보건법 시행규칙 is a 고용노동부령, which falls under 명령 in item 1. Its 별표 6 (안전보건표지의 종류와 형태) is part of the 시행규칙 itself, so the sign drawings in 별표 6 are very likely unprotected under 제7조 제1호. This is a legal interpretation, not a ruling; no source addresses the images in 별표 specifically. A separately produced design file, such as KOSHA's redrawn artwork, is a different work (see 5c).

**5c. KOSHA / 고용노동부 sign files [SEEN]**
- KOSHA post "[본부] 2025 픽토그램 80종", dated 2025.08.29. URL: https://kosha.or.kr/safety1team/tr/reference.do?mode=view&articleNo=456253&article.offset=10&articleLimit=10 (accessed 2026-12-14)
  - The post says: "공단에서 개발한 안전보건표지(픽토그램) 80종..." and "스티커, 포스터, 교육자료 등 자유롭게 활용하시기 바랍니다."
  - Attachment: "2025 픽토그램 80종.zip". Not downloaded.
  - **No 공공누리 type marking**. The footer reads "Copyright © 2023 by KOSHA All Rights Reserved."
  - [INFERENCE] The post permits free use for stickers, posters and education. It does not explicitly cover redistribution in software or modification, and it has no KOGL type. Status: permissive but not a formal licence. Ask KOSHA to confirm, or link to the post rather than bundling the files.
- 고용노동부 통영지청 자료실 "안전보건표지(외국인 번역본 포함)", dated 2025-03-31. URL: https://www.moel.go.kr/local/tongyeong/info/dataroom/view.do?bbs_seq=20250302102 (accessed 2026-12-14)
  - Attachments are PDFs, including "[2020-교육홍보본부-556] 안전보건표지(64종)_인쇄.pdf".
  - **No 공공누리 marking**. The footer reads "© Ministry of Employment and Labor. All rights reserved." There is also a "저작권정책" link, which was not fetched (UNVERIFIED).
- [SEEN-SNIPPET] KOSHA's 16-language "주요 안전보건 표지 안내 포스터" post (https://oshri.kosha.or.kr/safety1team/tr/reference.do?mode=view&articleNo=450970...) points to 자료마당 → 통합 자료실 for more material. Terms were not checked.

**5d. KS S ISO 7010 / ISO 7010 graphics**
- [SEEN-SNIPPET] The ISO 7010:2019 page (https://www.iso.org/standard/72424.html) says all ISO publications are copyright-protected and need written permission for reproduction; contact copyright@iso.org.
- [SEEN-SNIPPET] ISO help page (https://www.iso.org/contact-iso.html) and licence terms (https://www.iso.org/terms-conditions-licence-agreement.html): graphical symbols may be reproduced as needed to implement the ISO standard, but posting them on the Internet or selling them is not permitted.
- Both ISO pages returned HTTP 403 to WebFetch, so the exact wording is **UNVERIFIED** (search summary only).
- [SEEN-SNIPPET] ISO 7010:2019 is shown as soon to be replaced by ISO/PRF 7010.
- [INFERENCE] KS S ISO 7010 is an identical adoption sold by KSA, so similar restrictions likely apply. Not checked (UNVERIFIED). **Do not bundle ISO 7010 artwork.** The Korean 별표 6 designs (5b) are the safer source for Korean statutory signs.

---

## Open items for the user
1. In AI Studio, read Projects → "Billing Tier" column and API keys → "Plan". This is what confirms free vs paid.
2. In AI Studio → Rate limits, copy the free-tier RPM/RPD/TPM for `gemini-3.6-flash`.
3. If billing is on, set a Spend → "Monthly spend cap" (experimental), plus a Cloud Billing spend-cap budget.
4. In a normal browser, open the UNECE pictogram page and the copyright notice, and record the exact terms and file URLs.
5. Optionally, email KOSHA to confirm that redistributing the 80-pictogram set in an educational app is allowed.
