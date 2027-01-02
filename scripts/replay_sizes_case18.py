"""Eighteen-page case study: annual energy yield of an illustrative grid-connected rooftop PV array."""

from scripts.replay_content_sizes import chain, compare, flow, graph, section, table

SPEC = dict(
    topic="Energy Yield of a Grid-Connected Rooftop Solar Photovoltaic System",
    course="Electrical Engineering", branch="EEE", sdgs=["9"], chapter3="Case study overview",
    question="How much electrical energy does an illustrative grid-connected rooftop photovoltaic array deliver "
             "in a year, and how does that yield respond to changes in insolation and performance ratio?",
    objectives=["Compute the reference annual yield from rated capacity and annual peak sun hours.",
                "Determine the delivered annual energy after system losses and the resulting capacity factor.",
                "Assess the sensitivity of delivered energy to insolation and performance ratio."],
    method="An annual energy balance that multiplies rated array capacity by peak sun hours, applies a "
           "performance ratio, divides by the energy at continuous rated output and perturbs two inputs.",
    uses={1: "Offers a site-specific framework for judging when hybridising rooftop PV adds value in Ghana.",
          2: "Describes local consumption of rooftop solar energy in urban Lithuania and its effect on grid investment."},
    limitations=["Insolation and performance ratio are held constant over the year.",
                 "Module degradation and curtailment are neglected."],
    analysis=chain("Constant annual insolation and performance ratio, with no degradation or curtailment.",
                   {"Pc": (5, "kW", "Rated array capacity"), "Hy": (1825, "h", "Annual peak sun hours"),
                    "PR": (0.8, "1", "Performance ratio"), "Ty": (8760, "h", "Hours in a year")},
                   [("Eref", "Reference annual yield before losses", "Pc * Hy", "kWh"),
                    ("Ea", "Delivered annual energy", "Eref * PR", "kWh"),
                    ("CF", "Capacity factor", "Ea / (Pc * Ty)", "1")],
                   sensitivity=("Ea", "Hy", "PR")),
    expect={"Ea": 7300.0, "CF": 0.16667},
    scale={6: 1.06},
    abstract="""
A grid-connected rooftop photovoltaic system turns sunlight falling on a building into alternating current that serves local loads or flows into the distribution network.
Owners and planners need a credible estimate of its yearly output before they commit money and roof space.
Sizing an array to a yearly consumption target requires that estimate in kilowatt hours.
This case study examines how that output follows from the size of the array, the solar resource and the losses inside the installation.

The method uses a compact annual energy balance.
Rated capacity and peak sun hours together fix the reference yield that a lossless array would produce.
A performance ratio then accounts for heat, soiling, wiring and conversion losses, giving the energy delivered at the inverter output.
Dividing that energy by the output of the same array running at full rating around the clock gives the capacity factor.

An illustrative small rooftop installation supplies the worked case, with insolation and performance ratio held constant and with degradation and curtailment set aside.
The worked analysis traces energy through each stage and then raises insolation and performance ratio separately by a modest fraction.
Because both enter as simple multipliers, the delivered energy responds in direct proportion to either change.

The discussion connects the estimate to lower grid purchases, better use of existing roof area and a baseline for monitoring the plant.
It also treats shading, cell heating, dust and grid voltage rise, pairing each difficulty with a practical remedy.
The annual model suits early screening, while detailed design would call for hourly weather and demand data.
""",
    conclusion="""
The annual yield of a rooftop array can be traced through three linked quantities: a lossless reference, the energy left after system losses and the share of continuous rated output that this represents.
In the illustrative case the installation delivers most of its reference energy, yet its capacity factor stays modest because nights and weak sunlight occupy much of the year.

Insolation and performance ratio carry equal proportional weight in the model.
Designers have limited influence over the solar resource once a roof is chosen, so attention turns to ventilation, cleaning and careful wiring.
Neglecting degradation, curtailment and hourly variation confines the estimate to preliminary planning.
The short chain still lets a designer convert a yearly energy target into a required array rating before commissioning detailed design.
""",
    sections=[
        section("Introduction", "Introduction",
                "Define rooftop photovoltaic energy yield and motivate its estimation.", """
The energy yield of a photovoltaic system is the electrical energy it supplies over a stated period, usually a year, expressed in kilowatt hours.
Nameplate capacity describes instantaneous power under laboratory conditions, whereas yield reflects how that capacity performs through changing daylight.
Electricity bills, export credits and displaced fuel consumption are settled on energy, so yield governs the economic value of an array.

Rooftop installations place modules on the unused upper surface of houses, schools, offices and workshops.
A grid-connected arrangement ties the array to the utility network through an inverter and normally operates without batteries.
The building draws on solar power first when it is available, imports any shortfall and may export any surplus.
Removing storage from the design lowers the initial outlay and avoids periodic battery replacement.
Without storage, the split between self-consumption and export follows the instantaneous difference between inverter output and building load.

Before construction, designers estimate yield to fix the array rating and to apply for a grid connection.
An inflated estimate leaves the installed array short of the intended offset and lengthens the payback period.
A pessimistic estimate can lead a household to reject a worthwhile project or to choose an array that is too small.
Lenders size debt service around conservative yield estimates, and utilities use expected output to assess feeder loading.

This case study works through the estimate for one hypothetical small installation using a short chain of standard relations.
The chain follows the standard yield indices used in photovoltaic performance monitoring, aggregated over a full year.
Distributed generation of this kind supports SDG 9 by adding clean, modular capacity to existing electrical infrastructure.
Annual aggregation suits feasibility screening, where a designer has a roof plan and long-term weather averages but no load profile.
"""),
        section("Background", "Grid-Tied Conversion and Local Use",
                "Explain photovoltaic conversion and how solar energy consumed locally reduces supply to the distribution grid and infrastructure investment.", """
Photovoltaic cells convert light into electricity through the photovoltaic effect at a semiconductor junction.
Photons with energy above the band gap free electron and hole pairs, and the built-in field of the junction separates them to drive a direct current.
The law of conservation of energy governs the process, since incident radiation divides among electrical output, reflection and heat.
Figure 1 traces the path of power from the array through the inverter to the distribution board.
At that board, Kirchhoff's current law requires the currents from the inverter and the grid to balance the current drawn by the loads.
Energy used inside the building avoids the resistive losses of upstream feeders and transformers.

A grid-following inverter synchronises its output with the voltage and frequency of the utility supply.
Its controller tracks the maximum power point, the operating voltage at which the product of array current and voltage peaks.
Tracking matters because that point shifts with irradiance and cell temperature throughout the day.
Anti-islanding protection disconnects the inverter when the utility supply fails, so that it does not energise a dead line.
Modern inverters can additionally provide reactive power support to help regulate local voltage.
An output filter attenuates switching harmonics so that the injected current closely follows a sinusoid.

Vehicles parked at offices and civic buildings often stand idle during the hours of strongest sunlight.
A charger that modulates its current to follow surplus generation can absorb much of the midday peak.
A current transformer at the service entrance feeds the net power flow to the charger controller, which adjusts the pilot signal.
Workplace charging therefore complements rooftop generation in a way that overnight home charging does not.
Electric water heaters and chillers with thermal storage offer similar flexibility in buildings without vehicle fleets.
Chargers have a minimum current, so small surpluses below that threshold are still exported unless grid import tops them up.
""", cites=[
            ("Solar PV output could be used on site with little exported to the distribution grid, so that costly "
             "infrastructure investment might be unnecessary or limited [2].", 2,
             "energy generated by solar PV could be consumed locally with little supplied to the distribution grid, "
             "resulting in no or a limited need for expensive investments in infrastructure."),
            ("An electric vehicle charger installed at commercial or public buildings could raise the share of "
             "solar energy used locally [2].", 2,
             "locating an EV charger on the premises of COM or PUB buildings could improve the localized "
             "consumption of solar energy."),
        ], example="EV charger on the premises of commercial or public buildings and localized consumption",
            figure=graph("Grid-connected rooftop system",
                         ["Rooftop array", "Grid-tie inverter", "Distribution board", "Building loads", "Utility grid"],
                         [(0, 1), (1, 2), (2, 3), (2, 4)],
                         "Solar power flows from the rooftop array to local loads and the grid.", "power")),
        section("Background", "Solar Resource and Site Context",
                "Relate insolation and performance ratio to site conditions, hybridisation value in Ghana and rooftop preference in urban Lithuania.", """
Rooftop generation is sometimes weighed against, or combined with, other renewable sources at the same location.
Small hydropower depends on river flow, which follows rainfall patterns that may differ from the daily and seasonal course of sunlight.
Where the two resources complement each other, their combination can smooth the total supply.
Reservoir inflow that peaks in a cloudy wet season is one example of such complementarity.
Combining sources adds a turbine, a second converter and a shared controller, whose cost the extra firm output must justify.
The standalone solar output serves as the baseline against which the combined plant is judged.
Run-of-river schemes without storage offer less flexibility, since surplus daytime inflow must be spilled or generated at once.

Urban rooftops offer generation close to demand in dense districts where open land is scarce.
At high latitudes the sun stays low in winter, and the gap between summer and winter output is large.
Steeper tilts favour winter collection, while shallower tilts suit summer and reduce mutual shading between rows.
Snow cover and short days shift most of the annual production of northern arrays into the warmer months.
Reflected light from snow on the ground can contribute a little to the irradiance on steeply tilted modules.
Flat roofs on apartment blocks and warehouses allow the designer to choose orientation freely.
In overcast northern climates diffuse light forms a large share of the resource, which flattens the penalty for off-axis orientation.

Insolation is the solar energy received per unit area over a period, and it varies widely with latitude, cloud cover and atmospheric clarity.
Peak sun hours express the same quantity as the number of hours of standard irradiance that would deliver equal energy.
Standard test conditions define that irradiance together with a fixed cell temperature and a reference spectrum.
Manufacturers rate module capacity under those conditions, which lets the product of rating and peak sun hours represent an idealised yield.
Satellite-derived weather records and ground pyranometers are the usual sources of long-term insolation data.
Transposition models convert horizontal records to the module plane by adding beam, sky diffuse and ground-reflected components.

The performance ratio compares the energy actually delivered with the energy expected from the insolation received and the rated capacity.
Normalising by insolation allows installations in different climates to be compared on the quality of their design and operation.
Hot climates tend to depress the ratio because the voltage of crystalline silicon cells falls as they warm.
Weak winter light can also lower it when inverters spend long periods at partial load, where conversion is less efficient.
A high performance ratio describes an efficient installation and says little by itself about the abundance of sunshine.
Acceptance tests for new plants commonly rely on the performance ratio recorded over an initial operating period.
""", cites=[
            ("A documented comparative framework for a specific site quantifies the conditions under which "
             "hybridisation adds value, offering evidence for investment and policy choices in Ghana's power "
             "sector [1].", 1,
             "a documented, site-specific comparative framework that quantifies when hybridisation adds value, "
             "providing evidence-based guidance for policy and investment decisions in Ghana’s electricity sector."),
            ("In urban areas of Lithuania, rooftop solar PV systems are judged preferable [2].", 2,
             "rooftop solar PV systems in urban Lithuanian areas are preferable."),
        ], example="Hybridisation value for policy and investment in Ghana and rooftop PV in urban Lithuanian areas"),
        section("Case study overview", "Illustrative Rooftop Installation",
                "Describe the hypothetical installation, its baseline inputs and the governing yield relations.", """
The case concerns a hypothetical small building, such as a house or a neighbourhood clinic, fitted with a fixed crystalline silicon array of modest rating.
Modules are wired in series strings and feed a single string inverter mounted near the main distribution board.
The array faces the equator at a tilt close to the local latitude, a common choice for maximising annual collection.
No battery is installed, and the utility connection is assumed able to accept surplus power.
The modules sit on aluminium rails fixed to the roof structure, with a gap left beneath for airflow.
Isolating switches on both sides of the inverter permit the equipment to be shut down for service.

Three inputs define the baseline, and the accompanying table summarises how each is treated.
The reference yield is Eref = Pc × Hy, where Pc is the rated array capacity in kW, Hy is the annual peak sun hours in h and Eref is in kWh.
Delivered energy follows Ea = Eref × PR, with Ea in kWh and PR the dimensionless performance ratio.
The capacity factor is CF = Ea / (Pc × Ty), a dimensionless ratio in which Ty is the number of hours in a year.
Dividing Ea by Pc gives the specific yield in kWh per kW, also called the final yield in hours.

The chosen insolation represents a sunny location with a fairly even spread of sunshine across the seasons.
The chosen performance ratio is typical of a competently built grid-connected system with moderate thermal and electrical losses.
The daily average of the chosen insolation matches that of many subtropical and tropical sites.
Neither input is tied to a named city, so no local horizon or monsoon pattern is embedded.
The array size suits a roof of a few tens of square metres using current module efficiencies.

The accounting point for delivered energy lies at the alternating current terminals of the inverter.
Energy counted there includes both the portion consumed in the building and the portion exported.
A bidirectional meter at the service entrance would record imports and exports separately, although the estimate does not need that split.
Losses in the short cable run between inverter and board are treated as part of the aggregate allowance.
Placing the boundary at the inverter output matches the figure that most inverter monitoring portals display.
"""),
        section("Case study overview", "Loss Mechanisms Behind the Performance Ratio",
                "Identify the physical losses that the single performance ratio aggregates.", """
Thermal loss is often the largest single deduction for crystalline silicon arrays in warm regions.
Sunlight that is not converted heats the cells well above the surrounding air, especially on still afternoons.
Rising temperature increases the saturation current of the junction and lowers the open-circuit voltage, while the short-circuit current rises slightly.
The net effect is a decline in maximum power for each degree above the rating temperature.
Modules mounted flush against a roof run hotter than those on open racks because less air passes behind them.
Wind lowers cell temperature by forced convection, so exposed roofs tend to run cooler than sheltered ones.
Datasheets give a temperature coefficient of maximum power and a nominal operating cell temperature for estimating this loss.
Thin-film technologies generally show a weaker dependence on temperature than crystalline silicon.

Optical losses reduce the light that reaches the cells before conversion begins.
Dust, pollen and bird droppings on the front glass absorb and scatter incoming radiation.
At oblique angles of incidence, early and late in the day, the glass reflects a larger share of the beam.
Nearby parapets, water tanks and trees cast shadows that remove part of the direct beam for some hours.
Soiling accumulates gradually in dry weather and is partly washed away by heavy rain.
Deposits that collect along the lower frame edge can shade the bottom row of cells disproportionately.
Humid coastal air and industrial emissions leave films that ordinary rainfall may not remove.
Arrays tilted very gently drain poorly and tend to retain dirt for longer.

Electrical losses arise between the cells and the inverter input.
Small manufacturing differences among modules cause mismatch, so a series string is held back by its weaker members.
Resistance in cables, connectors and fuses dissipates power in proportion to the square of the current.
Crystalline silicon modules also lose a little output during their first exposure to sunlight through light-induced degradation.
Loose or corroded connectors add resistance and can become local hot spots over time.
Longer cable runs between roof and inverter raise resistive loss unless thicker conductors are used.
Parallel strings of unequal length or orientation settle at a compromise voltage that costs some power.
Potential-induced degradation, driven by high voltage between cells and frame, is another mechanism that can sap string output.

Conversion and availability losses complete the budget.
Switching and conduction in the inverter semiconductors, together with losses in its magnetic components, consume a small fraction of throughput.
When array output exceeds the inverter rating, the controller moves off the maximum power point and clips the excess.
Outages for maintenance, grid faults or inverter trips remove production entirely for their duration.
Inverter efficiency changes with loading and input voltage, so a single weighted efficiency is often quoted for comparisons.
Standby consumption of the inverter at night is a minor but persistent drain.
Below its start-up threshold near dawn and dusk, the inverter stays idle and the weak array output goes unused.
"""),
        section("Objective", "Aims of the Yield Estimate",
                "State the aims of computing reference yield, delivered energy and capacity factor.", """
The primary aim of this case study is to estimate the electrical energy that the illustrative rooftop array delivers to the building and the grid over one year.
In preliminary design this figure is set beside the consumption summed from a year of electricity bills to find the share that the array could offset.
Under annual net metering, designers commonly size the array so that yearly generation approaches yearly consumption, since excess credit may expire or be paid at a reduced rate.
The usable roof area, after deducting setbacks, walkways and shaded zones, caps the rating that can be installed.
The estimate is therefore sought for a fixed rating that fits within such physical and contractual limits.

A supporting aim is to establish the reference yield that the same array would produce without losses.
The reference yield rests on the assumption that array current, and hence power, scales linearly with irradiance at constant cell temperature.
The difference between reference and delivered energy is meant to quantify the annual energy forfeited inside the system.
Part of that gap is unavoidable, because cells in sunlight run above the rating temperature and semiconductor switches dissipate heat.
The recoverable portion lies mainly in soiling, avoidable shading, undersized conductors and downtime.
Standard monitoring practice splits the gap further into capture losses before the inverter and system losses within it.

The estimate also aims to express utilisation through the annual capacity factor.
Multiplying this factor by the rated capacity gives the mean power that the array supplies over the year, a quantity useful for matching continuous loads.
The denominator here uses the direct current rating of the modules, whereas utility statistics often use the smaller alternating current rating of the inverter.
Quoting the basis is necessary because the alternating current convention yields a higher factor for the same plant.
For dispatchable generators the factor largely reflects scheduling decisions, while for a fixed solar array it reflects daylight availability and losses.

Finally, the calculation aims to remain dimensionally consistent from input to output.
Resource data are often tabulated as daily averages, and entering a daily figure in an annual balance would understate output by the number of days in the year.
Weather records in megajoules per square metre need conversion to kilowatt hours per square metre before peak sun hours are derived.
A performance ratio entered as a percentage in place of a fraction would inflate delivered energy a hundredfold.
The closing ratio must emerge without units, which requires the same period length in numerator and denominator.
"""),
        section("Objective", "Aims of the Sensitivity Assessment",
                "State the aims of testing how delivered energy responds to insolation and performance ratio.", """
The aim of the sensitivity assessment is to determine how strongly the delivered annual energy responds to a modest rise in each of two uncertain inputs.
Annual peak sun hours and the performance ratio are selected because both remain uncertain when an array is planned.
Rated capacity is held fixed, since the module count is settled at purchase and the tolerance on factory flash ratings is comparatively narrow.
The hours in a year are a calendar constant and are likewise held fixed.
Holding capacity fixed also keeps the comparison on one roof layout, so that no extra modules, racking or inverter headroom are implied.

The values assigned to these inputs are illustrative educational assumptions chosen for this exercise.
No site records, equipment datasheets or client specifications were supplied for the case.
One purpose of perturbing insolation is to represent uncertainty in the solar resource.
Satellite retrievals infer surface irradiance from cloud brightness and can be biased over bright desert ground, snow or persistent haze.
Aerosol optical depth is another source of disagreement among databases, particularly in dusty or polluted airsheds.
Transposition from the horizontal to the tilted plane adds its own error through the treatment of diffuse light near the sun and the horizon.
The assessment seeks to show how a bias of this kind in the resource figure propagates into delivered energy.
The size of that propagation bears on whether a ground sensor campaign is worth funding before construction.

A parallel purpose of perturbing the performance ratio is to represent choices within the designer's control.
Doubling a conductor cross-section halves its resistance, so successive upgrades of cable size recover progressively less energy.
Transformerless inverter topologies and a well matched loading ratio act on the conversion share of the loss budget.
Comparing equal fractional changes is intended to establish whether either input dominates in this model.
The comparison is framed in relative terms so that the result applies to arrays of other ratings under the same assumptions.
Because the performance ratio is bounded near unity, the headroom available for improvement is the loss share itself.
The outcome is meant to support decisions on whether an equipment upgrade recovers enough energy to justify its cost.

The assessment further aims to state the limits within which its conclusions apply.
Each input is to be varied alone while the other stays at its baseline value.
The perturbation is kept small so that the comparison describes behaviour near the chosen operating point.
In the field the two inputs are coupled, since clearer skies bring stronger irradiance and hotter cells.
Dry, sunny years can also bring less rain for natural cleaning, which couples the resource to soiling loss.
Where the array is oversized relative to the inverter, extra irradiance near noon is partly clipped and the response becomes sublinear.
These couplings are excluded from the test, which is confined to the structure of the multiplicative model.
A probabilistic extension would assign distributions and a correlation to the two inputs and sample them jointly.
"""),
        section("Scope", "Technical Boundaries of the Model",
                "Define the physical and temporal boundaries of the annual energy model.", """
The technical scope extends from the sunlight incident on the plane of the modules to the alternating current delivered by the inverter.
Insolation is taken as already transposed to that plane, so no separate geometric conversion from horizontal irradiance is performed.
The array is treated as a single uniform generator with one orientation and one tilt.
Roofs with modules on several faces would need a separate resource figure for each face.
Bifacial gain from light reaching the rear of the modules is not considered, as the array is assumed monofacial.
The model treats diffuse and direct sunlight alike once both are included in the in-plane total.
Spectral shifts caused by air mass and water vapour are omitted, although the response of silicon varies across wavelengths.

The time horizon is one representative year evaluated as a single total.
Hourly, daily and monthly profiles are not resolved, and seasonal swings are absorbed into the annual sum.
The model consequently gives no information about the peak power reached at noon or the output on a cloudy week.
Self-consumption requires the overlap of generation and load in each interval and therefore falls outside this scope.
Demand charges based on the highest quarter-hour import are likewise beyond an annual energy total.
Leap years are disregarded, and the standard length of a non-leap year is used throughout.
Two sites with equal annual insolation receive the same estimate even if one has a pronounced monsoon season.

Operating conditions are idealised in two respects that bound the result.
Module output is assumed stable over the period, leaving out encapsulant browning, cell microcracks and solder fatigue that accumulate with age.
The grid is assumed to accept whatever the inverter produces, with no export limit or curtailment instruction from the utility.
Both assumptions favour a slightly generous estimate compared with a plant that ages or faces export restrictions.
Equipment availability is implicitly contained in the aggregate loss factor and receives no separate treatment.
The inverter is assumed large enough that clipping of peak output is negligible or already covered by the loss factor.
Low-light behaviour, in which module efficiency drops at weak irradiance, is also folded into the constant factor.

Several engineering tasks that accompany a real installation lie beyond the boundary.
String sizing is not undertaken, although it must keep cold-morning open-circuit voltage below the inverter maximum and hot-day operating voltage inside the tracking window.
Protection design, including string fuses for reverse current and the rating of the backfed breaker, is excluded.
Structural checks of roof members for dead load and wind uplift at edges and corners are left to detailed design.
Harmonic injection and phase imbalance on the local feeder are outside the energy balance.
Embodied energy from silicon refining and module manufacture is not netted against the output.
Selection of specific commercial modules and inverters would follow once the preliminary estimate justified proceeding.
"""),
        section("Scope", "Analytical Coverage and Exclusions",
                "Set out the stages covered by the calculation and the economic and environmental questions excluded.", """
The analytical coverage follows the four stages shown in Figure 2, from declared inputs to a utilisation ratio.
The calculation is open loop, with no feedback from delivered energy to the choice of array rating.
Each derived quantity is evaluated once in closed form, so the procedure needs neither iteration nor a convergence criterion.
The checks within scope concern unit agreement and the physical admissibility of each derived ratio.
No parameter is fitted to operating data, and the inputs are not recalibrated after evaluation.

Economic evaluation is excluded from the calculation.
A levelised cost of energy would require capital outlay, operating expenses, plant lifetime and a discount rate applied to future output.
Bill savings depend on the settlement scheme, since net metering credits exports at the retail rate while net billing pays a separate export price.
Under inclining block tariffs, solar output displaces the most expensive units first, which a flat rate would misstate.
The delivered energy computed here remains the physical input common to these appraisals.

Environmental accounting is also outside the boundary.
Avoided emissions depend on the marginal generator displaced during sunny hours, which can differ from the annual average grid intensity.
Embodied emissions vary with the electricity mix used to refine polysilicon and with the aluminium content of frames.
End-of-life recovery of glass, silicon and silver from retired modules is not assessed.
Glare toward neighbouring windows or flight paths is a separate optical question left out of the balance.

The choice of technology is fixed in advance and is not itself under examination.
Tracking mounts are excluded, as their moving parts and wind exposure make them uncommon on roofs.
Battery storage would add round-trip losses and a charge schedule that an annual total does not resolve.
Microinverters and power optimisers, which shift the balance between mismatch and conversion losses, are not compared with the string inverter.
The same relations scale to larger commercial rooftops, where medium-voltage transformers add a further loss stage.
"""),
        section("Methodology", "Annual Energy Balance Procedure",
                "Introduce the sequence of the verified annual yield calculation.", """
The procedure evaluates the annual energy balance in a fixed order, beginning with the ideal output of the array.
Integrating irradiance over the year before multiplying by the rating is equivalent to summing instantaneous ideal power, provided that power is linear in irradiance.
The aggregate loss factor is then applied once to that annual sum, which treats it as an energy-weighted mean of the instantaneous losses.
Hours of strong sunlight consequently carry more weight in that mean than dim hours.

The final step relates the expected supply to what the same hardware would generate if held at its rating without pause.
The denominator counts night hours as well as daylight, so the ratio combines resource availability with conversion quality.
Retaining the reference yield as an explicit intermediate preserves the loss-free benchmark used in acceptance testing.
Evaluating the ratio from the post-loss figure counts conversion and thermal deductions against utilisation.

A one-at-a-time perturbation then repeats the balance with a single input raised.
The upward step on the loss factor stays inside the admissible range below unity.
Because the chain contains no offset or threshold, an equal downward step would mirror the computed response.
Perturbing insolation passes through the reference stage, while perturbing the loss factor enters one stage downstream.
"""),
        section("Methodology", "Input Selection and Consistency Checks",
                "Explain how inputs are chosen and how the computed chain is checked for consistency.", """
Input selection starts with the rated capacity, taken as the sum of the nameplate ratings of the modules in the array.
Using the direct current rating is the convention behind the performance ratio, and mixing it with the inverter's alternating current rating would distort the result.
Peak sun hours are obtained in practice by dividing the annual in-plane irradiation in kilowatt hours per square metre by the standard irradiance.
The quotient has units of hours, which is why it can multiply a power rating directly.
A typical meteorological year, assembled from representative months of a long record, is a common source for that irradiation.
Far shading from hills or distant buildings is usually deducted from the irradiation before it enters the balance.

The performance ratio for a planned system is normally assembled from a loss budget or borrowed from comparable operating plants.
Individual loss fractions are combined multiplicatively, since each mechanism acts on the energy left by the previous one.
Simply adding the fractions tends to overstate the total loss.
The thermal term is typically the temperature coefficient applied to the irradiance-weighted excess of cell temperature over the rating value.
The wiring term uses the resistive drop at rated current, scaled down because average operating current is lower.
In this exercise the ratio enters as one declared value that stands for the outcome of such a budget.
The conversion term is taken from a weighted inverter efficiency that reflects time spent at partial load.

Dimensional and plausibility checks accompany the chain.
In the capacity factor, kilowatt hours in the numerator cancel those in the denominator.
Delivered energy must be smaller than the reference yield whenever the performance ratio is below one.
Substituting the earlier expressions into the capacity factor shows that rated capacity cancels, leaving the product of peak sun hours and performance ratio divided by the hours in the year.
Recomputing the factor by that shorter route provides an independent confirmation of the arithmetic.
The factor must also stay below the fraction of the year represented by the peak sun hours.
Peak sun hours themselves must remain well below the daylight hours in a year, since average daytime irradiance is far under the standard value.

The perturbation procedure changes one input by a fixed fraction, recomputes delivered energy and compares it with the baseline.
Dividing the fractional response by the fractional input change gives a normalised sensitivity coefficient.
For a product of inputs raised to the first power, that coefficient is unity for each input.
The input under test is returned to its baseline before the next one is varied.
An absolute step, such as a fixed number of hours, would have no counterpart for a dimensionless ratio.
Joint variation of both inputs would combine their effects multiplicatively in this model, adding a small cross term to the sum of the separate changes.
"""),
        section("Results & Benefits", "Yield Outcome and Owner Benefits",
                "Report the delivered energy and its sensitivity, then explain benefits to the building owner.", """
The illustrative array delivers four fifths of its reference yield, and the remaining fifth is lost inside the system.
Delivered energy rises in exact proportion when either peak sun hours or the performance ratio is raised, so the two inputs have equal sensitivity near the baseline.
Figure 3 contrasts these two routes to higher output, of which system quality is the more accessible on a fixed roof.
The tested rise in performance ratio consumes a substantial part of the lost fifth, which leaves less room for further gains.
An alternative of enlarging the array would add energy in the same proportion but would need more roof area and capital.

Lower purchases of grid electricity are the most direct benefit for the owner.
Each unit of solar energy consumed in the building replaces a unit that would otherwise be bought at the retail tariff.
Timers on borehole pumps and storage water heaters move deferrable loads into the midday window and increase the share used on site.
Pre-cooling a building with heavy thermal mass stores part of the afternoon surplus as a cooler structure.
Where export is compensated below the retail rate, such load shifting earns the spread between the two prices.
Dividing yearly consumption by the specific yield gives the owner the array rating needed for a full annual offset.

An explicit loss allowance gives the owner a firmer basis for comparing quotations.
Dividing a quoted annual output by the offered rating and the local peak sun hours exposes the performance ratio implied by each bid.
An implied ratio close to unity signals that thermal or soiling losses have probably been omitted.
Recomputing rival bids with one shared insolation value isolates differences in hardware and layout.
A maintenance agreement can tie part of the contractor fee to the weather-corrected performance ratio achieved.

The proportional response gives owners a simple way to value upkeep.
The energy regained by a cleaning visit is approximately the recovered fraction of output applied to the production expected before dirt builds up again.
Comparing the value of that energy with the fee for the visit sets an economic cleaning interval.
Repair of a failed string can be appraised the same way, using the share of array capacity that the string carries.
"""),
        section("Results & Benefits", "Utilisation and Wider Benefits",
                "Report the capacity factor and explain benefits for networks, buildings and plant operation.", """
The capacity factor of the illustrative array is one sixth, meaning that its annual output equals continuous operation at rated power for one sixth of the year.
The modest value stems mainly from the limited number of peak sun hours, with system losses reducing it further.
Under this model the factor does not depend on array size.
To supply a given average load over the year, an array of this kind needs a rating six times that load.

Generation near the point of use can benefit the distribution network.
Daytime solar output often coincides with commercial and cooling demand, which trims the midday load on feeders and distribution transformers.
Because conductor losses scale with the square of current, a modest cut in feeder current yields a proportionally larger cut in those losses.
Cooler transformer windings during hot afternoons also slow the ageing of paper insulation.
The benefit is smaller on residential feeders whose peak arrives after sunset.
Rooftop mounting avoids the land acquisition, grading and access roads required by a ground-mounted plant.
Modules intercept radiation that would otherwise heat the roof slab, which can lower the cooling load on the top floor.
Ballasted racking on flat roofs permits installation without penetrating the waterproof membrane.

The calculated yield provides a practical baseline for monitoring plant health.
Operators can compare metered output with the expectation and investigate persistent shortfalls.
A sawtooth pattern of gradual decline and abrupt recovery after rain points to soiling, whereas a sudden step often indicates a failed string or a tripped breaker.
A flat top on the daily power curve reveals clipping or an active export limit.
Comparing currents between identical strings on the same inverter exposes a weak string without a separate irradiance sensor.
A notch that recurs at the same hour on clear days points to a fixed obstruction near the array.
Automated alarms on the ratio of metered to expected output shorten the interval between a fault and its repair.
Logged output and fault codes support warranty claims when a module falls below its warranted power curve.

For the wider energy system, rooftop solar adds supply without fuel consumption or emissions during operation.
Displacing coal or gas generation in daylight hours reduces the associated sulphur dioxide, nitrogen oxide and particulate emissions.
Photovoltaic generation also needs little water beyond occasional cleaning, unlike steam-cycle plants with wet cooling.
Short installation times let capacity be added in step with load growth.
Rooftop projects avoid the long transmission lines and permitting lead times associated with remote utility-scale plants.
Output spread over many roofs is less exposed to a single equipment failure than the same capacity in one central unit.
Virtual net metering can apportion the output of one shared roof among the accounts of apartment residents.
Inverters with frequency-watt response can curtail output during overfrequency events and help arrest the excursion.
"""),
        section("Challenges & Solutions", "Field Losses and Their Mitigation",
                "Pair shading, heating and soiling challenges with remedies and state the limits of the model.", """
Partial shading is a frequent challenge on crowded roofs, where tanks, antennas and neighbouring structures obstruct the sun.
Because cells in a string carry the same current, one shaded module can depress the output of the whole string.
A shade survey overlays the obstruction profile on a sun path chart to locate the hours of beam blockage.
Bypass diodes, module-level power optimisers and separate inverter inputs for differently oriented strings limit the spread of the loss.
Trimming vegetation and relocating small obstructions such as antennas are inexpensive first steps.
Grouping modules that share a shading pattern on one tracker input keeps their operating points aligned.
The table on this page pairs shading and two related difficulties with their remedies.

Elevated cell temperature steadily erodes output in hot weather.
Leaving an air gap between modules and roof allows natural convection to carry heat away from the rear surface.
Selecting modules with a lower temperature coefficient reduces the penalty where ventilation is restricted.
Light-coloured roofing beneath the array can also moderate the surrounding temperature.
Mounting the inverter itself in shade keeps it from reducing output to protect its electronics.
Half-cut cells carry less current per cell, which trims internal resistive heating inside the laminate.
Keeping the eaves and ridge ends of the mounting gap unobstructed preserves the chimney effect behind pitched arrays.

Soiling presents a challenge that depends heavily on local conditions such as nearby roads, construction or farmland.
A cleaning schedule based on the observed drop in output avoids both neglected dirt and needless washing.
A modest tilt helps rainwater run off and carry loose dust with it.
Soft brushes and clean water protect the anti-reflective coating on the glass.
Cleaning in the cool of early morning avoids thermal shock to hot glass.
In dusty regions, anti-soiling coatings weaken particle adhesion and may slow the build-up between cleanings.
Where mains water is hard, deionised rinse water prevents mineral scale from drying on the glass.

The annual model has limits of its own, since a constant performance ratio hides the seasonal and hourly behaviour of these losses.
It also omits long-term degradation and any curtailment imposed by the network.
Validation would require at least a full year of inverter energy records together with in-plane irradiance from a sensor beside the array.
Comparing monthly performance ratios derived from those records with the assumed value would show where the simplification breaks down.
Module temperature records would help separate thermal effects from other causes of deviation.
An hourly model would be needed to validate estimates of self-consumption and inverter clipping.
"""),
        section("Challenges & Solutions", "Grid Integration and Reliability Issues",
                "Pair voltage rise, midday surplus, equipment faults and weather variability with engineering solutions.", """
Voltage rise on the local feeder can occur when many rooftop systems export at the same time.
Reverse power flow through the feeder impedance lifts the voltage at customer premises above that at the transformer.
Inverters may then trip on overvoltage, forfeiting generation during the sunniest hours.
Reactive power absorption by the inverter, often configured as a volt-var response, counteracts the rise.
Utilities can complement this by adjusting transformer taps or reinforcing heavily loaded feeder sections.
Export limiting at the inverter is a further option where the utility caps reverse flow.
Volt-watt control trims active power gradually above a set voltage, avoiding abrupt overvoltage trips.
Splitting single-phase inverters across the three phases of a feeder limits unbalance between phases.

A surplus at midday combined with ramping demand in the evening complicates system operation.
Conventional generators must reduce output while solar production peaks and then pick up load quickly as the sun sets.
Time-of-use tariffs encourage consumers to move flexible demand into the surplus period.
Battery storage, at household or network scale, can shift part of the midday excess into the evening.
Active power curtailment remains a last resort, and it reduces delivered energy below what an unconstrained estimate predicts.
Geographic dispersion of arrays smooths short fluctuations caused by clouds passing over individual roofs.
Improved forecasting of solar output helps system operators commit reserves ahead of the evening ramp.
Orienting part of an array westward shifts output toward the late afternoon and softens the evening ramp.

Equipment faults threaten both yield and the integrity of the installation.
Direct current arcs at damaged connectors are difficult to interrupt because the current has no natural zero crossing.
Arc-fault detection in the inverter, matched connector pairs and careful crimping reduce that risk.
Inverters generally have a shorter service life than modules, so planning for a replacement during the life of the array is prudent.
Surge protection on both sides of the inverter guards against lightning-induced transients.
Insulation monitoring in the inverter detects earth faults caused by moisture ingress or damaged cable sheaths.
Keeping connectors off the roof surface and out of standing water prolongs their life.
Thermal imaging during periodic inspections reveals hot cells and failing connections before they worsen.

Interannual weather variability makes the output of any single year uncertain.
A cloudy or unusually hazy year can pull production noticeably below the long-term expectation.
Designers derive a conservative exceedance case from the mean and standard deviation of a multi-year irradiation series.
Correcting operational comparisons for the irradiance actually received separates poor weather from poor equipment.
Longer satellite series capture more of the spread between years than a short campaign with a ground sensor.
Site adaptation regresses a short ground record against concurrent satellite values to correct bias in the long series.
Averaging over a multi-year settlement or loan period narrows the relative uncertainty of cumulative output.
Heavier aerosol loading in dry years attenuates the direct beam and should be reflected in the chosen weather series.
"""),
        section("Conclusion", "Conclusion",
                "Synthesize the yield findings, their sensitivity and the practical outlook.", """
This case study set out to estimate the yearly electrical output of a grid-connected rooftop photovoltaic array and to show how that output is built up.
The chain from rated capacity and peak sun hours to reference yield, delivered energy and capacity factor met that aim.
The illustrative installation converts most of its reference potential into usable electricity, and the forfeited share bounds what better hardware or upkeep could recover.
Its capacity factor nonetheless remains low relative to dispatchable plant, chiefly because strong sunlight is confined to part of each day.
Since rated capacity cancels out of that factor, enlarging the array scales energy and leaves utilisation unchanged.
Capacity credit, the contribution of a plant to meeting peak demand, is a separate quantity that depends on when the system peak occurs.
A designer can invert the same chain to obtain the rating required for a target annual output.

The sensitivity assessment found that delivered energy follows insolation and performance ratio in equal proportion.
Equal weight in the formula does not imply equal control in practice.
Once the building and the array orientation are settled, the solar resource is largely given, and better data mainly narrow the uncertainty.
System performance responds to design and care, although the recoverable margin shrinks as the ratio approaches unity.
Spending on resource assessment and spending on upkeep therefore buy different things, namely confidence in the forecast and preservation of output.
Prioritising between them in practice requires weighting each coefficient by the plausible spread of its input.
Where interannual weather swings exceed the attainable gain in performance, resource uncertainty dominates the risk to yearly output.

The practical worth of the generated energy depends on matters that the annual total leaves open.
Self-consumption, feeder hosting capacity and tariff structure determine how much of the output benefits the owner and the network.
Bypass diodes and separate tracker inputs for shading, rear ventilation for heat and condition-based cleaning for dust protect the assumed performance ratio.
Volt-var response and phase balancing address the voltage rise that concentrated export can cause on a feeder.
The annual figure is consequently suited to feasibility screening and to setting an expectation for later monitoring.
Omitting degradation and curtailment makes the estimate representative of an early operating year on an unconstrained feeder.

Extending the work would involve replacing the illustrative inputs with documented data for a real roof.
An hourly simulation driven by local weather and load records would resolve self-consumption, clipping and export.
Sweeping the inverter loading ratio through that simulation would locate the point where clipped energy outweighs savings on inverter cost.
Applying an annual degradation rate to successive years would give lifetime energy for a discounted cost evaluation.
A temperature-corrected performance ratio would remove seasonal bias when short commissioning records are judged.
Regressing that corrected ratio over several years would reveal the actual pace of ageing at the site.
A load flow model of the feeder would establish how much export the local network can host.
"""),
    ],
)

