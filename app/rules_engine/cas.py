"""CAS Registry Number validation (format + check digit).

Check digit rule (CAS): number written as NNNNNNN-NN-R. R = (sum of each digit, excluding R,
multiplied by its position counted from the right starting at 1) mod 10.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

_CAS_RE = re.compile(r"^(\d{2,7})-(\d{2})-(\d)$")
_DASHES = str.maketrans({"‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-"})


@dataclass(frozen=True)
class CasCheck:
    input: str
    normalized: Optional[str]
    valid_format: bool
    valid_checksum: bool
    expected_check_digit: Optional[int]
    reason: str

    @property
    def valid(self) -> bool:
        return self.valid_format and self.valid_checksum


def normalize_cas(raw: str) -> Optional[str]:
    if raw is None:
        return None
    s = str(raw).strip().translate(_DASHES).replace(" ", "")
    s = s.lstrip("0") if re.match(r"^0+\d", s) else s
    return s if _CAS_RE.match(s) else None


def check_cas(raw: str) -> CasCheck:
    norm = normalize_cas(raw)
    if norm is None:
        return CasCheck(str(raw), None, False, False, None, "형식 불일치 (NNNNNNN-NN-R 아님)")
    a, b, r = _CAS_RE.match(norm).groups()
    digits = a + b
    total = sum(int(d) * (i + 1) for i, d in enumerate(reversed(digits)))
    expected = total % 10
    ok = expected == int(r)
    return CasCheck(str(raw), norm, True, ok, expected, "정상" if ok else f"체크숫자 불일치 (기대값 {expected})")


def is_valid_cas(raw: str) -> bool:
    return check_cas(raw).valid
