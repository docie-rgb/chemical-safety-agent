"""Format and plausibility checks for reviewer answers to field questions (post-L1 defect D2).

These are input-format checks, not regulatory criteria: a temperature must be a number, an H-code must look like
one, a CAS number must pass its checksum. A rejected answer leaves the run waiting for input with a message.
Bounds are physical sanity limits (absolute zero, the pH scale), not legal thresholds.
"""
from __future__ import annotations

import re

from app.rules_engine.cas import check_cas

STATUS_WORDS = ("자료 없음", "정보 없음", "해당 없음")
_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")
_TEMP_FIELDS = ("flash_point", "boiling_point", "auto_ignition")
_STATE_WORDS = re.compile(r"고체|액체|기체|가스|분말|에어로졸|페이스트|겔|solid|liquid|gas|aerosol|powder|paste|gel|crystal|결정", re.I)
_SIGNAL = re.compile(r"^(위험|경고|danger|warning)!?$", re.I)
_HCODE = re.compile(r"^H\d{3}[A-Za-z]{0,2}$")


class AnswerRejected(ValueError):
    pass


def _numbers(val: str) -> list[float]:
    return [float(n.replace(",", ".")) for n in _NUM.findall(val)]


def check_field_answer(field: str, val: str) -> None:
    field = field.split("[")[0]
    v = (val or "").strip()
    if not v:
        raise AnswerRejected("빈 답변 — 값 또는 '자료 없음' / '해당 없음'을 입력")
    if v in STATUS_WORDS:
        return
    if field in _TEMP_FIELDS:
        nums = _numbers(v)
        if not nums:
            raise AnswerRejected("온도는 숫자로 입력 (예: '12 ℃', '> 100 ℃')")
        if any(n < -273.15 or n > 3000 for n in nums):
            raise AnswerRejected(f"온도 값이 물리적으로 가능한 범위 밖: {v}")
    elif field in ("specific_gravity", "density"):
        nums = _numbers(v)
        if not nums or any(n <= 0 for n in nums):
            raise AnswerRejected("비중·밀도는 0보다 큰 숫자")
    elif field == "ph":
        nums = _numbers(v)
        if not nums or any(n < 0 or n > 14 for n in nums):
            raise AnswerRejected("pH는 0~14 숫자")
    elif field == "physical_state":
        if not _STATE_WORDS.search(v):
            raise AnswerRejected("물리적 상태(고체·액체·기체 등)로 입력")
    elif field == "signal_word":
        if not _SIGNAL.match(v):
            raise AnswerRejected("신호어는 '위험' 또는 '경고'")
    elif field == "h_codes":
        bad = [h.strip() for h in v.split(",") if h.strip() and not _HCODE.match(h.strip())]
        if bad:
            raise AnswerRejected(f"H-code 형식 아님: {', '.join(bad)} (예: H225, H319)")
    elif field == "components":
        for line in v.splitlines():
            parts = [p.strip() for p in line.split("|")]
            if len(parts) != 3 or not parts[0]:
                raise AnswerRejected("성분 형식: 물질명 | CAS(또는 영업비밀) | 함유량 (모르면 '자료 없음')")
            if parts[1] not in ("영업비밀", "") and not check_cas(parts[1]).valid:
                raise AnswerRejected(f"CAS 번호 검증 실패: {parts[1]}")
