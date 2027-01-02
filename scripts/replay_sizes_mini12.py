"""Twelve-page mini project: sizing a helical compression spring for a light vehicle suspension."""

from scripts.replay_content_sizes import chain, compare, flow, graph, section, table

SPEC = dict(
    topic="Design of a helical compression spring for a light vehicle suspension",
    course="Mechanical Engineering", branch="MEC", sdgs=["9"], chapter3="Torsion Model of the Coil Spring",
    question="What corrected shear stress, axial deflection and stiffness follow for an illustrative helical "
             "compression spring of a light vehicle, and how strongly does deflection respond to geometry?",
    objectives=["Explain how a helical compression spring carries axial load through wire torsion.",
                "Compute the Wahl-corrected shear stress, axial deflection and stiffness of an illustrative spring.",
                "Compare the sensitivity of axial deflection to wire diameter, coil diameter and load."],
    method="Closed-form torsion analysis of a close-coiled spring: spring index, Wahl correction factor, "
           "corrected shear stress, axial deflection and stiffness, with a one-at-a-time sensitivity check.",
    uses={1: "States the isolating purpose of automobile coil suspension systems.",
          2: "Reports weight reduction with a composite suspension spring.",
          3: "Reports pitting corrosion found by metallographic analysis where coating was lost."},
    limitations=["The load is static, so fatigue and dynamic road inputs are excluded.",
                 "No allowable stress is specified for the wire material."],
    analysis=chain("Linear elastic steel wire, static axial load and a close-coiled helix.",
                   {"F": (3000, "N", "Axial load"), "d": (12, "mm", "Wire diameter"),
                    "D": (110, "mm", "Mean coil diameter"), "n": (7, "1", "Active coils"),
                    "G": (79.3, "GPa", "Shear modulus of spring steel")},
                   [("C", "Spring index", "D / d", "1"),
                    ("Kw", "Wahl correction factor", "(4*C - 1)/(4*C - 4) + 0.615/C", "1"),
                    ("tau", "Corrected shear stress", "Kw * 8 * F * D / (3.1416 * d**3)", "MPa"),
                    ("x", "Axial deflection", "8 * F * D**3 * n / (G * d**4)", "mm"),
                    ("k", "Spring stiffness", "F / x", "N/mm")],
                   sensitivity=("x", "d", "D", "F")),
    expect={"tau": 563.593, "x": 135.984},
    ranges={"G": (77, 83, "Handbook shear modulus range for carbon and alloy spring steels")},
    units=[["F", "N", "Axial compressive load on the spring"],
           ["G", "GPa", "Shear modulus of the spring steel wire"],
           ["tau", "MPa", "Wahl-corrected shear stress in the wire"],
           ["x", "mm", "Axial deflection under the applied load"],
           ["k", "N/mm", "Spring stiffness, load per unit deflection"]],
    table=table("Spring Design Evaluation Criteria",
                "Criterion|Basis|Characteristic",
                "Wire strength|Wahl-corrected shear stress|Compare with allowable shear stress",
                "Ride compliance|Load divided by deflection|Softer springs travel further",
                "Available travel|Axial deflection|Leave clearance before coil contact"),
    abstract="""
A light vehicle relies on helical compression springs to carry its body weight and to let each wheel follow an uneven road.
Choosing the wire and coil dimensions fixes both the compliance felt by passengers and the stress carried inside the wire.
This mini project examines that balance for one steel coil spring, treating the component as a machine element governed by torsion.

The method uses the standard closed-form model of a close-coiled spring under a static axial load, with the wire assumed to remain linear elastic.
The ratio of mean coil diameter to wire diameter gives the spring index, which sets the Wahl correction factor for curvature and direct shear.
That factor scales the nominal torsional stress, while deflection and stiffness follow from the twist accumulated along the active coils.

An illustrative set of dimensions and a representative corner load form the worked case.
Inputs given in mixed units are converted to a coherent system before substitution.
Each of the two diameters and the load is then raised slightly in turn to show how strongly the axial deflection responds to that change.
The same chain can be repeated for other candidate proportions during preliminary suspension layout.

The discussion interprets the computed stress as a demand that would be checked against an allowable value for a chosen steel.
It also weighs the trade-off between a compliant ride and the space needed for travel.
Fatigue, buckling and coil clash are identified as further checks that a production design would require before the spring could be released for road use.
""",
    conclusion="""
The close-coiled torsion model links the geometry of a suspension spring to its stress, deflection and stiffness through a short chain of relations.
In the illustrative case the moderately open coil proportions keep the Wahl correction modest, yet the correction still raises the design stress appreciably above the nominal value.
The computed deflection exceeds the mean coil diameter, which marks the spring as a compliant element that needs generous installation length.
Stiffness follows directly as the ratio of load to deflection.

The sensitivity check shows that geometry governs deflection far more strongly than load does.
A small increase in coil diameter lengthens travel by about triple the proportional rise in that input, and the same increase in wire diameter shortens it by a similar amount.
Thickening the wire therefore stiffens the spring and lowers its stress together, so compliance and strength pull in opposite directions.
Adjusting the number of active coils offers a way to tune stiffness while leaving stress unchanged.

These findings hold near the assumed inputs and within the elastic, static and close-coiled assumptions of the model.
No allowable shear stress is fixed, so the computed value remains a demand awaiting comparison with data for a selected steel and heat treatment.
A practical design would add checks for fatigue under repeated road loading, lateral buckling and clearance at full compression.
A load test on a prototype spring would then confirm the predicted stiffness before the finished part entered regular road service.
""",
    sections=[
        section("Overview", "Role of the Coil Spring",
                "Define the helical compression spring and its duty in a vehicle suspension.", """
A helical compression spring is wire wound into a helix that shortens when pushed axially.
In a vehicle it carries the body and lets the wheel rise over bumps.
Figure 1 traces that load path.
A damper beside the spring dissipates the stored energy as heat.
""", figure=flow(["Road bump", "Wheel rise", "Spring compression", "Body support"],
                "Road disturbances pass from the wheel through the spring to the body.")),
        section("Underlying concepts", "Torsion in the Wire",
                "Explain why axial compression twists the spring wire.", """
The axial force acts one mean coil radius away from the wire centre.
That offset creates a torque that twists the wire about its own axis.
The accumulated twist along the coils appears as axial shortening of the spring.
Elastic strain energy is stored in the twisted steel.
"""),
        section("Types or components", "Coil Forms and End Finishes",
                "Distinguish common coil shapes and end treatments.", """
Cylindrical springs with constant pitch give a nearly constant rate over their travel.
Conical and variable-pitch forms stiffen progressively as the closer coils touch.
Squared and ground ends provide a flat bearing face perpendicular to the axis.
Plain ends cost less but seat unevenly on the mounting plate.
"""),
        section("Applications", "Suspension Mounting Arrangements",
                "Describe where coil springs sit in light vehicle suspensions.", """
In a MacPherson strut the coil spring encircles the damper.
Double-wishbone layouts often seat the spring on the lower control arm.
A spring mounted inboard of the wheel moves less than the wheel itself.
Rear axles of small cars commonly place separate springs between the beam and the floor.
"""),
        section("Sustainable development goals addressed with a justified connection", "Link to SDG 9",
                "Justify the connection between spring sizing and industrial innovation.", """
Careful spring sizing supports SDG 9 by helping local manufacturers build durable transport components.
Transparent design relations let small workshops proportion a spring before cutting steel.
Matching wire size to the duty avoids excess material in the vehicle.
Longer-lasting suspension parts also reduce scrap from early replacement.
"""),
        section("Literature survey", "Purpose of Coil Suspension",
                "Review how automobile suspension isolates the chassis and passenger from road shocks and vibrations.", """
Within the elastic range Hooke's law gives F = k × x, with load F in N, stiffness k in N/mm and deflection x in mm.
Figure 2 contrasts compliant and stiff choices.
A lower rate reduces the natural frequency of the body.
""", cites=[
            ("Open coil suspensions in automobiles mainly isolate the chassis and passengers "
             "from shocks and vibrations caused by uneven roads [1].", 1,
             "The main purposes of automobile open coil suspension systems are to isolate the chassis of the "
             "vehicle and the passenger from shocks and vibrations caused by irregularities of the road surface."),
        ], example="Chassis and passenger isolation from road surface irregularities",
            figure=compare("Compliant spring", ["Softer ride", "Longer travel", "More body roll"],
                           "Stiff spring", ["Firmer ride", "Shorter travel", "Less body roll"],
                           "Ride and travel characteristics of compliant and stiff springs.")),
        section("Need for the study", "Need for a Transparent Sizing Route",
                "Explain why a hand calculation is useful before detailed design.", """
Early suspension layout needs quick estimates of stress and travel.
The dimensionless spring index C = D / d, with mean coil diameter D and wire diameter d both in mm, screens candidate proportions.
A very low index makes the wire hard to coil.
A very high index leaves the spring prone to tangling and sideways sway.
"""),
        section("First topic-specific comparison of the sources", "Steel and Composite Spring Materials",
                "Compare steel springs with lighter composite springs made for weight reduction.", """
Steel remains the usual choice because its shear modulus is high and its coiling processes are mature.
Fibre composites have a lower modulus and direction-dependent properties.
Replacing steel therefore calls for a revised wire section and coil geometry.
""", cites=[
            ("A comparison of suspension spring materials reports that the composite spring achieved a reduction "
             "in weight [2].", 2, "The study shows that the weight reduction achieved with composite spring."),
        ], example="Weight reduction achieved with composite spring"),
        section("Second topic-specific review of the methods", "Metallographic Failure Examination",
                "Review metallographic analysis of corrosion pitting where the protective coating exfoliated.", """
Metallography examines polished and etched sections of metal under a microscope.
Pits on the wire surface act as notches that concentrate cyclic stress.
Failure examination thus complements nominal stress formulas, which assume a smooth and undamaged surface.
""", cites=[
            ("Metallographic examination of a broken suspension spring found selective corrosion as pitting "
             "damage where the protective coating had flaked away [3].", 3,
             "The metallographic analysis revealed selective corrosion in the form of pitting damage in places "
             "of exfoliation of the protective coating."),
        ], example="Selective corrosion pitting at coating exfoliation"),
        section("Model or architecture", "Close-Coiled Spring Model",
                "State the idealisation and load path of the spring model.", """
The model treats the helix as close-coiled, so the small helix angle and the bending it causes are neglected.
Figure 3 shows the force passing between the two seats through the active coils.
The wire is assumed linear elastic under a static axial load.
""", figure=graph("Load path through the spring",
                 ["Upper seat", "Active coils", "Twisted wire", "Lower seat"],
                 [(0, 1), (1, 2), (1, 3)],
                 "Axial load passes between the seats and twists the wire.", "load")),
        section("Principal parts", "Geometric and Material Inputs",
                "Define the inputs that describe the modelled spring.", """
Active coils n form a dimensionless count of the turns free to deflect.
End turns on the seats add length without adding travel.
The shear modulus G in GPa expresses the resistance of the steel to twisting.
Free length and pitch are left outside the model.
"""),
        section("Interactions or relationships", "Curvature and the Wahl Factor",
                "Explain how the spring index sets the Wahl correction.", """
Fibres on the inside of a coil are shorter than those outside, so the same twist strains them more.
Direct shear from the axial force adds to the torsional stress on that inner side.
The dimensionless Wahl factor Kw combines both effects and grows as the index falls.
"""),
        section("Procedure or implementation", "Sequence of the Calculation",
                "Outline the order in which the spring quantities are computed.", """
The calculation first finds the spring index and then the Wahl factor.
Corrected shear stress tau in MPa follows by scaling the nominal torsional stress.
Deflection follows from wire twist, and stiffness is load divided by deflection.
Mixed input units are converted to coherent units beforehand.
"""),
        section("Constraints, signals or checks specific to the subject", "Design Checks for Service",
                "List the checks a spring design must satisfy beyond the computed response.", """
Corrected stress would be checked against the allowable value for the steel.
Clearance between neighbouring coils should remain at full bump to avoid coil clash.
A tall, slender spring needs a guide or shaped seats against lateral buckling.
Recomputing stiffness directly from geometry provides a consistency check.
"""),
        section("Operation of the model", "Response Under Static Load",
                "Describe how the model responds when load is applied.", """
As the static load rises, stress and deflection grow in direct proportion.
Stiffness stays constant throughout the elastic range.
The Wahl factor depends on geometry alone.
"""),
        section("Concrete worked example", "Illustrative Suspension Spring",
                "Introduce and interpret the illustrative worked case.", """
The inputs below are illustrative values for one corner of a light vehicle.
Deflection exceeds the coil diameter, which indicates a compliant spring.
The correction adds a modest margin to the nominal stress.
"""),
        section("Performance and efficiency or sensitivity", "Sensitivity of Deflection",
                "Interpret the sensitivity of deflection to the varied inputs.", """
Deflection responds far more strongly to either diameter than to load.
A wider coil softens the spring, whereas thicker wire stiffens it.
Tight wire tolerances therefore matter in production.
"""),
        section("Advantages and limitations", "Strengths and Limits of the Model",
                "Weigh the usefulness of the closed-form model against its omissions.", """
The closed-form model is quick and exposes the influence of each dimension.
It omits fatigue, dynamic impact and residual stresses from coiling.
Validation would require a load test on a prototype.
"""),
    ],
)
