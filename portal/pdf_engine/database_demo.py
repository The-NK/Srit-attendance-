"""Executable classroom dataset supplied with the v9 reference. No report text is executed."""

from contextlib import closing
import json
import sqlite3

DDL = [
    "CREATE TABLE Customers (customer_id INTEGER PRIMARY KEY, name TEXT NOT NULL)",
    "CREATE TABLE Products (product_id INTEGER PRIMARY KEY, name TEXT NOT NULL, catalog_cents INTEGER NOT NULL CHECK(catalog_cents>=0))",
    "CREATE TABLE Orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES Customers(customer_id), order_date TEXT NOT NULL)",
    "CREATE TABLE OrderLines (order_id INTEGER NOT NULL REFERENCES Orders(order_id), line_no INTEGER NOT NULL, product_id INTEGER NOT NULL REFERENCES Products(product_id), qty INTEGER NOT NULL CHECK(qty>0), paid_cents INTEGER NOT NULL CHECK(paid_cents>=0), PRIMARY KEY(order_id,line_no))",
]


QUERY = "SELECT order_id, SUM(qty*paid_cents) FROM OrderLines GROUP BY order_id ORDER BY order_id;"


def run_demo():
    with closing(sqlite3.connect(":memory:")) as DB:
        DB.execute("PRAGMA foreign_keys=ON")
        for q in DDL:
            DB.execute(q)
        DB.executemany(
            "INSERT INTO Customers VALUES (?,?)",
            [(1, "Asha"), (2, "Bala"), (3, "Charan")],
        )
        DB.executemany(
            "INSERT INTO Products VALUES (?,?,?)",
            [
                (10, "Notebook", 2000),
                (11, "Pen", 500),
                (12, "Bottle", 3500),
                (13, "Desk lamp", 9000),
            ],
        )
        DB.executemany(
            "INSERT INTO Orders VALUES (?,?,?)",
            [(101, 1, "2026-12-20"), (102, 2, "2026-12-21"), (103, 1, "2026-12-22")],
        )
        DB.executemany(
            "INSERT INTO OrderLines VALUES (?,?,?,?,?)",
            [
                (101, 1, 10, 2, 2000),
                (101, 2, 11, 3, 500),
                (102, 1, 12, 1, 3500),
                (102, 2, 10, 1, 2000),
                (103, 1, 11, 4, 500),
                (103, 2, 13, 1, 9000),
            ],
        )
        query = QUERY
        totals = DB.execute(query).fetchall()
        if not (totals == [(101, 5500), (102, 5500), (103, 11000)]):
            raise ValueError("Reference database check failed.")
        before = DB.execute(
            "SELECT paid_cents FROM OrderLines WHERE order_id=101 AND line_no=1"
        ).fetchone()[0]
        DB.execute("UPDATE Products SET catalog_cents=2500 WHERE product_id=10")
        if not (
            DB.execute(
                "SELECT paid_cents FROM OrderLines WHERE order_id=101 AND line_no=1"
            ).fetchone()[0]
            == before
            == 2000
        ):
            raise ValueError("Reference database check failed.")
        checks = []
        for name, sql in [
            ("Orphan order", "INSERT INTO Orders VALUES (104,99,'2026-12-23')"),
            ("Zero quantity", "INSERT INTO OrderLines VALUES (101,3,10,0,2000)"),
            ("Duplicate line", "INSERT INTO OrderLines VALUES (101,1,11,1,500)"),
        ]:
            try:
                DB.execute(sql)
                checks.append([name, "unexpectedly accepted"])
            except sqlite3.IntegrityError:
                checks.append([name, "rejected"])
        if not (all(r[1] == "rejected" for r in checks)):
            raise ValueError("Reference database check failed.")
        if not (DB.execute("PRAGMA foreign_key_check").fetchall() == []):
            raise ValueError("Reference database check failed.")
        joined = DB.execute(
            """SELECT o.order_id,l.line_no,c.name,p.name,l.qty,l.paid_cents
        FROM OrderLines l JOIN Orders o USING(order_id)
        JOIN Customers c ON o.customer_id=c.customer_id
        JOIN Products p ON l.product_id=p.product_id
        ORDER BY o.order_id,l.line_no"""
        ).fetchall()
        expected = [
            (101, 1, "Asha", "Notebook", 2, 2000),
            (101, 2, "Asha", "Pen", 3, 500),
            (102, 1, "Bala", "Bottle", 1, 3500),
            (102, 2, "Bala", "Notebook", 1, 2000),
            (103, 1, "Asha", "Pen", 4, 500),
            (103, 2, "Asha", "Desk lamp", 1, 9000),
        ]
        if not (joined == expected):
            raise ValueError("Reference database check failed.")
        counts = {
            t: DB.execute("SELECT COUNT(*) FROM " + t).fetchone()[0]
            for t in ("Customers", "Products", "Orders", "OrderLines")
        }
        flat = 50000 * 240
        components = [10000 * 100, 2000 * 90, 10000 * 40, 50000 * 24]
        normalized = sum(components)
        saving = flat - normalized
        if not ((flat, normalized, saving) == (12000000, 2780000, 9220000)):
            raise ValueError("Reference database check failed.")
        data = {
            "sqlite_version": sqlite3.sqlite_version,
            "row_counts": counts,
            "totals_cents": totals,
            "catalog_update_preserves_paid_price": True,
            "negative_checks": checks,
            "foreign_key_violations": 0,
            "reconstructed_lines": len(joined),
            "reconstruction_matches_expected": True,
            "illustrative_storage": {
                "flat": flat,
                "normalized": normalized,
                "saved": saving,
                "percent": 100 * saving / flat,
                "components": components,
            },
        }
        return data


if __name__ == "__main__":
    print(json.dumps(run_demo(), indent=2))
