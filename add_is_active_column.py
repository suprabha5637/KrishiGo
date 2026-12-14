
import sqlite3

DB_PATH = "krishigo.db"

connection = sqlite3.connect(DB_PATH)
cursor = connection.cursor()

try:
    cursor.execute("PRAGMA table_info(products)")
    columns = [column[1] for column in cursor.fetchall()]

    if "is_active" in columns:
        print("is_active column already exists. No migration needed.")
    else:
        cursor.execute("""
            ALTER TABLE products
            ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1
        """)

        connection.commit()
        print("is_active column added successfully.")

    cursor.execute("""
        SELECT COUNT(*) FROM products
        WHERE is_active = 1
    """)
    active_count = cursor.fetchone()[0]

    print("Existing active products:", active_count)

except Exception as error:
    connection.rollback()
    print("Migration failed:", error)

finally:
    connection.close()
