"""Seventeen-page mini project: volumetric flow of water through an illustrative Venturi meter."""

from scripts.replay_content_sizes import chain, compare, flow, graph, section, table

SPEC = dict(
    topic="Flow measurement using a Venturi meter",
    course="Fluid Mechanics", branch="MEC", sdgs=["9"], chapter3="Venturi Flow Model and Analysis",
    question="What volumetric flow rate corresponds to a given differential pressure across an illustrative "
             "Venturi meter, and how strongly does that rate depend on the meter diameters and the pressure signal?",
    objectives=["Explain how continuity and the Bernoulli equation relate differential pressure to flow in a Venturi meter.",
                "Compute the throat velocity, volumetric flow rate and inlet velocity for an illustrative water meter.",
                "Compare the sensitivity of the computed flow rate to the throat diameter, differential pressure and inlet diameter."],
    method="One-dimensional calculation combining the continuity and Bernoulli equations between inlet and throat, "
           "corrected by a discharge coefficient and followed by one-at-a-time sensitivity checks.",
    uses={1: "Lists the criteria used to assess Venturi performance.",
          2: "Combines computational fluid dynamics with laboratory results to examine the discharge coefficient.",
          3: "Surveys Venturi tube metering and compares nozzle-type and Herschel-type designs.",
          4: "Records the long use of Venturi meters for water and states the ideal flow assumptions."},
    limitations=["The discharge coefficient is held constant.",
                 "Permanent pressure loss and cavitation are outside the calculation."],
    analysis=chain("Steady incompressible flow of water through a horizontal meter with uniform velocity profiles.",
                   {"D1": (0.1, "m", "Inlet diameter"), "D2": (0.05, "m", "Throat diameter"),
                    "dp": (20000, "Pa", "Differential pressure"), "rho": (1000, "kg/m^3", "Water density"),
                    "Cd": (0.98, "1", "Discharge coefficient")},
                   [("A2", "Throat area", "3.1416 * D2**2 / 4", "m^2"),
                    ("v2", "Ideal throat velocity", "sqrt(2 * dp / (rho * (1 - (D2/D1)**4)))", "m/s"),
                    ("Q", "Volumetric flow rate", "Cd * A2 * v2", "m^3/s"),
                    ("v1", "Inlet velocity", "Q / (3.1416 * D1**2 / 4)", "m/s")],
                   checks=[("Throat faster than inlet", "v2", ">", "v1")],
                   sensitivity=("Q", "D2", "dp", "D1")),
    expect={"v2": 6.532, "Q": 0.012569},
    ranges={"rho": (958, 1000, "Density of liquid water from boiling point to maximum density near four degrees Celsius.")},
    units=[["Q", "m³/s", "Volume of water passing per second"],
           ["dp", "Pa", "Pressure drop from inlet to throat"],
           ["ρ", "kg/m³", "Mass of water per unit volume"],
           ["v", "m/s", "Mean axial speed of the water"],
           ["Cd", "dimensionless", "Ratio of actual to ideal discharge"]],
    table=table("Criteria for evaluating Venturi metering",
                "Criterion|Basis|Expected characteristic",
                "Flow estimate|Continuity and Bernoulli equations|Grows with root of pressure drop",
                "Real-fluid correction|Discharge coefficient|Slightly below ideal discharge",
                "Velocity ordering|Mass conservation across sections|Throat flow faster than inlet",
                "Input influence|One-at-a-time variation|Geometry and signal effects ranked"),
    abstract="""
Pipelines in water supply, process plants and hydraulic laboratories need a dependable indication of the volume passing through them.
A Venturi meter provides that indication indirectly by narrowing the passage and reading the resulting fall in static pressure.
This mini project examines how such a pressure difference is converted into a volumetric flow rate and which inputs most affect the conversion. The question matters wherever metering errors carry a financial or operational cost.

The analysis couples conservation of mass with the Bernoulli energy balance along a streamline between the inlet and the throat.
Water is treated as an incompressible fluid in steady motion through a horizontal meter, with a uniform velocity across each section.
A discharge coefficient slightly below unity accounts for wall friction and departures from the ideal profile. An approach factor retains the contribution of the upstream velocity.

An illustrative case with assumed diameters and an assumed differential pressure serves as the worked example.
The sequence proceeds from throat area to ideal throat velocity, corrected discharge and mean inlet velocity.
A consistency check compares the two velocities, and a local sensitivity analysis raises each of three inputs in turn while holding the rest fixed. Quantities are carried in SI units throughout.

The discussion interprets the ranking of those influences for the manufacture and operation of a meter.
It also weighs the low permanent loss and durable construction of the Venturi against its length, cost and narrow usable range.
The limits of a constant discharge coefficient are noted, together with the calibration that a practical installation would require. Attention is given to the throat bore as the controlling dimension.
""",
    conclusion="""
This mini project set out to relate the pressure drop across a Venturi meter to the volumetric flow passing through it.
Combining continuity with the Bernoulli equation gives an explicit expression for that flow, and the discharge coefficient brings the ideal estimate closer to real behaviour.
In the illustrative case the water accelerates strongly in the throat, and the mean inlet velocity remains within the range typical of water mains.
The ordering of the two velocities agrees with mass conservation. The worked sequence is short enough to repeat by hand.

The local sensitivity analysis places throat diameter well ahead of the other inputs, because an enlarged throat both opens the passage and raises the velocity implied by the same pressure signal.
Differential pressure has a moderate effect, damped by the square-root relation, while inlet diameter has the weakest influence.
Careful machining and inspection of the bore therefore deserve priority.
Choosing a narrower throat strengthens the signal at low flow but increases permanent loss and the risk of cavitation.

The conclusions apply near the assumed operating point and rest on a fixed discharge coefficient, a uniform velocity profile and steady incompressible flow.
Low Reynolds numbers, swirl from upstream fittings and entrained air would each weaken those assumptions.
Before the method is used on a working pipeline, the coefficient should be confirmed by calibration against a gravimetric or volumetric reference over the intended flow range.
An estimate of permanent pressure loss would also help in comparing the Venturi with alternative meters.
""",
    sections=[
        section("Overview", "Inferring flow from pressure",
                "Define differential pressure metering and trace the path from constriction to indicated discharge.", """
A Venturi meter is a fixed constriction built into a closed pipe that allows the discharge through the pipe to be inferred from a difference in static pressure.
Operators of pumping stations, cooling circuits and chemical plants rely on that inference to balance supplies, dose reagents and bill consumers.
Figure 1 follows the path from the incoming stream to the indicated flow rate.
The primary element is the shaped tube itself, and the secondary element is the manometer or transmitter that reads the pressure difference.
Because the tube contains no rotor or bearing, its response depends mainly on the internal geometry and the fluid density.
The reading is continuous and can be logged or fed to a controller.
Venturi meters belong to the wider family of differential pressure devices, alongside orifice plates and flow nozzles.
Among these devices the Venturi is distinguished by its gradual contraction and expansion.
""", figure=flow(["Pipe inflow", "Flow acceleration", "Pressure drop", "Flow indication"],
                   "A constriction converts pipe flow into a readable pressure signal.")),
        section("Underlying concepts", "Exchange of pressure and speed",
                "Explain the physical conversion between pressure energy and kinetic energy along the meter axis.", """
The operating principle of the Venturi meter is an exchange between pressure energy and kinetic energy in a moving fluid.
When the passage narrows, the same volume per second must cross a smaller area, so the fluid speeds up.
The energy for that acceleration comes from the static pressure, which reaches its minimum at the narrowest section.
Downstream, the widening passage slows the fluid and most of the pressure returns.
A modest fraction is lost permanently through friction and turbulent mixing in the diverging cone.
The useful signal is the temporary drop between inlet and throat, which is much larger than the permanent loss.
Kinetic energy per unit volume grows with the square of speed, and the pressure drop follows the same trend.
A gradual expansion helps the boundary layer stay attached to the wall during recovery.
Steep diffusers tend to produce eddies that waste recovered head.
"""),
        section("Types or components", "Classical Venturi constructions",
                "Classify Venturi tubes by manufacturing route and by body form.", """
Classical Venturi tubes are grouped by how the convergent section is made: as-cast, machined or rough-welded sheet iron.
Each class suits a different band of pipe sizes and carries its own discharge coefficient and surface finish.
The continuity equation and the Bernoulli equation govern these classes alike, provided the flow is steady and incompressible and the pipe runs full.
Body form offers a second classification.
A full-length tube expands back to the pipe diameter, whereas a truncated tube ends the diffuser early to save space.
Eccentric forms keep the lower wall flat so that sediment passes through.
Short-form and insert designs trade some pressure recovery for compactness.
""", tbl=table("Manufacturing classes of classical Venturi tubes",
                  "Class|Typical service|Surface character",
                  "As-cast|Medium to large water mains|Unmachined cast convergent",
                  "Machined|Small and medium process lines|Smooth turned bore",
                  "Rough-welded|Large ducts and conduits|Welded sheet construction")),
        section("Applications", "Where Venturi meters serve",
                "Identify industrial duties that favour a Venturi meter and the reason in each case.", """
Municipal water works install Venturi meters on trunk mains, where a low permanent loss reduces the pumping energy spent over decades of service.
Power stations use them on boiler feedwater lines to track turbine heat rate.
In mineral processing and dredging, the smooth bore passes abrasive slurries with less wear than a sharp-edged plate.
Gas and steam lines also employ the device, with an expansion factor added to allow for the change in density.
Hydraulic laboratories favour the meter as a teaching instrument because its pressure profile is easy to observe.
Wind tunnels use the same contraction principle to set test speeds.
Engine carburettors draw fuel through a similar low-pressure throat.
"""),
        section("Sustainable development goals addressed with a justified connection", "Link to resilient infrastructure",
                "Justify the connection between pipeline metering and SDG 9.", """
SDG 9 calls for resilient infrastructure, sustainable industrialisation and innovation, and reliable flow metering supports each of these aims in piped networks.
Comparing inflows and outflows across a district reveals leakage, so utilities can direct repairs to the mains that waste the most water.
In industry, accurate feed rates keep reactors and boilers near their intended operating points and limit wasted raw material.
The high pressure recovery of the Venturi also lowers the electricity drawn by pumps over the life of the plant.
Retrofitting older mains with metered sections is one practical route to upgrading existing assets.
Open access to flow records helps smaller utilities plan capacity.
"""),
        section("Literature survey", "Development of Venturi metering",
                "Survey the historical standing of Venturi metering in water service and the consolidation of early knowledge.", """
Figure 2 sets the earlier emphasis on shared practice beside the later interest in refining geometry.
Early installations were large cast tubes in municipal mains, read with mercury manometers.
Knowledge of their behaviour accumulated from separate calibrations carried out by manufacturers and hydraulic institutes.
Gathering that experience into a common account was a necessary step before engineers could trust a meter without testing each unit.
The long record in water service reflects the tolerance of a smooth bore for suspended matter.
Electronic transmitters later replaced liquid manometers, although the hydraulic principle stayed the same.
National codes for differential pressure devices grew out of the pooled calibration records.
Later international standards fixed proportions and coefficients for the classical tube.
""", cites=[
            ("For centuries, Venturi meters have served to gauge the volumetric flow of water and wastewater [4].", 4,
             "Venturi meters have been used for water and waste water volume flow rate measurements for centuries."),
            ("One survey seeks to give a broad picture of how far flow measurement with Venturi tubes had developed [3].", 3,
             "An attempt is made to present a comprehensive idea of the actual stage of development of the method of flow measurement by means of Venturi tubes."),
        ], example="stage of development of Venturi tubes used for water and waste water for centuries",
           figure=compare("Early consolidation", ["Shared test experience", "Common standards", "Comparison of tube types"],
                          "Later refinement", ["Shorter body length", "Tuned cone angles", "Numerical flow models"],
                          "Emphasis in Venturi metering shifted from consolidation to refinement.")),
        section("Need for the study", "Why a transparent model helps",
                "Motivate an explicit hand calculation and state the discharge relation with its variables.", """
A transparent calculation is needed because packaged flow computers hide the steps between a pressure signal and the displayed discharge.
The working relation is Q = Cd × A × v, where Q is the volumetric flow rate in m³/s, Cd is the dimensionless discharge coefficient, A is the throat area in m² and v is the ideal throat velocity in m/s.
Writing the relation out shows a student or technician which quantity deserves the closest control.
An error in the bore used by the flow computer, for instance, passes unnoticed into the totalised volume.
The same explicit form gives a baseline against which catalogue data for a commercial meter can be checked.
Hand evaluation also remains useful when a transmitter range has to be chosen before purchase.
Commissioning staff can use such a baseline to spot a reversed impulse line or a wrong density setting.
"""),
        section("First topic-specific comparison of the sources", "Geometry and performance criteria",
                "Compare how sources judge Venturi designs through discharge coefficient and pressure loss.", """
Both views treat the discharge coefficient and the lost pressure as the central figures of merit.
The coefficient describes how closely the real discharge approaches the ideal value, so a high and stable coefficient simplifies calibration.
Permanent loss describes the energy that the pump must replace, which matters for running cost.
The earlier comparison works at the level of whole tube families.
A Herschel-type tube has a conical entrance, while a nozzle-type tube has a rounded entrance profile, and the two shapes develop different boundary layers ahead of the throat.
The later assessment addresses compact designs and adds relative loss and accuracy as separate criteria.
Relative loss expresses the unrecovered pressure as a share of the differential signal, which allows meters of unlike size to be compared fairly.
Taken together, the two approaches show a shift from choosing among established families to adjusting proportions within one family.
A designer reading either account still faces the same compromise between a strong signal and a small energy penalty.
Accuracy in service also depends on installation effects that neither geometric criterion captures by itself.
""", cites=[
            ("Nozzle-type and Herschel-type Venturi tubes are examined in terms of their discharge coefficients and pressure losses [3].", 3,
             "Both the nozzle-type and the Herschel-type Venturi are discussed from the viewpoints of discharge coefficient and pressure losses."),
            ("The chief measures of how well a Venturi performs are its accuracy of measurement, its discharge coefficient, the pressure permanently lost and the coefficient of relative pressure loss [1].", 1,
             "The main criteria for assessing Venturi performance include permanent pressure loss, discharge coefficient, relative pressure loss coefficient, and measurement accuracy."),
        ], example="nozzle-type and Herschel-type criteria including relative pressure loss coefficient"),
        section("Second topic-specific review of the methods", "Ideal theory and viscous simulation",
                "Contrast the inviscid analytical treatment with combined numerical and laboratory investigation.", """
The idealised treatment supports a closed-form solution.
With viscosity and rotation set aside, the mechanical energy along a streamline is constant and a single algebraic expression links pressure to velocity.
Its weakness is that the discharge coefficient must be supplied from outside, since an inviscid model has no friction to generate a shortfall.
Computational fluid dynamics fills part of that gap by solving the viscous equations of motion throughout the converging and diverging passages.
A numerical model exposes separation, recirculation and the shape of the velocity profile, features hidden from a one-dimensional balance.
Pairing simulation with laboratory work guards against errors from the turbulence model or a coarse mesh.
The laboratory, in turn, covers fewer geometries because each variant must be built and installed.
The three methods therefore form a hierarchy of cost and detail.
For routine sizing in turbulent flow, the corrected one-dimensional equation is usually adequate, and the heavier methods are reserved for unusual shapes or disturbed approach flow.
Mesh refinement near the throat wall is a standard precaution in viscous simulation.
Repeat runs at several flow rates reveal whether a coefficient drifts with Reynolds number.
An analytical estimate remains a convenient first check on a simulated pressure field.
""", cites=[
            ("The analytical treatment further takes the flow to be steady, inviscid and irrotational [4].", 4,
             "It is also assumed that the flow is steady, non-viscous, and irrotational."),
            ("The investigation of convergent angle combines ANSYS FLUENT simulations with results from the laboratory [2].", 2,
             "This is done with the integration of ANSYS FLUENT and laboratory results."),
        ], example="integration of ANSYS FLUENT and laboratory results versus non-viscous irrotational assumption"),
        section("Model or architecture", "One-dimensional meter model",
                "Lay out the stations and flow path of the modelled meter.", """
The model represents the meter as a chain of four stations along a horizontal axis, shown in Figure 3.
Water enters through the inlet cylinder, accelerates in the convergent cone, passes the throat and decelerates in the diffuser.
The calculation itself uses two of these stations, the inlet and the throat, where the cross-sections are known and the streamlines are nearly parallel.
Conditions inside the cone and the diffuser are left unresolved.
Each station is described by one area, one mean velocity and one pressure.
The horizontal layout removes elevation change from the energy balance.
The diffuser influences the permanent loss but plays no part in computing discharge.
Mass flow is identical at the inlet and throat faces of the control volume.
Steady conditions allow storage of water inside the meter to be ignored.
""", figure=graph("Stations of the Venturi model",
                     ["Inlet cylinder", "Convergent cone", "Throat", "Diffuser"],
                     [(0, 1), (1, 2), (2, 3)],
                     "Water passes through four successive stations of the meter.", "flow")),
        section("Principal parts", "Cones, throat and tappings",
                "Describe the function of each physical part of the meter.", """
The inlet cylinder matches the pipe bore and holds the upstream pressure tapping.
The convergent cone is short, since a falling pressure keeps the flow pressed against the wall.
The cylindrical throat provides a brief length of parallel flow in which the low-pressure tapping can sit.
Several tappings around the circumference are often joined in a piezometer ring to average out local disturbances.
Downstream, the diffuser opens at a much shallower angle than the convergent cone, because rising pressure encourages the flow to detach from the wall.
Impulse lines carry both pressures to the transmitter.
Flanges at either end clamp the body into the pipeline.
Tapping holes are drilled small and flush with the bore to avoid disturbing the local pressure.
An inspection port near the throat eases cleaning in dirty service.
"""),
        section("Interactions or relationships", "Coupling of geometry and signal",
                "Explain how diameter ratio, approach velocity and pressure interact in the discharge equation.", """
The diameter ratio, throat bore divided by inlet bore, controls how the geometry and the pressure signal interact.
A smaller ratio produces a faster throat flow and a deeper pressure drop for the same discharge.
The approach factor in the denominator of the velocity equation corrects for the kinetic energy the water already has at the inlet.
Neglecting that factor would underestimate the discharge, and the error grows quickly as the throat nears the pipe size.
Density acts in the opposite direction to pressure, since a heavier fluid needs a lower speed for the same drop.
The discharge coefficient scales the ideal result in direct proportion.
""", tbl=table("Dependencies among model quantities",
                  "Quantity|Governing inputs|Effect on computed flow",
                  "Throat area|Throat diameter|Direct proportional increase",
                  "Approach factor|Diameter ratio|Grows as diameters approach",
                  "Ideal velocity|Pressure drop and density|Follows the square root")),
        section("Procedure or implementation", "Sequence of the calculation",
                "Set out the order of steps from inputs to discharge.", """
The procedure begins by fixing the two diameters, the fluid density, the discharge coefficient and the differential pressure in consistent SI units.
The throat area follows from the throat diameter.
Next, the ideal throat velocity is obtained from the pressure drop, the density and the approach factor.
Multiplying that velocity by the throat area and the discharge coefficient yields the volumetric flow rate.
Dividing the flow rate by the inlet area then gives the mean inlet velocity.
The final stage raises one input at a time and records the fractional change in discharge.
Keeping full precision between stages avoids accumulated rounding error.
Intermediate results are recorded so that a slip can be traced.
"""),
        section("Constraints, signals or checks specific to the subject", "Validity checks on the result",
                "List physical and arithmetic checks that bound the model.", """
The primary check requires the throat velocity to exceed the inlet velocity, as continuity demands for a contraction.
The throat pressure must also stay comfortably above the vapour pressure of water, otherwise vapour cavities form and choke the flow.
The Reynolds number in the pipe should lie in the turbulent range for which the assumed coefficient is representative.
A steady signal with the pipe running full is a further precondition.
Impulse lines must be free of trapped air, which would offset the reading.
The transmitter span should bracket the expected differential pressure.
Upstream swirl has to be given enough straight pipe to decay.
A negative differential suggests reversed connections or backflow.
"""),
        section("Operation of the model", "Assumed operating point",
                "State the illustrative inputs and the limits they place on the model.", """
The operating point uses illustrative dimensions, water properties and a pressure difference chosen for teaching, with no plant data supplied.
The model omits permanent loss and holds the coefficient fixed.
Validation would require calibration against a weighing tank over a range of flows.
Gas service would need an added expansion correction.
"""),
        section("Concrete worked example", "Discharge at the chosen point",
                "Interpret the computed velocities and discharge for the illustrative meter.", """
Halving the bore from inlet to throat leaves a quarter of the area, and the water speeds up in the same proportion.
The resulting discharge is typical of a medium-sized distribution main.
The inlet velocity is moderate for pressurised water service.
The coefficient trims the ideal discharge by a small margin, consistent with a smooth machined bore.
"""),
        section("Performance and efficiency or sensitivity", "Response to changing inputs",
                "Rank and explain the computed sensitivities of discharge to the three varied inputs.", """
Throat diameter dominates the local sensitivity of the computed discharge.
Enlarging it adds area with the square of the diameter and also raises the approach factor, so the discharge climbs by more than twice the imposed change.
Differential pressure ranks second, and its effect is roughly half the imposed change because velocity follows the square root of pressure.
Inlet diameter has a weak and inverse influence: a wider inlet lowers the approach factor and slightly reduces the discharge.
Figure 4 contrasts the strong geometric lever with the weaker ones.
These trends describe small shifts around the chosen point with the other inputs frozen.
In a real pipe, a larger throat at unchanged supply would also lower the pressure drop.
Deposits in the throat would bias the reading upward.
A zero offset in the transmitter matters most when the differential is small.
Bore gauging after manufacture is therefore a worthwhile precaution for custody or billing duty.
""", figure=compare("Strong influence", ["Throat diameter", "Area grows rapidly", "Approach factor rises"],
                   "Weaker influence", ["Differential pressure", "Inlet diameter", "Damped or inverse effect"],
                   "Throat diameter affects computed discharge more than the other inputs.")),
        section("Advantages and limitations", "Strengths and drawbacks in service",
                "Weigh the practical merits of the Venturi meter against its shortcomings.", """
The chief advantage of the Venturi meter is its high pressure recovery, which keeps pumping costs below those of an orifice plate in continuous duty.
The smooth converging profile resists clogging and retains its calibration longer than a sharp edge that erodes.
With no moving parts, routine attention is confined to the tappings and impulse lines.
On the other side, the long body is bulky and costly, particularly in large diameters.
The square-root law compresses the usable range, because a modest fall in discharge produces a much deeper fall in signal.
Pulsating flow from a reciprocating pump biases the averaged reading.
Electromagnetic and ultrasonic meters leave the bore unobstructed, though magnetic types need a conductive liquid.
Replacing a Venturi with one of another size disturbs the surrounding pipework.
For intermittent duty the cheaper orifice plate is often the more economical choice.
"""),
    ],
)
