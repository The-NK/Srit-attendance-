"""Deterministic offline content for verifying subject-specific report exports.

These fixtures are used only by the verification script. They do not call an AI
provider and are not available as a content source in the student portal.
"""

import copy

from portal.pdf_engine import evidence


def formula(expression, variables, output, unit, assumption):
    return dict(
        expression=expression,
        variables={k: dict(value=v, unit=u) for k, (v, u) in variables.items()},
        output=output,
        unit=unit,
        assumption=assumption,
    )


TOPICS = {
    "truss": dict(
        topic="Design and Analysis of a Steel Truss Bridge",
        short="steel truss bridge",
        discipline="quantitative",
        refs=[
            ("Russell C. Hibbeler, Engineering Mechanics: Statics.", ""),
            ("Russell C. Hibbeler, Mechanics of Materials.", ""),
            ("United Nations, Sustainable Development Goal 9: Industry, Innovation and Infrastructure.", "https://sdgs.un.org/goals/goal9"),
        ],
        formula=formula("F / A", {"F": (120000, "N"), "A": (0.002, "m^2")}, "stress", "Pa",
                        "Illustrative axial member under uniform tensile force within the elastic range."),
        equations=["ΣFx = 0", "ΣFy = 0", "ΣM = 0", "σ = F / A", "ΔL = F L / (A E)", "Fcr = π²EI / (KL)²"],
        nodes=["Define loads", "Find reactions", "Resolve joints", "Check members"],
        table=[["Quantity", "Symbol and unit", "Role in the model"],
               ["Axial force", "F, newtons", "Tension or compression in a member"],
               ["Cross-sectional area", "A, square metres", "Resistance to axial stress"],
               ["Elastic modulus", "E, pascals", "Stiffness of the steel"]],
        units=[["N", "newton", "Applied loads and support reactions"],
               ["m", "metre", "Span and member lengths"],
               ["Pa", "pascal", "Axial stress and elastic modulus"],
               ["m²", "square metre", "Cross-sectional area of a member"]],
        sections=[
            ("Load paths through a truss", [
                "A steel truss bridge carries deck loads through straight members connected at joints. The ideal model treats each joint as frictionless and applies external loads only at those joints. Consequently, each member carries an axial force, either tension or compression [1].",
                "The deck transfers traffic loads to stringers and floor beams before the forces enter the main trusses. Separating these stages makes it possible to identify which members are critical. A design based only on the total weight of the bridge would miss the distribution of forces between individual chords and diagonals."]),
            ("Equilibrium and support reactions", [
                "Static equilibrium requires the horizontal forces, vertical forces and moments to sum to zero. Fx and Fy denote force components in newtons, and M denotes moment in newton metres. The same sign convention must be retained when moving from the whole bridge to an individual joint [1].",
                "For a symmetric simply supported truss, a central vertical load produces equal vertical reactions at the supports. Moving the load toward one support increases that support's reaction. Checking the sum of both reactions against the applied load detects an arithmetic error before member forces are calculated."]),
            ("Methods of joints and sections", [
                "The method of joints resolves the forces meeting at a single connection. Starting at a joint with no more than two unknown member forces allows successive joints to be solved. Assuming tension initially is convenient because a negative calculated force then identifies compression.",
                "The method of sections cuts through the truss and isolates a portion of the structure. It is useful when only a few member forces are required. Choosing a moment centre where unknown forces intersect removes those forces from the moment equation and simplifies the calculation [1]."]),
            ("Geometry and determinacy", [
                "For a planar truss supported by three independent reactions, the relation m = 2j − 3 is a necessary condition for static determinacy, where m is the number of members and j is the number of joints. The count alone is insufficient because members can be arranged in a way that still permits movement.",
                "A Pratt arrangement places its diagonals so that they generally carry tension under gravity loading, whereas a Warren truss alternates diagonal directions. Increasing the depth of a truss reduces chord forces for a given bending moment, but longer web members may become more susceptible to buckling."]),
            ("Axial stress and deformation", [
                "Axial stress is the force divided by the cross-sectional area. For a uniform member, a larger area reduces stress under the same force. The linear elastic relation between stress and strain applies only below the proportional limit of the material [2].",
                "Elongation depends on member length and elastic modulus as well as force and area. Serviceability therefore requires a separate assessment from strength. A member may remain below its yield stress while the assembled bridge still deflects more than its intended use permits."]),
            ("Compression members and connections", [
                "Compression members can fail by buckling before the steel reaches its yield stress. Euler's critical load depends on elastic modulus E, second moment of area I, effective length factor K and member length L. The inverse square dependence on length makes lateral bracing particularly important for slender members [2].",
                "Bolted and welded connections introduce local stress concentrations. Holes reduce the net area of a tension member, and eccentric connections produce secondary bending. Connection checks should therefore consider bearing, tearing and the effective area remaining after fabrication."]),
            ("Loading alternatives and sustainability", [
                "Dead loads arise from the deck, steel members and permanent attachments. Live loads change as vehicles cross the span, while wind and temperature changes introduce additional demands. Each load combination should be evaluated separately because the critical member can differ between combinations.",
                "Reducing steel mass can lower material consumption, but removing material from a compression chord can increase its slenderness. A balanced design compares mass, stiffness, fabrication effort and access for inspection. Durable connections and drainage details also influence the maintenance required over the life of the bridge [3]."]),
            ("Model limitations and verification", [
                "The ideal pin-jointed model neglects joint rigidity, initial imperfections and dynamic amplification. Its results are suitable for preliminary analysis and teaching. A construction design would require applicable design-code checks, verified material properties, foundation data and an assessment of fatigue.",
                "An independent verification can compare forces obtained by joints and by sections. Repeating the analysis with a larger load should scale all forces proportionally while the model remains linear. Such checks establish consistency within the model; they do not replace physical inspection or a detailed structural analysis."]),
        ],
    ),
    "motor": dict(
        topic="Electromechanical Design and Transient Analysis of Three Phase Induction Motors",
        short="induction motor",
        discipline="quantitative",
        refs=[
            ("Stephen J. Chapman, Electric Machinery Fundamentals.", ""),
            ("Paul C. Krause et al., Analysis of Electric Machinery and Drive Systems.", ""),
            ("OpenStax, University Physics Volume 2.", "https://openstax.org/books/university-physics-volume-2"),
        ],
        equations=["Ns = 120 f / P", "s = (Ns − N) / Ns", "J dω/dt = Te − TL − Bω"],
        nodes=["Define supply", "Compute slip", "Balance torque", "Assess transient"],
        table=[["Quantity", "Symbol and unit", "Role in the model"],
               ["Synchronous speed", "Ns, rpm", "Speed of the rotating magnetic field"],
               ["Supply frequency", "f, Hz", "Frequency applied to the stator"],
               ["Rotor inertia", "J, kg m²", "Resistance to angular acceleration"]],
        units=[["Hz", "hertz", "Supply and rotor current frequencies"],
               ["rpm", "revolutions per minute", "Synchronous and rotor speeds"],
               ["Nm", "newton metre", "Electromagnetic and load torque"],
               ["W", "watt", "Mechanical output power"]],
        sections=[
            ("Rotating magnetic field", [
                "A three-phase supply produces a rotating magnetic field in the stator of an induction motor. The field induces currents in the rotor, and interaction between those currents and the field produces torque. The rotor must turn at a different speed from the field for sustained motoring torque to develop [1].",
                "Synchronous speed depends on supply frequency f and the number of poles P. Increasing the number of poles lowers the synchronous speed at a given frequency. This relationship provides the starting point for selecting a motor for a driven load."]),
            ("Illustrative operating point", [
                "Consider an illustrative four-pole induction motor supplied at 50 Hz and running at 1450 rpm. The synchronous speed is Ns = 120 × 50 / 4 = 1500 rpm. The slip is s = (1500 − 1450) / 1500 × 100 = 3.33%, and the rotor frequency is approximately 1.67 Hz.",
                "These values are educational assumptions rather than measurements from a machine. Slip is dimensionless when expressed as a fraction. At standstill the slip equals unity, whereas a rotor approaching synchronous speed has a slip approaching zero."]),
            ("Starting methods", [
                "A soft starter reduces the voltage applied during startup. At fixed frequency and unchanged impedance, an illustrative supply at 70% of rated voltage gives approximately 49% of the full-voltage starting torque. The reduction in current therefore comes with a reduction in available accelerating torque.",
                "A variable-frequency drive uses an inverter to control both frequency and voltage. Maintaining an appropriate voltage-to-frequency ratio helps preserve magnetic flux during acceleration. Current feedback and speed feedback allow the controller to adjust its commands as the load changes [2]."]),
            ("Mechanical transient model", [
                "The proposed transient model balances electromagnetic torque Te against load torque TL and viscous friction Bω. Here J is the combined inertia, ω is angular speed in radians per second and t is time in seconds. Acceleration is positive when the driving torque exceeds the opposing torques [2].",
                "A larger inertia slows the change in speed for the same net torque. If the load torque increases, the rotor decelerates and slip grows until a new balance is reached. This coupling explains why a steady-state operating point alone cannot describe startup."]),
            ("Torque and power", [
                "For an illustrative shaft output of 7500 W at 1450 rpm, angular speed is approximately 151.84 rad/s. Dividing power by angular speed gives a shaft torque of 49.39 Nm. Converting rotational speed before calculating torque avoids mixing revolutions and radians.",
                "Copper losses increase with the square of current, and prolonged starting can therefore raise winding temperature. Thermal limits should be considered alongside the mechanical acceleration requirement. A design that starts successfully once may still overheat if starts are repeated too frequently."]),
            ("Voltage sensitivity and control", [
                "Comparing reduced-voltage starting with direct starting requires the same frequency and load assumptions. Lower voltage reduces starting torque disproportionately because torque varies approximately with the square of voltage. A high-inertia load may fail to accelerate if the reduced torque falls below the load torque.",
                "The proposed simulation should specify initial speed, load torque and a sufficiently small integration step. Repeating the calculation with a smaller step would show whether the numerical result depends on the chosen step. No physical motor test is reported here."]),
            ("Limitations of the analysis", [
                "The simplified model treats parameters as constant and neglects magnetic saturation. In practice, resistance changes with temperature and leakage reactance can vary during startup. These effects limit the accuracy of predictions based on a single equivalent circuit [1].",
                "Further validation would compare the proposed model with documented manufacturer data or calibrated measurements. Until such evidence is available, the calculated values should be interpreted as consequences of the stated assumptions."]),
        ],
    ),
    "normalization": dict(
        topic="Database Normalization and Functional Dependencies",
        short="database normalization",
        discipline="software",
        refs=[
            ("E. F. Codd, A Relational Model of Data for Large Shared Data Banks, Communications of the ACM, 1970.", "https://doi.org/10.1145/362384.362685"),
            ("SQLite documentation, Foreign Key Support.", "https://www.sqlite.org/foreignkeys.html"),
            ("SQLite documentation, CREATE TABLE.", "https://www.sqlite.org/lang_createtable.html"),
        ],
        code="CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT NOT NULL);\nINSERT INTO students VALUES (1, 'Learner A');\nSELECT name FROM students WHERE id = 1;",
        nodes=["List attributes", "Find dependencies", "Decompose tables", "Check joins"],
        table=[["Normal form", "Requirement", "Problem addressed"],
               ["First", "Atomic attribute values", "Repeating groups"],
               ["Second", "No partial dependency on a key", "Partial redundancy"],
               ["Third", "Restricted transitive dependencies", "Update anomalies"]],
        units=[["PK", "primary key", "Identifier of a stored record"],
               ["FK", "foreign key", "Reference to another relation"],
               ["FD", "functional dependency", "Constraint between attribute sets"],
               ["SQL", "structured query language", "Definition and retrieval of data"]],
        sections=[
            ("Relations and redundancy", [
                "A relational database stores facts in relations whose rows are identified by keys. When several independent facts are stored in the same row, changing one fact may require updating many copies. Normalization separates facts according to the dependencies between attributes [1].",
                "Consider an illustrative enrolment relation containing a student identifier, student name, course identifier and instructor. If the student's name is repeated for every course, correcting that name requires every copy to change. A missed copy leaves the database inconsistent."]),
            ("Functional dependencies", [
                "A functional dependency states that the value of one set of attributes determines the value of another set. These dependencies describe rules of the application domain; inspecting a small sample of rows cannot prove that a rule always holds.",
                "The procedure for finding candidate keys begins with attributes that never appear on the right-hand side of a dependency. Computing attribute closures then determines whether a candidate determines every attribute. Removing any redundant member of the candidate establishes minimality."]),
            ("Successive normal forms", [
                "First normal form requires each attribute to contain a single value within the chosen data model. Second normal form removes partial dependencies of non-prime attributes on a composite candidate key. Third normal form further restricts dependencies between non-key attributes.",
                "Boyce–Codd normal form requires every determinant of a nontrivial dependency to be a superkey. A decomposition into this form is not always able to preserve every dependency. The designer must compare the benefit of removing redundancy with the cost of enforcing constraints across tables."]),
            ("Lossless decomposition", [
                "A decomposition is lossless when joining its relations reconstructs exactly the original relation. If the common attributes do not form a key of either component, the join can create spurious combinations. Testing the decomposition against the declared dependencies is therefore essential.",
                "Foreign keys protect references between the resulting tables. In SQLite, foreign key enforcement must be enabled for the connection. A child row that refers to a missing parent should be rejected when enforcement is active [2]."]),
            ("Implementation and testing", [
                "The illustrative implementation stores student identifiers and names in a separate relation. Its query retrieves the name associated with a given identifier. The expected output is the name inserted for that identifier, and an identifier that is absent should return no row.",
                "Additional tests should attempt to insert a duplicate primary key and a null name. Both operations violate the declared constraints and should fail [3]. These tests concern the database constraints themselves and do not establish the performance of a production system."]),
            ("Costs and practical trade-offs", [
                "Normalization reduces repeated updates, whereas reading a complete record may require joining several tables. Query cost depends on indexes, data distribution and the selected query plan. It should be evaluated with representative workloads before a schema is deliberately denormalized.",
                "Empty relations are an important edge case because they still have keys and dependencies even though they contain no rows. Constraints must remain valid when the first records are inserted. Documentation should record the business rule behind each dependency so later changes can be reviewed."]),
            ("Review of the resulting schema", [
                "A schema review should trace each original attribute to the relation that now stores it. Every dependency should either remain enforceable within one relation or have an explicit alternative enforcement mechanism. This review connects the formal decomposition to the behavior of the application.",
                "The enrolment example is illustrative. Applying the same procedure to another organization requires collecting that organization's rules, because identical attribute names can represent different constraints in different contexts."]),
        ],
    ),
    "algorithm": dict(
        topic="A Stable Event Coalescing Algorithm for Delayed Sensor Streams",
        short="event coalescing algorithm",
        discipline="software",
        refs=[
            ("Thomas H. Cormen et al., Introduction to Algorithms, MIT Press.", ""),
            ("Python Software Foundation, Data Structures.", "https://docs.python.org/3/tutorial/datastructures.html"),
            ("Python Software Foundation, Sorting Techniques.", "https://docs.python.org/3/howto/sorting.html"),
        ],
        code="events = [('a', 2), ('b', 4), ('a', 3)]\nresult = {}\nfor key, value in events:\n    result[key] = result.get(key, 0) + value\nassert result == {'a': 5, 'b': 4}\nprint(result)",
        nodes=["Read event", "Validate key", "Combine values", "Return totals"],
        table=[["Input case", "Expected behavior", "Reason"],
               ["Empty stream", "Return an empty mapping", "No events to combine"],
               ["Repeated key", "Add values for that key", "Preserve accumulated value"],
               ["Distinct keys", "Retain first appearance order", "Keep output predictable"]],
        units=[["n", "input length", "Number of events in the stream"],
               ["k", "distinct keys", "Number of retained event groups"],
               ["O", "asymptotic bound", "Growth of time or storage"],
               ["key", "event identifier", "Group to which an event belongs"]],
        sections=[
            ("Problem and proposed procedure", [
                "A delayed sensor stream can contain several events for the same source, and those events need not arrive together. The proposed algorithm combines additive values by source while preserving the order in which each source first appears. This is a design proposal for an educational implementation.",
                "The input is a finite sequence of key-value pairs. The output maps each distinct key to the sum of its values. Combining events is appropriate only when addition preserves the meaning of the data, as with counts of independent occurrences."]),
            ("Invariant and correctness", [
                "The algorithm maintains a mapping whose entries summarize the prefix already processed. When the next event arrives, the algorithm adds its value to the entry for its key or creates that entry. After the final event, every input value has contributed to exactly one group.",
                "The invariant explains why delayed arrival does not change the final sums: addition of the underlying values is associative and commutative for integers. Floating-point addition can introduce rounding differences, so applications requiring exact decimal totals should use an appropriate numeric representation."]),
            ("Implementation and expected output", [
                "The Python implementation uses a dictionary to accumulate values. For the illustrative input, the two events associated with the first key are combined, and the event associated with the second key remains separate [2]. The assertion checks the complete mapping rather than only its size.",
                "An empty input produces an empty mapping because the loop never executes. If all keys are distinct, the output contains one entry per input event. These edge cases distinguish a correct implementation from one that assumes the input always contains repeated events."]),
            ("Complexity and ordering", [
                "With expected constant-time dictionary operations, processing n events takes expected O(n) time. The mapping stores k distinct keys, giving O(k) auxiliary space. Sorting the entire input first would generally require O(n log n) comparisons and is unnecessary when only grouped sums are needed [1].",
                "Python dictionaries preserve insertion order, which makes the order of first appearance part of the observable output [3]. If a consumer instead needs chronological order, timestamps must be stored and used as a separate sorting criterion."]),
            ("Invalid inputs and bounded memory", [
                "An unhashable key cannot be inserted into a dictionary and should be rejected before processing or reported as invalid input. Missing values should not silently become zero unless the application explicitly defines that interpretation.",
                "An unbounded stream can contain an unbounded number of distinct keys. A practical service would therefore close aggregation windows or impose a memory limit. Evicting a key changes the result if a later event refers to it, so the eviction policy must be documented."]),
            ("Alternatives and evaluation plan", [
                "A batch alternative sorts events by key and then combines adjacent entries. It can be useful when the input is already sorted or when external sorting is available. The dictionary approach is simpler for an in-memory stream and returns groups without rearranging the original sequence.",
                "A future evaluation could compare both approaches on empty, repeated-key and distinct-key inputs. Such an evaluation should record input sizes, memory use and timing methods. This report proposes those comparisons and does not claim benchmark results."]),
            ("Applications and limitations", [
                "The same grouping principle can summarize messages, inventory movements or requests associated with a device. Each application must establish that its values can be combined without losing required information. Replacing detailed events with a sum prevents later recovery of the individual sequence.",
                "If duplicate delivery is possible, the input should include unique event identifiers and the algorithm should retain enough information to detect duplicates. Otherwise a repeated delivery would be counted twice. This limitation follows from the definition of the aggregation procedure."]),
        ],
    ),
    "mathematics": dict(
        topic="Eigenvalues and Eigenvectors of Linear Transformations",
        short="eigenvalue analysis",
        discipline="quantitative",
        refs=[
            ("Gilbert Strang, Linear Algebra and Its Applications.", ""),
            ("OpenStax, Precalculus 2e.", "https://openstax.org/books/precalculus-2e"),
            ("MIT OpenCourseWare, Linear Algebra.", "https://ocw.mit.edu/courses/18-06-linear-algebra-spring-2010/"),
        ],
        equations=["A v = λ v", "det(A − λ I) = 0"],
        nodes=["Form matrix", "Find polynomial", "Solve vectors", "Check products"],
        table=[["Concept", "Meaning", "Verification"],
               ["Eigenvector", "Nonzero direction preserved by transformation", "Transform each candidate vector"],
               ["Eigenvalue", "Scalar factor along that direction", "Compare scaled vector"],
               ["Characteristic polynomial", "Determinant defining eigenvalues", "Substitute each root"]],
        units=[["A", "square matrix", "Linear transformation under study"],
               ["v", "eigenvector", "Nonzero vector preserving its direction"],
               ["λ", "eigenvalue", "Scalar multiplier of an eigenvector"],
               ["I", "identity matrix", "Transformation leaving vectors unchanged"]],
        sections=[
            ("Directions preserved by a transformation", [
                "A linear transformation can rotate, stretch or reflect vectors. An eigenvector is a nonzero vector whose image remains on the same line through the origin. The corresponding eigenvalue gives the factor by which that vector is scaled [1].",
                "The zero vector is excluded because every matrix maps it to zero, which would make the defining equation uninformative. A negative eigenvalue reverses direction, and a zero eigenvalue indicates that the transformation collapses the corresponding direction."]),
            ("Characteristic equation", [
                "Rearranging the defining equation gives a homogeneous linear system. A nonzero solution exists precisely when the coefficient matrix is singular, so its determinant must vanish. Expanding that determinant produces the characteristic polynomial [1].",
                "After finding a root, substituting it back into the linear system gives the associated eigenspace. Solving the system by row reduction identifies free variables. Any nonzero choice of those variables yields an eigenvector."]),
            ("Illustrative diagonal transformation", [
                "Consider the illustrative diagonal matrix with diagonal entries two and three. The first coordinate vector is mapped to twice itself, and the second coordinate vector is mapped to three times itself. Thus the diagonal entries are eigenvalues of this matrix.",
                "For a diagonal matrix, the determinant used in the characteristic equation is the product of the diagonal entries minus the unknown eigenvalue. This makes the roots visible without a lengthy expansion. A general matrix usually requires more algebraic work."]),
            ("Independence and diagonalization", [
                "Eigenvectors associated with distinct eigenvalues are linearly independent. If a transformation on a finite-dimensional space has enough independent eigenvectors to form a basis, its matrix can be written in diagonal form in that basis [3].",
                "Diagonalization simplifies repeated application of a transformation because powers of a diagonal matrix are obtained by raising each diagonal entry to the required power. However, some matrices do not have a complete eigenvector basis, even when all roots of their characteristic polynomial are known."]),
            ("Geometric interpretation and applications", [
                "A planar rotation through a right angle has no real eigenvector because every nonzero real vector changes its line. Over the complex numbers, the same transformation has complex eigenvalues. The chosen scalar field therefore affects the existence of solutions.",
                "Eigenvalues also describe the growth or decay of linear dynamical systems. In a system governed by a constant matrix, an initial state along an eigenvector evolves along that same direction. Combining such components helps explain the behavior of more general initial states."]),
            ("Verification and numerical limitations", [
                "A computed eigenpair can be checked by multiplying the original matrix by the vector and comparing the result with the scaled vector. The trace and determinant provide additional checks: the trace equals the sum of eigenvalues, and the determinant equals their product, counting multiplicity over the complex numbers.",
                "Numerical calculations should report residuals and account for rounding. A small residual is useful evidence, but sensitivity depends on the matrix. Non-symmetric matrices can have eigenvalues that change substantially under small perturbations [3]."]),
            ("Connections between representations", [
                "Changing the basis changes the matrix representation while preserving eigenvalues. Similar matrices therefore describe the same underlying linear transformation in different coordinates. Their eigenvectors must be transformed consistently between those coordinates.",
                "The examples in this report are exact educational constructions. They illustrate definitions and proofs rather than observations. Extending the analysis to larger matrices requires the same checks of existence, independence and numerical accuracy."]),
        ],
    ),
    "experiment": dict(
        topic="Proposed Experimental Study of Plant Growth under Different Light Conditions",
        short="plant growth experiment",
        discipline="experimental",
        refs=[
            ("OpenStax, Biology 2e, Photosynthesis.", "https://openstax.org/books/biology-2e/pages/8-introduction"),
            ("NIST, Technical Note 1297, Guidelines for Evaluating and Expressing the Uncertainty of NIST Measurement Results.", "https://www.nist.gov/pml/nist-technical-note-1297"),
            ("OpenStax, Biology 2e.", "https://openstax.org/books/biology-2e"),
        ],
        nodes=["Prepare plants", "Assign light", "Record growth", "Compare groups"],
        table=[["Element", "Proposed definition", "Reason"],
               ["Independent variable", "Assigned light condition", "Factor deliberately changed"],
               ["Dependent variable", "Change in plant height", "Response to be observed"],
               ["Controlled variables", "Water, soil and temperature", "Reduce alternative explanations"]],
        units=[["m", "metre", "Plant height"],
               ["s", "second", "Duration of light exposure"],
               ["K", "kelvin", "Ambient temperature"],
               ["lx", "lux", "Illuminance at the plant"]],
        sections=[
            ("Research question and hypothesis", [
                "Light supplies energy for photosynthesis, but the response of a plant also depends on water, nutrients and temperature [1]. This proposed study asks how seedlings of the same species grow under different controlled light conditions. It describes a protocol and does not report completed experimental results.",
                "The working hypothesis is that changing the duration of daily illumination changes seedling growth when other conditions remain comparable. The hypothesis would be evaluated against observations collected after the protocol begins."]),
            ("Variables and experimental units", [
                "The independent variable is the assigned light condition. The primary dependent variable is the change in height from the initial measurement. Leaf count could serve as a secondary observation if the counting rule is defined before the study begins.",
                "Each seedling is an experimental unit. Seedlings should come from the same species and a similar stage of development. Recording their initial condition allows later analysis to distinguish growth during the study from differences that existed beforehand."]),
            ("Controls and allocation", [
                "A control group would receive the normal illumination used for growing the seedlings. Other groups would receive the proposed alternative light conditions. Water volume, soil type, container size and ambient temperature should be kept as consistent as possible.",
                "Random allocation reduces the chance that healthier seedlings are systematically assigned to one group. Rotating container positions can reduce effects caused by uneven light or temperature within the growing area. Any unavoidable difference between positions should be recorded."]),
            ("Proposed measurement procedure", [
                "Measure each seedling from the soil surface to the highest growing point using the same ruler or measuring device. Take readings at consistent times and record the identifier of the plant, the date and the assigned condition. Use a written schedule to reduce missed observations.",
                "Repeat measurements across several plants in each group because individual seedlings vary biologically. The number of plants should be chosen before data collection, taking account of available space and the variability expected for the species."]),
            ("Uncertainty and analysis plan", [
                "Instrument resolution and differences in identifying the growing point contribute to measurement uncertainty [2]. The same observer should use the same measurement convention throughout, or multiple observers should compare their techniques before collecting the main data.",
                "The planned analysis would summarize each group using its mean and a measure of spread, while also showing individual observations. Missing plants and damaged seedlings should be reported with reasons. Excluding an observation solely because it disagrees with the hypothesis would bias the result."]),
            ("Interpretation and limitations", [
                "If the groups differ, the interpretation should consider whether controlled conditions were actually maintained. A lamp can increase temperature as well as illumination, creating a confounding factor. Monitoring temperature helps separate these explanations.",
                "The study would concern only the species and conditions included in the protocol. Results from a short indoor experiment could not automatically be generalized to other plants or to outdoor agriculture. Conclusions should remain proportional to the collected evidence."]),
            ("Reproducibility and reporting", [
                "A reproducible report would include the allocation procedure, measurement schedule, raw observations and analysis decisions. Photographs can supplement written measurements if scale and camera position are consistent, but they should not replace the recorded data.",
                "No observations are supplied with this proposal. Consequently, the report makes no claim about which light condition produced the greatest growth. Completing the experiment and reviewing the recorded data are necessary before drawing that conclusion."]),
        ],
    ),
    "humanities": dict(
        topic="Competing Interpretations of the Abolition of the Corn Laws",
        short="abolition of the Corn Laws",
        discipline="interpretive",
        refs=[
            ("UK Parliament, The Corn Laws.", "https://www.parliament.uk/about/living-heritage/transformingsociety/tradeindustry/importexport/overview/corn-laws/"),
            ("UK Parliament, Living Heritage: agriculture and trade.", "https://www.parliament.uk/about/living-heritage/transformingsociety/tradeindustry/importexport/"),
            ("The National Archives, education and historical sources.", "https://www.nationalarchives.gov.uk/education/"),
        ],
        nodes=["Identify sources", "Compare accounts", "Evaluate interests", "Form interpretation"],
        table=[["Perspective", "Question for the sources", "Limitation"],
               ["Political leadership", "Why did ministers change policy?", "Retrospective justification"],
               ["Commercial interests", "How did merchants organize support?", "Unequal access to public debate"],
               ["Consumers and workers", "How was food policy experienced?", "Fragmentary surviving testimony"]],
        units=[["Source", "historical evidence", "Document used to support an interpretation"],
               ["Context", "historical setting", "Conditions surrounding a decision"],
               ["Bias", "source perspective", "Interests affecting an account"],
               ["Archive", "preserved records", "Collection of surviving documents"]],
        sections=[
            ("Historical question", [
                "The repeal of the Corn Laws in 1846 changed the British regulation of imported grain and became a lasting reference point in debates about free trade [1]. Explaining repeal requires attention to parliamentary politics, organized campaigning and the pressures created by food shortages.",
                "This report compares interpretations of that change. It treats repeal as a political decision with several contributing causes, rather than assuming that a single interest or event fully explains the outcome."]),
            ("Sources and their perspectives", [
                "Parliamentary debates record how legislators publicly justified their positions. Campaign pamphlets show how supporters and opponents tried to persuade a wider public. Both kinds of source are valuable, but each was produced for a particular audience and purpose [2].",
                "Official records tend to preserve the voices of people with access to political institutions. The experiences of workers and rural households may be less directly represented. Comparing different genres of evidence helps reveal what any one collection leaves out."]),
            ("Political interpretation", [
                "One interpretation emphasizes divisions within the governing Conservative Party and the changing position of Robert Peel. From this perspective, leadership and parliamentary calculation were central to making repeal possible. The argument draws attention to the decisions through which pressure became legislation.",
                "However, focusing on ministers can understate the influence of movements outside Parliament. A change in leadership becomes more understandable when placed alongside public campaigns and the broader economic circumstances in which those decisions occurred."]),
            ("Economic and social interpretations", [
                "Another interpretation emphasizes the Anti-Corn Law League and commercial opposition to restrictions on grain imports. Manufacturers and merchants could present free trade as beneficial to consumers while also advancing their own economic interests. Those motives need not be mutually exclusive.",
                "Landowners who supported protection often argued that domestic agriculture and social stability would suffer from imported grain. Their claims should be evaluated in relation to the interests they defended. Describing either side solely through its public language would conceal conflicts within that side."]),
            ("Food shortages and urgency", [
                "The Irish famine and poor harvests increased the urgency of debates about food supply. An interpretation centered on crisis explains why repeal became possible at a particular moment. It also raises questions about the relationship between emergency policy and longer-term commitments to free trade.",
                "Crisis alone does not determine the form of a policy response. Governments can choose among several measures, and the available choices depend on existing institutions and political coalitions. The timing of repeal therefore needs to be connected to the preceding campaign."]),
            ("Evaluating competing explanations", [
                "The competing interpretations differ partly because they answer different questions. Some explain the long development of opposition to protection, while others explain the immediate parliamentary decision. Distinguishing these questions allows the accounts to complement one another.",
                "A persuasive synthesis would identify evidence capable of weakening its own explanation. If private correspondence contradicted a minister's public justification, for example, the interpretation of that minister's motives would need revision. Critical evaluation depends on this openness to contrary evidence [3]."]),
            ("Conclusion and historical significance", [
                "Repeal can be understood through the interaction of political leadership, organized economic interests and pressure from food shortages. Giving each factor a role does not require treating all factors as equally important in every phase of the decision.",
                "The historical significance of repeal also depends on whose experience is considered. Later celebrations of free trade should be distinguished from the more varied responses of people living through the change. A careful conclusion keeps those perspectives visible and ties its judgments to the available sources."]),
        ],
    ),
}
from portal.pdf_engine.subject_review import illustration, validate_example

