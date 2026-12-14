
import sqlite3
import sys
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).resolve().parent / "krishigo.db"

APPLY = "--apply" in sys.argv

if not DB_PATH.is_file():
    raise SystemExit(f"Database not found: {DB_PATH}")


# ==========================================
# UNIQUE INDEX DEFINITIONS
# ==========================================

INDEXES = [

    (
        "uq_payment_transactions_order_id",
        "payment_transactions",
        ["order_id"],
        False,
        """
        CREATE UNIQUE INDEX uq_payment_transactions_order_id
        ON payment_transactions (order_id)
        """
    ),

    (
        "uq_payment_transactions_refund_reference",
        "payment_transactions",
        ["refund_reference"],
        False,
        """
        CREATE UNIQUE INDEX uq_payment_transactions_refund_reference
        ON payment_transactions (refund_reference)
        """
    ),

    (
        "uq_cart_items_user_product",
        "cart_items",
        ["user_id", "product_id"],
        False,
        """
        CREATE UNIQUE INDEX uq_cart_items_user_product
        ON cart_items (user_id, product_id)
        """
    ),

    (
        "uq_wallet_transactions_debit_refund",
        "wallet_transactions",
        ["user_id", "reference_id", "transaction_type"],
        True,
        """
        CREATE UNIQUE INDEX uq_wallet_transactions_debit_refund
        ON wallet_transactions (
            user_id,
            reference_id,
            transaction_type
        )
        WHERE transaction_type IN ('DEBIT', 'REFUND')
          AND reference_id IS NOT NULL
          AND TRIM(reference_id) != ''
        """
    )

]


# ==========================================
# PRE-MIGRATION VALIDATION QUERIES
# ==========================================

CHECKS = [

    (
        "Duplicate payment order IDs",
        """
        SELECT order_id, COUNT(*)
        FROM payment_transactions
        GROUP BY order_id
        HAVING COUNT(*) > 1
        """
    ),

    (
        "Duplicate refund references",
        """
        SELECT TRIM(refund_reference), COUNT(*)
        FROM payment_transactions
        WHERE refund_reference IS NOT NULL
        GROUP BY TRIM(refund_reference)
        HAVING COUNT(*) > 1
        """
    ),

    (
        "Duplicate cart combinations",
        """
        SELECT user_id, product_id, COUNT(*)
        FROM cart_items
        GROUP BY user_id, product_id
        HAVING COUNT(*) > 1
        """
    ),

    (
        "Duplicate wallet debit/refund references",
        """
        SELECT user_id, reference_id,
               transaction_type, COUNT(*)
        FROM wallet_transactions
        WHERE transaction_type IN ('DEBIT', 'REFUND')
          AND reference_id IS NOT NULL
          AND TRIM(reference_id) != ''
        GROUP BY user_id, reference_id, transaction_type
        HAVING COUNT(*) > 1
        """
    ),

    (
        "Invalid refund references",
        """
        SELECT id
        FROM payment_transactions
        WHERE refund_reference IS NOT NULL
          AND (
              TRIM(refund_reference) = ''
              OR refund_reference != TRIM(refund_reference)
          )
        """
    ),

    (
        "Invalid wallet references",
        """
        SELECT id
        FROM wallet_transactions
        WHERE transaction_type IN ('DEBIT', 'REFUND')
          AND (
              reference_id IS NULL
              OR TRIM(reference_id) = ''
              OR reference_id != TRIM(reference_id)
          )
        """
    ),

    (
        "Invalid cart ownership",
        """
        SELECT ci.id
        FROM cart_items ci
        LEFT JOIN users u ON ci.user_id = u.id
        LEFT JOIN products p ON ci.product_id = p.id
        WHERE u.id IS NULL OR p.id IS NULL
        """
    )

]


def validate_database(conn):

    print("\nPRE-MIGRATION VALIDATION\n")

    for title, query in CHECKS:

        rows = conn.execute(query).fetchall()

        if rows:
            raise RuntimeError(
                f"{title}: {len(rows)} conflicting groups"
            )

        print(f"[PASS] {title}")


def normalize_sql(sql):
    return " ".join(
        sql.strip().rstrip(";").split()
    ).lower()


