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
A clear method also helps students connect device physics with the planning of supply.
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
Even so, the short chain gives owners and students a dependable starting point for judging whether a roof merits closer engineering attention.
""",
    sections=[
        section("Introduction", "Introduction",
                "Define rooftop photovoltaic energy yield and motivate its estimation.", """
The energy yield of a photovoltaic system is the electrical energy it supplies over a stated period, usually a year, expressed in kilowatt hours.
Nameplate capacity describes instantaneous power under laboratory conditions, whereas yield reflects how that capacity performs through changing daylight.
Electricity bills, export credits and displaced fuel consumption depend on energy, so yield is the quantity that matters to an owner.

Rooftop installations place modules on the unused upper surface of houses, schools, offices and workshops.
A grid-connected arrangement ties the array to the utility network through an inverter and normally operates without batteries.
The building draws on solar power first when it is available, imports any shortfall and may export any surplus.
Removing storage from the design lowers the initial outlay and avoids periodic battery replacement.
The utility network effectively acts as a buffer that absorbs the mismatch between generation and use.

Estimating yield before construction is a routine task in electrical engineering.
An inflated estimate disappoints the buyer and lengthens the time needed to recover the investment.
A pessimistic estimate can lead a household to reject a worthwhile project or to choose an array that is too small.
Lenders and utilities also rely on such estimates when they appraise loans and connection requests.

This case study works through the estimate for one hypothetical small installation using a short chain of standard relations.
The chain is simple enough to check by hand, which makes the role of each input visible.
Distributed generation of this kind supports SDG 9 by adding clean, modular capacity to existing electrical infrastructure.
Later sections consider how the result can be used and where the simplified treatment departs from field behaviour.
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
The conversion stage is where direct current from the modules becomes compatible with ordinary appliances.

Vehicles parked at offices and civic buildings often stand idle during the hours of strongest sunlight.
A charger that modulates its current to follow surplus generation can absorb much of the midday peak.
Smart charging controls read the power flow at the service entrance and adjust the charging rate accordingly.
Workplace charging therefore complements rooftop generation in a way that overnight home charging does not.
Electric water heaters and chillers with thermal storage offer similar flexibility in buildings without vehicle fleets.
The timing of flexible loads shapes how much solar energy stays on the premises.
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
Combining sources brings extra equipment and control needs, so the gain has to be weighed against added cost.
Judging that value requires an estimate of the output of the solar component on its own.
A site-specific yield estimate is thus a building block for wider planning comparisons.

Urban rooftops offer generation close to demand in dense districts where open land is scarce.
At high latitudes the sun stays low in winter, and the gap between summer and winter output is large.
Steeper tilts favour winter collection, while shallower tilts suit summer and reduce mutual shading between rows.
Snow cover and short days shift most of the annual production of northern arrays into the warmer months.
Reflected light from snow on the ground can contribute a little to the irradiance on steeply tilted modules.
Flat roofs on apartment blocks and warehouses allow the designer to choose orientation freely.
Climate-specific resource data remain essential when a yield method is carried from one region to another.

Insolation is the solar energy received per unit area over a period, and it varies widely with latitude, cloud cover and atmospheric clarity.
Peak sun hours express the same quantity as the number of hours of standard irradiance that would deliver equal energy.
Standard test conditions define that irradiance together with a fixed cell temperature and a reference spectrum.
Manufacturers rate module capacity under those conditions, which lets the product of rating and peak sun hours represent an idealised yield.
Satellite-derived weather records and ground pyranometers are the usual sources of long-term insolation data.
The irradiance in the plane of the modules depends on their tilt and orientation as well as on climate.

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
Keeping power in kW and time in h gives energy directly in kWh without conversion factors.

The chosen insolation represents a sunny location with a fairly even spread of sunshine across the seasons.
The chosen performance ratio is typical of a competently built grid-connected system with moderate thermal and electrical losses.
Together these choices place the case in a realistic middle range for preliminary design.
Neither input is tied to a named city, which keeps the example generic.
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
The temperature coefficient on a module datasheet quantifies this dependence for a given product.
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
Uneven ageing across an array gradually widens the mismatch present at installation.
Potential-induced degradation, driven by high voltage between cells and frame, is another mechanism that can sap string output.

