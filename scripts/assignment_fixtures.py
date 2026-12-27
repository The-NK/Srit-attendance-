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
                "Consider an illustrative four-pole induction motor supplied at 50 Hz and running at 1450 rpm. The synchronous speed is Ns = 120 × 50 / 4 = 1500 rpm. The slip is s = (1500 − 1450) / 1500 = 3.33%, and the rotor frequency is approximately 1.67 Hz.",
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
               ["Eigenvector", "Nonzero direction preserved by transformation", "Apply the matrix"],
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