_S = SPEC["sections"]
_S[3]["table"] = table("Baseline Conditions of the Rooftop Case",
                       "Item|Baseline treatment|Operational boundary",
                       "Array capacity|Fixed direct current nameplate rating|Single orientation and tilt",
                       "Solar resource|Constant annual in-plane insolation|One representative year",
                       "System performance|Constant aggregate performance ratio|No degradation or curtailment")
_S[8]["figure"] = flow(["Declare inputs", "Reference yield", "Delivered energy", "Capacity factor"],
                       "The calculation proceeds from declared inputs to the capacity factor.")
_S[11]["figure"] = compare("Higher insolation",
                           ["Proportional gain", "Set by site and weather", "Little owner control"],
                           "Higher performance",
                           ["Proportional gain", "Set by design and upkeep", "Some owner control"],
                           "Two routes to higher delivered energy offer different degrees of control.")
_S[13]["table"] = table("Rooftop Yield Challenges and Mitigations",
                        "Challenge|Effect on yield|Mitigation",
                        "Partial shading|Current limited in a series string|Shade survey and module-level optimisers",
                        "Cell heating|Lower module voltage and power|Rear ventilation gap and low-coefficient modules",
                        "Soiling|Less light reaches the cells|Cleaning scheduled by observed output drop")
