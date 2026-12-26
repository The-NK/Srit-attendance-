"""Opt-in database example adapted from the supplied v9 reference."""

from .database_demo import DDL, QUERY, run_demo


def build():
    def p(x):
        return ("p", x)

    def h(x):
        return ("h", x)

    def tab(title, rows, widths):
        return ("table", rows, widths, title)

    def fig(key, caption, payload):
        return ("fig", key, caption, payload)

    def code(src, label=""):
        return ("code", src, label) if label else ("code", src)

    def page(ch, part, blocks):
        name = [
            "Introduction",
            "Literature Review",
            "Relational Schema Design and SQL",
            "Operation and Analysis",
        ][ch - 1]
        return (name, "Chapter " + str(ch) + (" / continued" if part else ""), blocks)

    refs = [
        (
            "MIT OpenCourseWare. 6.830 Database Systems, Lecture 3: Schema Design.",
            "https://ocw.mit.edu/courses/6-830-database-systems-fall-2010/pages/readings/lec3/",
        ),
        (
            "PostgreSQL Documentation. Data Definition: Constraints.",
            "https://www.postgresql.org/docs/current/ddl-constraints.html",
        ),
        (
            "SQLite Documentation. Foreign Key Support.",
            "https://www.sqlite.org/foreignkeys.html",
        ),
        (
            "SQLite Documentation. EXPLAIN QUERY PLAN.",
            "https://www.sqlite.org/eqp.html",
        ),
        (
            "United Nations. Sustainable Development Goal 9.",
            "https://sdgs.un.org/goals/goal9",
        ),
    ]
    title = "Relational Database Normalization for E-Commerce Order Management"
    abstract = [
        p(
            """An online store must retain the exact details of a sale while allowing product names and current catalogue prices to change. A flat order sheet mixes these unrelated facts, which creates redundant values and makes updates difficult to reason about. This project presents a small relational design in which each fact has an appropriate home."""
        ),
        p(
            """The method starts from a composite order-line key, identifies functional dependencies, removes partial and transitive dependencies, and checks the resulting relations against BCNF under explicitly stated business rules. The normalized design is implemented in SQLite using four relations and enforced primary, foreign and check constraints. The test dataset is synthetic; no real customer records are used."""
        ),
        p(
            f"""In the executed in-memory example, three customers, three orders, four products and six line items produce order totals of 5,500, 5,500 and 11,000 cents. Negative tests reject orphan orders, zero quantities and duplicate lines. A catalogue price change leaves the recorded sale price unchanged. These checks demonstrate the modeled constraints rather than claiming production reliability."""
        ),
        p(
            """A separate illustrative fixed-width calculation compares 50,000 flat order lines occupying 12,000,000 bytes with four normalized relations totaling 2,780,000 bytes. The calculated raw tuple reduction is 76.83%. It excludes indexes, compression, page headers and storage-engine overhead. No query latency benchmark is claimed."""
        ),
        tab(
            "Project method and verified outcomes",
            [
                ["Method", "Scope", "Result"],
                ["FD decomposition", "Four relations", "Keys and relationships"],
                ["SQLite checks", "Synthetic records", "3 negative tests rejected"],
                ["Tuple estimate", "Declared widths", "76.83% reduction"],
            ],
            [0.30, 0.38, 0.32],
        ),
    ]
    units = [
        ["FD", "Functional dependency", "A determinant fixes another attribute"],
        ["PK", "Primary key", "Unique non-null row identifier"],
        ["FK", "Foreign key", "Reference to an existing parent key"],
        ["B", "Byte", "Assumed raw tuple widths"],
        ["MB", "Megabyte (decimal)", "One million bytes"],
        ["NF", "Normal form", "Schema constraint property"],
    ]
    body = []
    body.append(
        page(
            1,
            0,
            [
                h("1.1 Overview and project objective"),
                p(
                    """A purchase is not simply a product lookup. It records a customer, the order date, one or more items, quantities and the prices agreed when payment was made. If all of this information is stored in one wide row per item, the customer name and catalogue information recur whenever another item is purchased. Changing a master attribute then requires deciding which rows represent the present and which represent historical facts."""
                ),
                p(
                    """The study asks whether a small normalized schema can represent the same sales without repeating master data, while still reconstructing the order-line view. Its objectives are to identify a candidate key for the flat relation, derive a set of dependencies from explicit assumptions, decompose the relation, write SQL constraints, and execute a reproducible set of acceptance checks. A fixed-width sizing example provides a separate, transparent engineering comparison."""
                ),
                p(
                    """The scope is deliberately limited to order management. Suppliers, shipments, tax rules, multiple currencies, stock reservations and refunds are outside the model. These exclusions prevent claims that a simplified classroom schema captures all production needs. The project demonstrates correctness for a known workload, not universal speed or safety. MIT schema-design material provides the conceptual starting point, and Figure 1 outlines the four-stage workflow [1]."""
                ),
                fig(
                    "flow",
                    "Workflow from a flat sales relation to an executable verified schema.",
                    [
                        "Define facts",
                        "Derive dependencies",
                        "Decompose relations",
                        "Run acceptance checks",
                    ],
                ),
            ],
        )
    )
    body.append(
        page(
            1,
            1,
            [
                h("1.2 Functional dependencies and candidate keys"),
                p(
                    """A functional dependency X → Y states that any two permissible rows agreeing on X also agree on Y. It is a business rule, not a pattern inferred just because a few sample rows happen to match. Here an order identifier denotes a single order header, a customer identifier denotes a profile, and a product identifier denotes the current catalogue entry. A line number is unique only within its own order."""
                ),
                p(
                    """The flat atomic relation therefore has a composite candidate key (OrderID, LineNo). Table 2 lists the four declared rules: OrderID determines the customer and order date; CustomerID determines the customer name; ProductID determines the catalogue name and current price; the full line key determines ProductID, quantity and the paid unit price. PaidPrice is not functionally determined by ProductID because promotions or price revisions can yield different sale prices for the same item."""
                ),
                tab(
                    "Declared dependencies in the atomic sales relation",
                    [
                        ["Determinant", "Determined attributes"],
                        ["OrderID", "CustomerID; OrderDate"],
                        ["CustomerID", "CustomerName"],
                        ["ProductID", "ProductName; CataloguePrice"],
                        ["OrderID, LineNo", "ProductID; Qty; PaidPrice"],
                    ],
                    [0.39, 0.61],
                ),
                p(
                    """Computing the attribute closure (OrderID, LineNo)⁺ starts with the composite key, adds ProductID, Qty and PaidPrice via the line rule, adds CustomerID and OrderDate via OrderID, and finally adds CustomerName, ProductName and CataloguePrice via the master rules. Because removing either OrderID or LineNo breaks uniqueness across orders or multi-item invoices, (OrderID, LineNo) is minimal and is the sole candidate key of the flat relation [1]."""
                ),
                p(
                    """In the synthetic ledger used for verification, customer Asha appears across four separate line rows spanning orders 101 and 103, while product Notebook appears on both order 101 and order 102. Foreign keys connect relations after decomposition; they are not automatically unique identifiers unless they also constitute a superkey of the referencing table."""
                ),
            ],
        )
    )
    body.append(
        page(
            1,
            2,
            [
                h("1.3 Insertion, update and deletion anomalies"),
                p(
                    """An insertion anomaly occurs when the structure requires a fact unrelated to the fact being inserted. In the wide sales ledger, a product that has not yet been ordered cannot be recorded without inventing an order and customer or leaving essential columns empty. The catalogue should instead accept a new product independently of any sale. This represents a difference in the kind of fact the two tables contain."""
                ),
                p(
                    """An update anomaly occurs when a logically single fact occupies multiple rows. If the customer profile appears on each invoice line, an address correction may be applied to some copies but not others. The difficulty grows when several transactions modify the same repeated attribute. A separate Customers relation provides one row per customer and identifies the update target without searching historical sales."""
                ),
                p(
                    """A deletion anomaly occurs when removing one fact unintentionally erases another. Deleting a customer's last draft order from a flat ledger may also delete the only copy of the customer profile. Keeping profiles and orders separately allows order-removal policy to be defined independently. In the example, restrictive parent references prevent accidental removal of objects that active records still require."""
                ),
                p(
                    """Not all repeated-looking values are errors. A paid price on each sale line is an independent historical fact. Retaining that value is essential even when many lines share the same number. The design separates a product's current reference price from its recorded transaction price, avoiding the common mistake of rewriting historical invoices whenever the catalogue changes."""
                ),
                p(
                    """These anomalies are conceptual consequences of an inappropriate representation; the SQLite exercises later verify selected constraints and operations. They do not claim that a normal form automatically prevents all application errors. A transaction can remain logically wrong even when every individual row satisfies its schema. Correct business workflows and transaction boundaries remain necessary in addition to normalization. [1, 2] An order reversal, for example, should be represented by the business process that authorizes it, not by arbitrarily deleting the customer record. The chosen design prevents an invalid parent reference but leaves cancellation and refund policy to a future implementation."""
                ),
            ],
        )
    )
    body.append(
        page(
            1,
            3,
            [
                h("1.4 Applications in commerce operations"),
                p(
                    """The normalized structure supports a product catalogue, order entry, customer-order history and invoice calculation. Order entry inserts the header first and then the corresponding lines. A catalogue query reads current product information; an invoice query retrieves the recorded line price and quantity. Keeping these interfaces distinct makes the purpose of each query easier to inspect."""
                ),
                p(
                    """A support team can use the order identifier to retrieve all associated lines and calculate the invoice without scanning duplicate customer data. A catalogue service can update product descriptions without modifying previous transactions. If a business later introduces shipment or payment entities, they should be modeled as independent facts with their own keys, rather than added as repeating columns to the order line."""
                ),
                h("1.5 Sustainable development goals addressed"),
                p(
                    """The most direct connection is to Goal 9, which encourages resilient infrastructure and innovation [5]. Dependable information systems support business continuity by making data relationships explicit and reducing avoidable update errors. This project demonstrates those mechanisms on a classroom scale. It does not measure improvements in national infrastructure, electricity consumption or carbon emissions."""
                ),
                p(
                    """Resource efficiency is a possible downstream benefit of eliminating redundant master attributes, but the amount depends on storage-engine behavior, indexes and actual workload. A physical study would need to compare identical datasets, file sizes and runtime resource consumption under controlled conditions. The raw tuple model presented here is a preliminary accounting exercise, not an environmental impact assessment."""
                ),
                p(
                    """In practice, preserving invoice history also has a governance benefit. A business can better distinguish the data used at the time of a sale from contemporary catalogue values. This separation assists audits and dispute resolution. The design does not replace access controls, backups, encryption or organizational policies; it gives those safeguards a clearer schema on which to operate. [2]"""
                ),
            ],
        )
    )
    body.append(
        page(
            2,
            0,
            [
                h("2.1 Literature survey and sources"),
                p(
                    """MIT OpenCourseWare treats entity-relationship modeling and functional dependencies as complementary tools for reasoning about schema design [1]. Entity modeling describes which business objects exist and how they relate; dependency analysis tests whether a relation mixes facts that ought to be separate. Together they provide the theoretical basis for the proposed transformation."""
                ),
                p(
                    """The PostgreSQL constraint documentation describes database-enforced primary keys, foreign keys and check constraints [2]. SQLite documentation explains its foreign-key enforcement behavior [3]. These sources help translate the abstract model into executable SQL, but neither is evidence that this specific schema achieves a particular latency or storage improvement. The project intentionally separates the design proof from engine-specific testing and measurements."""
                ),
                p(
                    """SQLite query-plan documentation explains the interpretation of a scan versus an indexed search [4]. A plan can reveal the strategy a database chooses, yet it does not directly provide measured response time. This source informs the proposed performance evaluation methodology and clarifies why a normalized schema must still be assessed against workload and access patterns."""
                ),
                fig(
                    "compare",
                    "Distinction between logical normalization and physical implementation.",
                    dict(
                        leftTitle="Logical schema",
                        rightTitle="Physical implementation",
                        leftPoints=[
                            "Functional dependencies",
                            "Lossless reconstruction",
                            "Candidate-key analysis",
                        ],
                        rightPoints=[
                            "Index choice",
                            "Query execution plan",
                            "Measured workload behavior",
                        ],
                    ),
                ),
                p(
                    """Figure 2 summarizes this boundary. Logical schema rules establish anomaly freedom and lossless join reconstruction from declared dependencies alone, whereas physical storage choice, B-tree indexing and execution plans depend on the database engine and workload statistics [1, 2, 4]. Treating those layers separately keeps every claim in this report traceable to its actual source of evidence."""
                ),
            ],
        )
    )
    body.append(
        page(
            2,
            1,
            [
                h("2.2 Need for the study and research gap"),
                p(
                    """Normalization exercises often stop once the names of the resulting tables have been listed. Such answers can obscure why the chosen keys work, whether the same sales can be reconstructed, and how constraints behave when a flawed input is attempted. For a mini project, an executable example is valuable because it connects the formal model with observable database behavior."""
                ),
                p(
                    """A second gap concerns the treatment of historical prices. A simplified product-order example frequently assumes that the unit price always depends on the product identifier. That statement can be valid for a current catalogue but fails for a sale that occurred before a price change. The distinction is essential when describing a commerce system. This project therefore keeps both facts in separate attributes with distinct dependencies."""
                ),
                p(
                    """A third gap arises when estimated data redundancy is mistaken for a measured performance improvement. A raw tuple-size calculation can be reproduced using only row counts and width assumptions. A production storage comparison requires actual database files, settings, indexes and records. Furthermore, join latency depends on selectivity, hardware, caching and query plans. The study deliberately avoids treating one measure as proof of the others. [4]"""
                ),
                p(
                    """The evaluation criteria are consequently explicit. The normalized schema should reconstruct each synthetic order line; permitted inserts and updates should work; invalid parent references, nonpositive quantities and duplicate line keys should be rejected; changing the catalogue price should not alter a paid invoice total. The sizing estimate should show its assumptions and arithmetic. These criteria can be checked without proprietary datasets or benchmarking infrastructure."""
                ),
                p(
                    """The limits of this approach are equally important. A small in-memory database cannot establish distributed scalability, concurrency performance or the suitability of a real inventory architecture. It can reveal errors in key selection and constraint definition before such expensive evaluation begins. Subsequent work would expand the workload only after the basic invariants are shown to hold. [1, 3]"""
                ),
            ],
        )
    )
    body.append(
        page(
            2,
            2,
            [
                h("2.3 Comparison of design and implementation perspectives"),
                p(
                    """Conceptual design starts by identifying the business objects: customers, orders, products and sale lines. Relational normalization starts with the facts in a proposed relation and analyses how attributes determine each other. The first perspective is useful when developing a new system; the second is useful when reviewing an existing spreadsheet or legacy table. Both should agree on the resulting relationships. [1]"""
                ),
                p(
                    """Constraint documentation [2, 3] contributes a different perspective. It explains the mechanisms through which identifiers, references and value restrictions can be enforced by a database. That implementation evidence is distinct from the dependency analysis: a foreign key can protect a reference but does not prove that the referencing table is in BCNF. Logical design and database constraints must be checked separately."""
                ),
                h("2.4 Methodological choices"),
                p(
                    """The transformation uses a top-down decomposition because the input is a single wide sales relation. The declared dependencies are first grouped by determinant. Order-header facts are removed from the line relation, and customer and catalogue facts are subsequently isolated. The resulting design is then checked relation by relation rather than assuming that each split automatically guarantees every normal form."""
                ),
                p(
                    """The alternative 3NF synthesis approach builds relations from a canonical cover of functional dependencies. A suitable 3NF synthesis can preserve dependencies and include a key relation. BCNF is stronger but a decomposition into BCNF need not preserve every possible dependency in arbitrary cases. For this specific dependency set, the four resulting relations satisfy the claimed condition directly, so no cross-relation dependency needs to be enforced through a complex join."""
                ),
                p(
                    """The methodology is completed by an explicit verification plan. A reconstructed sales view is compared with the intended line facts; arithmetic is calculated from integers; the negative SQL cases supply invalid input deliberately; and estimated tuple capacity is separated from physical database size. This makes the reasoning traceable from initial assumptions to final results. [1, 3]"""
                ),
            ],
        )
    )
    body.append(
        page(
            3,
            0,
            [
                h("3.1 Relational architecture and entity relationships"),
                p(
                    """The four-relation model assigns master data to Customers and Products, order-level facts to Orders, and line-level facts to OrderLines. The model is designed around stable identifiers rather than relying on names, which can change or be shared by different people or products. The order header carries the customer reference, and each line carries references to its order and product."""
                ),
                p(
                    """Figure 3 presents the complete entity-relationship schema with primary keys, foreign keys, non-key attributes and one-to-many cardinalities: a customer places many orders, an order contains many lines, and a product appears in many order lines. OrderLines resolves the conceptual many-to-many association between orders and products, while its composite key permits a product to appear more than once under distinct line numbers."""
                ),
                p(
                    """No direct customer-product foreign key is required; their association is reached through Orders and OrderLines. The design does not imply that every customer must place an order or that every catalogue product must have been sold. Likewise, the existence of at least one line in a finalized order is a separate workflow rule, not a condition enforced by the listed foreign keys [2, 3]. Restricting parent deletion while child rows exist preserves historical invoices so past revenue records never lose their customer or product references."""
                ),
                fig(
                    "er",
                    "Entity-relationship diagram with primary keys, foreign keys, attributes and cardinalities.",
                    dict(
                        title="Normalized e-commerce order schema",
                        entities=[
                            {
                                "name": "Customers",
                                "keys": "PK: CustomerID",
                                "attributes": ["CustomerName"],
                            },
                            {
                                "name": "Orders",
                                "keys": "PK: OrderID; FK: CustomerID",
                                "attributes": ["OrderDate"],
                            },
                            {
                                "name": "Products",
                                "keys": "PK: ProductID",
                                "attributes": ["ProductName", "CataloguePrice"],
                            },
                            {
                                "name": "OrderLines",
                                "keys": "PK: OrderID, LineNo; FK: OrderID, ProductID",
                                "attributes": ["Qty", "PaidPrice"],
                            },
                        ],
                        relationships=[
                            {"from": 0, "to": 1, "cardinality": "1:N", "label": "places"},
                            {"from": 1, "to": 3, "cardinality": "1:N", "label": "contains"},
                            {"from": 2, "to": 3, "cardinality": "1:N", "label": "supplies"},
                        ],
                    ),
                ),
            ],
        )
    )
    body.append(
        page(
            3,
            1,
            [
                h("3.2 Transformation from UNF through BCNF"),
                p(
                    """The unnormalized record could store a group of product identifiers, quantities and prices as a list within a single order. First Normal Form replaces that repeating group with separate atomic rows. Each row receives a line number local to its order, making the pair of identifiers sufficient to distinguish records. At this stage, the flat table still includes duplicated header and catalogue attributes."""
                ),
                p(
                    """Second Normal Form removes attributes depending on a proper subset of the composite key. OrderID determines order date and customer identifier even when the line number is unknown; isolating Orders therefore removes the partial dependency. The remaining line records still contain customer or catalogue descriptions determined by nonkey identifiers, which requires a further split summarized in Table 3."""
                ),
                tab(
                    "Decomposition reasoning and preserved keys",
                    [
                        ["Step", "Dependency addressed", "Relation produced"],
                        ["UNF to 1NF", "Repeating item groups", "Atomic sales rows"],
                        ["1NF to 2NF", "OrderID fixes header", "Orders and line facts"],
                        ["2NF to 3NF", "CustomerID fixes name", "Customers"],
                        ["2NF to 3NF", "ProductID fixes catalogue", "Products"],
                        [
                            "BCNF check",
                            "Each determinant is key",
                            "Four final relations",
                        ],
                    ],
                    [0.23, 0.41, 0.36],
                ),
                p(
                    """Third Normal Form isolates the customer and product descriptions, yielding the four final relational schemas: Customers(CustomerID, CustomerName), Products(ProductID, ProductName, CataloguePrice), Orders(OrderID, CustomerID, OrderDate) and OrderLines(OrderID, LineNo, ProductID, Qty, PaidPrice). Under the declared dependency set, every nontrivial determinant within these four relations is a superkey, so each relation satisfies BCNF as well as 3NF [1]."""
                ),
                p(
                    """This normal-form guarantee is conditional on the stated dependency assumptions rather than a universal property of every commerce database. If a future business rule made CataloguePrice depend on regional currency or store branch, a separate pricing relation keyed by product and region would be required to preserve BCNF."""
                ),
            ],
        )
    )
    body.append(
        page(
            3,
            2,
            [
                h("3.3 Lossless joins and dependency preservation"),
                p(
                    """To verify a binary decomposition, consider its common attributes. If the intersection functionally determines all attributes of one component relation, then joining the two components cannot introduce spurious combinations under the assumed dependencies. This is the standard lossless-join condition for a binary decomposition. Applying the condition stepwise to the proposed model, OrderID links the header to the line data and determines the header attributes. [1]"""
                ),
                p(
                    """The next split separates customer information from Orders. CustomerID is shared between the order header and customer profile, and it determines the customer profile attributes. The corresponding product split uses ProductID as the common key. Together, these steps allow reconstruction of the wide order-line view with three inner joins over the parent keys, provided every line has valid references."""
                ),
                p(
                    """Dependency preservation is a related but different requirement. A dependency is preserved when it can be checked within the decomposed relations without reconstructing the full relation. In this model, the customer-name rule is local to Customers, the catalogue-name and reference-price rules are local to Products, the header rules are local to Orders, and the line-fact rules are local to OrderLines. No claim is made about dependencies omitted from the design."""
                ),
                p(
                    """The selected SQLite constraints enforce key uniqueness and parent existence in the executable demonstration. They support the model but do not independently prove minimality of the dependency set. The proof comes from the determinant analysis above. This distinction matters because an indexed foreign key can ensure that an identifier exists without saying anything about all other attributes in its relation."""
                ),
                p(
                    """Reconstruction uses the current catalogue name when the query joins Products. If the requirement is to preserve the precise item description printed on a historical invoice, a separate historical description or version identifier would be needed. The current example preserves paid price and quantity, but does not claim to implement every historical catalog attribute. This limitation identifies an additional fact rather than a failure of normalization. A versioned catalogue could address that separate historical requirement."""
                ),
            ],
        )
    )
    body.append(
        page(
            3,
            3,
            [
                h("3.4 Executable SQL implementation"),
                p(
                    """Table 4 lists the SQLite-compatible DDL statements defining all four relations. Integer prices are stored in cents rather than floating-point money values. Every order references a customer, each line references an order and product, and CHECK constraints forbid nonpositive quantities or negative prices. Foreign-key enforcement is enabled via PRAGMA before executing the definitions [3]."""
                ),
                tab(
                    "Executable schema definitions (SQLite)",
                    [
                        ["Relation", "SQL definition"],
                        ["Customers", DDL[0] + ";"],
                        ["Products", DDL[1] + ";"],
                        ["Orders", DDL[2] + ";"],
                        ["OrderLines", DDL[3] + ";"],
                    ],
                    [0.20, 0.80],
                ),
                h("3.5 Integrity checks and test criteria"),
                p(
                    """The demonstration executes three deliberately invalid DML statements shown below against an in-memory SQLite database with foreign keys enabled: an order referencing nonexistent customer 99, a zero-quantity line, and a duplicate composite key. Each must raise an IntegrityError, followed by a clean PRAGMA foreign key check; verified outcomes appear in Chapter 4."""
                ),
                code(
                    "PRAGMA foreign_keys = ON;\n"
                    "INSERT INTO Orders VALUES (104, 99, '2026-12-23');\n"
                    "INSERT INTO OrderLines VALUES (101, 3, 10, 0, 2000);\n"
                    "INSERT INTO OrderLines VALUES (101, 1, 11, 1, 500);",
                    "SQL · Negative Integrity Test Statements",
                ),
            ],
        )
    )
    body.append(
        page(
            4,
            0,
            [
                h("4.1 Operation of the normalized schema"),
                p(
                    """The synthetic dataset contains three customers (Asha, Bala, Charan), four products, three order headers and six line items. Order 101 holds two notebooks at 2,000 cents and three pens at 500 cents; order 102 holds one bottle at 3,500 cents and one notebook at 2,000 cents; order 103 holds four pens at 500 cents and one desk lamp at 9,000 cents. Table 5 reports the totals computed by SQLite."""
                ),
                tab(
                    "Sample invoices computed by SQLite",
                    [
                        ["Order", "Line-price calculation", "Total cents"],
                        ["101", "2 × 2000 + 3 × 500", "5500"],
                        ["102", "1 × 3500 + 1 × 2000", "5500"],
                        ["103", "4 × 500 + 1 × 9000", "11000"],
                    ],
                    [0.20, 0.48, 0.32],
                ),
                p(
                    """A subsequent catalogue update changes the Notebook price from 2,000 to 2,500 cents while order 101 retains its recorded paid price of 2,000 cents. The aggregate SQL query below returns one row per order totaling 22,000 cents across the three invoices, and the three-table inner join reconstructs all six original order lines losslessly."""
                ),
                code(QUERY, "SQL · Invoice Aggregate Query"),
                code(
                    "SELECT o.order_id, l.line_no, c.name, p.name, l.qty, l.paid_cents\n"
                    "FROM OrderLines l\n"
                    "JOIN Orders o USING(order_id)\n"
                    "JOIN Customers c ON o.customer_id = c.customer_id\n"
                    "JOIN Products p ON l.product_id = p.product_id\n"
                    "ORDER BY o.order_id, l.line_no;",
                    "SQL · Lossless Three-Table Join Reconstruction",
                ),
                p(
                    """Only orders with at least one line appear in the grouped aggregate. To inspect empty draft orders, start from Orders with a LEFT JOIN to OrderLines and check for NULL line numbers before treating missing totals as zero."""
                ),
            ],
        )
    )
    body.append(
        page(
            4,
            1,
            [
                h("4.2 Worked numerical storage estimate"),
                p(
                    """This analysis uses an independent illustrative workload of 50,000 order lines, 10,000 customers, 2,000 products and 10,000 orders. For simple arithmetic, assume a flat combined row averages 240 bytes. In the normalized estimate shown in Table 6, assign a fixed illustrative width of 100 bytes to Customers, 90 to Products, 40 to Orders and 24 to OrderLines. These are declared modeling assumptions, not measured database record sizes."""
                ),
                tab(
                    "Declared relation counts and raw tuple widths",
                    [
                        ["Relation", "Rows × bytes per row", "Raw bytes"],
                        ["Customers", "10,000 × 100", "1,000,000"],
                        ["Products", "2,000 × 90", "180,000"],
                        ["Orders", "10,000 × 40", "400,000"],
                        ["OrderLines", "50,000 × 24", "1,200,000"],
                        ["Total normalized", "Sum of four relations", "2,780,000"],
                    ],
                    [0.30, 0.39, 0.31],
                ),
                p(
                    """The flat estimate is 50,000 × 240 = 12,000,000 bytes. Summing the normalized relation volumes gives 2,780,000 bytes. Subtracting these totals gives 12,000,000 − 2,780,000 = 9,220,000 bytes removed from the illustrative raw tuple budget. The reduction is the saving divided by the original estimate, expressed as a percentage."""
                ),
                ("eq", "(12,000,000 − 2,780,000) / 12,000,000 × 100 = 76.83%"),
                p(
                    """The wide flat row duplicates customer text, product descriptions and order-header metadata across every line item, whereas OrderLines stores only compact integer keys, quantity and paid price in 24 bytes per row. Because order lines outnumber products by twenty-five to one and orders by five to one, isolating the narrowest relation drives most of the raw tuple savings."""
                ),
                p(
                    """This estimate does not include physical page overhead, row headers, variable-length encoding, indexes, free space, compression or transaction logs. A real comparison must measure equivalent data stored by the selected database engine. The model quantifies only the consequence of the declared row widths and cardinalities."""
                ),
            ],
        )
    )
    body.append(
        page(
            4,
            2,
            [
                h("4.3 Verification and performance evaluation"),
                p(
                    """The actual verification performed is a correctness exercise, not a latency benchmark. The script enables foreign-key checking, inserts the synthetic dataset, aggregates the invoices and then tests deliberately invalid operations. Three rejected statements show that the constraints are active in this environment. A further foreign-key check reports no remaining violations after the tests. The three-parent join reconstructs all six expected line records, including customer and product names, quantities and paid prices."""
                ),
                tab(
                    "Observed SQLite validation outcomes",
                    [
                        ["Test", "Observed result", "Reason"],
                        ["Orphan order", "Rejected", "Missing parent customer"],
                        ["Zero quantity", "Rejected", "CHECK(qty>0)"],
                        ["Duplicate line", "Rejected", "Composite PK"],
                        [
                            "Catalogue update",
                            "Paid price unchanged",
                            "Separate transaction fact",
                        ],
                        ["Foreign key check", "0 violations", "Valid references"],
                    ],
                    [0.34, 0.31, 0.35],
                ),
                p(
                    """A separate benchmark should use identical semantic datasets in both a flat and normalized design, document the database version, indexes, query, cache settings and hardware, and execute repeated trials. The median and spread of observed query durations could then be reported with units and a clear measurement procedure. No such measurements were conducted for this report."""
                ),
                p(
                    """Query-plan inspection can help identify missing indexes on commonly filtered or joined columns. SQLite distinguishes a scan from an indexed search in its EXPLAIN QUERY PLAN output [4]. That information is a description of strategy, not a measured duration. A suitable index might improve one workload while adding maintenance cost to another."""
                ),
                p(
                    """The correctness checks and raw width estimate therefore address different questions. The first confirms selected behavior in actual SQLite execution; the second is a reproducible mathematical model. Keeping these forms of evidence distinct prevents a computed storage percentage from being misrepresented as latency, throughput or an energy-saving measurement."""
                ),
            ],
        )
    )
    body.append(
        page(
            4,
            3,
            [
                h("4.4 Advantages, limitations and interpretation"),
                p(
                    """The principal strength of the normalized schema is that distinct business facts are identifiable and updates can be scoped to the relation containing the appropriate attribute. The historical-price test shows this concretely. Referential and domain constraints offer additional safeguards against invalid inputs. They do not replace application permissions, transaction design, backups or validation of higher-level business rules."""
                ),
                p(
                    """The main operational limitation is that a complete sales view must join several relations. The cost of doing so depends on query patterns, indexing, row distribution and the engine. A materialized reporting view may be appropriate for read-heavy workloads, but it must have a clearly defined refresh and consistency policy. The project does not assert that normalization automatically improves all performance metrics."""
                ),
                p(
                    """The chart shows the four component volumes of the declared normalized estimate: Customers 1.00 MB, Products 0.18 MB, Orders 0.40 MB and OrderLines 1.20 MB. The values share a common decimal megabyte unit and sum to 2.78 MB. This provides a transparent view of the estimated normalized tuple budget rather than inventing unmeasured intermediate normal-form storage or timing figures."""
                ),
                fig(
                    "bar",
                    "Illustrative raw tuple volumes by normalized relation, in decimal MB.",
                    dict(
                        title="Illustrative normalized tuple volume (MB)",
                        bars=[
                            ["Customers", 1.00],
                            ["Products", 0.18],
                            ["Orders", 0.40],
                            ["OrderLines", 1.20],
                        ],
                        highlight=3,
                        unit="MB",
                        basis="computed",
                        dataExplanation="Multiply each relation count by its row width and divide by one million.",
                    ),
                ),
            ],
        )
    )
    body.append(
        (
            "Conclusion",
            "",
            [
                p(
                    """The project converted a wide e-commerce sales representation into a four-relation design by distinguishing order headers, customer profiles, catalogue attributes and line-specific facts. The declared dependencies establish a composite line key and support the stepwise decomposition. Under the assumed business rules, each final relation has only superkey determinants for its nontrivial dependencies, which is the basis for the BCNF claim."""
                ),
                p(
                    """The executable SQLite demonstration confirmed the expected synthetic invoice totals and rejected the three deliberately invalid inputs. The catalogue-price update preserved the agreed sale price, illustrating the separation of contemporary master data from transaction history. These are observed correctness checks from the supplied script, not statements about production performance."""
                ),
                p(
                    """A fixed-width model estimated a reduction of 76.83% in raw tuple bytes using explicitly declared relation counts and widths. A realistic storage or performance comparison would need equivalent data, actual database files and a controlled query workload. The project therefore offers a defensible educational foundation and identifies specific next steps for a production evaluation. Future work should add a historical shipping address, order state rules and explicitly measured query plans and timings on a larger representative dataset. Each extension should introduce its own acceptance criteria without weakening the verified key and price-history invariants."""
                ),
                h("References"),
            ]
            + [("ref", f"[{i}]", name, url) for i, (name, url) in enumerate(refs, 1)],
        )
    )
    plan = {
        "title": title,
        "abstract": abstract,
        "body": body,
        "units": units,
        "bodyStart": 9,
    }

    proof = run_demo()
    plan["numericEvidence"] = [
        dict(
            basis="computed",
            value=v / 1000000,
            unit="MB",
            inputs=[n, w, 1000000],
            derivation="rows × width / 1000000",
            label=name,
        )
        for name, n, w, v in zip(
            ("Customers", "Products", "Orders", "OrderLines"),
            (10000, 2000, 10000, 50000),
            (100, 90, 40, 24),
            proof["illustrative_storage"]["components"],
        )
    ]
    plan["calculationResults"] = proof
    return plan
