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

The discussion relates these quantities to compressor efficiency, heat exchanger sizing and the temperature lift imposed by the site.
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
Adding auxiliary power to the compressor term gives a combined coefficient for judging these options.

The results describe one steady operating point for an unnamed refrigerant and carry no claim about a particular machine.
Friction in the piping, heat gain in the suction line, motor losses and cycling under part load would each reduce the performance seen in service.
Extending the analysis would require property data for a named fluid, a compressor map and records from an operating plant.
With those inputs, the same balances could be repeated over bins of outdoor temperature to estimate annual electricity use.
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
The compressor and the expansion device divide the circuit into a low-pressure side and a high-pressure side.

Compression begins the sequence by drawing cool, low-pressure vapour into the compressor and discharging it as hot, high-pressure vapour.
Mechanical work supplied by a motor drives this step and accounts for most of the energy that the system consumes.
The discharge vapour then enters the condenser, where outdoor air or cooling water removes its superheat and then its latent heat until it becomes liquid.
Condenser fans or pumps usually add a smaller share to the total power demand.

Expansion follows when the high-pressure liquid passes through a narrow restriction and drops abruptly in pressure.
Part of the liquid flashes into vapour, chilling the remaining mixture to the saturation temperature that corresponds to the lower pressure.
Evaporation completes the loop as the cold mixture absorbs heat from the space being served and leaves the coil as vapour ready for compression again.
Vapour formed by flashing passes through the evaporator with little capacity left to absorb heat.

This mini project concentrates on the energy performance of a simple single-stage loop serving one evaporator.
Single-stage operation suits duties in which the pressure ratio stays within the envelope of one compressor and the discharge temperature remains tolerable for the lubricant.
The analysis covers the cooling delivered, the power drawn and the effect of supplying cooler liquid to the expansion device.
Multistage arrangements appear as background, since their split mass flows would need additional balances.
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
Because the temperature gap sits in the denominator, the Carnot bound climbs steeply as the two reservoirs approach each other.

Phase change lets the refrigerant exchange heat at a nearly uniform temperature inside each coil.
A pure refrigerant boils and condenses at constant temperature when the pressure is held fixed, and the latent heat involved is large compared with the sensible heat of the same mass.
Inside the two-phase region, the vapour quality fixes the enthalpy between the saturated liquid and saturated vapour values.
Zeotropic blends instead show a temperature glide during evaporation, because their more volatile component boils off preferentially.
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
Economised screw compressors inject flash vapour at an intermediate port, obtaining part of the benefit of two stages in one machine.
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
Truck refrigeration units often take drive from the vehicle engine and need compact, vibration-resistant coils.
Heat pumps deliver the rejected heat for space and water heating, so their coefficient of performance exceeds the cooling value by one.
"""),

        section("Sustainable development goals addressed with a justified connection",
                "Link to Industry and Innovation",
                "Justify the connection between efficient refrigeration and resilient, resource-efficient infrastructure.", """
The analysis connects to SDG 9, which concerns resilient infrastructure, sustainable industrialisation and innovation.
One target of that goal calls for industries to be retrofitted so that they use resources more efficiently and adopt cleaner technologies.
Refrigeration compressors run for long hours in dairies, pharmaceutical plants and data centres, where cooling is a continuous process utility.
For a fixed cooling duty, the electrical input falls in inverse proportion to the coefficient of performance, and the emissions tied to grid generation fall with it.
Liquid subcooling is a retrofit that can be fitted to an existing circuit, so a plant may gain efficiency without scrapping serviceable compressors.
A component-level balance lets the owner estimate the annual energy saving and set it against the installed cost of the added heat exchanger.
Lower compressor demand also releases capacity in transformers and backup generators, which helps a facility ride through supply interruptions.
Redundant compressor racks and stored chilled water or ice extend that resilience by carrying critical loads during an outage.
When a plant changes to a refrigerant with lower global warming potential, the indirect emissions from electricity use belong in the same assessment as direct leakage.
Desuperheaters on the discharge line can preheat wash water in food factories and displace boiler fuel.
Small processors with dependable cold storage can aggregate harvests and sell to buyers beyond their local market.
"""),

        section("Literature survey", "Operating Temperatures and Irreversibility",
                "Review how evaporative and condenser temperatures affect performance and how exergy analysis locates irreversibility.", """
