"""Bounded recovery for generator-caused page defects.

Repairs only the affected plan content or page balance. The independent PDF
audit is re-run after every change. No filler is added and fonts are not shrunk.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Optional

from .quality_gate import _SENT_SPLIT, _sent_key


_DUP_SENT = re.compile(
    r'Duplicated sentence on pages (\d+) and (\d+): "(.*?)(?:…|\.\.\.)?"\.?\s*$'
)
_DUP_TABLE = re.compile(
    r'Duplicate table title "([^"]+)" on pages (\d+) and (\d+)\.'
)
_PAGE = re.compile(r"Page (\d+)")
_CONTENTS_PAGE = re.compile(r"Contents entry '.+?' (?:not found on page|points to missing page) (\d+)")
_LIST_PAGE = re.compile(r"List of (?:Figures|Tables) says .+ is on page (\d+) but it is on page (\d+)")
_CITATIONS = re.compile(r"\[\d+(?:\s*,\s*\d+)*\]")


def classify_layout(message: str) -> str:
    text = str(message or "")
    low = text.casefold()
    if "duplicated sentence" in low:
        return "duplicated_sentence"
    if "duplicate table title" in low:
        return "duplicate_table"
    if "sparse" in low:
        return "sparse"
    if "page count" in low or "missing planned page" in low:
        return "page_count"
    if "contents" in low or "list of figures" in low or "list of tables" in low:
        return "contents"
    if any(token in low for token in (
        "outside the printable", "extends outside page", "overlapping text",
        "collides with diagram",
    )):
        return "geometry"
    if "missing or altered" in low or "out of order" in low or "missing or incomplete" in low:
        return "clipped"
    if "too long" in low or "overflow" in low:
        return "overflow"
    return "other"


def body_start(plan: dict[str, Any], kind: str, pages: int) -> int:
    if kind == "mini":
        return int(plan.get("bodyStart", 8 if pages == 12 else 9))
    return 2


def locate_blocks(
    plan: dict[str, Any], kind: str, page: int, pages: int,
) -> Optional[list[Any]]:
    if kind == "mini" and page == 6:
        abstract = plan.get("abstract")
        return abstract if isinstance(abstract, list) else None
    start = body_start(plan, kind, pages)
    body = plan.get("body") or []
    index = page - start
    if 0 <= index < len(body) and isinstance(body[index], (list, tuple)) and len(body[index]) >= 3:
        blocks = body[index][2]
        return blocks if isinstance(blocks, list) else None
    return None


def _citations(sentence: str) -> set[str]:
    return set(_CITATIONS.findall(sentence))


def _snippet_key(snippet: str) -> str:
    cleaned = str(snippet or "").replace("…", "").replace("...", "").strip()
    return _sent_key(cleaned)


def _sentences(text: str) -> list[str]:
    parts = [part.strip() for part in _SENT_SPLIT.split(" ".join(str(text).split())) if part.strip()]
    return parts or ([str(text).strip()] if str(text).strip() else [])


def _matches_snippet(sentence: str, snippet_key: str) -> bool:
    key = _sent_key(sentence)
    return bool(snippet_key) and (key == snippet_key or key.startswith(snippet_key) or snippet_key.startswith(key))


def _first_occurrence(
    plan: dict[str, Any], kind: str, pages: int, earlier_page: int, snippet_key: str,
) -> Optional[str]:
    blocks = locate_blocks(plan, kind, earlier_page, pages) or []
    for block in blocks:
        if not block or block[0] != "p":
            continue
        for sentence in _sentences(block[1]):
            if _matches_snippet(sentence, snippet_key):
                return sentence
    return None


def drop_later_duplicate(
    plan: dict[str, Any], kind: str, pages: int, earlier_page: int, later_page: int, snippet: str,
) -> bool:
    """Remove the later copy of a duplicated sentence. Keep the first occurrence."""
    snippet_key = _snippet_key(snippet)
    first = _first_occurrence(plan, kind, pages, earlier_page, snippet_key)
    blocks = locate_blocks(plan, kind, later_page, pages)
    if not blocks or not snippet_key:
        return False
    from .verified_analysis import guard

    fixed = guard(plan)
    if any(fixed(b) and any(_matches_snippet(s, snippet_key) for s in _sentences(b[1])) for b in blocks):
        # The later copy is verified analysis, so the earlier copy is the one that can go.
        blocks = locate_blocks(plan, kind, earlier_page, pages)
        if not blocks:
            return False
        first = None
    for index, block in enumerate(blocks):
        if not block or block[0] != "p" or fixed(block):
            continue
        kept: list[str] = []
        dropped = None
        for sentence in _sentences(block[1]):
            if dropped is None and _matches_snippet(sentence, snippet_key):
                dropped = sentence
                continue
            kept.append(sentence)
        if dropped is None:
            continue
        if first is not None and not _citations(dropped) <= _citations(first):
            return False
        remaining = " ".join(kept).strip()
        if len(remaining.split()) < 8:
            return False
        blocks[index] = ("p", remaining, *block[2:])
        return True
    return False


def drop_later_duplicate_table(
    plan: dict[str, Any], kind: str, pages: int, later_page: int, title: str,
) -> bool:
    """Remove a later table only when its title and rows already appear earlier."""
    later = locate_blocks(plan, kind, later_page, pages)
    if not later:
        return False
    wanted = str(title or "").strip().casefold()
    earlier_rows = None
    for page in range(1, later_page):
        blocks = locate_blocks(plan, kind, page, pages) or []
        for block in blocks:
            if block and block[0] == "table" and len(block) > 3 and str(block[3]).strip().casefold() == wanted:
                earlier_rows = block[1]
                break
        if earlier_rows is not None:
            break
    if earlier_rows is None:
        return False
    for index, block in enumerate(later):
        if not block or block[0] != "table" or len(block) < 4:
            continue
        if str(block[3]).strip().casefold() != wanted:
            continue
        if block[1] != earlier_rows:
            return False
        if len(later) <= 1:
            return False
        later.pop(index)
        return True
    return False


def _pages_from(message: str) -> list[int]:
    pages = [int(value) for value in _PAGE.findall(message)]
    match = _CONTENTS_PAGE.search(message)
    if match:
        pages.append(int(match.group(1)))
    listed = _LIST_PAGE.search(message)
    if listed:
        pages.extend(int(value) for value in listed.groups())
    return pages


def expected_body_pages(kind: str, pages: int, plan: dict[str, Any]) -> Optional[int]:
    body = plan.get("body")
    if not isinstance(body, list):
        return None
    return len(body)


def repair_layout(
    plan: dict[str, Any],
    kind: str,
    failures: Iterable[tuple[str, str] | str],
    pages: int,
) -> dict[str, Any]:
    """Apply local layout repairs. Returns what changed and which pages still need fit work."""
    messages = [item[1] if isinstance(item, tuple) else str(item) for item in failures]
    changed = False
    overflow_pages: set[int] = set()
    sparse_pages: set[int] = set()
    unrecoverable: list[str] = []
    rebalance = False

    for message in messages:
        kind_name = classify_layout(message)
        if kind_name == "duplicated_sentence":
            match = _DUP_SENT.search(message)
            if match and drop_later_duplicate(
                plan, kind, pages, int(match.group(1)), int(match.group(2)), match.group(3),
            ):
                changed = True
            else:
                unrecoverable.append(message)
        elif kind_name == "duplicate_table":
            match = _DUP_TABLE.search(message)
            if match and drop_later_duplicate_table(plan, kind, pages, int(match.group(3)), match.group(1)):
                changed = True
            else:
                unrecoverable.append(message)
        elif kind_name == "sparse":
            found = _PAGE.search(message)
            if found:
                sparse_pages.add(int(found.group(1)))
            else:
                unrecoverable.append(message)
        elif kind_name in {"geometry", "clipped", "contents", "overflow"}:
            mapped = [
                page for page in _pages_from(message)
                if locate_blocks(plan, kind, page, pages) is not None
            ]
            if mapped:
                overflow_pages.update(mapped)
                rebalance = True
            elif kind_name == "contents" and "not found" not in message.casefold() and "missing '" in message.casefold():
                unrecoverable.append(message)
            else:
                rebalance = True
        elif kind_name == "page_count":
            body_len = expected_body_pages(kind, pages, plan)
            if not body_len:
                unrecoverable.append(message)
            else:
                # Recover by refitting existing pages. Never insert a filler page.
                rebalance = True
                last = body_start(plan, kind, pages) + body_len - 1
                if locate_blocks(plan, kind, last, pages) is not None:
                    overflow_pages.add(last)
        else:
            unrecoverable.append(message)

    if rebalance:
        from .planner import rebalance_adjacent_pages

        if rebalance_adjacent_pages(plan, kind):
            changed = True

    return dict(
        changed=changed,
        overflow_pages=sorted(overflow_pages),
        sparse_pages=sorted(sparse_pages),
        unrecoverable=unrecoverable,
    )


def only_sparse(failures: Iterable[tuple[str, str] | str]) -> bool:
    messages = [item[1] if isinstance(item, tuple) else str(item) for item in failures]
    return bool(messages) and all(classify_layout(message) == "sparse" for message in messages)
