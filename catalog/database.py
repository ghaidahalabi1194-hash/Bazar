
import sqlite3
from pathlib import Path
import os

# Database file location
DB_PATH = Path(
    os.getenv(
        "CATALOG_DB_PATH",
        str(Path(__file__).resolve().parent / "catalog.db")
    )
)

def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Connect to SQLite
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Create the books table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            topic TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL
        )
    """)

    # Initial books for Lab 1 and Lab 2
    books = [
        (1, "How to get a good grade in DOS in 40 minutes a day",
         "distributed systems", 40, 10),
        (2, "RPCs for Noobs",
         "distributed systems", 50, 5),
        (3, "Xen and the Art of Surviving Undergraduate School",
         "undergraduate school", 25, 8),
        (4, "Cooking for the Impatient Undergrad",
         "undergraduate school", 20, 6),
        (5, "How to finish Project 3 on time",
         "distributed systems", 45, 10),
        (6, "Why theory classes are so hard.",
         "undergraduate school", 30, 8),
        (7, "Spring in the Pioneer Valley",
         "undergraduate school", 35, 7)
    ]

    # Insert missing books without modifying existing books
    cursor.executemany("""
        INSERT OR IGNORE INTO books
        (id, title, topic, price, quantity)
        VALUES (?, ?, ?, ?, ?)
    """, books)

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Catalog database initialized successfully!")
