"""Independent numeric checks for recognized worked tables, never untrusted code execution."""

import math
import re
from decimal import Decimal, InvalidOperation


def number(token, unit=""):
    value = str(token).strip().replace(",", "").replace("−", "-")
    if unit:
        if not value.endswith(unit):
            raise ValueError(f"Expected {unit} in {token}.")
        value = value[: -len(unit)].strip()
    try:
        result = Decimal(value)
    except InvalidOperation:
        raise ValueError(f"Invalid worked value {token}.") from None
    if not result.is_finite():
        raise ValueError("Non-finite worked value.")
    return result


def check_worked_tables(plan):
    blocks = list(plan.get("abstract") or []) + [
        b for _, _, page in plan.get("body", []) for b in page
    ]
    tables = [b[1] for b in blocks if b[0] == "table"]
    text = " ".join(b[1] for b in blocks if b[0] in ("p", "eq"))
    inputs = {}
    for rows in tables:
        if (
            len(rows) < 2
            or not rows[0]
            or any(len(row) != len(rows[0]) for row in rows)
        ):
            raise ValueError("A table needs a header and matching data rows.")
        if rows[0] == ["Quantity", "Value", "Meaning"]:
            inputs.update({row[0]: row[1] for row in rows[1:]})
    for header, *rows in tables:
        if header == ["Angle", "Rise", "Total height"] and {"d", "e"} <= inputs.keys():
            distance = number(inputs["d"], "m")
            offset = number(inputs["e"], "m")
            for angle, rise, total in rows:
                degrees = number(angle, "°")
                if not 0 < degrees < 90 or distance <= 0:
                    raise ValueError("Invalid survey geometry.")
                expected = float(distance) * math.tan(math.radians(float(degrees)))
                for token, target in [
                    (rise, expected),
                    (total, expected + float(offset)),
                ]:
                    shown = number(token, "m")
                    if not math.isclose(
                        float(shown),
                        target,
                        rel_tol=0,
                        abs_tol=0.5 * 10 ** shown.as_tuple().exponent + 1e-12,
                    ):
                        raise ValueError(f"Incorrect tower height or rise for {angle}.")
        if header == ["Relation", "Rows", "Bytes per row", "Total bytes"]:
            total = 0
            for _, count, width, size in rows:
                a, b, c = map(number, (count, width, size))
                if min(a, b, c) < 0 or a * b != c:
                    raise ValueError(
                        "Raw storage row does not match its count and width."
                    )
                total += c
            for raw, normalized, reduction in re.findall(
                r"from ([\d,]+) to ([\d,]+) bytes, a reduction of ([\d.]+)%", text, re.I
            ):
                old = number(raw)
                stated = number(reduction)
                if (
                    old <= 0
                    or number(normalized) != total
                    or abs(100 * (old - total) / old - stated)
                    > Decimal("0.5").scaleb(stated.as_tuple().exponent)
                ):
                    raise ValueError(
                        "Storage reduction disagrees with declared inputs."
                    )
        if header[0].casefold() == "state and action":
            check_transitions(header, rows)


def check_transitions(header, rows):
    """Require a named action and a complete probability vector for each row."""
    if (
        len(header) < 4
        or not rows
        or header[-1].casefold() not in {"points", "reward", "immediate reward"}
    ):
        raise ValueError(
            "Incomplete transition table. Include next states and a reward."
        )
    states = {
        col[5:].strip().casefold()
        for col in header[1:-1]
        if col.casefold().startswith("next ")
    }
    if "" in states or len(states) != len(header) - 2:
        raise ValueError("Name each next state once in the transition table.")
    pairs = set()
    for row in rows:
        state, _, action = row[0].casefold().partition(",")
        pair = (state.strip(), action.strip())
        if pair[0] not in states or not pair[1] or pair in pairs:
            raise ValueError(
                "Specify a distinct state, action pair for each transition."
            )
        pairs.add(pair)
        probabilities = [number(cell) for cell in row[1:-1]]
        if not all(0 <= x <= 1 for x in probabilities) or sum(probabilities) != 1:
            raise ValueError("Transition probabilities must sum to one.")
        number(row[-1])
    if {state for state, _ in pairs} != states:
        raise ValueError("A state has no transition or reward data.")


