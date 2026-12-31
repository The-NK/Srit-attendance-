"""Restricted demonstrations can use realistically sized arrays while total allocation stays bounded."""

from portal.pdf_engine.code_evidence import check_code, demonstration_issue, diagnostic

SIEVE = """def primes_up_to(limit):
    flags = [True] * (limit + 1)
    flags[0] = flags[1] = False
    for n in range(2, int(limit ** 0.5) + 1):
        if flags[n]:
            flags[n * n::n] = [False] * len(range(n * n, limit + 1, n))
    return sum(flags)
assert primes_up_to(10000) == 1229"""

COUNTING_SORT = """def counting_sort(values, largest):
    counts = [0] * (largest + 1)
    for v in values:
        counts[v] += 1
    ordered = []
    for v in sorted(set(values)):
        ordered.extend([v] * counts[v])
    return ordered
assert counting_sort([19999, 3, 3, 250], 20000) == [3, 3, 250, 19999]"""


def test_sieve_over_ten_thousand_numbers_is_verified():
    assert demonstration_issue(SIEVE) == ""
    assert check_code(SIEVE)["status"] == "executed"


def test_counting_array_of_twenty_thousand_slots_is_verified():
    assert demonstration_issue(COUNTING_SORT) == ""


def test_repeated_reads_of_a_large_array_are_not_charged():
    source = (
        "table = [1] * 50000\ntotal = 0\nfor i in range(0, 50000, 25):\n"
        "    total += table[i] + table[-1]\nassert total == 4000 and len(table) == 50000"
    )
    assert check_code(source)["status"] == "executed"


def test_single_container_above_the_limit_reports_the_limit():
    source = "bits = [0] * 100000\nassert len(bits) == 100000"
    assert check_code(source)["status"] == "not-executed"
    assert "65,536" in diagnostic(source)


def test_retaining_many_large_containers_is_rejected():
    source = "rows = []\nfor i in range(20):\n    rows.append([0] * 60000)\nassert len(rows) == 20"
    assert check_code(source)["status"] == "not-executed"
    assert "in total" in diagnostic(source)


def test_repeated_copies_are_charged():
    source = "data = [0] * 60000\nfor i in range(12):\n    data = data[:]\nassert len(data) == 60000"
    assert check_code(source)["status"] == "not-executed"
    assert "in total" in diagnostic(source)