Raising the evaporating temperature narrows the pressure ratio across the compressor, so less work is needed for each kilogram of vapour.
Lowering the condensing temperature acts in the same direction and also reduces the amount of flash vapour formed at the expansion device.
In an ejector cycle the entrainment ratio, which compares the suction flow drawn into the ejector with the motive flow driving it, adds a further variable.
Figure 2 contrasts the energy view with the exergy view of cycle performance.
Inside the ejector, high-pressure motive fluid expands through a nozzle, entrains suction vapour and recovers pressure in a diffuser.

Exergy is the maximum useful work obtainable as a system comes to equilibrium with its surroundings.
Unlike energy, exergy is destroyed by irreversible processes such as friction, throttling and heat transfer across a temperature difference.
An energy balance treats a unit of heat at any temperature alike, so it gives no indication of which component wastes the most work potential.
The destruction rate in a component equals the entropy generated there multiplied by the absolute temperature of the surroundings.
Second law efficiency expresses the result as the ratio of the actual coefficient of performance to the reversible one.

Exergy accounting values heat removed at a low temperature more highly than the same heat removed near ambient.
The exergy of a cooling duty is the heat rate multiplied by the temperature difference between ambient and the cold space, divided by the absolute cold-space temperature.
Losses in the throttling valve grow as condensation moves toward the critical point, where latent heat shrinks and more liquid flashes.
An ejector or work-recovering expander targets that particular loss, whereas a larger coil targets the loss from heat transfer across a temperature gap.
Computing component losses requires entropy at each state point together with a stated reference temperature for the surroundings.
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

        section("Need for the study", "Engineering Need for a Cycle Balance",
                "Explain which equipment selection, diagnosis and retrofit decisions require component-level energy balances.", """
Compressor selection depends on knowing how catalogue ratings relate to the conditions of an actual installation.
Manufacturers tabulate cooling capacity and power input against evaporating and condensing temperatures at fixed values of suction superheat and liquid subcooling.
When the installed superheat or subcooling differs from those rating conditions, the tabulated capacity has to be corrected through the ratio of the actual refrigerating effect to the rated one.
A balance built from state enthalpies supplies that correction directly.
For an unusual duty, a designer needs an independent estimate before approaching suppliers.
Packaged units carry a single nameplate rating at one standard test point, which leaves the behaviour on a hotter roof or in a colder store unstated.

Component sizing needs the intermediate flows that a single rating omits.
The condenser must reject the sum of the evaporator duty and the heat added by compression, so selecting it from the cooling load alone would undersize the coil.
Pipe diameters follow from the refrigerant mass flow and the density in each line, with suction lines sized to limit pressure loss while still carrying oil back to the compressor.
Expansion valves are chosen from the required flow, the pressure difference available and the temperature of the entering liquid.
Electrical feeders and motor starters are specified from the compressor input at the most demanding corner of the operating envelope.
An oversized thermostatic valve tends to hunt, swinging between flooding and starving the evaporator.

Fault diagnosis relies on the same balances to separate equipment defects from ordinary changes in weather or load.
A rise in compressor current on a hot afternoon may be entirely expected, whereas the same rise in mild weather points to a fouled condenser or a failed fan.
High suction superheat combined with low subcooling suggests a shortage of refrigerant, while high superheat with high subcooling suggests a restriction in the liquid line.
Worn compressor valves tend to show up as a raised suction pressure together with reduced current and reduced capacity.
Interpreting such symptoms requires a reference for the capacity and power that healthy equipment would deliver at the observed pressures.
Technicians derive that reference from pressure and temperature readings converted into enthalpies at the component boundaries.

Retrofit proposals for liquid subcooling need a quantitative screen before hardware is bought.
The benefit available from a passive subcooler is capped by the margin between the condensing temperature and the temperature of the cooling medium.
Liquid rising through a tall vertical line loses static pressure, and some subcooling must be reserved to keep bubbles from forming ahead of the valve.
The remaining margin sets how much extra refrigerating effect a proposed exchanger could deliver.
Expressing that effect as a relative gain allows the expected saving in electricity to be priced against the cost of the exchanger, its piping and any added fan.
Isolating the liquid state in a simple loop also gives a baseline for judging whether more elaborate schemes, such as ejectors or heat-driven plants, justify their added complexity.
"""),

        section("First topic-specific comparison of the sources", "Judging Cooling in Combined Plants",
                "Compare performance indicators for stand-alone cooling with those for a solar-driven cogeneration plant.", """
A stand-alone refrigerator is usually judged by one ratio, since electricity is its sole input and cooling its sole product.
When a heat engine driven by solar collectors supplies the compressor, the plant delivers two products and draws on a heat source whose availability varies through the day.
Thermal efficiency then describes the conversion of collected heat, while the coefficient of performance continues to describe the cooling loop.
Combining the two into one figure is awkward because a unit of cooling and a unit of electricity have different thermodynamic worth.
Exergy-based indicators address that difficulty by placing both products on a common scale.
A hotter collector outlet favours engine efficiency but increases thermal losses from the receiver tube, which creates a compromise in the choice of operating temperature.
For the simple loop considered in this mini project, a single ratio remains sufficient because the boundary encloses one input and one useful output.
The product of engine efficiency and the cooling coefficient gives the heat removed per unit of collected solar heat.
Thermal storage charged at midday can keep the engine and compressor running after sunset, at the cost of standing losses from the tank.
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
Volumetric cooling capacity, the refrigerating effect divided by the suction specific volume, indicates the compressor displacement each candidate fluid would need.
For fish storage, the load includes pulling the catch down from its landing temperature as well as offsetting heat gain through the insulated walls.
Holding compressor displacement constant across a sweep, as opposed to holding mass flow constant, exposes the loss of capacity that a real machine suffers in hot weather.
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
The inlet quality equals the liquid enthalpy less the saturated liquid enthalpy at evaporator pressure, divided by the latent heat there.
A multi-circuit evaporator uses a distributor after the valve to share that two-phase mixture evenly among parallel tubes.

The compressor balance yields the specific work, equal to the discharge enthalpy minus the suction enthalpy.
For an ideal machine this rise would follow a line of constant entropy on the chart.
Internal friction and turbulence tilt the path, so a real compressor delivers a higher discharge enthalpy for the same pressure rise.
The model accepts the discharge enthalpy as given and therefore includes such internal losses implicitly.
Shaft friction and motor winding losses outside the vapour path are absent from this term.
Dividing the vapour-side power by a combined motor and transmission efficiency would give the electrical draw.

Heat rejected in the condenser per unit mass equals the discharge enthalpy minus the liquid enthalpy at its outlet, covering both desuperheating and condensation.
On the air side, the same duty equals the product of airflow, specific heat and the temperature rise across the coil.
The valve contributes no energy term, because the kinetic energy gained in its orifice dissipates within a short distance downstream.
In the calculation chain the condenser duty is implicit and equals the sum of the evaporator and compressor terms.
The desuperheating zone has a lower heat transfer coefficient than the condensing zone, although its larger temperature difference partly compensates.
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
The fractional gain therefore reduces to the drop in liquid enthalpy divided by the base refrigerating effect.
The condenser duty grows by the same amount per kilogram, since the extra heat absorbed in the evaporator must leave the loop somewhere.
Because the gain is relative, an identical drop in liquid enthalpy is worth more in a cycle whose base refrigerating effect is small.
Fluids with a large liquid heat capacity compared with their latent heat tend to fall into that group.

Operating pressures tie the enthalpies together in any real fluid.
A higher condensing pressure lifts the liquid enthalpy and the discharge enthalpy together, shrinking the refrigerating effect while enlarging the work.
A lower evaporating pressure reduces suction density and widens the pressure ratio, which cuts the mass flow that a fixed compressor can pass.
These couplings explain why capacity and efficiency usually rise or fall together as conditions change.
Near the critical point the latent heat falls quickly, so a further rise in condensing pressure erodes the refrigerating effect at an accelerating rate.
Interaction with the surroundings adds an outer loop, as a heavier load in the cooled space raises the evaporating pressure until the compressor throughput matches it.
Plotting compressor capacity and evaporator capacity against evaporating temperature locates that balance point where the two curves cross.
"""),

        section("Procedure or implementation", "Sequence of Calculation Steps",
                "Set out the order in which the model equations are evaluated and the reason for that order.", """
The calculation is ordered by dependency, so each expression refers to inputs or to results already evaluated.
The specific refrigerating effect comes first, as compressor inlet enthalpy minus condenser outlet enthalpy, because two later steps reuse it.
Multiplying that effect by the mass flow rate converts kJ/kg and kg/s into cooling capacity in kW.
Compressor power is formed in one expression by multiplying the enthalpy rise across the compressor by the same flow rate.
Dividing cooling capacity by compressor power cancels the units and yields the coefficient of performance.
The last step recomputes the refrigerating effect with the subcooled enthalpy, divides by the base value and subtracts one to give the fractional increase.
For a named refrigerant, the inputs would be prepared beforehand in a set sequence.
Suction enthalpy and entropy would be read at the evaporating pressure and the chosen superheat.
The isentropic discharge enthalpy would then be found at that entropy and the condensing pressure, and the ideal rise divided by the isentropic efficiency to obtain the actual rise.
Liquid enthalpy would be taken at the condensing pressure and the liquid temperature, or approximated by the saturated liquid value at that temperature.
Mass flow would follow as swept volume rate multiplied by volumetric efficiency and suction density.
Enthalpies drawn from different property tables would need conversion to one reference state before any subtraction.
"""),

        section("Constraints, signals or checks specific to the subject", "Consistency Checks on the Model",
                "List the sign, ordering and closure checks that the inputs and outputs should satisfy.", """
Consistency checks on the inputs begin with their ordering.
Discharge enthalpy must exceed suction enthalpy, which must exceed liquid enthalpy, or the signs of work and cooling reverse.
The subcooled enthalpy must lie below the base liquid enthalpy for the comparison to represent subcooling.
Condenser heat rejection computed from its own enthalpy drop should match the sum of cooling capacity and compressor power.
Mixing joules with kilojoules or minutes with seconds scales both rates wrongly while leaving their ratio apparently sound.
With a named fluid, the enthalpy entering the evaporator should lie between the saturated liquid values at the evaporating and condensing pressures, which places the evaporator inlet inside the two-phase dome.
The suction enthalpy should be at least the saturated vapour value at evaporating pressure, since a lower value implies wet compression.
For an adiabatic compressor, the discharge enthalpy should be no lower than the isentropic value at the same pressure.
Where temperatures are known, the coefficient should fall below the Carnot value for the same reservoirs.
A passive subcooler should leave the liquid warmer than the air or water that cools it.
In a liquid-suction exchanger, the enthalpy lost by the liquid should equal that gained by the vapour when both streams carry equal flow.
An alternative such as a warmer evaporator would face the same tests, applied to a complete new set of enthalpies.
"""),

        section("Operation of the model", "Base and Subcooled Operating Modes",
                "Describe how the model is run in its base and subcooled modes and how its inputs map to plant operation.", """
In the base mode the model takes the three principal enthalpies and the mass flow rate and returns one steady operating point.
That point represents continuous running with the evaporator duty matched to the load.
Where a liquid receiver is fitted downstream of the condenser, saturated liquid leaving the receiver is the usual choice for the base liquid state.
A thermostatic expansion valve holds the outlet superheat near its setting, which keeps the suction enthalpy close to a fixed value.
For a unit switched by a thermostat, average output can be approximated by multiplying steady capacity by the fraction of time the compressor runs.

In the subcooled mode the lower liquid enthalpy replaces the base value while suction, discharge and flow stay fixed.
The fixed-flow reading corresponds to a constant-speed compressor and delivers the gain as extra cooling capacity at unchanged power.
The fixed-duty reading divides the base flow by one plus the fractional gain, so compressor power falls by slightly less than that fraction.
Both readings give the same coefficient of performance.
Fixed duty suits a variable-speed drive that slows until output again matches the load.
Valve manufacturers apply a correction factor for liquid temperature, and deep subcooling may call for a smaller orifice.

Operation at another condition requires a matched replacement of the whole input set.
The designer selects evaporating and condensing temperatures from the room setpoint and the outdoor design temperature, adding an allowance for each heat exchanger.
New enthalpies and a new mass flow are then derived for that pair of pressures.
Running several such points weighted by the hours spent in each outdoor temperature band gives an estimate of seasonal energy use.
On an installed plant, the operating point would be read after pressures and temperatures have settled following start-up.
Head pressure controls that hold condensing pressure up in winter define the lowest condensing condition worth evaluating.
Manufacturer tables usually include motor losses, so their power figures need reconciling with the vapour-side term.
""", tbl=table("Operating Modes of the Cycle Model",
                "Mode|Input treatment|Expected response",
                "Base operation|Liquid leaves at condenser outlet state|Reference capacity and power",
                "Subcooled, fixed flow|Lower liquid enthalpy at the valve|More cooling at the same power",
                "Subcooled, fixed duty|Lower liquid enthalpy and less flow|Less power for the same cooling")),

        section("Concrete worked example", "Illustrative Operating Point",
                "Introduce and interpret the illustrative worked calculation.", """
The worked calculation uses illustrative enthalpies for an unnamed refrigerant, assumed for this example and independent of any real plant.
The accompanying working shows each substitution in the order of the procedure.
The resulting coefficient shows that the loop delivers a little more than four units of cooling for each unit of compressor work.
The specific work is roughly a quarter of the refrigerating effect, and the cooling capacity is of a scale suited to a small commercial installation.

Subcooling the liquid adds a modest fraction to that coefficient, in proportion to the extra refrigerating effect.
The heat taken from the liquid during subcooling is a little over a quarter of the specific compression work.
The result is limited to one steady point with cost-free subcooling, and validation would need properties of a named fluid and catalogue data for a compressor.
Heat rejection at the condenser exceeds the cooling capacity by roughly a quarter in the base case.
"""),

        section("Performance and efficiency or sensitivity", "Influences on Cycle Performance",
                "Discuss qualitatively how operating conditions and hardware choices raise or lower performance.", """
Temperature lift is the dominant influence on the performance of a vapour compression cycle.
Each reduction in the gap between evaporating and condensing temperatures cuts the specific work and trims the flash loss during expansion.
Designers exploit this by selecting generous heat exchanger surfaces, which let the refrigerant evaporate closer to the temperature of the cooled space and condense closer to the ambient.
Added coil surface gives diminishing returns, so its size balances capital cost against energy saved.
The illustrative result reflects a moderate lift, and a frozen-food duty would be expected to give a distinctly lower coefficient.
Floating head pressure control follows the weather downward until the expansion valve nears its minimum feed pressure.

Compressor efficiency determines how much of the electrical input becomes useful pressure rise.
Isentropic efficiency compares the ideal enthalpy rise with the actual one, and a lower value inflates the power term directly.
Volumetric efficiency, reduced by re-expansion of vapour trapped in the clearance space and by internal leakage, governs the mass flow delivered.
Both efficiencies generally decline as the pressure ratio grows.
Variable-speed drives help at part load by slowing the compressor, which lets the heat exchangers operate with smaller temperature differences.
Frequent on-off cycling wastes energy because pressures equalise during stops and must be re-established at each start.
Hot gas bypass holds capacity down without stopping the compressor, but it keeps power draw high at light load.

The route chosen to obtain subcooling decides how much of the calculated gain survives.
Subcooling inside an enlarged condenser uses the available ambient sink and costs mainly surface area and some fan power.
A liquid-suction heat exchanger transfers heat from the liquid to the suction vapour, and the hotter vapour requires more work to compress.
Fluids with a high vapour heat capacity tend to benefit from that exchange, whereas ammonia generally loses performance.
Mechanical subcooling with a separate small circuit pays for the gain with additional power, which must be charged against the combined system.
Heat picked up by an uninsulated liquid line passing through a warm plant room can undo part of the subcooling already achieved.

Parasitic effects in an installed plant erode the coefficient further.
Insulation with a sealed vapour barrier on the suction line curbs both heat gain and condensation on the pipe.
Pressure drop across filters, bends and distributors widens the lift that the compressor must overcome.
Crankcase heaters, defrost cycles and standby electronics consume energy that a refrigerant-side balance does not register.
Heat from evaporator fans enters the cooled space and is paid for again as added load.
Non-condensable gases trapped in the condenser raise the head pressure and add to the compressor burden.
An incorrect refrigerant charge has a similar penalty, either starving the evaporator or flooding the condenser with liquid.
Demand defrost, triggered by air pressure drop or coil condition, avoids the surplus heating of fixed-timer schedules.
"""),

        section("Advantages and limitations", "Strengths and Limits of the Approach",
                "Weigh the usefulness of the enthalpy-based model against what it leaves out.", """
The enthalpy-based model has the advantage of needing few inputs, namely the state enthalpies and one mass flow rate.
Its equations are explicit and sequential, so a solution requires no iteration or initial guess.
Figure 4 sets these strengths beside the main limitations.
Because the balances use enthalpy differences, a uniform shift in the reference state leaves the outputs unchanged.
The same expressions accept properties for other refrigerants, whether read from printed tables or returned by a property library.
A discharge enthalpy inferred from compressor test data carries the internal losses of that machine into the balance.

The relative form of the subcooling gain is independent of machine size and transfers between plants of different capacity.
An upper bound on the gain supports early rejection of a subcooling option that would fail to repay its cost even without auxiliary consumption.
At fixed flow, the gain also sets a break-even budget for auxiliary power equal to the fractional gain multiplied by the main compressor power.
Errors in the inputs propagate in a predictable way, with a given enthalpy error weighing more heavily on the small compression rise than on the larger refrigerating effect.
The closed-form outputs make convenient starting values for iterative system simulations.
Reporting condenser duty as a separate output would take one further subtraction between existing states.

The limitations begin with the absence of a named refrigerant and of stated temperatures.
Without them the model offers no Carnot bound, no discharge temperature and no suction volume for sizing a compressor.
Independently chosen enthalpies admit combinations that no real fluid and compressor pair would produce.
Neglecting pressure drop hides the fall in saturation temperature along a coil and the extra lift imposed on the compressor.
Treating the exchangers as fixed states omits their conductance, so the model gives no indication of the surface area a duty requires.
The cost-free subcooling assumption overstates the net benefit wherever fans or a second compressor provide it.
A single steady point leaves out pull-down after door openings, refrigerant migration during off periods and seasonal variation in load.
""", figure=compare("Strengths", ["Few inputs required", "Solves without iteration", "Suits other fluids"],
                   "Limitations", ["No named refrigerant", "Free subcooling assumed", "One steady condition"],
                   "Strengths and limitations of the enthalpy-based cycle model.")),
    ],
)