def check_domain_claims(plan):
    """Recognize concrete contradictions without inferring unreported assumptions."""
    groups = [plan.get("abstract", [])] + [
        blocks for _, _, blocks in plan.get("body", [])
    ]
    tables = [b[1] for g in groups for b in g if b[0] == "table"]
    text = " ".join(
        str(b[1]) for g in groups for b in g if b[0] in ("p", "eq", "table")
    )
    prose = " ".join(b[1] for g in groups for b in g if b[0] in ("p", "eq"))
    if re.search(r"\(\s*Order\s*ID\s*,\s*Product\s*ID\s*\)", text, re.I):
        for sentence in re.split(r"(?<=[.!?])\s+", prose):
            if (
                re.search(
                    r"Product\s*ID\s*(?:→|->|determines|determining)\s*Supplier\s*City",
                    sentence,
                    re.I,
                )
                and re.search(r"\btransitive\b", sentence, re.I)
                and not re.search(
                    r"(?:not|rather than) (?:a )?transitive", sentence, re.I
                )
            ):
                raise ValueError(
                    "ProductID is part of the stated candidate key. Check the partial dependency on ProductID."
                )
    for original, retained, removed in re.findall(
        r"([\d,]+) copies.{0,50}?\bto (one|[\d,]+)\b.{0,45}?(?:remov\w*|sav\w*|eliminat\w*)\s+([\d,]+)",
        prose,
        re.I,
    ):
        remaining = 1 if retained.lower() == "one" else number(retained)
        if number(original) - remaining != number(removed):
            raise ValueError(
                "Copies removed equal the original count minus retained copies. Report the ratio separately."
            )
    if re.search(
        r"(?:sav(?:es?|ing|ed)|reduction of)\s+[\d,]+[- ]bytes?|[\d,]+[- ]bytes?\s+(?:sav|reduction)",
        prose,
        re.I,
    ) and not re.search(
        r"width|bytes? (?:per|each)|bytes?/row|\d\s*[×*]\s*\d", text, re.I
    ):
        raise ValueError("State the width and count assumptions behind byte savings.")
    if re.search(
        r"\b(?:is|was|proves?|guarantees?)\s+(?:the\s+)?globally optimal\b", prose, re.I
    ) and re.search(r"policy|markov|mdp|state.action", text, re.I):
        if not any(
            t[0][0].lower() == "state and action" for t in tables
        ) or not re.search(
            r"(?:discount(?: factor)?|γ)\s*(?:of|is|=|:)?\s*0\.\d+\b", text, re.I
        ):
            raise ValueError(
                "Missing transition, reward or discount data for policy comparison."
            )
    for header, *rows in tables:
        if header == ["Order", "Line-price calculation", "Total cents"]:
            from .quality_gate import evaluate_numeric_expression

            for _, expr, total in rows:
                if evaluate_numeric_expression(expr) != number(total):
                    raise ValueError("Invoice total does not match its line items.")
        if header != ["Relation", "Rows × bytes per row", "Raw bytes"]:
            continue
        by_name = {}
        for relation, product, amount in rows[:-1]:
            factors = product.split("×")
            if len(factors) != 2 or number(factors[0]) * number(factors[1]) != number(
                amount
            ):
                raise ValueError("Check row counts and byte widths.")
            by_name[relation] = number(amount)
        total = sum(by_name.values())
        if total != number(rows[-1][-1]):
            raise ValueError("The normalized storage total is incorrect.")
        for group in groups:
            for block in group:
                if (
                    block[0] == "fig"
                    and block[1] == "bar"
                    and block[3].get("unit") == "MB"
                ):
                    for label, v in block[3]["bars"]:
                        if label in by_name and number(v) * 1000000 != by_name[label]:
                            raise ValueError(
                                "Chart disagrees with the declared raw byte widths."
                            )
        flat = re.search(r"flat estimate is ([\d,]+) × ([\d,]+)", prose, re.I)
        if flat:
            raw = number(flat[1]) * number(flat[2])
            if raw <= 0:
                raise ValueError("Expected positive baseline storage.")
            storage_claims = [
                sentence
                for sentence in re.split(r"(?<=[.!?])\s+", prose)
                if re.search(
                    r"storage|tuple|byte|payload|flat estimate", sentence, re.I
                )
                or ("× 100" in sentence and str(int(raw)) in sentence.replace(",", ""))
            ]
            storage_claims.extend(
                " ".join(row)
                for table in tables
                for row in table
                if re.search(r"storage|tuple|byte|payload", " ".join(row), re.I)
            )
            for shown in re.findall(r"(\d+(?:\.\d+)?)%", " ".join(storage_claims)):
                value = number(shown)
                if abs((raw - total) * 100 / raw - value) > Decimal("0.5").scaleb(
                    value.as_tuple().exponent
                ):
                    raise ValueError("Storage reduction disagrees across the report.")