# Additional subject-specific discussion, distributed across fixture pages.
EXTRA = {
"truss": [
"Triangular panels give a truss its geometric stability. Unlike a four-sided frame with pinned corners, a triangle cannot change shape unless the length of at least one side changes. This property allows slender steel members to carry loads efficiently across a span.",
"The choice between a through truss and a deck truss depends on clearance, drainage and the position of the roadway. In a through truss, vehicles travel between the main side frames. In a deck truss, the roadway lies above the supporting structure, which can simplify lateral bracing.",
"Support conditions must be represented consistently. A pinned support restrains movement in both planar directions, while a roller permits longitudinal movement caused by thermal expansion. Restraining both ends against expansion would introduce forces that the simple gravity model does not include.",
"Zero-force members are another useful feature of joint analysis. Such a member may carry no force under one loading arrangement but become active when the loading changes. It may also brace a longer member, so identifying it as inactive under a single load does not justify removing it.",
"Steel grades differ in yield strength, tensile strength and ductility. The designer should obtain these properties from the relevant material specification. Using a higher-strength grade does not necessarily increase stiffness, because the elastic modulus of common structural steels varies much less than their strength.",
"Built-up sections and rolled sections offer different fabrication advantages. A rolled section is usually simpler to obtain and detail, whereas a built-up section can place material farther from its centre and improve resistance to bending or buckling. Welding and inspection requirements influence that choice.",
"Deflection can be estimated by applying virtual work to the axial deformations of all members. The calculation sums the contribution of each member's extension or shortening. Members with large forces and long lengths generally contribute more to the displacement.",
"Fatigue deserves attention when vehicles repeatedly cross the bridge. Stress ranges and the number of cycles affect welded details even when the maximum stress remains below yield. Smooth transitions and accessible inspection points reduce the likelihood that small cracks will remain unnoticed.",
"Corrosion protection commonly combines suitable detailing with paint or galvanizing. Water should drain away from joints, and enclosed spaces should be sealed or made accessible. Maintenance planning should identify locations where debris can retain moisture against the steel.",
"Erection can create load paths that differ from those of the completed bridge. Temporary supports and lifting points therefore require their own analysis. A member that is stable after the deck and bracing are installed may need temporary restraint during assembly.",
"Wind acts on the exposed deck, vehicles and truss members. Horizontal bracing transfers these forces toward the bearings and foundations. Considering wind separately also helps establish whether a chord experiences a reversal between tension and compression.",
"The foundations receive vertical reactions and any horizontal forces transmitted by the bearings. Soil conditions, settlement and scour near water can alter support levels. Differential settlement introduces additional demands, particularly in structures with redundant members.",
"A preliminary comparison of alternatives should use the same span, loading and material assumptions. Recording mass, estimated deflection, connection complexity and maintenance access in a consistent format prevents an apparently lighter option from being selected without considering its drawbacks.",
"Dimension checks provide a simple review of the calculations. Dividing force by area must produce pressure, and multiplying strain by length must produce a change in length. These checks do not prove that the structural model is complete, but they reveal inconsistent substitutions.",
"The final arrangement should coordinate structural requirements with construction tolerances. Bolt-hole alignment, member straightness and bearing positions affect how the assembled bridge behaves. Clear drawings and a defined inspection sequence connect the analytical model to practical fabrication.",
"Service inspections should look for deformation, loose fasteners, coating damage and unusual movement at bearings. Comparing successive inspections helps distinguish stable conditions from progressive deterioration. The inspection plan is therefore part of the bridge design rather than an activity added only after damage appears.",
],
"motor": [
"The stator winding is distributed around the air gap so that balanced phase currents create a travelling field. Reversing the sequence of any two supply phases reverses the direction of this field and therefore reverses the motor's direction of rotation.",
"A squirrel-cage rotor contains conducting bars joined by end rings. Its simple construction makes it robust, although the rotor bar geometry still affects starting current, starting torque and efficiency. A wound rotor permits external resistance to be connected during starting.",
"The air gap influences the magnetizing current. A larger gap requires more current to establish the magnetic field, which can reduce the power factor. Mechanical design must nevertheless maintain sufficient clearance between the rotor and stator.",
"Rotor frequency decreases as the machine accelerates. At the instant of connection, the rotor sees the full supply frequency; near normal running speed, the induced frequency is much smaller. This change also alters rotor leakage reactance during the starting period.",
"Electrical transients and mechanical transients occur on different time scales. Flux and current can change rapidly after switching, whereas the speed of a large rotating load usually changes more slowly. A detailed model may need to represent both effects.",
"Direct numerical integration replaces the continuous torque balance with a sequence of small time steps. At each step, the net torque determines the change in speed. The updated speed then determines slip and the next value of electromagnetic torque.",
"Load characteristics influence the final operating point. A fan often requires torque that rises strongly with speed, while a lifting mechanism may impose an approximately constant torque. The intersection of motor and load torque curves identifies possible steady operation.",
"Protection should distinguish a normal acceleration from a stalled rotor. Overload relays, temperature sensors and short-circuit protection address different fault conditions. Their settings need to reflect the motor rating and the expected starting duty.",
"Cooling depends on the motor's construction and speed. A shaft-mounted fan moves less air at low speed, so continuous low-speed operation may require additional cooling or reduced load. This consideration is important for variable-speed applications.",
"Power factor and efficiency vary with loading. Selecting a much larger motor than required can leave it operating under light load for long periods. The selection should consider the actual duty cycle, starting requirements and available supply.",
"Harmonic components from an inverter can increase losses and produce torque ripple. Filtering, cable selection and appropriate switching strategies can reduce these effects. The drive and motor should therefore be considered as a combined system.",
"Before interpreting a simulated speed curve, check its initial value and final equilibrium. The initial slope should agree with the net starting torque divided by inertia. At equilibrium, the calculated acceleration should approach zero.",
],
"normalization": [
"Insertion anomalies occur when a fact cannot be stored without also supplying an unrelated fact. Deletion anomalies occur when removing one record unintentionally removes the only stored description of another entity. Separating entities reduces both problems.",
"A candidate key may contain several attributes. In an enrolment example, the combination of student and course can identify an enrolment even though neither attribute identifies it alone. The choice of key determines which dependencies are considered partial.",
"Armstrong's axioms provide rules for deriving additional dependencies. Reflexivity, augmentation and transitivity can be applied repeatedly to obtain a closure. These rules allow a designer to reason about dependencies without enumerating every possible database instance.",
"A relation can satisfy third normal form while retaining some redundancy if it has overlapping candidate keys. Boyce–Codd normal form addresses this situation by applying a stricter condition to determinants. The distinction matters mainly when several candidate keys share attributes.",
"Dependency preservation means that the original constraints can be checked within the decomposed relations. If a dependency spans multiple tables, enforcing it may require a join or an additional application check. This can make updates more complicated.",
"Surrogate keys simplify references but do not replace the constraints of the underlying data. If an external identifier must remain unique, the schema should still declare a uniqueness constraint on that identifier.",
"Indexes can improve retrieval after decomposition, especially for columns used in joins. Each additional index also consumes storage and must be updated when data changes. Index selection should follow the queries that the application actually performs.",
"Transactions keep related changes consistent. Moving information between tables during a migration should occur within a transaction, with checks that compare the original and reconstructed data before the migration is accepted.",
"Null values require careful interpretation. A missing instructor and an instructor who is not applicable are different situations. Defining whether an attribute permits nulls helps prevent ambiguous records and unexpected query results.",
"Denormalization may be justified for reporting systems that repeatedly read the same combined information. Such a decision should identify how copied data will remain synchronized and who is responsible for correcting discrepancies.",
"Testing a migration with an empty database checks that the schema can be created, but it does not show that existing records survive transformation. A separate test should populate the original schema with representative records, including duplicates and missing optional values.",
"The relational model separates logical organization from physical storage. This separation allows indexes or storage layouts to change while preserving the meaning of queries, provided that the declared relations and constraints remain the same.",
],
"algorithm": [
"The order of first appearance gives the output a deterministic arrangement. A consumer comparing two runs receives the same ordering whenever the input ordering is the same. This property is useful when reviewing logs or writing regression tests.",
"If the required summary were a maximum rather than a sum, the update operation could be replaced while retaining the same dictionary structure. The chosen operation must still be associative if partial summaries are to be combined later.",
"Negative values are acceptable for signed adjustments because they can be added to an existing total. If the application represents counts that cannot be negative, validation should reject such values and identify the offending event.",
"Memory consumption depends on the number of distinct keys rather than solely on the number of events. A long stream containing a small set of repeated sources can therefore be summarized compactly, while a stream of unique identifiers retains nearly every input.",
"A window-based implementation can emit completed groups when a time boundary is reached. Events arriving after that boundary require a defined policy: they may be rejected, placed in a correction output or used to reopen the window.",
"Hash collisions affect running time even though they do not change the meaning of dictionary lookup. The expected linear bound assumes that keys are distributed reasonably and that computing a hash is inexpensive relative to the input.",
"Parallel aggregation can divide the stream among workers and merge their local mappings. The merge operation must preserve the same combination rules. If output ordering matters, each worker also needs to retain information about the original positions.",
"A reference implementation can use a simple list and scan it for each event. Although inefficient for large inputs, this reference is easy to understand and can serve as an independent comparison during testing on small sequences.",
"Property-based tests can generate many input sequences and check that the sum of all output values equals the sum of all input values. They can also verify that processing two partitions and merging the results agrees with processing the complete sequence.",
"The algorithm does not itself recover missing sensor events. It summarizes only the events it receives. Detecting loss would require sequence numbers, timestamps or another source of information about expected deliveries.",
"Logging invalid events should avoid storing unnecessary sensitive payload data. Recording an error category and a position in the input is often sufficient for diagnosis, while preserving the privacy of the original stream.",
"The proposed design is most suitable when the summary retains everything the consumer needs. If later analysis requires individual timing or the distribution of values within a group, the system should preserve the original events alongside the aggregate.",
],
"mathematics": [
"The eigenspace associated with an eigenvalue consists of all vectors satisfying the rearranged equation, including zero. It is a subspace because linear combinations of solutions remain solutions. Only its nonzero members are called eigenvectors.",
"Algebraic multiplicity counts how often a root occurs in the characteristic polynomial. Geometric multiplicity is the dimension of the corresponding eigenspace. Geometric multiplicity cannot exceed algebraic multiplicity, and a difference between them prevents diagonalization.",
"Real symmetric matrices have particularly useful properties: their eigenvalues are real, and eigenvectors belonging to different eigenvalues are orthogonal. They admit an orthonormal basis of eigenvectors, which simplifies many calculations in mechanics and data analysis.",
"The characteristic polynomial is unchanged by a similarity transformation. Consequently, changing coordinates does not alter the eigenvalues. This invariance supports the interpretation of eigenvalues as properties of the linear transformation itself.",
"If a matrix is triangular, its determinant is the product of its diagonal entries. Applying the same observation after subtracting the unknown scalar from the diagonal shows that the diagonal entries of a triangular matrix are its eigenvalues.",
"Eigenvectors are not unique in length or direction along their line. Multiplying an eigenvector by any nonzero scalar produces another eigenvector for the same eigenvalue. Normalization chooses a convenient representative without changing the underlying direction.",
"The power method repeatedly applies a matrix to a starting vector and rescales the result. Under suitable conditions, the iteration approaches an eigenvector associated with the dominant eigenvalue. It may fail to converge for an unsuitable starting vector or for eigenvalues of equal magnitude.",
"For numerical work, explicitly forming a characteristic polynomial can be less stable than applying iterative matrix algorithms. The polynomial remains valuable for understanding small examples and proving properties, while larger computations generally use other methods.",
"A zero eigenvalue means that the matrix has a nontrivial kernel. The corresponding eigenvectors are mapped to zero, and the matrix is not invertible. Conversely, if every eigenvalue is nonzero, the linear transformation is invertible.",
"Complex eigenvalues of a real matrix occur in conjugate pairs. They often describe rotational behavior, as in a two-dimensional rotation. Discarding them would lose information about the transformation.",
"In a discrete dynamical system, repeatedly applying a transformation multiplies each eigenvector component by the corresponding eigenvalue. Components whose eigenvalue magnitude is less than one decay, while those with magnitude greater than one grow.",
"The relationship between a determinant and eigenvalues also helps explain volume changes. The determinant gives the signed factor by which a linear transformation scales volume. It can therefore be interpreted through the combined scaling represented by the eigenvalues.",
],
"experiment": [
"Before starting, conduct a small pilot to check that the containers, lighting equipment and measurement procedure work as intended. Data from a pilot should be identified separately if they are not part of the final study.",
"Use the same type of water and the same watering schedule for all groups. If soil moisture differs substantially among containers, record that difference rather than assuming that equal watering produced identical conditions.",
"Light intensity can vary with distance from the source. Position the lamps consistently and check illumination at the level of the plants. A timer can control exposure duration and reduce variation caused by manual switching.",
"Label containers with identifiers that remain readable throughout the study. Keeping the allocation list separate from the measurement sheet can allow the person taking measurements to work without knowing each plant's assigned condition.",
"Define the observation period in advance. Stopping early because an apparent difference has emerged can exaggerate chance variation. A fixed schedule also makes comparisons between plants more consistent.",
"If destructive measurements such as dry mass are planned, they should occur only at the end of the study. Non-destructive measurements can track the same plant over time and reveal the pattern of growth.",
"Plants sharing a tray or a lighting fixture may experience common influences. The analysis should recognize this grouping, because several plants in one shared environment are not necessarily independent replicates.",
"Record calibration checks for rulers, balances and light meters along with instrument resolution. When an instrument is replaced during the study, compare readings from the old and new instruments before continuing.",
"A graph of individual growth trajectories can reveal unusual patterns that group averages conceal. Any visualization should identify the units and distinguish missing observations from actual zero values.",
"The conclusion should address the original hypothesis directly and state the limits of generalization. If the observed variation is large, collecting additional data may be more appropriate than making a strong claim.",
"Dispose of or retain plant material according to the laboratory's normal procedures. Keep electrical lighting equipment away from spilled water, and ensure that the growing area remains safe throughout the proposed experiment.",
"Store the protocol, allocation record and raw data together. Documentation of changes to the environment, including equipment failures, helps explain unexpected observations and supports replication by another class or investigator.",
],
"humanities": [
"The Corn Laws regulated imported grain through restrictions intended to protect domestic agriculture. Their operation changed over time, so a discussion of repeal should distinguish the original postwar legislation from the arrangements in force during the final crisis.",
"Support for repeal brought together people whose reasons differed. Some emphasized the price of food, others the principles of political economy, and others the possibility of reducing social unrest. A shared vote did not imply a single unified political program.",
"The language of parliamentary speeches often appealed to the national interest. Reading those speeches alongside correspondence and local reporting can show how public claims related to private concerns and to the expectations of particular constituencies.",
"The Anti-Corn Law League used meetings, publications and electoral organization to spread its arguments. Its effectiveness is important to interpretations that emphasize civil society. Nevertheless, the ability to organize and publicize a campaign was itself unevenly distributed.",
"Protectionist arguments were not limited to defending personal income. Some speakers connected agriculture with rural employment, national security and the established social order. Taking these arguments seriously helps explain why repeal produced such a deep political division.",
"The famine in Ireland created an urgent moral and administrative challenge. Repeal did not immediately provide sufficient food to those who were suffering, and later interpretations have debated the relationship between commercial policy and government relief.",
"Political consequences continued after the vote. The division among Conservatives affected party organization and the formation of subsequent governments. These consequences should be separated analytically from the causes that made repeal possible.",
"Economic interpretations can examine prices, wages and trade, but surviving evidence does not always isolate the effect of a single law. Weather, population and other policy changes also influenced living conditions during the same period.",
"A source's proximity to an event does not guarantee neutrality. Participants may have had detailed knowledge while also seeking to defend their own actions. Later historians may offer broader comparisons while relying on an incomplete documentary record.",
"Teaching these competing interpretations encourages students to connect claims with specific evidence. A useful exercise is to compare two accounts of the same decision and identify the assumptions that lead their authors to different conclusions.",
"The case also illustrates a broader question about policy change: whether institutions respond primarily to ideas, to organized interests or to emergencies. The abolition of the Corn Laws allows each of these explanations to be examined within one connected historical episode.",
"Any synthesis should preserve uncertainty where the evidence is incomplete. Acknowledging uncertainty does not prevent a reasoned judgment; it clarifies which parts of that judgment are firmly supported and which remain open to debate.",
],
}


