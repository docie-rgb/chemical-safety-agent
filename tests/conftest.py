import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.rules_engine.facts import Component, Evidence, ProductFacts  # noqa: E402
from app.rules_engine.loader import load_rules  # noqa: E402
from app.rules_engine.values import NumRange  # noqa: E402


def pytest_configure(config):
    config.addinivalue_line("markers", "live: calls a paid/external API (excluded by default)")


@pytest.fixture(scope="session")
def rules():
    return load_rules()


def R(lo, hi=None, unit=None):
    return NumRange(lo=lo, hi=lo if hi is None else hi, unit=unit)


def liquid(name="test", fp=None, bp=None, ait=None, **kw):
    return ProductFacts(product_key=name, name=name, physical_state="liquid",
                        flash_point_c=None if fp is None else R(*fp) if isinstance(fp, tuple) else R(fp),
                        boiling_point_c=None if bp is None else R(*bp) if isinstance(bp, tuple) else R(bp),
                        auto_ignition_c=None if ait is None else R(ait), fictional=True, **kw)


def comp(name, cas, lo=None, hi=None, unit="wt%"):
    return Component(name=name, cas=cas, conc=None if lo is None else R(lo, hi), conc_unit=unit if lo is not None else None)


def ev(text, section=10, page=1):
    return Evidence(section=section, page=page, text=text)