Conversion and availability losses complete the budget.
Switching and conduction in the inverter semiconductors, together with losses in its magnetic components, consume a small fraction of throughput.
When array output exceeds the inverter rating, the controller moves off the maximum power point and clips the excess.
Outages for maintenance, grid faults or inverter trips remove production entirely for their duration.
Inverter efficiency changes with loading and input voltage, so a single weighted efficiency is often quoted for comparisons.
Standby consumption of the inverter at night is a minor but persistent drain.
The single performance ratio used here folds these separate mechanisms into one annual multiplier.
"""),
        section("Objective", "Aims of the Yield Estimate",
                "State the aims of computing reference yield, delivered energy and capacity factor.", """
The primary aim of this case study is to estimate the electrical energy that the illustrative rooftop array delivers to the building and the grid over one year.
The estimate is intended to be reproducible from a handful of declared inputs.
Each intermediate quantity is to be stated openly, so that a reader can see where energy is lost between sunlight and usable supply.
The result should serve as a first screening figure of the kind prepared before detailed design begins.
At that stage an owner usually knows the available roof area and little else about the prospective system.
A quick estimate at this point helps frame the conversation with prospective installers.

A supporting aim is to establish the reference yield that the same array would produce without losses.
Separating this ideal figure from the delivered figure keeps the influence of the solar resource distinct from the quality of the installation.
The difference between the two quantities is meant to indicate the annual energy forfeited inside the system.
That forfeited amount sets an upper bound on what improved equipment or upkeep could recover.
Expressing losses in energy terms is also intended to make them tangible to readers unfamiliar with ratios.
The reference figure is also meant to give a consistent benchmark if the loss assumptions are revised later.

The estimate also aims to express utilisation through the annual capacity factor.
Owners sometimes expect an array to produce its rated power for most of the day, and the capacity factor offers a corrective view.
Normalising by rating is intended to let the small rooftop case be compared with plants of other sizes and technologies.
The comparison should be framed carefully, since a solar plant and a dispatchable generator serve different roles.
The utilisation figure is sought as an aid to interpretation alongside the absolute energy value.
Both values together describe the scale of production and the intensity with which the hardware is used.

Finally, the calculation aims to remain dimensionally consistent from input to output.
Each step is to carry its units, and the closing ratio is to come out without units as its definition requires.
Internal consistency checks are sought so that an arithmetic slip would be exposed.
The same structure should accept revised inputs for another roof without alteration of the procedure.
A transparent hand calculation can also act as a sanity check on output from commercial design software.
Students following the procedure should be able to trace each output back to the inputs that produced it.
Clarity of presentation is treated as part of the objective, alongside numerical correctness.
"""),
        section("Objective", "Aims of the Sensitivity Assessment",
                "State the aims of testing how delivered energy responds to insolation and performance ratio.", """
The aim of the sensitivity assessment is to determine how strongly the delivered annual energy responds to a modest rise in each of two uncertain inputs.
Annual peak sun hours and the performance ratio are selected because both vary in practice and neither is known exactly at the planning stage.
Rated capacity is left fixed, as it is a design choice that the owner settles at purchase.
The hours in a year are a calendar constant and are likewise held fixed.
Varying capacity would merely rescale the output and reveal nothing about uncertainty in operating conditions.

The values assigned to these inputs are illustrative educational assumptions chosen for this exercise.
No site records, equipment datasheets or client specifications were supplied for the case.
The inputs should therefore be read as representative magnitudes for a sunny site and a sound installation.
Substituting documented local values would turn the same procedure into a site-specific estimate.
One purpose of perturbing insolation is to represent uncertainty in the solar resource.
Weather differs from year to year, and a long-term average conceals brighter and duller years.
Resource databases can also disagree for the same location because of differences in their underlying models.
The assessment seeks to show how an error of that kind in the resource figure carries through to the energy estimate.
Knowing that carry-over helps decide how much effort to spend on obtaining better weather data.

A parallel purpose of perturbing the performance ratio is to represent choices within the designer's control.
Cable sizing, inverter selection, mounting clearance and cleaning frequency each shift the ratio to some degree.
The assessment is meant to place an improvement in system quality on the same footing as a change in sunshine.
Comparing equal fractional changes is intended to reveal whether either input dominates in this model.
The comparison is framed in relative terms so that it does not hinge on the size of the array.
The outcome should help an owner judge the worth of maintenance that preserves performance.
Equal treatment of the two inputs avoids prejudging which one deserves closer scrutiny.