REVIEWS = {
"truss": [
 ("Deck loads", "Transfer through floor beams", "Trace the complete load path"),
 ("Support reactions", "Apply global equilibrium", "Compare reactions with applied loads"),
 ("Joint forces", "Resolve horizontal and vertical components", "Check signs at adjacent joints"),
 ("Member arrangement", "Examine triangular panels", "Check for mechanisms"),
 ("Tensile members", "Evaluate net cross-sectional area", "Compare stress with material resistance"),
 ("Compression members", "Evaluate effective lengths", "Check buckling and lateral restraint"),
 ("Connections", "Inspect bolts, welds and gusset plates", "Account for eccentricity"),
 ("Service conditions", "Estimate deformation under working loads", "Compare deflection with project limits"),
 ("Wind actions", "Transfer horizontal forces through bracing", "Check possible force reversals"),
 ("Thermal movement", "Allow expansion at suitable bearings", "Review restraint assumptions"),
 ("Fabrication", "Detail sections and connection geometry", "Coordinate drawings and tolerances"),
 ("Erection", "Provide temporary stability", "Analyze intermediate construction stages"),
 ("Durability", "Protect steel against moisture", "Provide drainage and inspection access"),
 ("Foundations", "Transmit bearing forces into supports", "Assess settlement and scour"),
 ("Fatigue", "Identify repeated stress ranges", "Inspect critical welded details"),
 ("Final verification", "Compare independent calculation methods", "Document unresolved design limitations"),
],
"motor": [
 ("Supply", "Establish frequency and phase sequence", "Confirm balanced operating conditions"),
 ("Stator", "Create the rotating magnetic field", "Check winding and insulation requirements"),
 ("Rotor", "Induce current through relative motion", "Account for rotor resistance"),
 ("Starting", "Select direct or reduced-voltage starting", "Compare starting torque with load torque"),
 ("Drive control", "Adjust frequency through an inverter", "Maintain suitable magnetic flux"),
 ("Mechanical load", "Determine inertia and opposing torque", "Check acceleration throughout startup"),
 ("Thermal behavior", "Estimate losses during operation", "Review repeated starting duty"),
 ("Protection", "Detect overload and stalled conditions", "Coordinate protective device settings"),
 ("Transient solution", "Integrate the torque balance", "Repeat with a smaller time step"),
 ("Steady operation", "Locate balance between driving and load torque", "Verify slip and output power"),
 ("Cooling", "Determine airflow at operating speed", "Consider continuous low-speed duty"),
 ("Validation", "Compare predictions with documented data", "Separate assumptions from observations"),
],
"normalization": [
 ("Attributes", "Identify individual stored facts", "Remove repeating groups"),
 ("Primary keys", "Choose identifiers for each relation", "Reject duplicate identifiers"),
 ("Dependencies", "Record application-specific rules", "Confirm rules with domain requirements"),
 ("Partial dependencies", "Examine composite candidate keys", "Separate partially dependent attributes"),
 ("Transitive dependencies", "Trace relationships among non-key attributes", "Move independent facts into separate relations"),
 ("Decomposition", "Divide relations according to dependencies", "Verify reconstruction through joins"),
 ("Foreign keys", "Link child records to parent records", "Enable constraint enforcement"),
 ("Updates", "Change each fact in one location", "Check consistency within transactions"),
 ("Queries", "Join related tables when retrieving data", "Review indexes for frequent operations"),
 ("Migration", "Transfer existing records into new relations", "Compare original and restored information"),
 ("Missing values", "Define permitted null attributes", "Distinguish unknown and inapplicable data"),
 ("Maintenance", "Document reasons for each constraint", "Review dependencies when requirements change"),
],
"algorithm": [
 ("Input sequence", "Read events in arrival order", "Handle an empty sequence"),
 ("Key validation", "Require identifiers usable as dictionary keys", "Report unsupported key types"),
 ("Aggregation", "Accumulate values belonging to each key", "Confirm addition preserves meaning"),
 ("Output ordering", "Retain the first appearance of each key", "Compare repeated executions"),
 ("Memory use", "Store one entry per distinct key", "Set limits for unbounded streams"),
 ("Delayed events", "Determine whether a window remains open", "Define handling of late arrivals"),
 ("Duplicate delivery", "Identify repeated event identifiers", "Prevent unintended double counting"),
 ("Invalid values", "Check values before aggregation", "Report the position of invalid input"),
 ("Parallel processing", "Combine local summaries from workers", "Preserve ordering information if required"),
 ("Testing", "Compare results with a simple reference", "Include distinct and repeated keys"),
 ("Complexity", "Count dictionary operations and stored keys", "State assumptions about hashing"),
 ("Deployment", "Choose suitable window and retention policies", "Monitor resource use without exposing payloads"),
],
"mathematics": [
 ("Linear transformation", "Use a square array to represent transformation", "Check the chosen coordinate basis"),
 ("Eigenvectors", "Find directions preserved under transformation", "Exclude the zero vector"),
 ("Characteristic polynomial", "Calculate the characteristic determinant", "Substitute roots into the polynomial"),
 ("Eigenspaces", "Solve the corresponding homogeneous system", "Identify independent free variables"),
 ("Multiplicity", "Compare polynomial roots and eigenspace dimensions", "Determine whether diagonalization is possible"),
 ("Diagonal representation", "Collect independent eigenvectors into a basis", "Recover the original linear transformation"),
 ("Symmetric matrices", "Use orthogonality of distinct eigenspaces", "Normalize the resulting basis"),
 ("Complex spectrum", "Consider roots over complex numbers", "Pair conjugate eigenvalues"),
 ("Iterative computation", "Apply the matrix and rescale repeatedly", "Measure the residual"),
 ("Dynamical behavior", "Follow components along eigenvectors", "Distinguish growth from decay"),
 ("Singular transformations", "Identify eigenvalues equal to zero", "Relate them to a nontrivial kernel"),
 ("Verification", "Compare transformed vectors with scaled vectors", "Check trace and determinant"),
],
"experiment": [
 ("Seedling selection", "Choose plants of the same species", "Record initial differences"),
 ("Allocation", "Assign seedlings randomly to groups", "Retain the allocation record"),
 ("Illumination", "Set the assigned light conditions", "Check exposure using a timer"),
 ("Watering", "Apply a consistent watering schedule", "Note differences in soil moisture"),
 ("Temperature", "Monitor conditions near the plants", "Identify heating caused by lamps"),
 ("Height measurement", "Use a consistent starting point", "Record instrument resolution"),
 ("Replication", "Include several plants in each group", "Recognize shared environmental influences"),
 ("Data recording", "Preserve original observations", "Document corrections and missing entries"),
 ("Analysis", "Summarize groups and individual variation", "Follow the predefined analysis plan"),
 ("Safety", "Keep water away from electrical equipment", "Follow laboratory procedures"),
 ("Interpretation", "Consider confounding factors", "Limit conclusions to studied conditions"),
 ("Replication", "Publish the protocol and recorded data", "Report deviations from the procedure"),
],
"humanities": [
 ("Parliamentary debates", "Examine public justifications for repeal", "Consider the audience of each speech"),
 ("Campaign publications", "Identify arguments circulated by reformers", "Compare circulation and authorship"),
 ("Ministerial leadership", "Trace changes within the governing party", "Compare public and private accounts"),
 ("Commercial interests", "Examine support from manufacturers and merchants", "Distinguish economic and moral arguments"),
 ("Agricultural interests", "Examine arguments for continued protection", "Recognize differences among landowners"),
 ("Food shortages", "Place repeal within the context of famine", "Separate immediate pressures from long-term causes"),
 ("Workers and consumers", "Seek evidence of everyday experience", "Consider gaps in surviving records"),
 ("Political consequences", "Follow subsequent changes in party organization", "Distinguish causes from consequences"),
 ("Economic consequences", "Compare accounts of trade and prices", "Consider other simultaneous changes"),
 ("Historical archives", "Assess how documents were preserved", "Look for underrepresented perspectives"),
 ("Competing interpretations", "Identify the question each account addresses", "Evaluate evidence that challenges each account"),
 ("Synthesis", "Relate institutions to individual decisions", "State remaining uncertainty"),
],
}

