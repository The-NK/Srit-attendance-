"""The bundled Trigonometry sample fills its pages with arithmetically correct content."""
import json
import math
import re
from decimal import Decimal, getcontext
from pathlib import Path

import pytest

from portal.pdf_engine import library_content as lib

ROOT = Path(__file__).resolve().parents[1]
getcontext().prec = 40
D = lambda v: Decimal(str(v))


def _pi():
    def arctan_inv(n):
        x, total, k, term = D(1) / n, D(0), 1, D(1) / n
        while abs(term) > D("1e-38"):
            total += term / k * (1 if k % 4 == 1 else -1)
            term, k = term / (n * n), k + 2
        return total
    return 16 * arctan_inv(5) - 4 * arctan_inv(239)


PI = _pi()


def rad(deg):
    return D(deg) * PI / 180


def _series(x, start):
    x = x % (2 * PI)
    term = D(1) if start == 0 else x
    total, k = term, start
    while abs(term) > D("1e-38"):
        term = -term * x * x / ((k + 1) * (k + 2))
        total, k = total + term, k + 2
    return total


def sin(deg): return _series(rad(deg), 1)
def cos(deg): return _series(rad(deg), 0)
def tan(deg): return sin(deg) / cos(deg)


def angle_of(ratio):
    """Degrees whose tangent equals ratio, by bisection."""
    lo, hi = D(0), D(89)
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if tan(mid) < ratio else (lo, mid)
    return lo


def shown(value, places):
    return f"{value:.{places}f}".replace("-", "−")


H = 50 * tan(30)
TOL = angle_of((H + D("0.5")) / 50) - 30
TWO = 10 / (1 / tan(30) - 1 / tan(40))
HIGH, LOW = D("1.5") + D("50.1") * tan("30.5"), D("1.5") + D("49.9") * tan("29.5")
RAW = _series(D(30), 1) / _series(D(30), 0)
A345 = angle_of(D(3) / 4)
EXPECTED = {
    "inverse": [(A345, 2), (90 - A345, 2)],
    "force": [(200 * cos(30), 1), (200 * sin(30), 1)],
    "quadrant": [(cos(210), 3), (sin(210), 3)],
    "slope": [(50 * cos(5), 2), (50 * sin(5), 2), (H - 50 * cos(5) * tan(30), 2)],
    "derivative": [(50 / cos(30) ** 2, 2), (rad("0.5"), 5), (50 / cos(30) ** 2 * rad("0.5"), 3)],
    "tolerance": [(30 + TOL, 2), (TOL, 2), (TOL * 60, 0), (50 * tan("30.4") - H, 3)],
    "combined": [(HIGH, 2), (LOW, 2), (HIGH - LOW, 2)],
    "units": [(RAW, 3), (50 * RAW, 2)],
    "twostation": [(TWO, 2), (TWO / tan(40), 2)],
    "zenith": [(50 * tan(60), 2)],
    "decision": [(TOL, 2), (TOL * 60, 0)],
    "roof": [(4 * tan(25), 2), (4 / cos(25), 2)],
    "guy": [(20 / sin(60), 2), (20 / tan(60), 2)],
    "depression": [(20 / tan(25), 2)],
    "rms": [(10 / D(2).sqrt(), 2), (D(1000) / 50 / 8, 1)],
    "steep": [(50 * tan("30.5") - H, 2), (50 * (tan("60.5") - tan(60)), 2), (50 * tan(60), 2)],
}


def test_series_matches_known_values():
    assert abs(float(sin(30)) - 0.5) < 1e-12 and abs(float(RAW) - math.tan(30)) < 1e-12


def test_every_extension_is_checked():
    assert set(EXPECTED) == set(lib.more)


@pytest.mark.parametrize("key", sorted(EXPECTED))
def test_extension_arithmetic(key):
    numbers = re.findall(r"−?\d+(?:\.\d+)?", lib.more[key])
    for value, places in EXPECTED[key]:
        assert shown(value, places) in numbers, (key, shown(value, places))


def test_qualitative_claims():
    assert abs(tan(210) - tan(30)) < D("1e-30")
    assert abs(tan(60) / tan(30) - 3) < D("1e-30")
    assert abs(10 * sin(45) - 10 / D(2).sqrt()) < D("1e-30")
    assert 50 * tan("30.4") - H < D("0.5")
    assert abs((200 * cos(30)) ** 2 + (200 * sin(30)) ** 2 - 40000) < D("1e-25")
    assert abs(TWO / tan(30) - TWO / tan(40) - 10) < D("1e-30")


def test_extensions_appear_once_per_report():
    seed = json.loads((ROOT / "data/SRIT_Template_Seed.json").read_text(encoding="utf-8"))
    plans = [lib.mini_example("T", n) for n in range(12, 18)]
    plans += [lib.case_example("T", n, seed["caseStudy"]["sections"]) for n in range(6, 12)]
    plans.append(lib.seminar_example("T", seed["seminar"]["sections"]))
    used = set()
    for plan in plans:
        texts = [b[1] for _, _, blocks in plan["body"] for b in blocks if b[0] == "p"]
        for text in lib.more.values():
            assert texts.count(text) <= 1
            if text in texts:
                used.add(text)
    assert used == set(lib.more.values())


@pytest.mark.parametrize("kind,pages", [("mini", 17), ("caseStudy", 7), ("seminar", 9)])
def test_previously_sparse_sizes_reach_target(kind, pages, monkeypatch):
    # The original style was the sparsest; scripts/check_sample_fill.py covers every size and style.
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import check_sample_fill

    rows = check_sample_fill.measure(kind, pages, ("original",))
    assert rows and min(r["fill"] for r in rows) >= check_sample_fill.TARGET