The assessment further aims to state the limits within which its conclusions apply.
Each input is to be varied alone while the other stays at its baseline value.
The perturbation is kept small so that the comparison describes behaviour near the chosen operating point.
Interactions between the inputs, such as hotter cells in sunnier years, are acknowledged as lying beyond this test.
The intended outcome is a ranking of influences that a planner can interpret quickly.
The findings are to be read as indicative for the illustrative case and not as a forecast for a particular installation.
A broader uncertainty analysis could later build on the same input structure.
The direction and size of each response are to be reported in a form that non-specialists can follow.
"""),
        section("Scope", "Technical Boundaries of the Model",
                "Define the physical and temporal boundaries of the annual energy model.", """
The technical scope extends from the sunlight incident on the plane of the modules to the alternating current delivered by the inverter.
Insolation is taken as already transposed to that plane, so no separate geometric conversion from horizontal irradiance is performed.
The array is treated as a single uniform generator with one orientation and one tilt.
Roofs with modules on several faces would need a separate resource figure for each face.
Bifacial gain from light reaching the rear of the modules is not considered, as the array is assumed monofacial.
Reflection from neighbouring walls or glazing is likewise ignored.
The model treats diffuse and direct sunlight alike once both are included in the in-plane total.

The time horizon is one representative year evaluated as a single total.
Hourly, daily and monthly profiles are not resolved, and seasonal swings are absorbed into the annual sum.
The model consequently gives no information about the peak power reached at noon or the output on a cloudy week.
Questions about the coincidence of generation with demand fall outside what an annual total can answer.
Passing clouds that cause rapid fluctuations in output are invisible at this resolution.
Multi-year totals would require repeating the calculation with inputs suited to each year.
Leap years are disregarded, and the standard length of a non-leap year is used throughout.
Day-to-day operating decisions, such as when to run an appliance, need finer data than this scope provides.

Operating conditions are idealised in two respects that bound the result.
Module output is assumed stable over the period, with no gradual ageing of cells or encapsulant.
The grid is assumed to accept whatever the inverter produces, with no export limit or curtailment instruction from the utility.
Both assumptions favour a slightly generous estimate compared with a plant that ages or faces export restrictions.
Equipment availability is implicitly contained in the aggregate loss factor and receives no separate treatment.
Grid outages, during which a grid-following inverter stops producing, are not modelled explicitly.
The inverter is assumed large enough that clipping of peak output is negligible or already covered by the loss factor.

Several engineering tasks that accompany a real installation lie beyond the boundary.
String sizing, which checks that cold-weather voltage stays below the inverter limit, is not undertaken.
Protection coordination, earthing design and the structural check of roof members under wind load are also excluded.
Power quality effects such as harmonic injection and phase imbalance on the local feeder are left aside.
These tasks would follow once the preliminary energy estimate justified proceeding.
Selection of specific commercial modules and inverters is left to that later design stage.
Roof waterproofing, fire service access paths and permitting procedures belong to detailed project development.
The embodied energy of manufacturing the equipment is not netted against the output.
"""),
        section("Scope", "Analytical Coverage and Exclusions",
                "Set out the stages covered by the calculation and the economic and environmental questions excluded.", """
The analytical coverage follows the four stages shown in Figure 2, from declared inputs to a utilisation ratio.
Each stage uses the output of the one before, which keeps the chain closed and easy to audit.
The substitutions and arithmetic of the chain are carried out in the methodology, where the values appear in sequence.
Within the scope, the checks are confined to unit agreement and to verifying that each derived ratio is physically admissible.
No attempt is made to fit the model to operating data or to tune its inputs after the fact.

Economic evaluation is excluded from the calculation.
Capital cost, tariffs, export compensation, discount rates and payback periods would each require further assumptions about a particular market.
The delivered energy is nevertheless the principal physical input to any later financial appraisal.
Leaving money out keeps the result applicable across tariff regimes.
Taxes, subsidies and financing terms vary by jurisdiction and would otherwise obscure the engineering content.
A reader interested in revenue can apply a local tariff to the delivered energy afterwards.

Environmental accounting is also outside the boundary.
Avoided emissions depend on which generators are displaced on the grid at the hour of production, and embodied emissions depend on the supply chain of the modules.
Neither effect is quantified, although both could be attached to the energy figure in an extension.
Land use and end-of-life recycling of modules are similarly not assessed.
Questions of visual impact and neighbourhood acceptance are outside an energy balance of this kind.

The choice of technology is fixed in advance and is not itself under examination.
Alternative cell types, tracking mounts, bifacial modules and battery storage are not compared.
The sensitivity test covers two inputs varied one at a time and does not amount to a probabilistic risk analysis.
Results apply to the illustrative configuration and indicate tendencies for similar systems.
Larger commercial rooftops obey the same relations, though their loss budgets and connection rules differ.
"""),
        section("Methodology", "Annual Energy Balance Procedure",
                "Introduce the sequence of the verified annual yield calculation.", """