def verify_index(conn, definition):

    name, table, expected_columns, partial, sql = definition

    indexes = conn.execute(
        "SELECT * FROM pragma_index_list(?)",
        (table,)
    ).fetchall()

    index = next(
        (item for item in indexes if item["name"] == name),
        None
    )

    if index is None:
        raise RuntimeError(f"Index not found: {name}")

    if not index["unique"]:
        raise RuntimeError(f"Index is not unique: {name}")

    if bool(index["partial"]) != partial:
        raise RuntimeError(f"Incorrect partial index: {name}")

    columns = conn.execute(
        "SELECT * FROM pragma_index_info(?)",
        (name,)
    ).fetchall()

    actual_columns = [
        column["name"] for column in columns
    ]

    if actual_columns != expected_columns:
        raise RuntimeError(f"Incorrect index columns: {name}")

    existing = conn.execute("""
        SELECT sql
        FROM sqlite_master
        WHERE type = 'index' AND name = ?
    """, (name,)).fetchone()

    if (
        not existing
        or not existing["sql"]
        or normalize_sql(existing["sql"]) != normalize_sql(sql)
    ):
        raise RuntimeError(
            f"Unexpected index definition: {name}"
        )

    print(f"[VERIFIED] {name}")


print("=" * 65)
print("KRISHIGO UNIQUE INDEX MIGRATION")
print("=" * 65)
print(f"Database: {DB_PATH}")
print("Mode:", "APPLY" if APPLY else "DRY RUN")

mode = "rw" if APPLY else "ro"

conn = sqlite3.connect(
    DB_PATH.as_uri() + f"?mode={mode}",
    uri=True
)

conn.row_factory = sqlite3.Row
conn.execute("PRAGMA foreign_keys = ON")

backup_path = None
created = 0
already_exists = 0

try:

    if APPLY:

        # Create database backup
        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        backup_path = DB_PATH.with_name(
            f"krishigo_backup_before_unique_indexes_"
            f"{timestamp}.db"
        )

        backup_conn = sqlite3.connect(backup_path)

        try:
            conn.backup(backup_conn)
        finally:
            backup_conn.close()

        print(f"\nBackup created: {backup_path}")

        # Prevent concurrent database writers
        conn.execute("BEGIN IMMEDIATE")

    else:

        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")

    # Revalidate existing records
    validate_database(conn)

    print("\nUNIQUE INDEX MIGRATION PLAN\n")

    pending = []

    for definition in INDEXES:

        name, table, columns, partial, sql = definition

        existing = conn.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'index' AND name = ?
        """, (name,)).fetchone()

        if existing:

            verify_index(conn, definition)
            already_exists += 1

        else:

            pending.append(definition)

            print(f"[READY] {name}")
            print(f"        Table: {table}")
            print(f"        Columns: {columns}")
            print(f"        Partial: {partial}")

    if not APPLY:

        conn.rollback()

        print("\n" + "=" * 65)
        print("DRY RUN SUCCESSFUL")
        print("=" * 65)
        print(f"Indexes ready to create: {len(pending)}")
        print(f"Indexes already present: {already_exists}")
        print("Database modifications: NONE")
        print("\nUse --apply to create the indexes.")

    else:

        print("\nCREATING UNIQUE INDEXES\n")

        for definition in pending:

            name, table, columns, partial, sql = definition

            conn.execute(sql)

            created += 1

            print(f"[CREATED] {name}")

        print("\nVERIFYING UNIQUE INDEXES\n")

        for definition in INDEXES:

            verify_index(conn, definition)

        violations = conn.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

        if violations:
            raise RuntimeError(
                "Foreign key violations detected"
            )

        conn.commit()

        print("\n" + "=" * 65)
        print("UNIQUE INDEX MIGRATION SUCCESSFUL")
        print("=" * 65)

        print(f"New indexes created: {created}")
        print(f"Indexes already present: {already_exists}")
        print(f"Total required indexes verified: {len(INDEXES)}")
        print("Existing data records: UNCHANGED")
        print(f"Backup: {backup_path}")

except Exception as error:

    conn.rollback()

    print("\n" + "=" * 65)
    print("MIGRATION ABORTED")
    print("=" * 65)
    print(f"Reason: {error}")
    print("Uncommitted changes rolled back.")

    raise SystemExit(1)

finally:

    conn.close()
