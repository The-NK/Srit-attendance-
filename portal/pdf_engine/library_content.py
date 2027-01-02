"""A self-contained trigonometry example with cited educational material."""
def h(s):return ('h',s)
def p(s):return ('p',s)
def eq(s):return ('eq',s)
def fig(kind,cap):return ('fig',kind,cap)
def tab(data,widths):
    names={'Quantity':'Inputs and results for the tower and signal models',
           'Function':'Ratios and reciprocals in a 3–4–5 triangle',
           'Given':'Selecting a trigonometric relationship from the measurements',
           'Included in model':'Scope boundaries of the illustrative survey model',
           'Angle':'Tower rise and total height across elevation angles',
           'Challenge':'Field survey challenges and practical remedies',
           'Output':'Summary of illustrative height estimates'}
    if data[0]==['Quantity','Value','Meaning']:
        names['Quantity']='Tower survey inputs'
    return ('table',data,widths,names.get(data[0][0],' / '.join(data[0])))
base='https://openstax.org/books/precalculus-2e/pages/'
refs=[
('OpenStax, Precalculus 2e, §5.4. Right Triangle Trigonometry.',base+'5-4-right-triangle-trigonometry'),
('OpenStax, Precalculus 2e, §5.2. Unit Circle, Sine and Cosine Functions.',base+'5-2-unit-circle-sine-and-cosine-functions'),
('OpenStax, Precalculus 2e, §6.1. Graphs of the Sine and Cosine Functions.',base+'6-1-graphs-of-the-sine-and-cosine-functions'),
('OpenStax, Precalculus 2e, §5.1. Angles.',base+'5-1-angles'),
('United Nations. Sustainable Development Goal 9, target 9.1.','https://sdgs.un.org/goals/goal9')]
abstract=[
p('How tall is a tower that cannot be climbed, and how much confidence should we place in the answer? This project uses a right triangle to convert two accessible quantities, a horizontal distance and an angle of elevation, into an estimate of vertical height.'),
p('In the worked example, an observer stands 50 m from a tower and sights its top at 30°. The tangent ratio gives a rise of 28.87 m above the horizontal line through the observer. For an instrument 1.50 m above level ground, the estimated total height becomes 30.37 m.'),
p('The analysis varies the angle from 29° to 31° while keeping the distance fixed. A change of just half a degree near 30° shifts the result by about 0.58 m. This makes the choice of reference level and the precision of the angle as important as the calculation itself.'),
p('A second example uses the unit circle to connect the geometry of a rotating point to the voltage of an ideal sinusoidal signal. The same sine and cosine functions that describe a position also predict a value at a particular instant.'),
p('All numerical inputs are illustrative. The report separates assumptions, mathematical consequences and practical limitations so that each result can be checked without treating a calculation as a field observation.'),
tab([['Quantity','Illustrative input','Calculated result'],['Tower rise','50 m at 30°','28.87 m'],['Height from ground','Instrument at 1.50 m','30.37 m'],['Signal period','Frequency of 50 Hz','20 ms']],[.31,.36,.33])]
a=[
h('1.1 Overview'),
p('A surveyor can stand on level ground and measure the distance to the base of a tower. Measuring the height directly is harder. Trigonometry connects the two lengths through the angle between a horizontal line and the line of sight to the top.'),
h('1.2 Right triangles and ratios'),
p('Choose an acute angle in a right triangle. The side across from it is the opposite side. The shorter side that touches the angle is the adjacent side. The side across from the right angle is the hypotenuse, which is always the longest side. [1]'),
fig('triangle','The 30° angle fixes which sides are called opposite and adjacent.'),
p('Doubling every side leaves the angles unchanged. Both the numerator and the denominator of each ratio double, so their quotient stays constant. This is why the angle alone determines the ratio, even if the size of the triangle is unknown.'),
eq('sin θ = opposite / hypotenuse   •   cos θ = adjacent / hypotenuse'),
p('Dividing sine by cosine cancels the common hypotenuse. The resulting ratio, tan θ, compares vertical rise directly with horizontal distance.')]
b=[
h('1.3 Six trigonometric functions'),
p('The three primary ratios and their reciprocals describe the same triangle. For a quick numerical check, consider a triangle with sides 3, 4 and 5. Take the side of length 3 to be opposite the angle of interest.'),
tab([['Function','Ratio of sides','Value'],['Sine','Opposite / hypotenuse','3 / 5'],['Cosine','Adjacent / hypotenuse','4 / 5'],['Tangent','Opposite / adjacent','3 / 4'],['Cosecant','Hypotenuse / opposite','5 / 3'],['Secant','Hypotenuse / adjacent','5 / 4'],['Cotangent','Adjacent / opposite','4 / 3']],[.25,.53,.22]),
h('1.4 Applications in engineering'),
p('Surveyors use tangent when they know a horizontal baseline. If the available measurement is a sloping distance, sine gives the vertical component and cosine gives the horizontal component. Engineers also use these projections to resolve a force along perpendicular axes.'),
h('1.5 Sustainable development goals addressed'),
p('United Nations Sustainable Development Goal 9 includes resilient infrastructure under target 9.1. [5] Survey measurements help engineers check elevations and clearances during planning. This example illustrates one relevant calculation. A real infrastructure assessment would also require verified site data and engineering review.')]
cc=[
h('2.1 Literature survey'),
p('OpenStax introduces the right-triangle approach through the relationship between an acute angle and the sides of a triangle. [1] This model fits the tower problem because the ground and the vertical tower supply a right angle. It also forces a useful distinction between horizontal and sloping distances.'),
p('The unit-circle approach in the same text defines cosine and sine through coordinates. [2] It explains signs and rotations beyond a single quadrant. A triangle with positive lengths alone cannot show why the sine of 210° is negative.'),
fig('circle','The point at 60° has coordinates (0.500, 0.866), rounded to three decimals.'),
h('2.2 Need for the study'),
p('A correct formula can still produce an incorrect height if the baseline is a sloping distance, if the instrument is elevated or if an angle is entered in the wrong unit. The project therefore checks the physical meaning of each input before evaluating the expression.'),
p('The two models serve different purposes. A right triangle determines an unknown side. A point moving around the unit circle explains how a coordinate changes over time.')]
dd=[
h('2.3 Angle units and circular motion'),
p('A full turn is 360 degrees or 2π radians. A radian measures the angle that subtends an arc equal in length to the radius. This definition makes radians the natural unit when the input comes from angular speed or frequency. [4]'),
eq('Angle in radians = angle in degrees × π / 180'),
p('For example, 30° equals π/6 radians. A calculator in degree mode accepts 30 directly. Software that expects radians must receive π/6. Keeping the unit attached to the input prevents this conversion from being overlooked.'),
h('2.4 Periodic models in engineering'),
p('The sine and cosine graphs repeat after a full turn. [3] The curves have equal amplitude and period, but cosine reaches its maximum one quarter of a cycle before sine.'),
fig('wave','Sine and cosine over one revolution. The vertical axis is dimensionless.'),
p('At 0° the point is at (1, 0). At 90° it is at (0, 1). These two positions account for the first maximum of each curve and give a simple check on the orientation of the graph.')]
ee=[
h('3.1 Establishing the measurement model'),
p('Let d be the horizontal distance to the tower, θ the elevation angle and e the height of the instrument above the ground. Assume the tower is vertical and the ground at both ends is at the same elevation. The right triangle starts at the instrument, so its opposite side measures the rise above that instrument.'),
eq('Rise h = d × tan θ      •      Total height H = e + h'),
h('3.2 Choosing a method from the available data'),
p('The known length determines the ratio to use. If a rangefinder gives the direct line-of-sight length s, using it in place of d would overstate the rise. Instead calculate h = s × sin θ and recover the baseline from d = s × cos θ.'),
tab([['Given','Required','Relationship'],['Baseline d, angle θ','Rise h','h = d × tan θ'],['Sight length s, angle θ','Rise h','h = s × sin θ'],['Sight length s, angle θ','Baseline d','d = s × cos θ'],['Rise h, baseline d','Angle θ','θ = arctan(h / d)']],[.39,.29,.32]),
p('For a 50 m horizontal baseline and a 30° angle, the line of sight is 50 / cos 30° = 57.74 m. Multiplying this unrounded length by sin 30° gives the same 28.87 m rise as the tangent calculation.'),
p('This agreement checks the algebra. Both calculations still rely on the same input angle, so neither can detect a misaligned instrument.')]
ff=[
h('3.3 From rotation to a voltage signal'),
p('A point rotating at constant speed has a vertical coordinate that varies sinusoidally. Scaling that coordinate by a peak voltage A gives a simple model for a periodic signal with frequency f and time t in seconds. [2, 3]'),
eq('v(t) = A sin(2πft)      •      Period T = 1 / f'),
p('Consider an ideal signal with a peak of 10 V and a frequency of 50 Hz. One cycle takes 1/50 s, or 20 ms. At 5 ms the phase is π/2 radians and the voltage reaches its positive peak.'),
fig('period','An ideal 50 Hz sinusoid. Markers show successive quarter-cycle values.'),
h('3.4 Practical checks for a numerical model'),
p('At 0, 5, 10, 15 and 20 ms the predicted voltages are 0, 10, 0, −10 and 0 V. These values give a quick check on the time unit and on the sign of the signal. The swing between the two extreme values is 20 V.'),
h('3.5 Sampling a periodic signal'),
p('Sampling only at 20 ms intervals would return zero at every observation in this example. The signal would appear constant because every sample occurs at the same phase. A denser set of samples reveals the shape of the cycle.')]
gg=[
h('4.1 Measuring an inaccessible height'),
p('Mark the tower base and choose a position from which its top is visible. Measure the horizontal distance, level the instrument and record its height. Measure the elevation angle from the horizontal through the instrument.'),
fig('tower','The 30° sight line measures the rise above the instrument.'),
h('4.2 Worked example at 50 metres'),
p('With a baseline of 50.00 m and an elevation angle of 30°, divide the unknown vertical rise by the baseline to get tan 30°. Solving for the rise gives the following result.'),
eq('h = 50 × tan 30° = 50 / √3 = 28.8675… m'),
p('This gives a rise of 28.87 m. If the sight line starts at ground level, that is also the height of the tower. If the instrument is 1.50 m above the same ground level, add this offset once.'),
eq('H = 1.50 m + 28.8675… m = 30.37 m (rounded)'),
p('The rise is less than the baseline, as expected for an elevation below 45°. A result greater than 50 m would require checking the ratio, the angle unit or the measured distance.')]
hh=[
h('4.3 Sensitivity to measurement error'),
p('Keep the baseline at 50 m and vary only the elevation angle. The figure compares five estimates of the rise above the instrument. The vertical axis begins at 27 m to show small changes clearly.'),
fig('sensitivity','Estimated vertical rise when the measured angle varies by up to one degree.'),
p('At 29.5° the rise is 28.29 m and at 30.5° it is 29.45 m. Relative to 28.87 m, this is a change of approximately 0.58 m in either direction. The range shows how the calculation responds to changes in the inputs.'),
p('By comparison, increasing the baseline by 0.10 m while keeping the angle at 30° increases the estimate by 0.10 × tan 30°, or about 0.058 m. In this example the specified angular change has around ten times the effect of the specified distance change.'),
h('4.4 Advantages and limitations'),
p('The model needs only a baseline and an angle to estimate a rise. The calculation is easy to repeat from another position. A second setup can help identify a poor reading or an incorrect baseline.'),
p('The simple formula assumes a common ground level. If the tower base is higher than the observer’s ground, subtract that elevation difference from the computed height. A leaning tower also changes the effective horizontal distance to its top.')]
end=[
p('The tower example gives two distinct results. The vertical rise from the instrument is 28.87 m. The total height is 30.37 m when the instrument stands 1.50 m above level ground. Both answers follow from the same triangle, but they refer to different starting levels.'),
p('The sensitivity calculation shows why recording the angle carefully matters. A half-degree change shifts the result by about 0.58 m. Reporting the calculated value to two decimal places does not mean the measurement is accurate to a centimetre.'),
p('The signal example extends the same geometry to periodic motion. A rotating point yields a 20 ms cycle at 50 Hz. In both applications, a sketch, explicit units and an independent check of physical meaning make a numerical result easier to evaluate.'),
p('A useful field check is to mark the tower base and the point directly below the instrument. A tape laid on a slope overstates the horizontal leg. If the two ground points differ in elevation, the observer must also transfer the instrument height to the tower datum before adding the rise.'),
p('For a signal trace, record the sampling interval and the time origin. A sequence measured once per period could show the same value at every observation and conceal the oscillation. A second trace at a shorter interval can expose this ambiguity. A paper sketch of expected zero crossings gives a separate check on the time base and the polarity of the probe.'),
h('References')]+[('ref',f'[{i}]',*r) for i,r in enumerate(refs,1)]
# Worked extensions for the longer layouts. tests/test_v15_sample_fill.py recomputes their numbers.
more={
'inverse':'Each inverse function recovers the same angle of the 3–4–5 triangle: arcsin(3/5), arccos(4/5) and arctan(3/4) all give 36.87°. The other acute angle is its complement, 53.13°, and the sine of one angle equals the cosine of the other.',
'force':'As a worked projection, a 200 N pull on a cable inclined at 30° to the ground has a horizontal component of 200 × cos 30° = 173.2 N and a vertical component of 200 × sin 30° = 100.0 N. Recombining them with the Pythagorean theorem returns the original 200 N.',
'quadrant':'The sign at 210° follows from the reference angle of 30°. The point lies in the third quadrant at (cos 210°, sin 210°) = (−0.866, −0.500). Both coordinates are negative, so their ratio, the tangent, is positive and equals tan 30°.',
'slope':'Consider a 50.00 m tape laid along a 5° incline. Its horizontal projection is 50 × cos 5° = 49.81 m and its ends differ in height by 50 × sin 5° = 4.36 m. Treating the tape length as the baseline at a 30° sight angle would overstate the rise by 0.11 m.',
'derivative':'To quantify that change, differentiate h = d × tan θ to get dh/dθ = d / cos² θ, with θ in radians. At 50 m and 30° this is 66.67 m per radian, so half a degree, or 0.00873 rad, shifts the rise by 0.582 m.',
'tolerance':'Inverting the model gives the angular precision that the 0.50 m tolerance demands. A rise 0.50 m above the central value corresponds to 30.43°, so the angle must be held within about 0.43°, or roughly 26 minutes of arc. An instrument good to 0.4° would move the rise by at most 0.467 m.',
'combined':'If both errors act in the same direction, a 50.10 m baseline at 30.5° gives a total height of 31.01 m and a 49.90 m baseline at 29.5° gives 29.73 m. This worst-case band spans 1.28 m.',
'units':'The size of a unit mistake is easy to demonstrate. Passing 30 to a function that expects radians gives tan 30 rad = −6.405, and the computed rise becomes −320.27 m. A negative or implausibly large rise is therefore a strong sign that the conversion was skipped.',
'twostation':'If the base were out of reach, two stations in line with the tower could replace the measured baseline. With angles of 40° at the nearer station and 30° at a station 10 m farther back, the shared rise is h = 10 / (cot 30° − cot 40°) = 18.51 m, and the nearer station stands 22.06 m from the tower.',
'zenith':'Some instruments report a zenith angle measured down from the vertical. The elevation is its complement, θ = 90° − z, so a zenith reading of 60° describes this same 30° sight line. Entering 60° as the elevation would triple the computed rise to 86.60 m.',
'decision':'Holding the rise within 0.50 m at this station requires an angle error below 0.43°, about 26 minutes of arc.',
'roof':'A pitched roof shows the same ratios at building scale. For a horizontal run of 4.00 m and a pitch of 25°, the ridge rises 4 × tan 25° = 1.87 m and each rafter measures 4 / cos 25° = 4.41 m, before any allowance for overhang.',
'guy':'A guy wire anchored to a mast 20 m above level ground and meeting the ground at 60° needs a straight length of 20 / sin 60° = 23.09 m. Its anchor lies 20 / tan 60° = 11.55 m from the foot of the mast.',
'depression':'The same choice of ratio works in reverse. From a point 20 m above the water, a boat seen at a 25° angle of depression is 20 / tan 25° = 42.89 m away horizontally.',
'rms':'For an ideal sinusoid the root-mean-square voltage is the peak divided by √2. A 10 V peak therefore corresponds to 7.07 V RMS, which equals the instantaneous value one eighth of a cycle, or 2.5 ms, after the upward zero crossing.',
'steep':'Sensitivity grows quickly at steeper angles because dh/dθ = d / cos² θ. On the same 50 m baseline, raising the angle by half a degree adds 0.58 m at 30° but 1.77 m at 60°, where the rise itself is 86.60 m.',
}
def x(*keys):return [p(more[k]) for k in keys]
chapters=['Introduction','Literature Review','Trigonometric Models in Engineering','Operation and Analysis']
def trig_mini(title='Trigonometry'):
    blocks=[a,b,cc,dd,ee,ff,gg,hh]
    return dict(title=title,abstract=abstract,
                units=[['m','metre','Distance, rise and height'],['°','degree','Elevation angle'],
                       ['rad','radian','Angles used in the signal model'],['s','second','Time'],['ms','millisecond','Signal period and sampling interval'],
                       ['Hz','hertz','Cycles per second'],['V','volt','Amplitude and instantaneous voltage']],
                body=[(chapters[i//2],f'Chapter {i//2+1}'+(' / continued' if i%2 else ''),v) for i,v in enumerate(blocks)]+[('Conclusion','',end)])

# Short versions keep all required subsections while reducing the depth.
short=[
[h('1.1 Overview'),a[1],h('1.2 Right triangles and ratios'),a[3],fig('triangle','The 30° reference angle determines which side is opposite.'),h('1.3 Six trigonometric functions'),p('Sine, cosine and tangent give opposite / hypotenuse, adjacent / hypotenuse and opposite / adjacent, respectively. Their reciprocals are cosecant, secant and cotangent.'),h('1.4 Applications in engineering'),b[4],h('1.5 Sustainable development goals addressed'),b[6]],
[cc[0],cc[1],cc[2],cc[4],cc[5],dd[0],dd[1],dd[2],dd[4],dd[5],dd[6]],
[ee[0],ee[1],ee[2],ee[3],ee[4],ff[0],ff[1],ff[2],ff[3],ff[5],ff[6],ff[7],p('Sampling only at the period of 20 ms would miss every peak because each observation repeats the zero crossing. Use shorter intervals to capture the changing voltage: at 5 ms the quarter-period sine reaches its +10 V peak, and at 15 ms it reaches −10 V, giving a direct check on sample timing and probe polarity.')],
[gg[0],gg[1],gg[2],gg[3],gg[4],gg[5],gg[6],gg[7],hh[0],hh[3],hh[5],p('A single angle and baseline suffice on level ground. On uneven ground, correct for the elevation difference between the two endpoints.')]]
# Extended after `short` has taken its blocks by position.
b=b[:3]+x('inverse')+b[3:5]+x('force')+b[5:]
cc=cc[:4]+x('quadrant')+cc[4:]
ee=ee+x('slope')
def mini_example(title,pages):
    if not 12<=pages<=17:raise ValueError('Select 12 to 17 pages for the included example.')
    full=trig_mini(title)
    old=full['body']
    result=[]
    for i in range(4):
        if i in [3,2,0,1][:max(0,pages-13)]:result.extend(old[2*i:2*i+2])
        else:result.append((chapters[i],f'Chapter {i+1}',short[i]))
    return {**full,'body':result+[old[-1]]}

case_text=[
[p('A maintenance team needs a height estimate for a vertical tower before planning a closer inspection. The base can be located from the ground, but the top is inaccessible. This illustrative case uses a 50 m horizontal baseline and an angle of elevation of 30°. It asks how far a simple trigonometric calculation can support a preliminary decision.'),
p('The result depends on the starting point of the measurement. An instrument set above the ground measures the rise from its own level. The analysis keeps this offset visible throughout and checks the effect of small changes in the angle. No field survey was conducted.'),
p('The team has to decide whether the initial estimate is precise enough to plan the next survey. Suppose the required accuracy is half a metre and the angle can be read only to within half a degree. A calculation at the central angle alone cannot answer that question. The readings at both limits must also be considered.'),
p('The case therefore starts with the geometry, then changes one input at a time. Comparing the effect of an angular error with the effect of a small distance error shows which measurement needs more attention on a second visit.')],
[p('A vertical object on level ground forms a right triangle with the horizontal line through an observer. In the right-triangle model described in OpenStax [1], tangent is the opposite length divided by the adjacent length. The ratio depends on the angle and remains constant when a triangle is enlarged.'),
p('The reported height is measured from the tower base. Since the angle is read at the instrument, its height must be added to the vertical rise. The horizontal distance also has to be distinguished from the longer line of sight.'),fig('triangle','The horizontal baseline is adjacent to the measured angle.'),p('Consider two geometrically similar triangles with baselines of 25 m and 50 m. At 30°, their rises are approximately 14.43 m and 28.87 m. Doubling the baseline doubles the rise only if the angle remains the same.')],
[p('The calculation uses an instrument at 1.50 m above a level observation point. The instrument and tower base share the same ground elevation. The vertical projection of the top falls directly over the base.'),
tab([['Quantity','Value','Meaning'],['d','50.00 m','Horizontal baseline'],['θ','30°','Elevation angle'],['e','1.50 m','Instrument height'],['H','Unknown','Total tower height']],[.25,.24,.51]),p('The available values are assumed inputs. They provide a reproducible example for checking a calculation without implying any actual structure was measured. Separating horizontal distance, elevation angle and tripod offset prevents sign or datum mistakes during later sensitivity checks.'),fig('tower','Geometry of the illustrative survey setup.')],
[p('Estimate the vertical rise, convert it into a total height and determine how much the estimate changes when the angle varies by half a degree. The analysis also checks which measurement deserves closer attention in this particular setup.'),
p('A usable result should identify the reference level, state units and give enough information for a second person to reproduce the calculation. It should distinguish the precision shown on a calculator from the precision supported by the inputs.'),eq('Measured rise h = d × tan θ   •   Total height H = h + e'),p('A secondary objective is to compare the computed uncertainty against the proposed 0.50 m clearance tolerance. Expressing both angular and linear sensitivities in metres places different error sources on one common engineering scale.')],
[p('The case covers a vertical structure, a level baseline and a clearly visible top. The angle is measured upwards from horizontal. The calculations treat the distance, instrument height and angle as independent inputs.'),
p('The analysis varies one input at a time. It does not model a leaning tower, terrain changes or uncertainty in the setting of the horizontal reference. The estimate is suitable for demonstrating a method. A professional survey would need separate checks of equipment and site conditions.'),p('The baseline and angle define one vertical plane. If the top is displaced sideways, the plan position of the top must be established before the two-dimensional triangle can be used. Over a short 50 m baseline, Earth curvature and atmospheric refraction remain negligible compared with angular reading uncertainty.')],
[p('Record the horizontal baseline and the instrument height separately. Sight the top, measure the angle from horizontal and convert degrees to radians if required by the calculation software. Use the unrounded tangent value and round only the final height.'),
('fig','flow','Methodology flow for estimating height from a horizontal baseline.',['Measure baseline','Sight the top','Compute rise','Add offset']),eq('H = 1.50 + 50 × tan 30° = 30.37 m'),p('For an algebraic check, divide 50 m by cos 30° to obtain the sloping distance. Multiplying the unrounded result by sin 30° yields the same 28.87 m rise. The check verifies the relationship between the ratios, but it cannot detect an incorrect angle reading.'),p('Repeat the calculation with the angle set to 29.5° and 30.5° to bracket a half-degree uncertainty. In a separate test increase the baseline by 0.10 m while holding the angle at 30° so the two error contributions can be compared directly in metres.')],
[p('The model gives a rise of 28.87 m and a total height of 30.37 m. Ignoring the instrument elevation would understate the tower height by exactly 1.50 m.'),
fig('sensitivity','Sensitivity of rise to the angle at a fixed horizontal distance of 50 m.'),
p('A half-degree change in the angle changes the calculated rise by about 0.58 m, compared with about 0.058 m for a 0.10 m change in horizontal distance. Checking the angle first gives the greatest benefit for these inputs.'),
tab([['Angle','Rise','Total height'],['29.5°','28.29 m','29.79 m'],['30.0°','28.87 m','30.37 m'],['30.5°','29.45 m','30.95 m']],[.27,.32,.41])],
[p('An unlevel instrument changes the apparent elevation angle. Check its horizontal reference and repeat the sighting. A sloping ground measurement creates a second error. Reduce it to its horizontal projection before using the tangent formula.'),
p('If the two ground points differ in elevation, correct the result for that difference. A tower base higher than the observation point reduces the height relative to the uncorrected formula.'),
p('Finally, record the angle unit with every reading. If software expects radians, convert the degree value using π/180. Check that the rise at 30° is positive and smaller than the horizontal baseline.')],
[p('For this example, an observer 50 m away estimates a height of 30.37 m after accounting for the instrument. A half-degree error can change the estimate by 0.58 m, exceeding the proposed half-metre tolerance. The team should repeat the angle measurement with greater precision.'),
p('The result is a model estimate. Before using it for a clearance decision, a surveyor would need field readings, a check of the ground levels and a record of instrument accuracy. Recording calibration details, the chosen horizontal datum and both angular tolerance bounds alongside the final height ensures the preliminary calculation remains transparent and auditable.')]
]
def case_example(title,pages,sections):
    groups={6:[[1,2,3,4],[5],[6,7,8]],7:[[1,2],[3,4,5],[6],[7,8]],8:[[1,2],[3,4],[5],[6],[7,8]],9:[[1],[2],[3,4],[5],[6],[7,8]],10:[[1],[2],[3,4],[5],[6],[7],[8]],11:[[1],[2],[3],[4],[5],[6],[7],[8]]}
    if pages not in groups:raise ValueError('Select 6 to 11 pages for the included case study.')
    body=[('1. Introduction','',case_text[0])]
    if pages!=9:
        body=[('1. Introduction','',case_text[0]+[p('A preliminary estimate can help select a station for a follow-up observation. Before relying on either reading, the team must identify the same point at the top and confirm that the base lies on the chosen ground reference. A parapet or antenna can change the target, so a marked photograph would help resolve any disagreement.')])]
    for group in groups[pages]:
        first=group[0];blocks=[]
        for i in group:
            if i!=first:blocks.append(h(f'{i+1}. {sections[i]}'))
            if len(group)==1:
                blocks+=case_text[i]
                if i==3:blocks+= [('fig','flow','From a measured baseline to an estimate.',['Locate base','Measure angle','Compute rise','Add offset']),p('Each step records its own input value and unit so an independent reviewer can trace how 50.00 m, 30° and 1.50 m combine into the 30.37 m estimate.')]
                if i==4:blocks+=[fig('triangle','The model assumes a right angle at the tower.'),p('Restricting the model to a single vertical plane keeps the calculation transparent while making every geometric boundary condition explicit before field verification begins.'),p('Any field condition that breaks this geometry—such as sloping terrain between stations, an obstructed tower base, or an out-of-plumb mast—requires leveling or two-station triangulation rather than substituting raw tape distances into the right-triangle tangent equation.')]
                if i==7:blocks+=[('fig','flow','Checks before accepting the estimate.',['Level the instrument','Check units','Repeat reading','Compare heights'])]
                if i==8:blocks+=[tab([['Output','Estimate'],['Vertical rise','28.87 m'],['Instrument offset','1.50 m'],['Total height','30.37 m']],[.64,.36]),p('An independent reading should use a newly measured baseline and a separately recorded angle. Comparing the two estimates can reveal an inconsistent observation before the result is used.'),p('For a two-station verification at a second baseline of 40.00 m on the same level datum, the expected elevation angle to the 28.87 m rise is approximately 35.82°. Agreement between both stations builds confidence in the horizontal reference and tower verticality.'),p('Summary engineering recommendations are therefore to verify level calibration first, log angles with explicit degree units, report sensitivity intervals alongside central values, and treat preliminary calculations separately from certified survey measurements.')]
                
            elif len(group)>2:
                blocks+=[case_text[i][0]]
                if i==5:blocks+=[case_text[5][1],case_text[5][2]]
                if i==6:blocks+=[case_text[6][1],case_text[6][2]]
                if i==2:blocks.append(case_text[i][1])
            elif i==1:blocks+=case_text[i][:3]
            elif i==2:blocks+=case_text[i][:2]
            else:blocks+=case_text[i]
        if 7 in group:
            # Keep each challenge beside its remedy, even in the six-page version.
            pos=blocks.index(case_text[7][0])
            rows=[['Challenge','Solution'],
                  ['Unlevel instrument','Check the horizontal reference and repeat the sighting.'],
                  ['Sloping baseline','Use the horizontal projection of the measured distance.'],
                  ['Different ground elevations','Subtract the base elevation relative to the observer’s ground.'],
                  ['Angle unit mismatch','Convert from degrees to radians when the software requires it.']]
            if len(group)>2:blocks[pos:pos+1]=[tab(rows[:3],[.32,.68])]
            else:
                blocks[pos:pos+3]=[tab(rows,[.32,.68]),
                    p('A useful independent check is to repeat the observation at a second position. The angle will change as the observer moves, but both estimates of the same tower should agree within the precision of the instruments.'),
                    p('For a calculated height of 30.37 m and an instrument height of 1.50 m, the expected angle at 40 m is arctan(28.87 / 40), or about 35.82°. A large discrepancy would call for a check of the baseline and the instrument level.')]
        if 6 in group:
            blocks.insert(blocks.index(case_text[6][0]),h('Results'))
            blocks.insert(blocks.index(case_text[6][2]),h('Benefits'))
        if pages!=9 and group == [1]:
            blocks.append(p('A second check uses sine. Divide the baseline by the cosine of the angle to recover the sloping sight distance. Its vertical component must equal the rise computed with tangent. A disagreement often means the recorded baseline was a slope distance or the angle was measured from the vertical.'))
        if pages!=9 and group == [3,4]:
            blocks.append(p('A sloping tape illustrates the boundary of the method. Project the tape onto the horizontal plane before using the tangent ratio. When the tower stands uphill, subtract the elevation difference from the computed height above the observation site. Record the sign of that correction alongside the reading. Without an independent level reading this correction remains unknown, even when the sight angle is exact.'))
        if pages!=9 and group in ([2],[5],[7],[8],[7,8]):
            blocks.append(p({
                2:'The sketch separates the horizontal sight axis from the ground line. The right triangle closes at the instrument level, leaving the lower segment outside the triangle.',
                5:'Check the angle mode with a known right triangle before converting a field reading. At an elevation of 45° the computed rise must equal the horizontal distance.',
                7:'Record both readings before calculating the difference. If the estimates disagree, inspect the level and the chosen sight point before averaging any observations.',
                8:'Both readings may share the same calibration error. Check the inclinometer against a known horizontal reference, and compare the instrument height with a separate tape reading before accepting the result.'
            }[first]))
        if pages!=9:
            for key,anchor in {(1,2,3,4):[('derivative',case_text[3][0])],(1,):[('twostation',None)],(2,):[('zenith',None)],
                               (6,):[('tolerance',case_text[6][0]),('combined',case_text[6][0])],
                               (8,):[('decision',None)]}.get(tuple(group),()):
                at=blocks.index(anchor)+1 if anchor else len(blocks)
                blocks[at:at]=x(key)
            if group==[7,8]:
                at=blocks.index(h(f'9. {sections[8]}'))
                blocks[at:at]=x('units')
        body.append((f'{first+1}. {sections[first]}','',blocks))
    # Publication-grade nine-page offline case. Each added block is substantive,
    # reproducible, and tied to a particular page rather than generic filler.
    if pages==9:
        additions={
            0:[p('The study defines a consistent measurement record: horizontal baseline, elevation angle, instrument height, and ground reference. In a real survey the corresponding instrument checks and repeated observations would also be recorded. Here the stated values remain illustrative, so the analysis is reproducible without suggesting that a field visit occurred.')],
            1:[p('Figure 1 fixes the orientation of the right triangle: the horizontal baseline lies adjacent to the 30° sight line, while the vertical rise sits opposite it. Checking the exact trigonometric identity sin² 30° + cos² 30° = 0.25 + 0.75 = 1.00 and tan 30° = 1 / √3 ≈ 0.5774 confirms the angle mode before evaluating field distances [1].'),
               p('The angle between the vertical tower and the sloping sight line is 60°. At the 50 m station the sight line is 57.74 m. An independent check multiplies the unrounded sloping distance by sin 30°, yielding the same 28.87 m rise. This check verifies the triangle but cannot detect an incorrect field input.')],
            2:[p('The datum is the ground plane shared by the tripod and tower base. The instrument sits 1.50 m above it; the measured angle begins at that raised point. Distinguishing the rise from total height prevents a systematic error in every subsequent calculation.'),
               p('If the tower base stood 0.40 m higher than the observer station, the same inputs would give 29.97 m above the tower base. This is an illustrative correction, not a measured elevation difference. Record the datum before taking readings.')],
            3:[p('The stated tolerance is an illustrative decision criterion rather than a professional surveying standard. The two inputs are varied individually, so the study identifies which input deserves attention without pretending to establish a statistical confidence interval.'),tab([['Included in model','Outside the model'],['Level datum and straight sight','Uneven or obstructed terrain'],['Single-variable sensitivity','Statistical confidence interval'],['Calculated preliminary estimate','Certified survey or clearance approval']],[.48,.52])],
            4:[p('Use a level or inclinometer, a tape or distance instrument, and a field notebook. Verify horizontal reference and document both stations before taking the sight. Repeat the observation after resetting the instrument. This is a classroom exercise. For a professional treatment of trigonometric leveling, see the USGS report [3].'),
               p('For reproducibility, store d, θ and e separately in the notebook. Calculate rise first, add the offset next, and round only at the end. Then recompute at the angular limits; do not average rounded heights as a substitute for the central calculation.')],
            5:[p('The calculated interval from 29.79 m to 30.95 m spans 1.16 m. Its width is not a confidence interval: it is the response to the stated angle bounds with the remaining inputs fixed. A real uncertainty analysis also requires uncertainties in distance and instrument offset [2].')],
            6:[p('For a real measurement, record the instrument identification, level check, actual station coordinates, height datum, repeated readings and instrument resolution. The repeat observation should be compared against a documented acceptance limit. If it differs appreciably, examine the setup rather than averaging away the discrepancy.'),
               p('The study therefore recommends improving angular precision before collecting a more precise baseline under these particular assumptions. The final height is a preliminary model estimate only; site measurements and documented uncertainty are needed before relying on it for clearance or construction.')],
        }
        revised=[]
        for i,(title_i,chapter,blocks) in enumerate(body):
            if i==2:
                blocks=[('fig','survey_tower','Survey geometry showing the instrument offset, vertical rise, and total height.') if b[0]=='fig' and b[1]=='tower' else b for b in blocks]
            elif i==4:
                blocks=[('fig','survey_method','Methodology flow: collect the inputs, calculate, and independently check.') if b[0]=='fig' and b[1]=='flow' else b for b in blocks]
            revised.append((title_i,chapter,blocks+additions.get(i,[])))
        body=revised
        case_refs=[refs[0],
            ('NIST Technical Note 1297, Appendix A. Law of propagation of uncertainty.','https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-appendix-law-propagation-uncertainty'),
            ('U.S. Geological Survey. Procedures and best practices for trigonometric leveling.','https://doi.org/10.3133/tm11D3')]
    else:case_refs=[refs[0]]
    return dict(title=title,body=body,refs=['  '.join(r) for r in case_refs])
def seminar_example(title,sections):
    material=[
        [p('How can the same geometry explain the height of a tower and the voltage of a signal? This seminar explores two applications of trigonometry using illustrative inputs.'),
         p('A 50 m baseline and a 30° elevation angle give a rise of 28.87 m. The height becomes 30.37 m when the instrument is 1.50 m above level ground. A rotating point then illustrates why a 50 Hz sinusoid completes a cycle every 20 ms.'),
         p('The examples use two simple checks. For the tower, the rise is compared with the measured baseline. For the signal, the predicted voltage is checked at each quarter of a cycle. Both checks help identify errors in units and in the choice of reference point.')],
        [a[1],a[3],a[4],a[5],p('Because every right triangle with an acute angle of 30° is similar, scaling the baseline from 10 m to 50 m multiplies both the opposite side and the hypotenuse by five while preserving sin 30° = 0.500 and cos 30° = 0.866. Checking sin² 30° + cos² 30° = 0.25 + 0.75 = 1.00 confirms geometric consistency before moving to real surveying dimensions.')],
        [p('The first objective is to identify the available measurements and choose a suitable ratio. The second is to distinguish the height above an instrument from the height above ground. A final objective is to relate a rotating point to a periodic signal.'),
         ee[1],ee[2],ee[5],ee[6],p('Choosing the right function also depends on angle units. Engineering calculators and programming libraries default to radians, where 60° equals 60 × π / 180 = 1.047 rad, so verifying degree-to-radian conversion prevents silent factor-of-57 errors during analysis.')],
        [cc[1],cc[2],cc[3],p('The same geometry describes the position of a rotating point. The vertical coordinate is positive above the horizontal axis and negative below it. Tracking this coordinate through successive turns produces a sine wave.'),p('For a 50 Hz AC waveform, one full revolution of 2π radians completes in 20 ms, giving an angular frequency of 2 × π × 50 = 314.16 rad/s. Quadrant symmetry explains why the positive and negative half-cycles share identical magnitudes with opposite signs across every period.')],
        [p('A surveyor can estimate the height of a structure from a distance. The method uses a baseline and an angle that can be recorded at ground level, with no direct measurement along the vertical face.'),
         gg[2],gg[4],gg[5],gg[6],gg[7],
         p('An independent check is possible using the sloping distance and sine. The two approaches should agree when the baseline and angle describe the same triangle.')],
        [p('Small errors in the elevation angle can noticeably shift the height estimate. Consider a 50 m horizontal baseline and a range of angles centred on 30°.'),
         hh[2],hh[3],hh[4],hh[7]],
        [p('A second application arises when a sensor records a repeating voltage. The amplitude determines the peak value, and the frequency determines the number of cycles per second. [3]'),
         ff[2],ff[3],ff[4],ff[6],
         p('For an illustrative 10 V peak, 50 Hz waveform, evaluating at t = 5 ms gives 10 × sin 90° = 10.0 V and t = 10 ms returns cleanly to 0 V, linking geometric quarter-turns directly to oscilloscopic measurements.')]
    ]
    for page,explanation in {
        0:'The audience can reproduce the comparison with a calculator. Set the angular mode to degrees for the sighting, then mark the zero crossings on a sketch of the signal. The sketches make the two different reference levels explicit. In particular, voltage can be negative during part of a cycle even though the radius of the rotating point is always positive. The sign follows from the vertical projection. Mark the positive direction on both sketches before comparing heights or reading voltages.',
        2:'A useful check is to double the baseline while keeping the angle fixed. Similarity predicts twice the rise, while the instrument offset stays constant.',
        4:'Separate the two estimates before comparing them. A common error in the angle can affect both calculations even if they agree.',
        5:'The upper and lower results describe sensitivity to an assumed angular bound. A confidence interval would require a statistical model of the observation errors.',
        6:'To check the sign, continue the trace beyond the first half cycle. The negative peak follows the second zero crossing. A trace that never falls below zero may have an offset or may be displaying rectified voltage.'
    }.items():material[page].append(p(explanation))
    for page,keys in {1:('roof','guy'),2:('depression',),3:('quadrant','rms'),5:('steep','units')}.items():material[page]+=x(*keys)
    return dict(title=title,body=[(s,'',v) for s,v in zip(sections,material)],refs=['  '.join(r) for r in refs[:3]])