The procedure evaluates the annual energy balance in a fixed order, beginning with the ideal output of the array.
Combining the nameplate rating with the yearly solar resource gives the ceiling against which real operation is judged.
Applying the aggregate loss factor next converts that ceiling into an expected supply of usable electricity.
The values used throughout are the illustrative ones declared for the hypothetical installation.
No correction for a particular month or season enters at any stage.

The final step relates the expected supply to what the same hardware would generate if held at its rating without pause.
This ordering mirrors the path that energy takes through the plant and keeps each intermediate value open to inspection.
Each quantity carries a distinct symbol, so the link between successive lines of working remains unambiguous.
The resulting utilisation ratio summarises the whole chain in one dimensionless number.

A one-at-a-time perturbation then repeats the balance with a single input raised.
Reporting the response beside the baseline makes the influence of resource and system quality directly comparable.
The perturbed outcomes describe local behaviour around the baseline and are read with that restriction in mind.
The worked lines that accompany this outline list each input and derived quantity with its unit.
"""),
        section("Methodology", "Input Selection and Consistency Checks",
                "Explain how inputs are chosen and how the computed chain is checked for consistency.", """
Input selection starts with the rated capacity, taken as the sum of the nameplate ratings of the modules in the array.
Using the direct current rating is the convention behind the performance ratio, and mixing it with the inverter's alternating current rating would distort the result.
Peak sun hours are obtained in practice by dividing the annual in-plane irradiation in kilowatt hours per square metre by the standard irradiance.
The quotient has units of hours, which is why it can multiply a power rating directly.
For a real site the irradiation would come from a multi-year average so that one unusual year does not bias the estimate.
Where several databases are available, comparing their annual totals gives a rough sense of resource uncertainty.

The performance ratio for a planned system is normally assembled from a loss budget or borrowed from comparable operating plants.
Individual loss fractions are combined multiplicatively, since each mechanism acts on the energy left by the previous one.
Simply adding the fractions tends to overstate the total loss.
In this exercise the ratio enters as one declared value that stands for the outcome of such a budget.
A designer refining the estimate would replace that value with itemised factors for the chosen equipment.
Dimensional checks accompany each step of the chain.
Multiplying kilowatts by hours yields kilowatt hours, and scaling by a dimensionless ratio leaves that unit unchanged.
In the capacity factor, kilowatt hours in the numerator cancel those in the denominator.
A leftover unit at that point would signal an inverted or incomplete expression.
Unit tracking is a cheap safeguard against confusing power with energy, a frequent error in yield estimates.

Plausibility checks test the structure of the results.
Delivered energy must be smaller than the reference yield whenever the performance ratio is below one.
Substituting the earlier expressions into the capacity factor shows that rated capacity cancels, leaving the product of peak sun hours and performance ratio divided by the hours in the year.
Recomputing the factor by that shorter route provides an independent confirmation of the arithmetic.
The factor must also stay below the fraction of the year represented by the peak sun hours.

The perturbation procedure changes one input by a fixed fraction, recomputes delivered energy and compares it with the baseline.
Expressing the response as a fractional change allows inputs with different units to be ranked.
Holding the remaining inputs constant isolates the contribution of the one under test.
The same routine could be applied to any other multiplier that a more detailed model might introduce.
Recording the baseline alongside each perturbed value keeps the comparison auditable.
The approach assumes that the inputs are independent over the narrow range examined.
Joint variation of both inputs would combine their effects multiplicatively in this model.
"""),
        section("Results & Benefits", "Yield Outcome and Owner Benefits",
                "Report the delivered energy and its sensitivity, then explain benefits to the building owner.", """
The illustrative array delivers four fifths of its reference yield, and the remaining fifth is lost inside the system.
Delivered energy rises in exact proportion when either peak sun hours or the performance ratio is raised, so the two inputs have equal sensitivity near the baseline.
Figure 3 contrasts these two routes to higher output, of which system quality is the more accessible on a fixed roof.
An alternative of enlarging the array would add energy in the same proportion but would need more roof area and capital.

Lower purchases of grid electricity are the most direct benefit for the owner.
Each unit of solar energy consumed in the building replaces a unit that would otherwise be bought at the retail tariff.
Shifting water pumping, laundry or pre-cooling into daylight hours increases the share used on site.
Reduced exposure to tariff increases also makes household or business energy budgets more predictable.
Where export is compensated, surplus units earn a credit that further lowers the net bill.
Knowing the expected annual output in advance helps the owner choose an array size suited to yearly consumption.
Households with steady daytime occupancy tend to capture more of this saving directly.

