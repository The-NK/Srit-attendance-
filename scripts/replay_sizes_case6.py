"""Six-page case study: sizing a shunt capacitor bank for an illustrative workshop load."""

from scripts.replay_content_sizes import chain, compare, graph, section

SPEC = dict(
    topic="Power Factor Correction with Capacitor Banks in Small Industries",
    course="Electrical Engineering", branch="EEE", sdgs=["9"], chapter3="Case study overview",
    question="What shunt capacitor rating raises the power factor of an illustrative workshop load to its target, "
             "and how much does the upstream line loss fall?",
    objectives=["Explain how a shunt capacitor bank compensates lagging reactive power.",
                "Size a capacitor bank for an illustrative workshop load.",
                "Determine the fractional reduction in upstream line loss."],
    method="Power triangle calculation of reactive power before and after correction, followed by the change in "
           "resistive line loss at constant real power and voltage.",
    uses={1: "Links inductive loads to low power factor and correction to lower losses.",
          2: "Describes capacitor banks connected in parallel with motor circuits."},
    limitations=["One operating point is considered.", "Harmonic distortion and voltage rise are neglected."],
    analysis=chain("Sinusoidal steady state, constant real power and constant supply voltage.",
                   {"P": (100, "kW", "Real power of the load"), "pf1": (0.75, "1", "Initial power factor"),
                    "pf2": (0.95, "1", "Target power factor")},
                   [("Q1", "Initial reactive power", "P * tan(acos(pf1))", "kVAR"),
                    ("Q2", "Reactive power after correction", "P * tan(acos(pf2))", "kVAR"),
                    ("Qc", "Capacitor bank rating", "Q1 - Q2", "kVAR"),
                    ("dL", "Fractional reduction in line loss", "1 - (pf1 / pf2)**2", "1")]),
    expect={"Qc": 55.323, "dL": 0.37673},
    abstract="""
Small workshops often drive their machines with induction motors, which draw a magnetising current that lags the supply voltage.
The resulting low power factor forces feeders and transformers to carry extra current for the same useful output.
This case study considers how a shunt capacitor bank can supply that reactive demand close to the motors.

The method rests on the power triangle for sinusoidal steady-state conditions.
Reactive power is obtained from real power and the phase angle before and after correction, and their difference gives the bank rating.
The change in resistive loss upstream of the bank follows from the ratio of the two power factors.

An illustrative workshop load serves as the worked case, with real power and supply voltage held constant.
The calculation yields the reactive demand in each state, the required compensation and the fractional fall in line loss.

The discussion relates these results to feeder heating and released supply capacity.
It also considers overcorrection at light load and harmonic resonance, together with practical remedies for both.
""",
    conclusion="""
A shunt capacitor bank supplies reactive power locally, so the feeder carries less current for unchanged real power.
In the illustrative case the required rating equals the difference between the reactive demands at the two operating states.
Line loss upstream of the bank falls by a larger fraction than the current because heating depends on the square of current.

The target stops short of unity, which leaves a margin against a leading power factor when motors are switched off.
Automatic step switching and detuning reactors address varying load and resonance.
Applying the method to a real plant would need logged load profiles and a harmonic survey.
""",
    sections=[
        section("Introduction", "Introduction", "Introduce low power factor in motor-driven workshops.", """
Power factor is the ratio of real power, which does useful work, to the apparent power that the supply must deliver.
In small industries such as machine shops, rice mills and textile units, induction motors form the bulk of the electrical load.
Their windings need a magnetising current to establish the rotating field, and that current lags the applied voltage.

The lagging component carries energy back and forth between the source and the magnetic field in each cycle.
Although it contributes no net work, it still flows through cables, switchgear and transformer windings.
Lightly loaded motors make the situation worse, because the magnetising current stays nearly constant while the useful current falls.
Utilities therefore often penalise consumers whose power factor remains low.

Power factor correction reduces the reactive power drawn from the supply by providing it near the load.
Capacitor banks are the usual means, since a capacitor draws a leading current that offsets the lagging current of the motors.
They have no moving parts, occupy modest space and can be added in stages as a workshop grows.

This case study sizes such a bank for one hypothetical workshop and interprets the effect on its supply feeder.
The aim is a transparent calculation that a student can follow and repeat with other inputs.
"""),
        section("Background", "Background",
                "Explain how inductive loads cause low power factor and how parallel capacitor banks correct motor circuits.", """
Under sinusoidal conditions the power factor equals the cosine of the phase angle between voltage and current.
Real power P in kW, reactive power Q in kVAR and apparent power S in kVA form the sides of the power triangle.
Kirchhoff's current law applies at the common bus, where the leading and lagging currents cancel in part.
Figure 1 shows the bank connected in parallel with the motors at the switchboard.
""", cites=[
            ("A growing share of inductive loads in power systems often leads to low power factor, heavy reactive "
             "power demand and voltage instability [1].", 1,
             "The increasing penetration of inductive loads in power systems often results in low power factor, "
             "excessive reactive power demand, and voltage instability, which degrade overall system efficiency."),
            ("Capacitor banks placed in parallel with motor circuits provide the correction and may sit at the "
             "starter, the switchboard or the distribution panel [2].", 2,
             "The correction is achieved by the addition of capacitor banks in parallel with the connected motor "
             "circuits and can be applied to the starter, applied at the switchboard or the distribution panel."),
        ], figure=graph("Shunt compensation at the switchboard",
                        ["Utility supply", "Main switchboard", "Capacitor bank", "Induction motors"],
                        [(0, 1), (2, 1), (1, 3)],
                        "A capacitor bank feeds reactive power into the switchboard.", "power")),
        section("Case study overview", "Case study overview", "Describe the hypothetical workshop and the sizing relation.", """
The case concerns a hypothetical machining workshop supplied through a single feeder and one main switchboard.
Lathes, drills and a compressor run together during the day shift, and several of them operate below rated load.
The owner wants to install central compensation at the switchboard, where one bank can serve the whole group.
The required rating follows Qc = P × (tan(acos(pf1)) − tan(acos(pf2))), where pf1 and pf2 are the dimensionless power factors before and after correction.
Here P is the real power in kW and Qc is the bank rating in kVAR.
Central placement keeps installation and maintenance simple, although the branch cables to individual motors remain uncompensated.
"""),
        section("Objective", "Objective", "State the aims of the sizing exercise.", """
The objective of this case study is to determine the capacitor rating that lifts the workshop power factor to a chosen target.
A second aim is to find how far the resistive loss in the upstream feeder falls after compensation.
The final aim is to identify operating risks of the chosen arrangement and suitable remedies.
"""),
        section("Scope", "Scope", "Bound the operating point and the excluded effects.", """
The scope covers one balanced operating point of the workshop under sinusoidal steady-state conditions.
Real power and supply voltage are treated as constant, and the input values are illustrative choices.
Harmonic currents, tariff savings and the small voltage rise caused by the bank lie outside the scope.
"""),
        section("Methodology", "Methodology", "Outline the sequence of the power triangle calculation.", """
The method first recovers the phase angle from each power factor and multiplies its tangent by the real power.
Subtracting the corrected reactive demand from the initial one gives the bank rating.
Because feeder current varies inversely with power factor, the loss ratio is the square of the ratio of initial to target power factor.
"""),
        section("Results & Benefits", "Results & Benefits", "Interpret the computed rating and loss reduction.", """
The illustrative bank supplies well over half of the initial reactive demand, and upstream line loss drops by more than a third.
A higher target would need a disproportionately larger bank for little further relief.

The main benefit is cooler feeder conductors and spare capacity in the supply transformer for added machines.
Figure 2 contrasts the two operating states.
""", figure=compare("Before correction", ["High reactive demand", "Larger feeder current", "Higher line loss"],
                   "After correction", ["Lower reactive demand", "Smaller feeder current", "Lower line loss"],
                   "Feeder conditions before and after shunt compensation.")),
        section("Challenges & Solutions", "Challenges & Solutions", "Pair operating risks with remedies.", """
A fixed bank can overcorrect when motors stop, producing a leading power factor and raised voltage.
An automatic controller that switches smaller steps in and out keeps compensation matched to the load.
Capacitors can also resonate with supply inductance, which series detuning reactors help to prevent.
The model neglects both effects, and validating it would require logged load data and a harmonic survey.
"""),
        section("Conclusion", "Conclusion", "Synthesize the outcome of the sizing exercise.", """
The power triangle gives a direct route from a target power factor to a capacitor rating for the workshop.
Local compensation lowers upstream current and, more strongly, the associated resistive loss.
Stopping short of unity balances that gain against the cost of extra capacitance.
A stepped, detuned bank would carry the result into practical service.
"""),
    ],
)
