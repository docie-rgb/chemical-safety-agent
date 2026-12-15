"""Parse numbers as written in SDS text into NumRange without guessing.

Supports "-18", "-18 ℃", "93~98", "93 - 98", "30–40 %", "<1", "≤ 0.1", ">99", "≥ 60",
"1.84 g/cm3", "약 56". Returns None for anything else (→ not used, user review).
Fahrenheit is converted only when explicitly marked °F.
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Optional

from app.rules_engine.values import NumRange

NUM = r"[-−–]?\s?\d+(?:[.,]\d+)?"
_RANGE = re.compile(r"([-−–]?\s?\d+(?:[.,]\d+)?)\s*(?:~|∼|〜|-|–|—|to)\s*([-−–]?\s?\d+(?:[.,]\d+)?)")
_BOUND = re.compile(rf"(<=|>=|≤|≥|<|>|이하|미만|이상|초과)?\s*({NUM})\s*(이하|미만|이상|초과)?")
OPEN_HI = Decimal("1e9")
OPEN_LO = Decimal("-1e9")


def _d(s: str) -> Decimal:
    s = s.replace("−", "-").replace("–", "-").replace(" ", "").replace(",", ".")
    return Decimal(s)


def parse_range(text: Optional[str], *, kind: str = "generic") -> Optional[NumRange]:
    """kind: 'conc' (bounded 0..100), 'temp' (°C; °F converted), 'generic'."""
    if text is None:
        return None
    t = str(text).strip()
    if not t or re.search(r"자료\s*없음|해당\s*없음|not\s+(available|applicable|determined)|no data|n/?a\b", t, re.I):
        return None
    fahrenheit = bool(re.search(r"°\s*F|℉", t))
    m = _RANGE.search(t)
    if m:
        lo, hi = _d(m.group(1)), _d(m.group(2))
        if lo > hi:
            lo, hi = hi, lo
        r = (lo, hi)
    else:
        m2 = _BOUND.search(t)
        if not m2:
            return None
        op = m2.group(1) or m2.group(3)
        v = _d(m2.group(2))
        lower = Decimal(0) if kind == "conc" else OPEN_LO
        upper = Decimal(100) if kind == "conc" else OPEN_HI
        if op in ("<", "≤", "<=", "이하", "미만"):
            r = (lower, v)
        elif op in (">", "≥", ">=", "이상", "초과"):
            r = (v, upper)
        else:
            r = (v, v)
    if fahrenheit and kind == "temp":
        conv = lambda f: f if f in (OPEN_LO, OPEN_HI) else ((f - 32) * 5 / 9)  # noqa: E731
        r = (conv(r[0]), conv(r[1]))
    return NumRange(lo=r[0], hi=r[1])


def is_open(r: NumRange) -> bool:
    return r.lo == OPEN_LO or r.hi == OPEN_HI


def normalise_state(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    t = text.lower()
    if re.search(r"기체|가스|gas|aerosol|에어로졸|압축|liquefied gas|액화가스", t):
        return "gas"
    if re.search(r"액체|liquid", t):
        return "liquid"
    if re.search(r"고체|분말|결정|solid|powder|crystal|pellet", t):
        return "solid"
    return None


def conc_unit(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    t = text.lower().replace(" ", "")
    if re.search(r"wt%|w/w|중량%|중량퍼센트|wt\.%|%\(w/w\)", t):
        return "wt%"
    if re.search(r"vol%|v/v|부피%|용량%", t):
        return "vol%"
    if "mol%" in t:
        return "mol%"
    if "ppm" in t:
        return "ppm"
    if "%" in t:
        return "%"
    return None