def build(key, d):
    from portal.pdf_engine.planner import section_plan
    from portal.pdf_engine.report import seed
    from portal.pdf_engine.quality_gate import validate_and_polish_plan
    from portal.pdf_engine.library_content import chapters

    spec = TOPICS[key]
    kind = d["kind"]
    sections = spec["sections"]
    layout = section_plan(kind, d["pages"])
    count = len(layout)
    body = []
    refs = spec["refs"]
    pool = EXTRA[key]

    for i, group in enumerate(layout):
        heading, paragraphs = sections[i % len(sections)]
        if i >= len(sections):
            heading = heading + " and further considerations"
        blocks = [("h", heading)] if kind == "mini" else []
        blocks.extend(("p", text) for text in paragraphs)
        if i == 0:
            blocks.append(("table", copy.deepcopy(spec["table"]), [.25, .32, .43],
                           "Concepts and definitions for " + spec["short"]))
        equations = spec.get("equations", [])
        if equations and i < len(equations):
            blocks.append(("eq", equations[i]))
        if i == 1:
            blocks.append(("fig", "flow", "Sequence of analysis for " + spec["short"] + ".", list(spec["nodes"])))
            blocks.append(("p", f"The diagram summarizes the sequence used to examine {spec['short']}. Each stage supplies information for the following stage, and a question raised later in the analysis may require an earlier assumption to be reconsidered."))
        if i == 2 and spec.get("formula"):
            blocks.append(("p", illustration(spec["formula"]) + " " + spec["formula"]["assumption"]))
        if i == 2 and spec.get("code"):
            blocks.append(("code", spec["code"], "Illustrative implementation"))
        if i == 3 and d.get("notes"):
            blocks.append(("p", "The supplied notes specify the following scope for this report: " + d["notes"]))

        # Distribute unused sections and additional discussion across shorter reports.
        remaining = []
        for extra_heading, extra_paragraphs in sections[count:]:
            remaining.extend(extra_paragraphs)
        for j, text in enumerate(remaining):
            if j % count == i:
                blocks.append(("p", text))
        share = [text for j, text in enumerate(pool) if j % count == i]
        for j in range(0, len(share), 2):
            blocks.append(("p", " ".join(share[j:j + 2])))

        rows = [list(row) for j, row in enumerate(REVIEWS[key]) if j % count == i]
        if rows:
            blocks.append(("table", [["Review item", "Analytical approach", "Verification criterion"], *rows],
                           [.23, .39, .38], "Review criteria: " + heading.lower()))
        blocks.append(("p", f"The discussion in this section is informed by the selected literature [{i % len(refs) + 1}]."))

        if kind == "mini":
            chapter = group[0]
            name = chapters[chapter]
            if chapter == 2:
                name = "Design and Technical Analysis"
            label = f"Chapter {chapter + 1}" + (" / continued" if group[1] else "")
        else:
            heads = seed[kind]["sections"]
            name = heads[group[0]]
            label = ""
        body.append((name, label, blocks))

    if kind != "mini":
        # The opening page of these report types shares space with course details.
        first_blocks = body[0][2]
        moved = [b for b in first_blocks if b[0] != "p"]
        body[0] = (body[0][0], body[0][1], [b for b in first_blocks if b[0] == "p"])
        if moved and len(body) > 1:
            body[1][2].extend(moved)

    conclusion = [
        ("p", f"This report examined {spec['short']} by relating its central concepts to a structured analysis. The discussion separates the available evidence from the assumptions introduced to explain the subject."),
        ("p", f"The analysis also identifies the limits of its approach. Conclusions about {spec['short']} remain dependent on the stated scope, and applying them to a different situation requires the relevant evidence and conditions to be reviewed again."),
        ("p", "A final review should check that each claim is supported, that the chosen method is appropriate and that alternative explanations or designs have been considered. These checks make the reasoning easier to evaluate and reproduce."),
        ("p", f"The principal considerations identified for {spec['short']} include " +
         ", ".join(row[0].lower() for row in REVIEWS[key][:3]) +
         ". Considering these aspects together helps connect the opening question to the analysis developed in the individual sections."),
        ("p", "Further work should begin by collecting evidence specific to the intended application. " +
         REVIEWS[key][-1][1] + " would provide a useful next step. " +
         REVIEWS[key][-2][1] + " would complement that review and help determine whether the conclusions remain appropriate."),
        ("p", "The references provide starting points for readers who wish to examine the underlying principles in greater detail. "
         "Any extension of this report should preserve the distinction between established principles, illustrative reasoning and findings supported by direct evidence."),
    ]
    plan = dict(title=d["input"], titleSuggestion="", body=body, unresolvedQuestions=[])
    if kind == "mini":
        abstract = []
        for idx in (0, 1, 3, len(sections) - 1):
            text = " ".join(sections[idx][1])
            import re
            abstract.append(("p", re.sub(r"\s*\[\d+\]", "", text)))
        abstract.append(("table", [
            ["Aspect", "Approach", "Purpose"],
            ["Scope", "Define the subject and its boundaries", "Establish what the report examines"],
            ["Method", "Apply subject-specific principles", "Make the analysis reproducible"],
            ["Review", "Examine assumptions and limitations", "Determine where conclusions apply"],
        ], [.2, .4, .4], "Overview of the report approach"))
        plan.update(abstract=abstract, units=copy.deepcopy(spec["units"]),
                    bodyStart=8 if d["pages"] == 12 else 9)
        conclusion.append(("table", [
            ["Closing consideration", "Recommended action"],
            [REVIEWS[key][0][0] + " assessment", REVIEWS[key][0][2]],
            [REVIEWS[key][1][0] + " assessment", REVIEWS[key][1][2]],
            ["Future application", "Collect evidence for the intended setting"],
        ], [.38, .62], "Summary of recommendations for further review"))
        plan["body"].append(("Conclusion", "", conclusion + [("h", "References")] +
                             [("ref", f"[{i}]", title, url) for i, (title, url) in enumerate(refs, 1)]))
    else:
        plan["refs"] = [f"{title}  {url}" if url else title for title, url in refs]
    if spec.get("formula"):
        plan["workedFormula"] = copy.deepcopy(spec["formula"])
        validate_example(plan)
    plan = validate_and_polish_plan(kind, plan)
    contract = evidence.build_contract(d)
    plan["evidenceContract"] = evidence.seal(contract)
    plan["evidenceLedger"] = evidence.build_ledger(plan, d, contract)
    return plan

