
import sqlite3

DB_PATH = "krishigo.db"

connection = sqlite3.connect(DB_PATH)
cursor = connection.cursor()

try:
    # Check existing users table columns
    cursor.execute("PRAGMA table_info(users)")
    columns = [column[1] for column in cursor.fetchall()]

    if "is_active" in columns:
        print("users.is_active already exists. No migration needed.")

    else:
        cursor.execute("""
            ALTER TABLE users
            ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT 1
        """)

        connection.commit()
        print("users.is_active column added successfully.")

    # Verify existing users
    cursor.execute("""
        SELECT COUNT(*) FROM users
        WHERE is_active = 1
    """)

    active_users = cursor.fetchone()[0]

    print("Existing active users:", active_users)

except Exception as error:
    connection.rollback()
    print("Migration failed:", error)

finally:
    connection.close()
