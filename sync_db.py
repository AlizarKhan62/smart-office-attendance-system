import os
import sys
import argparse
import mysql.connector
from pathlib import Path

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
BASE_DIR    = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "dataset"

DB_CONFIG = dict(
    host      = "localhost",
    user      = "root",
    password  = "ranksol266@",
    database  = "employee_tracking",
    autocommit = True,
)


# ─────────────────────────────────────────────
# DB HELPERS
# ─────────────────────────────────────────────
def get_connection():
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except mysql.connector.Error as e:
        print(f"[ERROR] Cannot connect to MySQL: {e}")
        sys.exit(1)


def db_get_all_employees(conn) -> dict:
    """Return {emp_id (str): row_dict} for ALL employees (active + inactive)."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, name, designation, status FROM employees")
    rows = {str(r["id"]): r for r in cur.fetchall()}
    cur.close()
    return rows


def db_insert_employee(conn, emp_id: str, name: str, designation: str, apply: bool):
    if not apply:
        print(f"  [DRY-RUN] Would INSERT  id={emp_id}  name={name!r}  designation={designation!r}")
        return
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO employees (id, name, designation) VALUES (%s, %s, %s)",
            (emp_id, name, designation),
        )
        print(f"  [ADDED]       id={emp_id}  name={name!r}  designation={designation!r}")
    except mysql.connector.Error as e:
        print(f"  [ERROR] Insert failed: {e}")
    cur.close()


def db_deactivate(conn, emp_id: str, name: str, apply: bool):
    """Hard delete — removes employee AND all their attendance logs."""
    if not apply:
        print(f"  [DRY-RUN] Would DELETE  id={emp_id}  name={name!r}  (ALL data including logs)")
        return
    cur = conn.cursor()
    # Delete attendance logs first (FK constraint)
    cur.execute("DELETE FROM attendance_logs WHERE employee_id=%s", (emp_id,))
    logs_deleted = cur.rowcount
    # Then delete the employee
    cur.execute("DELETE FROM employees WHERE id=%s", (emp_id,))
    cur.close()
    print(f"  [DELETED]     id={emp_id}  name={name!r}  ({logs_deleted} attendance logs also deleted)")


def db_reactivate(conn, emp_id: str, name: str, apply: bool):
    if not apply:
        print(f"  [DRY-RUN] Would REACTIVATE  id={emp_id}  name={name!r}")
        return
    cur = conn.cursor()
    cur.execute("UPDATE employees SET status='ACTIVE' WHERE id=%s", (emp_id,))
    cur.close()
    print(f"  [REACTIVATED] id={emp_id}  name={name!r}")


# ─────────────────────────────────────────────
# FOLDER PARSER
# ─────────────────────────────────────────────
def parse_folder(folder_name: str) -> tuple:
    
    parts = folder_name.split("_")

    if not parts:
        return None, folder_name

    # New format: emp_<id>_<name...>
    # if parts[0].lower() == "emp" and len(parts) >= 3:
    #     emp_id = parts[1]
    #     name   = " ".join(parts[2:])
    #     return emp_id, name
    if parts[0].lower() == "emp" and len(parts) >= 3:
        emp_id      = parts[1]
        # Last part is designation, middle parts are name
        designation = parts[-1].replace("_", " ")
        name        = " ".join(parts[2:-1])
        return emp_id, name, designation

    # Old format: <id>_<name...>
    if parts[0].isdigit() and len(parts) >= 2:
        emp_id = parts[0]
        name   = " ".join(parts[1:])
        return emp_id, name

    return None, folder_name


def scan_dataset() -> dict:
    
    if not DATASET_DIR.exists():
        print(f"[ERROR] dataset/ not found at: {DATASET_DIR}")
        sys.exit(1)

    found = {}
    for item in sorted(DATASET_DIR.iterdir()):
        if not item.is_dir():
            continue
        # emp_id, name = parse_folder(item.name)
        emp_id, name, designation = parse_folder(item.name)
        if emp_id is None:
            print(f"  [SKIP] Cannot parse folder: {item.name}")
            continue
        # found[emp_id] = {"name": name, "folder": item.name}
        found[emp_id] = {"name": name, "designation": designation, "folder": item.name}

    return found


# ─────────────────────────────────────────────
# PROMPT FOR DESIGNATION (only when adding new)
# ─────────────────────────────────────────────
def prompt_designation(emp_id: str, name: str, apply: bool) -> str:
    
    if not apply:
        return "— enter when applying —"

    print(f"\n  New employee found: ID={emp_id}  Name={name!r}")
    desig = input(f"  Enter designation for {name}: ").strip()
    return desig if desig else "Employee"


# ─────────────────────────────────────────────
# MAIN SYNC
# ─────────────────────────────────────────────
def sync(apply: bool):
    print()
    print("=" * 64)
    print("  EMPLOYEE DATASET  ↔  DATABASE  SYNC")
    print(f"  Mode: {'APPLY  (writing to DB)' if apply else 'DRY-RUN (no changes written)'}")
    print("=" * 64)

    conn         = get_connection()
    db_employees = db_get_all_employees(conn)
    ds_employees = scan_dataset()

    print(f"\n  📁 Dataset folders : {len(ds_employees)}")
    print(f"  🗄️  DB employees    : {len(db_employees)}\n")

    added = deactivated = reactivated = skipped = 0

    # ── 1. New or restored employees ────────────────────────────────
    print("── New / Restored employees ──────────────────────────────────")
    for emp_id, info in ds_employees.items():
        if emp_id not in db_employees:
            # Brand new — ask for designation
            designation = prompt_designation(emp_id, info["name"], apply)
            db_insert_employee(conn, emp_id, info["name"], designation, apply)
            added += 1

        elif db_employees[emp_id]["status"] == "INACTIVE":
            # Folder was restored — reactivate
            db_reactivate(conn, emp_id, db_employees[emp_id]["name"], apply)
            reactivated += 1

        else:
            # Already active and in sync
            db_name  = db_employees[emp_id]["name"]
            db_desig = db_employees[emp_id]["designation"]
            print(f"  [OK]          id={emp_id}  name={db_name!r}  designation={db_desig!r}")
            skipped += 1

    # ── 2. Removed employees (folder deleted) ───────────────────────
    print("\n── Removed employees ─────────────────────────────────────────")
    any_removed = False
    for emp_id, row in db_employees.items():
        if emp_id not in ds_employees:
            # Delete regardless of ACTIVE or INACTIVE status
            db_deactivate(conn, emp_id, row["name"], apply)
            deactivated += 1
            any_removed = True

    if not any_removed:
        print("  No removed employees found.")

    conn.close()

    # ── Summary ──────────────────────────────────────────────────────
    print()
    print("=" * 64)
    print("  SUMMARY")
    print(f"  ✅ Added        : {added}")
    print(f"  🔄 Reactivated  : {reactivated}")
    print(f"  ⛔ Deactivated  : {deactivated}")
    print(f"  ⏭️  Already OK   : {skipped}")
    if not apply and (added + deactivated + reactivated) > 0:
        print()
        print("  ➡️  Run with --apply to write these changes.")
    print("=" * 64)
    print()


# ─────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Sync dataset/ folders with MySQL employees table."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write changes to DB. Without this flag, only a dry-run is shown.",
    )
    args = parser.parse_args()
    sync(apply=args.apply)