def fit(key, d, plan, template):
    """Adjust offline fixture density using the unchanged PDF quality checks."""
    import re
    from portal import routes_assignments as routes

    plan = copy.deepcopy(plan)
    kind = d["kind"]
    start = int(plan.get("bodyStart", 9)) if kind == "mini" else 2
    additions = {}
    reviews = REVIEWS[key]

    def insert(blocks, block):
        if any(b[0] == "ref" for b in blocks):
            pos = next((i for i, b in enumerate(blocks) if b[0] == "h" and b[1] == "References"), len(blocks))
            blocks.insert(pos, block)
        else:
            blocks.append(block)

    for iteration in range(40):
        try:
            routes._render_binaries_sync(d, copy.deepcopy(plan), list(routes.STYLES), template)
            return plan
        except routes._QualityAuditError as exc:
            pages = {}
            for _, message in exc.failures:
                match = re.search(r"Page (\d+): sparse", message)
                if not match:
                    raise
                pages[int(match.group(1))] = message
            for num in pages:
                idx = num - start
                if not 0 <= idx < len(plan["body"]):
                    raise
                blocks = plan["body"][idx][2]
                attempt = additions.get(idx, 0)
                additions[idx] = attempt + 1
                a = reviews[idx % len(reviews)]
                b = reviews[(idx + 3) % len(reviews)]
                heading = sections_heading(plan, idx)
                if attempt == 0 and not any(x[0] == "fig" for x in blocks) and not (kind != "mini" and idx == 0):
                    figure = ("fig", "compare", f"Comparison of review considerations for {heading.lower()}.", {
                        "leftTitle": a[0], "rightTitle": b[0],
                        "leftPoints": [a[1], a[2]],
                        "rightPoints": [b[1], b[2]],
                    })
                    insert(blocks, figure)
                else:
                    item = reviews[(idx + attempt * 2) % len(reviews)]
                    variants = [
                        f"An independent reviewer examining {item[0].lower()} would begin with the following action: {item[1].lower()}. The next step would be to {item[2].lower()}, recording any discrepancy and the evidence used to resolve it.",
                        f"The treatment of {item[0].lower()} also affects how the findings should be communicated. A clear account identifies the relevant conditions, explains why the chosen approach is suitable, and states which questions remain open for {TOPICS[key]['short']}.",
                        f"Consider a change in the conditions surrounding {item[0].lower()}. If the available information no longer supports the original approach, the reviewer should revisit {item[2].lower()} before extending the conclusion. This keeps the recommendation tied to the scope of the analysis.",
                        f"For {heading.lower()}, the relationship to {item[0].lower()} can be documented through a short sequence of decisions. First identify the information required; then {item[1].lower()}; finally compare the outcome with the stated objective and explain any remaining uncertainty.",
                    ]
                    insert(blocks, ("p", variants[min(attempt, len(variants) - 1)]))
        except ValueError as exc:
            match = re.search(r"(?:Content on page|page)\s+(\d+)", str(exc), re.I)
            if not match or not any(word in str(exc).lower() for word in ("too long", "overflow")):
                raise
            num = int(match.group(1))
            idx = num - start
            if not 0 <= idx < len(plan["body"]):
                raise
            blocks = plan["body"][idx][2]
            candidates = [i for i, b in enumerate(blocks) if b[0] == "p"]
            # Preserve the opening explanation and any detailed calculation.
            removable = [
                i for i in candidates[2:]
                if not re.search(r"\d|supplied notes", blocks[i][1])
            ]
            if removable:
                blocks.pop(removable[-1])
                continue
            moved = next((i for i in range(len(blocks) - 1, -1, -1)
                          if blocks[i][0] in ("fig", "table")), None)
            if moved is not None and idx + 1 < len(plan["body"]):
                block = blocks.pop(moved)
                insert(plan["body"][idx + 1][2], block)
                continue
            raise
    raise ValueError(f"Could not fit offline fixture {key} to the required pages.")


def sections_heading(plan, idx):
    name, _, blocks = plan["body"][idx]
    for block in blocks:
        if block[0] == "h":
            return str(block[1])
    return str(name)