An explicit loss allowance gives the owner a firmer basis for comparing quotations.
Installers who quote output close to the reference yield can be asked to justify their assumed losses.
Separating resource from performance lets the buyer see whether a higher forecast comes from better hardware or from sunnier assumptions.
The same yardstick helps when reviewing service contracts that promise a minimum level of output.
A buyer equipped with an independent estimate can negotiate from a better informed position.
Consistent accounting also simplifies the comparison of offers that bundle different module and inverter brands.

The proportional response gives owners a simple way to value upkeep.
Raising the performance ratio by a given fraction yields the same fractional gain in energy for the year.
That rule of thumb lets an owner weigh the fee for cleaning or repair against the energy likely to be regained.
Because the arithmetic is linear, the owner can apply it without specialist software.
Regular attention to the array thus translates into a predictable return in energy.
"""),
        section("Results & Benefits", "Utilisation and Wider Benefits",
                "Report the capacity factor and explain benefits for networks, buildings and plant operation.", """
The capacity factor of the illustrative array is one sixth, meaning that its annual output equals continuous operation at rated power for one sixth of the year.
The modest value stems mainly from the limited number of peak sun hours, with system losses reducing it further.
Under this model the factor does not depend on array size.

Generation near the point of use can benefit the distribution network.
Daytime solar output often coincides with commercial and cooling demand, which trims the midday load on feeders and distribution transformers.
Lighter loading reduces upstream resistive losses and can defer reinforcement where peaks occur in daylight.
The benefit is smaller on residential feeders whose peak arrives after sunset.
Aggregated across many roofs, the midday contribution can reduce the need to run costly peaking generators on hot, bright days.
Rooftop mounting makes productive use of space that is already built upon.
No additional land has to be acquired, cleared or fenced, unlike a ground-mounted plant of similar output.
Modules shade the roof surface beneath them, which can lower heat gain into the top floor during sunny hours.
Existing buildings can host generation without changing their primary function.
Modular construction allows capacity to be added in small increments as funds permit.

The calculated yield provides a practical baseline for monitoring plant health.
Operators can compare metered output with the expectation and investigate persistent shortfalls.
A gradual decline may point to accumulating dirt, whereas a sudden step often indicates a failed string or a tripped breaker.
Early detection saves energy that would otherwise be lost unnoticed for months.
Maintenance effort can then be directed at the faults that cost the most production.
Comparing the achieved performance ratio across successive periods shows whether upkeep is sustaining the plant.
Owners who track output through a monitoring portal can raise warranty claims with supporting evidence.
Shared performance data from many small systems help installers refine their loss assumptions for future designs.

For the wider energy system, rooftop solar adds supply without fuel consumption or emissions during operation.
Many small generators spread across a service area reduce dependence on any single plant.
Short installation times allow new capacity to come online quickly compared with large central stations.
Local generation also retains a greater part of energy spending within the community through installation and service work.
Training of local electricians in photovoltaic work builds skills that support further adoption of clean technology.
Displacing fossil generation during sunny hours can also cut local air pollutants near cities served by such plants.
Predictable annual production from many rooftops helps planners estimate how much fuel conventional stations will need.
Community schemes that share one large roof extend these advantages to residents of apartment buildings.
"""),
        section("Challenges & Solutions", "Field Losses and Their Mitigation",
                "Pair shading, heating and soiling challenges with remedies and state the limits of the model.", """
Partial shading is a frequent challenge on crowded roofs, where tanks, antennas and neighbouring structures obstruct the sun.
Because cells in a string carry the same current, one shaded module can depress the output of the whole string.
A shade survey before installation helps position modules away from obstructions.
Bypass diodes, module-level power optimisers and separate inverter inputs for differently oriented strings limit the spread of the loss.
Trimming vegetation and relocating small obstructions such as antennas are inexpensive first steps.
Grouping modules that share a shading pattern on one tracker input keeps their operating points aligned.
The table on this page pairs shading and two related difficulties with their remedies.

Elevated cell temperature steadily erodes output in hot weather.
Leaving an air gap between modules and roof allows natural convection to carry heat away from the rear surface.
Selecting modules with a lower temperature coefficient reduces the penalty where ventilation is restricted.
Light-coloured roofing beneath the array can also moderate the surrounding temperature.
Mounting the inverter itself in shade keeps it from reducing output to protect its electronics.
Open-rack mounting on flat roofs generally runs cooler than flush mounting on pitched roofs.
Choosing a module technology suited to the climate addresses heat loss at the design stage.

