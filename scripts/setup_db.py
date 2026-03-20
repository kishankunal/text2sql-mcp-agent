import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "sample.db"


def setup()->None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if Path(DB_PATH).exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    curr = conn.cursor()
    curr.execute('''
        CREATE TABLE IF NOT EXISTS employees (
        id integer PRIMARY KEY, name TEXT NOT NULL, department TEXT NOT NULL,
        salary REAL NOT NULL, city TEXT NOT NULL);
        ''')

    # 2. Generate 20 diverse rows
    # Structured as: (ID, Name, Dept, Salary, City)
    names = ["Alice", "Bob", "Charlie", "David", "Eve", "Frank", "Grace", "Heidi", "Ivan", "Judy",
             "Kishan", "Leo", "Mallory", "Niaj", "Oscar", "Peggy", "Quentin", "Rose", "Steve", "Trent"]

    depts = ["Engineering", "Product", "Design", "HR", "Sales"]
    cities = ["Pune", "Berlin", "Singapore", "Dubai", "Bangalore"]

    # Use a list comprehension to build the 20-row dataset
    employee_data = [
        (i + 1, names[i], depts[i % 5], 60000 + (i * 2500), cities[i % 5])
        for i in range(20)
    ]

    # 3. Bulk Insert using the '?' placeholder pattern
    curr.executemany(
        "INSERT INTO employees (id, name, department, salary, city) VALUES (?, ?, ?, ?, ?)",
        employee_data
    )


    curr.execute("DROP TABLE IF EXISTS customers")
    curr.execute("""
        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            country TEXT NOT NULL,
            currency TEXT NOT NULL,
            balance REAL NOT NULL
        );
    """)

    customer_data = [
        (1, "Acme GmbH", "Germany", "EUR", 15400.50),
        (2, "Prague Widgets", "Czech Republic", "CZK", 342000.00),
        (3, "Berlin Tech", "Germany", "EUR", 88200.00),
        (4, "London Analytics", "UK", "GBP", 45000.00),
        (5, "CZ Solutions", "Czech Republic", "CZK", 198000.00),
        (6, "Euro Supplies", "France", "EUR", 23100.75),
        (7, "Nordic Data", "Sweden", "SEK", 67000.00),
        (8, "Praha Services", "Czech Republic", "CZK", 410000.00),
        (9, "Milan Corp", "Italy", "EUR", 54200.00),
        (10, "Swiss Holdings", "Switzerland", "CHF", 120000.00)
    ]

    curr.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", customer_data)

    # --- 2. Create and populate ORDERS (Relational) ---
    curr.execute("DROP TABLE IF EXISTS orders")
    curr.execute("""
        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER NOT NULL,
            product TEXT NOT NULL,
            amount REAL NOT NULL,
            order_date TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );
    """)

    # Note: customer_id references the IDs (1-10) above
    order_data = [
        (101, 1, "Cloud Server Sub", 1200.00, "2024-03-01"),
        (102, 2, "Widget Pack A", 5500.00, "2024-03-02"),
        (103, 3, "AI API Credits", 800.00, "2024-03-03"),
        (104, 1, "Security Audit", 4500.00, "2024-03-05"),
        (105, 5, "Hardware Upgrade", 12000.00, "2024-03-07"),
        (106, 4, "Data Analytics Suite", 3200.00, "2024-03-10"),
        (107, 8, "Consulting Fee", 15000.00, "2024-03-12"),
        (108, 10, "Swiss Support Plan", 2100.00, "2024-03-15"),
        (109, 6, "Logistics Software", 4400.00, "2024-03-16"),
        (110, 2, "Widget Pack B", 3200.00, "2024-03-18")
    ]

    curr.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", order_data)

    conn.commit()
    print(f"DataBase created at {DB_PATH}")
    print("✅ Successfully created 'customers' and 'orders' tables with linked data.")
    conn.close()

if __name__ == "__main__":
    setup()