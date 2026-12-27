from unittest import TestCase
from unittest.mock import patch
from portal.pdf_engine.academic import audit, contract, example, graph, motor
from portal.pdf_engine.provenance import verify_claims
from portal.pdf_engine.quality_gate import figure_fit_problem


class EvidenceTests(TestCase):
    def test_illustration(self):
        row = motor(50, 4, 1450, 0.7, 7500)
        for key, value in dict(
            sync=1500, slip=3.33, rotor=1.67, starting=49, torque=49.39
        ).items():
            self.assertAlmostEqual(row[key], value, places=2)
        for poles, rpm in [(3, 1400), (4, 1501), (4, 0)]:
            with self.assertRaises(ValueError):
                motor(50, poles, rpm, 0.7, 7500)
        notes = example("induction motor")
        verify_claims(
            dict(body=[("A", "", [("eq", "Ns = 120 f / P = 1500 rpm")])]), notes
        )
        with self.assertRaises(ValueError):
            verify_claims(
                dict(body=[("A", "", [("eq", "Ns = 120 f / P = 1500 rpm")])]),
                example("oral history"),
            )

    def test_unknown(self):
        self.assertTrue(contract("dialect atlas", "seminar"))

        def check(topic, text):
            audit(topic, dict(body=[("A", "", [("p", text)])]))

        check(
            "oral history",
            "Accounts disagree on whether the archive may publish transcripts.",
        )
        with self.assertRaises(ValueError):
            check("numerical analysis", "A model might be accurate.")
        with self.assertRaises(ValueError):
            check("soil", "We simulated the experiment.")

    def test_source(self):
        url = "https://doi.org/10.1234/mock"
        passage = "The latency of the sample was 40 ms under load."
        record = dict(
            basis="cited", value=40, unit="ms", passage=passage, url=url, citation="[1]"
        )
        plan = dict(
            body=[("A", "", [("p", "Latency was 40 ms [1].")])],
            refs=[url],
            numericEvidence=[record],
        )
        with patch(
            "portal.pdf_engine.academic.publication",
            return_value=dict(abstract=passage),
        ):
            verify_claims(plan, "")
            for key, value in [
                ("unit", "Hz"),
                ("value", 50),
                ("passage", "Invented observation under load was 40 ms."),
            ]:
                with self.assertRaises(ValueError):
                    verify_claims(
                        dict(plan, numericEvidence=[dict(record, **{key: value})]), ""
                    )

    def test_graph(self):
        data = dict(
            nodes=["Supply", "Inverter", "Motor", "Command", "Controller", "Sensor"],
            edges=[
                [0, 1, "power"],
                [1, 2, "power"],
                [2, 5, "data"],
                [5, 4, "data"],
                [4, 1, "feedback"],
                [3, 4, "data"],
            ],
        )
        self.assertIsNone(figure_fit_problem("architecture", data))
        # Legitimate nonadjacent edges are semantically valid and routed independently of grid coordinates.
        nonadj = graph(dict(data, edges=data["edges"] + [[0, 2, "power"]]))
        self.assertIsNone(figure_fit_problem("architecture", nonadj))
        for e in [[1, 0, "power"], [5, 6, "data"]]:
            with self.assertRaises(ValueError):
                graph(dict(data, edges=data["edges"] + [e]))
        with self.assertRaises(ValueError):
            graph(
                dict(nodes=["A", "B", "C"], edges=[[0, 1, "feedback"], [0, 2, "data"]])
            )

    def test_dimension_change(self):
        with self.assertRaisesRegex(ValueError, "units"):
            verify_claims(
                dict(
                    numericEvidence=[
                        dict(basis="computed", derivation="20 * 2", value=40, unit="Hz")
                    ]
                ),
                "2 operations of 20 ms",
            )

    def test_empty_draft(self):
        plan = dict(
            body=[("Motor", "", [("p", "Illustrative shaft speed is 1450 rpm.")])]
        )
        verify_claims(plan, "", example("induction motor"))
        self.assertEqual(plan["quantitySources"][0]["source"], "illustrative example")

    def test_sourced_formula(self):
        url = "https://doi.org/10.1234/mock"
        passage = "The steady current is defined by I = V / R for a resistor."
        evidence = dict(
            basis="cited",
            equation="I = V / R",
            passage=passage,
            url=url,
            citation="[1]",
        )
        plan = dict(
            body=[("A", "", [("eq", "I = V / R")])],
            refs=[url],
            numericEvidence=[evidence],
        )
        with patch(
            "portal.pdf_engine.academic.publication",
            return_value=dict(abstract=passage),
        ):
            verify_claims(plan, "")
            with self.assertRaises(ValueError):
                verify_claims(dict(plan, body=[("A", "", [("eq", "I = V * R")])]), "")
