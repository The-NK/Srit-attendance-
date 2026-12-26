import unittest
from portal.pdf_engine.semantic_v9 import (
    figure_contract,
    performance_claim_issues,
    repetition_issues,
    table_reuse_issues,
)


class TestSemanticV9(unittest.TestCase):
    def test_numbered_filler(self):
        plan = {
            "body": [
                (
                    "A",
                    "",
                    [
                        (
                            "p",
                            f"Verification check {i}-1-1 applies explicit synthetic test rows to confirm that inserting a new product never requires a dummy order. [1]",
                        )
                    ],
                )
                for i in range(1, 7)
            ]
        }
        self.assertTrue(repetition_issues(plan))

    def test_distinct_sentences(self):
        plan = {
            "body": [
                (
                    "A",
                    "",
                    [
                        (
                            "p",
                            "An order contains several line items, and the price at checkout remains in the line record to preserve history.",
                        )
                    ],
                ),
                (
                    "B",
                    "",
                    [
                        (
                            "p",
                            "A foreign key protects references to existing parent records, whereas a transaction determines whether several statements commit together.",
                        )
                    ],
                ),
            ]
        }
        self.assertFalse(repetition_issues(plan))

    def test_duplicate_with_renamed_rows(self):
        def tab(n):
            return (
                "table",
                [
                    ["Entity", "Key"],
                    [f"Customers {n}", "CustomerID"],
                    [f"Orders {n}", "OrderID"],
                ],
                [0.5, 0.5],
                f"Stage {n}",
            )

        self.assertTrue(
            table_reuse_issues({"body": [("A", "", [tab(1)]), ("B", "", [tab(9)])]})
        )

    def test_numeric_data_not_stripped(self):
        def tab(n):
            return (
                "table",
                [["Entity", "Value"], ["Customers", n], ["Orders", 1]],
                [0.5, 0.5],
                f"Values {n}",
            )

        self.assertFalse(
            table_reuse_issues({"body": [("A", "", [tab(1)]), ("B", "", [tab(9)])]})
        )

    def test_figure_fallback(self):
        for caption, kind in [
            ("Primary entity relationship diagram.", "er"),
            (
                "Comparison of query latency across various normalization levels in ms.",
                "bar",
            ),
        ]:
            with self.assertRaises(ValueError):
                figure_contract(
                    kind, ("fig", "flow", caption, ["Input", "Model", "Output"])
                )

    def test_unsupported_latency(self):
        p = {
            "body": [
                (
                    "A",
                    "",
                    [
                        (
                            "p",
                            "A query latency of 140ms was observed compared with 45ms.",
                        ),
                        (
                            "table",
                            [
                                ["Constraint", "Validation Latency (ms)"],
                                ["PK", "0.15 - 0.35"],
                                ["FK", "0.55 - 1.2"],
                            ],
                            [0.5, 0.5],
                            "Tests",
                        ),
                    ],
                )
            ]
        }
        self.assertTrue(performance_claim_issues(p))

    def test_evidence_record_required(self):
        p = {"body": [("A", "", [("p", "The illustrative query latency is 40 ms.")])]}
        self.assertTrue(performance_claim_issues(p))
        p["numericEvidence"] = [
            {
                "value": 40,
                "unit": "ms",
                "basis": "illustrative",
                "inputs": "Assumed 20 ms per step, two steps",
                "derivation": "20 ms multiplied by two steps",
            }
        ]
        self.assertFalse(performance_claim_issues(p))

    def test_valid_er(self):
        d = {
            "entities": [{"name": str(i), "keys": "PK"} for i in range(4)],
            "relationships": [{"from": 0, "to": 1, "cardinality": "1:N"}],
        }
        self.assertTrue(
            figure_contract(
                "er", ("fig", "er", "Primary entity relationship diagram.", d)
            )
        )


if __name__ == "__main__":
    unittest.main()
