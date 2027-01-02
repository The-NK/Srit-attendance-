"""Twenty-four-page mini project: energy balance of an illustrative vapour compression cycle."""

from scripts.replay_content_sizes import chain, compare, flow, graph, section, table

SPEC = dict(
    topic="Performance Analysis of a Vapour Compression Refrigeration Cycle",
    course="Mechanical Engineering", branch="MEC", sdgs=["9"],
    chapter3="Energy Balance Model of the Cycle",
    question="How do cooling capacity, compressor power and coefficient of performance follow from the state "
             "enthalpies of an illustrative vapour compression cycle, and how does liquid subcooling change "
             "that performance?",
    objectives=["Relate the processes of a vapour compression cycle to enthalpy changes in each component.",
                "Determine cooling capacity, compressor power and coefficient of performance for an illustrative "
                "operating point.",
                "Evaluate the relative gain in coefficient of performance from liquid subcooling."],
    method="Steady-flow energy balances on the evaporator, compressor and expansion valve using illustrative "
           "enthalpies of an unnamed refrigerant, with a comparison case for subcooled liquid.",
    uses={1: "Describes how operating temperatures and irreversibility enter the assessment of an ejector cycle.",
          2: "Lists performance parameters for a cogeneration system and stresses careful collector design.",
          3: "Describes software modelling of a simple cycle for fish storage with two refrigerants."},
    limitations=["The enthalpies are illustrative values for an unnamed refrigerant.",
                 "Pressure losses and transient operation are neglected.",
                 "Subcooling is treated as having no energy cost."],
    analysis=chain("Steady flow, isenthalpic throttling, no pressure losses in the heat exchangers and negligible "
                   "kinetic and potential energy changes.",
                   {"m": (0.05, "kg/s", "Refrigerant mass flow rate"),
                    "h1": (240, "kJ/kg", "Enthalpy at compressor inlet"),
                    "h2": (275, "kJ/kg", "Enthalpy at compressor outlet"),
                    "h3": (95, "kJ/kg", "Enthalpy at condenser outlet"),
                    "h3s": (85, "kJ/kg", "Enthalpy after subcooling")},
                   [("qe", "Specific refrigerating effect", "h1 - h3", "kJ/kg"),
                    ("Qe", "Cooling capacity", "m * qe", "kW"),
                    ("Wc", "Compressor power", "m * (h2 - h1)", "kW"),
                    ("COP", "Coefficient of performance", "Qe / Wc", "1"),
                    ("gCOP", "Relative improvement in COP with subcooling", "(h1 - h3s) / qe - 1", "1")]),
    expect={"Qe": 7.25, "COP": 4.1429},
    abstract="""
Vapour compression refrigeration moves heat from a cold space to warmer surroundings by circulating a refrigerant through a closed loop.
The electricity drawn by its compressor makes the ratio of useful cooling to work input a central concern for designers and operators.
This mini project examines how that ratio arises from the energy changes that occur in each component of a single-stage cycle.

The proposed method applies steady-flow energy balances to the evaporator, the compressor and the expansion valve.
Throttling is treated as isenthalpic, pressure losses in the heat exchangers are neglected, and changes in kinetic and potential energy are disregarded.
Differences in specific enthalpy then describe the heat absorbed and the work supplied per unit mass of refrigerant.
The same mass flow rate passes through each device, which ties the component balances into one consistent account of the loop.

An illustrative operating point, built from assumed enthalpies of an unnamed refrigerant and an assumed mass flow rate, serves as the worked case.
The sequence of steps leads from the specific refrigerating effect to the cooling capacity, the compressor power and the coefficient of performance.
A second case lowers the enthalpy of the liquid entering the valve to show the relative effect of subcooling.

The discussion interprets these quantities and considers how they would respond to changes in the operating temperatures.
It weighs the benefit of subcooling against the extra heat exchange surface or auxiliary equipment needed to obtain it.
The limitations of a single steady operating point are also identified, along with the property data and plant records that a practical assessment would require.
""",
    conclusion="""
The steady-flow energy balance connects the performance of a vapour compression cycle directly to the enthalpy changes across its components.
In the illustrative case, each unit of compressor work moves several units of heat out of the cooled space.
Mass flow rate scales cooling capacity and compressor power in the same proportion, so the coefficient of performance depends on the state enthalpies alone.
Lowering the enthalpy of the liquid before throttling raises the refrigerating effect and gives a modest relative improvement.

That improvement rests on the assumption that subcooling costs no additional work.
In practice, a larger condenser adds material and fan power, while a dedicated mechanical subcooler consumes electricity of its own.
A liquid-suction heat exchanger avoids an external sink but warms the suction vapour, which increases the specific work of compression.
The choice among these options therefore depends on the refrigerant, the climate and the price of heat transfer surface.
A fair comparison charges any such extra consumption against the gain in cooling.

The results describe one steady operating point for an unnamed refrigerant and carry no claim about a particular machine.
Friction in the piping, heat gain in the suction line, motor losses and cycling under part load would each reduce the performance seen in service.
Extending the analysis would require property data for a named fluid, a compressor map and records from an operating plant.
Even so, the same sequence of balances remains a sound starting point for judging modifications to a refrigeration system.
""",
    units=[["m", "kg/s", "Refrigerant mass flow rate through the loop"],
           ["qe", "kJ/kg", "Heat absorbed per unit mass in the evaporator"],
           ["Qe", "kW", "Rate of heat removal in the evaporator"],
           ["Wc", "kW", "Power supplied to the vapour in the compressor"],
           ["COP", "dimensionless", "Ratio of cooling capacity to compressor power"]],
    table=table("Evaluation Criteria for the Cycle",
                "Criterion|Basis|Characteristic",
                "Refrigerating effect|Enthalpy rise across the evaporator|Heat absorbed per unit mass",
                "Compressor demand|Enthalpy rise across the compressor|Work required to drive the loop",
                "Performance ratio|Cooling delivered per unit of work|Overall energy effectiveness",
                "Subcooling gain|Lower liquid enthalpy before the valve|Relative rise in performance"),
    sections=[
        section("Overview", "The Vapour Compression Loop",
                "Define vapour compression refrigeration and outline the sequence of its four processes.", """
Vapour compression refrigeration is a method of cooling in which a volatile fluid circulates in a sealed circuit and carries heat from a low-temperature region to a high-temperature one.
The fluid boils inside the cooled space, where it takes up latent heat, and condenses outside that space, where it gives the heat away.
Because the boiling point of a fluid rises with pressure, a single substance can boil below the temperature of the cold space and condense above the temperature of the surroundings.
Figure 1 shows the order of the four processes that make this possible.
Most domestic refrigerators, room air conditioners and commercial chillers rely on the same arrangement.

Compression begins the sequence by drawing cool, low-pressure vapour into the compressor and discharging it as hot, high-pressure vapour.
Mechanical work supplied by a motor drives this step and accounts for most of the energy that the system consumes.
The discharge vapour then enters the condenser, where outdoor air or cooling water removes its superheat and then its latent heat until it becomes liquid.
Condenser fans or pumps usually add a smaller share to the total power demand.

Expansion follows when the high-pressure liquid passes through a narrow restriction and drops abruptly in pressure.
Part of the liquid flashes into vapour, chilling the remaining mixture to the saturation temperature that corresponds to the lower pressure.
Evaporation completes the loop as the cold mixture absorbs heat from the space being served and leaves the coil as vapour ready for compression again.
The vapour fraction formed during expansion contributes little to the cooling that follows.

This mini project concentrates on the energy performance of a simple single-stage loop.
The central questions concern how much cooling the loop delivers, how much power it draws and how a cooler liquid supply to the expansion device alters the outcome.
Multistage and cascade arrangements appear briefly as background and remain outside the calculation.
Environmental properties of particular refrigerants are likewise left for a separate assessment.
""", figure=flow(["Compression", "Condensation", "Expansion", "Evaporation"],
                   "The four processes of the vapour compression cycle follow a fixed order.")),

        section("Underlying concepts", "Governing Thermodynamic Laws",
                "State the first and second laws, the Carnot limit and the role of phase change in refrigeration.", """
The first law of thermodynamics requires that energy be conserved around a refrigeration cycle.
For a device operating in steady flow, with negligible changes in velocity and elevation, the difference between the heat added and the work done per unit mass equals the change in specific enthalpy.
Enthalpy combines internal energy with the flow work needed to push fluid across the boundary of a device, which makes it the natural property for open components.
Taken around the whole loop, the heat rejected must equal the sum of the heat absorbed and the work supplied.
Enthalpy values depend on an arbitrary reference state, so differences between them carry the physical meaning.

The second law explains why refrigeration needs an external input of work.
In the Clausius statement, heat does not pass spontaneously from a colder body to a warmer one without some other effect.
The coefficient of performance, defined as the heat removed from the cold region divided by the net work input, expresses how effectively that work is used.
A value above unity is normal because the machine transports heat and does not create it from work.

The reversed Carnot cycle sets the upper bound on this coefficient between two thermal reservoirs.
Its value equals the absolute temperature of the cold reservoir divided by the difference between the reservoir temperatures.
Real cycles fall short of that bound because of friction, finite temperature differences in the heat exchangers and irreversible throttling.
A smaller gap between the reservoir temperatures raises the Carnot bound sharply.

Phase change gives the vapour compression cycle its practical character.
A pure refrigerant boils and condenses at constant temperature when the pressure is held fixed, and the latent heat involved is large compared with the sensible heat of the same mass.
Inside the two-phase region, the vapour quality fixes the enthalpy between the saturated liquid and saturated vapour values.
Zeotropic blends depart from this behaviour by changing temperature as they evaporate.
""", tbl=table("Thermodynamic Principles Behind Refrigeration",
                "Principle|Condition of use|Consequence for the cycle",
                "First law|Steady flow through each device|Enthalpy change tracks heat and work",
                "Clausius statement|Heat moved from cold to warm|External work input is required",
                "Carnot limit|Reversible operation between reservoirs|Upper bound on performance")),

        section("Types or components", "Components and Cycle Arrangements",
                "Describe the hardware used for compression, heat exchange and expansion, and the main cycle variants.", """
Compressors for refrigeration fall into positive displacement and dynamic families.
Reciprocating machines trap vapour in a cylinder and squeeze it with a piston, an arrangement that tolerates a wide range of pressure ratios.
Scroll and rotary compressors use orbiting or rotating elements with fewer valves, which gives quieter running in domestic and light commercial equipment.
Screw compressors serve medium and large industrial plants, while centrifugal machines accelerate vapour with an impeller and suit high-capacity water chillers.
Hermetic construction seals the motor and compressor inside one welded shell, whereas open compressors are driven through a shaft seal.
Liquid droplets entering a positive displacement compressor can damage valves and wash lubricant from bearing surfaces.
Suction accumulators placed ahead of the compressor catch stray liquid before it reaches the machine.

Condensers and evaporators are heat exchangers whose form depends on the fluid on the other side.
Air-cooled condensers and air-cooling evaporators commonly use copper tubes bonded to aluminium fins, with a fan forcing air across the coil.
Water-cooled condensers often take a shell-and-tube form, in which refrigerant condenses on the outside of tubes carrying water.
Brazed plate exchangers pack a large surface into a small volume and hold a modest refrigerant charge.
In a dry expansion evaporator the refrigerant leaves as slightly superheated vapour, while a flooded evaporator keeps the surfaces wetted with boiling liquid.
Frost that gathers on a cold air coil restricts airflow and has to be removed periodically.
Evaporative condensers spray water over the coil so that the wetted surface rejects heat near the wet-bulb temperature of the air.

Expansion devices meter refrigerant from the high-pressure side to the low-pressure side.
A capillary tube is a long, narrow bore with no moving parts, cheap and well matched to small systems with steady loads.
A thermostatic expansion valve senses the superheat at the evaporator outlet and adjusts its opening to keep the coil fed without flooding the compressor.
Electronic expansion valves perform the same task with a stepper motor and respond more quickly to changing conditions.
Float valves regulate the liquid level in flooded evaporators and receivers.
A filter drier upstream of the expansion device traps moisture and debris that could block the narrow passage.

Cycle arrangements extend the basic loop when the temperature lift is large or the duty is unusual.
Two-stage compression with intercooling divides the pressure rise between two compressors and limits the discharge temperature.
A flash chamber placed between the stages separates vapour formed in the first expansion and sends it straight to the second compressor.
Cascade systems couple two separate loops, each with a refrigerant suited to its own temperature range, through an intermediate heat exchanger.
Ejector-assisted cycles recover part of the expansion work to precompress the suction vapour.
Reversible heat pumps add a four-way valve that swaps the roles of the indoor and outdoor coils.
Oil separators on the discharge line return lubricant to the crankcase in larger installations.
"""),

        section("Applications", "Uses of Mechanical Cooling",
                "Survey the main duties served by vapour compression equipment and what each demands.", """
Vapour compression equipment serves duties that range from household food storage to large industrial processes.
Domestic refrigerators and freezers hold perishable goods at temperatures that slow microbial growth, using small sealed units that run for years with little attention.
Cold stores, refrigerated trucks and supermarket display cabinets extend the same function along the supply chain from farm to shop.
In buildings, air conditioners remove both sensible heat and moisture from indoor air, and chilled water plants distribute cooling through offices, hospitals and data centres.
Industrial users chill process streams in dairies, breweries, chemical works and plastics moulding, where stable temperatures protect product quality.
Medical stores depend on controlled cooling to preserve vaccines, blood and laboratory samples.
Whatever the duty, engineers compare machines through COP = Qe ÷ Wc, where Qe is the cooling capacity in kW, Wc is the compressor power in kW and COP is the dimensionless coefficient of performance.
Comfort cooling works across a modest temperature lift and therefore tends to reach higher coefficients than frozen storage.
Ice rinks and freeze dryers sit at the demanding end of the range, where low evaporating temperatures call for staged compression.
Transport refrigeration adds constraints on weight, vibration and exposure to changing weather.
Heat pumps use identical hardware with the rejected heat as the useful product for space and water heating.
"""),

        section("Sustainable development goals addressed with a justified connection",
                "Link to Industry and Innovation",
                "Justify the connection between efficient refrigeration and resilient, resource-efficient infrastructure.", """
The analysis connects to SDG 9, which concerns resilient infrastructure, sustainable industrialisation and innovation.
One target of that goal calls for industries to be upgraded so that they use resources more efficiently and adopt cleaner technologies.
Refrigeration is part of the infrastructure behind food processing, pharmaceutical manufacture and digital services, and its compressors form a steady electrical load in many facilities.
Raising the coefficient of performance lowers the electricity needed for a given cooling duty, which reduces both operating cost and the emissions tied to power generation.
A transparent energy balance supports that aim by showing where a modification such as liquid subcooling acts and how large its effect could be.
Engineers can use such a balance to screen retrofit ideas before committing capital to new equipment.
Dependable cold chains also strengthen infrastructure resilience, since fewer interruptions in storage mean less spoiled produce and fewer lost medicines.
The same reasoning applies when plants move to refrigerants with lower global warming potential, because a replacement fluid should be judged on its energy use as well as on its direct climate impact.
Training students to carry out these balances builds the technical capacity that industrial upgrading requires.
Lower peak demand from cooling equipment eases the burden on distribution networks in hot weather.
Efficient cooling equipment also helps small food processors compete in distant markets.
"""),

        section("Literature survey", "Operating Temperatures and Irreversibility",
                "Review how evaporative and condenser temperatures affect performance and how exergy analysis locates irreversibility.", """
Raising the evaporating temperature narrows the pressure ratio across the compressor, so less work is needed for each kilogram of vapour.
Lowering the condensing temperature acts in the same direction and also reduces the amount of flash vapour formed at the expansion device.
In an ejector cycle the entrainment ratio, which compares the suction flow drawn into the ejector with the motive flow driving it, adds a further variable.
Figure 2 contrasts the energy view with the exergy view of cycle performance.
An ejector has no moving parts, although its behaviour depends strongly on nozzle and mixing geometry.

Exergy is the maximum useful work obtainable as a system comes to equilibrium with its surroundings.
Unlike energy, exergy is destroyed by irreversible processes such as friction, throttling and heat transfer across a temperature difference.
An energy balance treats a unit of heat at any temperature alike, so it gives no indication of which component wastes the most work potential.
Locating those losses helps a designer decide whether effort is better spent on the compressor, the heat exchangers or the expansion stage.
Second law efficiency expresses the result as the ratio of the actual coefficient of performance to the reversible one.

The two viewpoints complement each other in the assessment of a refrigeration plant.
Energy accounting answers how much cooling is delivered and how much power must be bought.
Exergy accounting explains how far the plant sits from the reversible limit and why.
Published abstracts of this kind describe the quantities examined without listing numerical outcomes, so the direction and size of individual effects remain unspecified here.
A full exergy assessment would also need entropy values and a defined ambient temperature.
The choice of that reference temperature can shift the apparent share of losses among components.
""", cites=[
            ("One investigation of an ejector-vapour compression cycle examined how evaporating and condensing "
             "temperatures influence the coefficient of performance, second law efficiency, rate of exergy "
             "destruction and entrainment ratio [1].", 1,
             "The effects of the evaporative and condenser temperatures on the coefficient of performance (COP), "
             "second law efficiency, exergy destruction rate and entrainment ratio were investigated."),
            ("Exergy analysis served to find where irreversibility arises in the cycles and how large it is [1].", 1,
             "The exergy analysis is employed in order to identify the amounts and locations of the "
             "irreversibility within the cycles."),
        ], example="Ejector cycle entrainment ratio and locations of irreversibility",
            figure=compare("Energy view", ["Tracks heat and work", "Yields performance ratio", "Treats heat alike"],
                           "Exergy view", ["Tracks work potential", "Locates irreversibility", "Benchmarks against ideal"],
                           "Energy and exergy views describe different aspects of cycle performance.")),

        section("Need for the study", "Why a Transparent Balance Is Needed",
                "Explain the gap that a hand-traceable energy balance fills for learners and early design screening.", """
A hand-traceable energy balance meets a need that packaged design tools and nameplate ratings leave open.
Software for refrigeration design returns capacity and power within moments, yet the intermediate steps often stay hidden behind menus and built-in property libraries.
A student who accepts the output without tracing it may struggle to explain why a change in one state point moves the result.
Writing out each balance exposes the chain of reasoning from state enthalpies to the final performance figure.
Errors in units or in the ordering of states also become easier to spot when each step is visible.
Seeing the intermediate values also builds a feel for how large the work term is relative to the cooling term.
Learners who have built the balance themselves are better placed to question an implausible catalogue figure.

Nameplate ratings present a related difficulty for buyers and operators.
A rated coefficient of performance applies to one pair of test conditions chosen by a standard, and field conditions frequently differ from that pair.
An air conditioner installed on a sunlit roof or a cold room in a humid coastal town may run well away from its rating point.
Understanding how the coefficient is built up allows an operator to anticipate the direction of that departure.
Seasonal ratings combine several part-load points, which makes the underlying physics harder to see.
Maintenance staff face the same issue when deciding whether a gradual rise in power draw signals a fouled coil or merely warmer weather.
A clear model of expected behaviour gives that judgement a firmer basis.

Early design screening is a third reason for keeping a compact model.
Before selecting a compressor or sizing coils, an engineer wants a rough idea of the power demand and of the refrigerant flow that the piping must carry.
A short sequence of balances supplies those estimates and shows whether an added feature deserves closer attention.
Liquid subcooling is a good candidate for such screening because its effect enters through a single state point.
Screening of this kind costs little and can be repeated quickly for other assumptions.
Comparing options on one consistent basis prevents a promising idea from being favoured merely because it was assessed with different assumptions.
The estimates can later be refined as firmer data arrive.

Separating the structure of the calculation from the properties of a particular fluid has a teaching value of its own.
Refrigerant tables differ in their reference states, and commercial fluids change as regulations evolve.
Working with an unnamed fluid and illustrative enthalpies keeps attention on the relations among the quantities.
Once those relations are clear, the same steps accept values read from the chart of any chosen refrigerant.
The approach also gives a reference against which the output of more elaborate tools can be checked for plausibility.
Agreement between a hand balance and a detailed program on a simple case increases confidence in both.
"""),

        section("First topic-specific comparison of the sources", "Judging Cooling in Combined Plants",
                "Compare performance indicators for stand-alone cooling with those for a solar-driven cogeneration plant.", """
A stand-alone refrigerator is usually judged by one ratio, since electricity is its sole input and cooling its sole product.
When a heat engine driven by solar collectors supplies the compressor, the plant delivers two products and draws on a heat source whose availability varies through the day.
Thermal efficiency then describes the conversion of collected heat, while the coefficient of performance continues to describe the cooling loop.
Combining the two into one figure is awkward because a unit of cooling and a unit of electricity have different thermodynamic worth.
Exergy-based indicators address that difficulty by placing both products on a common scale.
The collector field governs how much heat reaches the engine and at what temperature, so its sizing and tracking influence everything downstream.
For the simple loop considered in this mini project, a single ratio remains sufficient because the boundary encloses one input and one useful output.
Comparisons between plants are meaningful when the system boundaries and the chosen indicators match.
Storage tanks for heat add another layer, since surplus collected at midday may drive cooling after sunset.
""", cites=[
            ("For a solar-driven cogeneration system, the chosen performance parameters were thermal efficiency, "
             "exergy efficiency, exergy destruction and coefficient of performance [2].", 2,
             "Thermal efficiency, exergy efficiency, exergy destruction and the coefficient of performance of the "
             "cogeneration system were considered to be performance parameters."),
            ("Careful design of the parabolic trough collectors was found necessary for better cogeneration "
             "performance [2].", 2,
             "It was concluded that it was necessary to design the PTCs carefully in order to achieve better "
             "cogeneration performance."),
        ], example="Parabolic trough collectors in a cogeneration system"),

        section("Second topic-specific review of the methods", "Software Modelling of Simple Cycles",
                "Review software-based comparison of refrigerants across condensation temperatures for a simple cycle.", """
Dedicated refrigeration software holds property relations for many fluids and solves the component balances once the user fixes the evaporating and condensing conditions.
Sweeping the condensation temperature in such a tool imitates the effect of a hotter climate or a fouled condenser on the same machine.
Repeating the sweep for a second fluid shows how the choice of refrigerant shifts capacity, discharge conditions and pressure levels.
A pressure-enthalpy chart drawn by the program displays these shifts as changes in the width and height of the cycle outline.
Results of this type depend on the compressor efficiency and the degrees of superheat and subcooling entered by the user.
The hand calculation adopted in this mini project follows the same component balances for one operating point, with the enthalpies stated openly.
Keeping the inputs visible makes the arithmetic easy to audit, at the cost of covering far fewer cases than a software sweep.
Fishing communities often work far from a reliable grid, which makes economical chilling especially valuable there.
Published comparisons of this kind are most useful when the full set of input settings is disclosed.
""", cites=[
            ("CoolPack software was used to simulate a simple cycle with two different refrigerants over a range "
             "of condensation temperatures [3].", 3,
             "The simulation was completed using the CoolPack software on two different refrigerants and analysed "
             "at various condensation temperatures."),
            ("The modelling sought a level of cycle performance appropriate for preserving fish [3].", 3,
             "The aim is to find a cycle performance that is suitable for fish preservation applications."),
        ], example="CoolPack simulation of two refrigerants"),

        section("Model or architecture", "Control Volumes Around the Loop",
                "Define the system boundary, the state points and the simplifying assumptions of the model.", """
The model represents the cycle as four connected control volumes, one for each component, through which a single stream of refrigerant passes.
Figure 3 shows the closed path of that stream from the compressor through the condenser, the expansion valve and the evaporator.
State points sit at the junctions between components, so the outlet of one control volume is the inlet of the next.
Three enthalpies define the base case: the compressor inlet, the compressor outlet and the condenser outlet.
A fourth enthalpy, describing subcooled liquid, replaces the condenser outlet value in the comparison case.

Steady flow is assumed, meaning that the mass flow rate is identical in each component and that no refrigerant accumulates anywhere.
The expansion valve is treated as adiabatic and workless, which makes the enthalpy at the evaporator inlet equal to that at the condenser outlet.
Pressure is taken as uniform through each heat exchanger, and the connecting lines introduce no losses.
Changes in kinetic and potential energy between inlet and outlet are neglected as small beside the enthalpy changes.
Under these conditions the energy balance of each device reduces to an enthalpy difference multiplied by the mass flow rate.

The outer boundary of the model encloses the refrigerant circuit and nothing beyond it.
Heat crosses that boundary inward at the evaporator and outward at the condenser, and work crosses inward at the compressor.
Fan motors, defrost heaters and controls lie outside the boundary and draw no power in the calculation.
The compressor is regarded as adiabatic, so the work input equals the rise in enthalpy of the vapour passing through it.
Temperatures and pressures are left implicit, since the energy balances need enthalpies alone.
""", figure=graph("Refrigerant path in the model",
                   ["Compressor", "Condenser", "Expansion valve", "Evaporator"],
                   [(0, 1), (1, 2), (2, 3), (3, 0)],
                   "Refrigerant circulates through four connected control volumes.")),

        section("Principal parts", "Energy Terms of Each Device",
                "Derive the specific energy transfer in the evaporator, compressor, condenser and valve.", """
The evaporator balance yields the specific refrigerating effect, written qe and expressed in kJ/kg.
With no work crossing the boundary, qe equals the enthalpy of the vapour leaving the coil minus the enthalpy of the mixture entering it.
On a pressure-enthalpy chart this quantity is the length of the lower horizontal line of the cycle.
The part of the chart between the saturated liquid curve and the evaporator inlet represents flash vapour that has already formed.
A longer evaporating line means that each kilogram in circulation does more useful cooling.
Reducing the flash vapour share moves the inlet state to the left on the chart and widens the useful span.

The compressor balance yields the specific work, equal to the discharge enthalpy minus the suction enthalpy.
For an ideal machine this rise would follow a line of constant entropy on the chart.
Internal friction and turbulence tilt the path, so a real compressor delivers a higher discharge enthalpy for the same pressure rise.
The model accepts the discharge enthalpy as given and therefore includes such internal losses implicitly.
Shaft friction and motor winding losses outside the vapour path are absent from this term.
Dividing the vapour-side power by a combined motor and transmission efficiency would give the electrical draw.

The condenser and the valve complete the set of devices.
Heat rejected in the condenser per unit mass equals the discharge enthalpy minus the liquid enthalpy at its outlet, covering both desuperheating and condensation.
The valve has no energy term of its own, since its inlet and outlet enthalpies are equal.
Its role in the model is to carry the liquid enthalpy unchanged to the evaporator entrance.
Although the condenser duty is not a separate output, it follows directly from the other two terms.
Desuperheating takes place over a gliding vapour temperature, whereas condensation occurs on the flat portion of the isobar.
Throttling dissipates the work that the pressure drop could have delivered, so entropy rises across the valve.
""", tbl=table("Interfaces Between Model Components",
                "Interface|Transferred quantity|Constraint in the model",
                "Evaporator to compressor|Suction vapour enthalpy|Same mass flow on both sides",
                "Compressor to condenser|Discharge vapour enthalpy|Work input equals enthalpy rise",
                "Condenser to evaporator|Liquid enthalpy through the valve|Enthalpy unchanged by throttling")),

        section("Interactions or relationships", "Coupling Among Flow, Duty and Ratio",
                "Explain how mass flow, the shared suction state and the pressure levels couple the model outputs.", """
Mass flow rate links the specific quantities to the size of the machine.
Multiplying the specific refrigerating effect by the flow gives cooling capacity, and the same multiplication turns specific work into compressor power.
When the two products are divided to form the coefficient of performance, the flow cancels.
Within the model, doubling the circulation therefore doubles both capacity and power while leaving the ratio untouched.
In a real plant the flow is set by compressor displacement and suction vapour density, and larger flows also raise pressure losses in the piping.
Capacity control by cylinder unloading or speed variation exploits this proportional link in practice.
For a required duty, the designer inverts the relation and divides the load by the refrigerating effect to find the necessary flow.

The suction enthalpy is shared by two of the balances, which couples them.
Raising it while holding the other states fixed lengthens the refrigerating effect and shortens the specific work at the same moment.
Both changes push the coefficient of performance upward, so this state has a compounded influence on the result.
Physically, the discharge enthalpy tends to move together with the suction enthalpy, because compression starts from wherever suction ends.
Treating the two as independent is acceptable for inspecting the arithmetic but would mislead if used to predict an actual machine.
Moderate superheat at the evaporator outlet illustrates the coupling, since it adds some refrigerating effect while also shifting the start of compression.
If that superheat is picked up outside the cooled space, the extra enthalpy brings no useful credit.

The liquid enthalpy acts on one side of the ratio alone.
A lower value increases the refrigerating effect and leaves the specific work unchanged in the model.
The coefficient of performance then rises in direct proportion to the refrigerating effect.
This one-sided action is what allows the subcooling gain to be written as a ratio of refrigerating effects.
The condenser duty grows by the same amount per kilogram, since the extra heat absorbed in the evaporator must leave the loop somewhere.
Because the gain is relative, an identical drop in liquid enthalpy is worth more in a cycle whose base refrigerating effect is small.
Fluids with a large liquid heat capacity compared with their latent heat tend to fall into that group.

Operating pressures tie the enthalpies together in any real fluid.
A higher condensing pressure lifts the liquid enthalpy and the discharge enthalpy together, shrinking the refrigerating effect while enlarging the work.
A lower evaporating pressure reduces suction density and widens the pressure ratio, which cuts the mass flow that a fixed compressor can pass.
These couplings explain why capacity and efficiency usually rise or fall together as conditions change.
The illustrative model holds each enthalpy separately, and its outputs should be read with that simplification in mind.
Interaction with the surroundings adds an outer loop, as a heavier load in the cooled space raises the evaporating pressure until the compressor throughput matches it.
The balance point of a real installation emerges from this interplay between coil, compressor and valve.
"""),

        section("Procedure or implementation", "Sequence of Calculation Steps",
                "Set out the order in which the model equations are evaluated and the reason for that order.", """
The calculation proceeds in a fixed order so that each step uses values already known.
First, the condenser outlet enthalpy is subtracted from the compressor inlet enthalpy to obtain the specific refrigerating effect.
Second, that effect is multiplied by the mass flow rate, which converts kJ/kg and kg/s into kW of cooling capacity.
Third, the enthalpy rise across the compressor is multiplied by the same flow rate to obtain compressor power in kW.
Fourth, cooling capacity is divided by compressor power, and the units cancel to leave a dimensionless coefficient.
The final step recomputes the refrigerating effect with the subcooled liquid enthalpy, divides it by the base value and subtracts one.
The outcome is the fractional gain in the coefficient of performance, valid while the specific work stays constant.
Placing the subcooling step last keeps the base case independent of the modification being assessed.
Keeping the specific and rate quantities in separate steps also shows clearly where the size of the machine enters.
A spreadsheet or a short script can hold the sequence, with the five inputs in separate cells so that alternatives are easy to try.
Recording intermediate values allows a reader to follow the path from inputs to outputs without repeating hidden arithmetic.
Rounding should wait until the results are displayed.
Stating the assumptions beside the inputs reminds later users of the conditions attached to the outputs.
"""),

        section("Constraints, signals or checks specific to the subject", "Consistency Checks on the Model",
                "List the sign, ordering and closure checks that the inputs and outputs should satisfy.", """
Several checks guard the calculation against inconsistent inputs.
The discharge enthalpy must exceed the suction enthalpy, which in turn must exceed the liquid enthalpy, or the signs of work and cooling would reverse.
The subcooled enthalpy must lie below the base liquid enthalpy for the comparison to represent subcooling.
Closure of the overall balance offers a further test: condenser heat rejection computed directly from its own enthalpy drop should match the sum of cooling capacity and compressor power.
Dividing the specific refrigerating effect by the specific compressor work should reproduce the coefficient obtained from the two rates.
Unit consistency deserves attention as well, because mixing joules with kilojoules or minutes with seconds scales the rates wrongly while leaving the ratio apparently sound.
Where temperatures are known, the result should also fall below the Carnot coefficient for the same reservoirs.
As an alternative to extra subcooling, a designer might raise the evaporating temperature, and the same checks would apply to that case.
A positive gain in the final step confirms that the modification acts in the expected direction.
An implausibly large gain would suggest a mistyped subcooled enthalpy and should prompt a second look at that input.
The magnitudes of capacity and power can be compared with the rating of equipment of similar size as a rough plausibility test.
"""),

        section("Operation of the model", "Base and Subcooled Operating Modes",
                "Describe how the model is run in its base and subcooled modes and how its inputs map to plant operation.", """
In the base mode the model reads the three principal enthalpies and the mass flow rate and returns one steady operating point.
That point corresponds to a plant running continuously with its load exactly matched by the evaporator duty.
The liquid reaches the valve in the condition in which it leaves the condenser.
Outputs from this mode serve as the reference for any later comparison.
Because the model has no thermal storage, start-up and pull-down periods are outside its reach.
Cycling of a thermostat-controlled unit could be approximated afterwards by multiplying the steady capacity by the fraction of time the compressor runs.

In the subcooled mode the liquid enthalpy is switched to its lower value while suction, discharge and flow keep their base values.
Holding the flow fixed represents a compressor that continues to pass the same mass, so the gain appears as added cooling capacity at unchanged power.
An alternative reading holds capacity fixed and lets the flow fall, in which case the saving appears as reduced compressor power.
Both readings lead to the same coefficient of performance.
The second reading fits a variable-speed compressor serving a constant load.
Switching between the two modes requires editing a single input, which keeps accidental changes to other states unlikely.

Running the model for other conditions means replacing the input set as a whole.
An operator would choose evaporating and condensing temperatures, read the matching enthalpies from property data and enter them together.
The mass flow rate would be updated from the suction density and the compressor displacement.
Adjusting inputs in matched sets preserves the physical link among the state points.
Each run then stands as a separate snapshot of steady operation.
A series of such snapshots across a range of ambient conditions can sketch a seasonal profile of power demand.
Tabulating the inputs beside the outputs of each run keeps the comparison orderly and open to review.
Where a liquid receiver is fitted, the base mode may be taken to represent saturated liquid leaving that vessel.
""", tbl=table("Operating Modes of the Cycle Model",
                "Mode|Input treatment|Expected response",
                "Base operation|Liquid leaves at condenser outlet state|Reference capacity and power",
                "Subcooled, fixed flow|Lower liquid enthalpy at the valve|More cooling at the same power",
                "Subcooled, fixed duty|Lower liquid enthalpy and less flow|Less power for the same cooling")),

        section("Concrete worked example", "Illustrative Operating Point",
                "Introduce and interpret the illustrative worked calculation.", """
The worked case applies the sequence to illustrative enthalpies for an unnamed refrigerant, chosen for teaching and not taken from a real plant.
The accompanying working lists each assumption, substitution and result in the order of the procedure.
The resulting coefficient shows that the loop delivers a little more than four units of cooling for each unit of compressor work.
The specific work is roughly a quarter of the refrigerating effect, and the cooling capacity is of a scale suited to a small commercial installation.

Subcooling the liquid adds a modest fraction to that coefficient, in proportion to the extra refrigerating effect.
With flow and compressor power unchanged, the whole of that gain is available as added cooling capacity.
The values illustrate the method, and applying it to equipment would need real fluid properties and test data.
The single operating point also says little about behaviour across a season.
"""),

        section("Performance and efficiency or sensitivity", "Influences on Cycle Performance",
                "Discuss qualitatively how operating conditions and hardware choices raise or lower performance.", """
Temperature lift is the dominant influence on the performance of a vapour compression cycle.
Each reduction in the gap between evaporating and condensing temperatures cuts the specific work and trims the flash loss during expansion.
Designers exploit this by selecting generous heat exchanger surfaces, which let the refrigerant evaporate closer to the temperature of the cooled space and condense closer to the ambient.
Clean coils and unobstructed airflow preserve that advantage over the life of the equipment.
The illustrative result reflects a moderate lift, and a frozen-food duty would be expected to give a distinctly lower coefficient.
Floating the condensing temperature downward in cool weather is a common control strategy that draws on this relationship.

Compressor efficiency determines how much of the electrical input becomes useful pressure rise.
Isentropic efficiency compares the ideal enthalpy rise with the actual one, and a lower value inflates the power term directly.
Volumetric efficiency, reduced by re-expansion of vapour trapped in the clearance space and by internal leakage, governs the mass flow delivered.
Both efficiencies generally decline as the pressure ratio grows.
Variable-speed drives help at part load by slowing the compressor, which lets the heat exchangers operate with smaller temperature differences.
Frequent on-off cycling wastes energy because pressures equalise during stops and must be re-established at each start.
Inverter-driven units avoid much of that waste by running steadily at reduced output.

The route chosen to obtain subcooling decides how much of the calculated gain survives.
Subcooling inside an enlarged condenser uses the available ambient sink and costs mainly surface area and some fan power.
A liquid-suction heat exchanger transfers heat from the liquid to the suction vapour, and the hotter vapour requires more work to compress.
Whether that exchange gives a net benefit depends on the thermodynamic properties of the refrigerant.
Mechanical subcooling with a separate small circuit pays for the gain with additional power, which must be charged against the combined system.
Heat picked up by an uninsulated liquid line passing through a warm plant room can undo part of the subcooling already achieved.

Parasitic effects in an installed plant erode the coefficient further.
Heat leaking into a long suction line adds superheat that provides no useful cooling.
Pressure drop across filters, bends and distributors widens the lift that the compressor must overcome.
Crankcase heaters, defrost cycles and standby electronics consume energy that a refrigerant-side balance does not register.
Field assessments therefore tend to report lower figures than calculations confined to the refrigerant loop.
Non-condensable gases trapped in the condenser raise the head pressure and add to the compressor burden.
An incorrect refrigerant charge has a similar penalty, either starving the evaporator or flooding the condenser with liquid.
Routine cleaning, leak repair and charge verification therefore protect performance as effectively as many hardware upgrades.
"""),

        section("Advantages and limitations", "Strengths and Limits of the Approach",
                "Weigh the usefulness of the enthalpy-based model against what it leaves out.", """
The chief strength of the enthalpy-based model is its economy of inputs.
A handful of state values and one flow rate suffice to produce the quantities that matter most in early design.
Each output traces back to a definite component, so a surprising number can be followed to its origin.
Figure 4 sets these strengths beside the main limitations.
The structure carries over unchanged to other refrigerants once their properties are supplied.
The modest data requirement also suits early project stages, when detailed geometry of coils and piping is still unknown.

A further advantage lies in the separation of size from efficiency.
Expressing the subcooling benefit as a relative gain makes it comparable between machines of different capacity.
The same framework accepts additional cases, such as a different condensing condition, without new equations.
Students can reproduce the working by hand and see at once how an altered input propagates.
Because the balances rest on conservation of energy, the framework remains valid whatever control hardware or compressor type is installed.
Results expressed per unit mass also give a convenient basis for comparing candidate operating points side by side.
The clear layout of inputs and outputs eases checking by a second engineer.

The limitations follow from the same simplicity.
Without a named refrigerant or stated temperatures, the outputs have no link to a real fluid and give no Carnot bound for comparison.
Independent enthalpies permit combinations that no actual compressor and fluid pair would produce.
The gain attributed to subcooling is an upper estimate for the assumed enthalpy drop, since no cost of obtaining it is deducted.
Steady-state treatment ignores cycling losses, which matter in systems controlled by on-off switching.
Economics, refrigerant charge and environmental impact are likewise absent.
Addressing these gaps would call for a property library, manufacturer data for the compressor and logged operating records from a plant.
Even with those additions, uncertainty in load estimates and weather would remain in any prediction of annual energy use.
""", figure=compare("Strengths", ["Few inputs required", "Traceable hand steps", "Suits other fluids"],
                   "Limitations", ["No named refrigerant", "Free subcooling assumed", "One steady condition"],
                   "Strengths and limitations of the enthalpy-based cycle model.")),
    ],
)