Soiling presents a challenge that depends heavily on local conditions such as nearby roads, construction or farmland.
A cleaning schedule based on the observed drop in output avoids both neglected dirt and needless washing.
A modest tilt helps rainwater run off and carry loose dust with it.
Soft brushes and clean water protect the anti-reflective coating on the glass.
Cleaning in the cool of early morning avoids thermal shock to hot glass.
In dusty regions, anti-soiling coatings may slow the build-up between cleanings.
Water availability on site should be considered when the cleaning plan is drawn up.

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
Coordinated control across many inverters spreads the burden of voltage support more evenly.
Splitting single-phase inverters across the three phases of a feeder limits unbalance between phases.

A surplus at midday combined with ramping demand in the evening complicates system operation.
Conventional generators must reduce output while solar production peaks and then pick up load quickly as the sun sets.
Time-of-use tariffs encourage consumers to move flexible demand into the surplus period.
Battery storage, at household or network scale, can shift part of the midday excess into the evening.
Active power curtailment remains a last resort, and it reduces delivered energy below what an unconstrained estimate predicts.
Geographic dispersion of arrays smooths short fluctuations caused by clouds passing over individual roofs.
Improved forecasting of solar output helps system operators commit reserves ahead of the evening ramp.
Demand response programmes can pay consumers to increase consumption when surplus generation is available.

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
Prudent planning examines a conservative resource case alongside the average one.
Correcting operational comparisons for the irradiance actually received separates poor weather from poor equipment.
Regular inspection of mounting clamps and cable insulation helps the array keep its performance through such varying conditions.
Maintaining a log of weather events and repairs makes later diagnosis of underperformance quicker.
Prudent financial reserves help owners absorb an occasional weak year.
Using several independent weather datasets reduces the chance of relying on one biased resource estimate.
"""),
        section("Conclusion", "Conclusion",
                "Synthesize the yield findings, their sensitivity and the practical outlook.", """
This case study set out to estimate the yearly electrical output of a grid-connected rooftop photovoltaic array and to show how that output is built up.
The chain from rated capacity and peak sun hours to reference yield, delivered energy and capacity factor met that aim with a small set of transparent relations.
Keeping the lossless reference separate showed how much of the available potential survives the passage through real hardware.
The dimensional and algebraic checks confirmed that the steps agree with one another.
The illustrative installation converts most of its reference potential into usable electricity.
Its capacity factor nonetheless remains low relative to dispatchable plant, chiefly because strong sunlight is confined to part of each day.
That contrast is a reminder that nameplate ratings of solar and conventional generators describe quite different annual contributions.
Judging a rooftop proposal by its expected energy gives a fairer picture than judging it by its rating.
Utilities comparing resource options apply the same reasoning when they plan how much firm capacity must back up solar additions.

The sensitivity assessment found that delivered energy follows insolation and performance ratio in equal proportion.
Equal weight in the formula does not imply equal control in practice.
Once the building and the array orientation are settled, the solar resource is largely given, and better data mainly narrow the uncertainty.
System performance, by contrast, responds to design and care through ventilation, shading avoidance, sound wiring and sensible cleaning.
Spending on resource assessment and spending on upkeep therefore buy different things, namely confidence in the forecast and preservation of output.
A balanced project budget gives some attention to each.

The practical worth of the generated energy depends on matters that the annual total leaves open.
Self-consumption, feeder hosting capacity and tariff structure determine how much of the output benefits the owner and the network.
The remedies discussed for shading, heat, dust, voltage rise and faults indicate how an installation can stay close to its expected performance.
An estimate of this type is most useful as an early filter and as a reference for later monitoring.
Clear communication of these boundaries helps prevent a screening figure from being mistaken for a firm commitment.
Owners who understand the assumptions are better placed to interpret a year that turns out above or below expectation.

Extending the work would involve replacing the illustrative inputs with documented data for a real roof.
An hourly simulation driven by local weather and load records would resolve self-consumption, clipping and export.
Adding a degradation rate and an economic evaluation would carry the analysis from a single year to the life of the plant.
Metered performance from comparable nearby systems would offer the strongest test of the assumed losses.
Periodic recalculation of the performance ratio over several years would reveal the actual pace of ageing at the site.
Such follow-up would also show which of the remedies discussed deliver the largest gains in local conditions.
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
