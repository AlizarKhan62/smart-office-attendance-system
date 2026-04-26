# backend/app/database.py

import mysql.connector
from datetime import date

# ==========================================
# DATABASE CONNECTION
# ==========================================
def get_db_connection():
    try:
        return mysql.connector.connect(
            host="localhost",
            user="root",
            password="ranksol266@",
            database="employee_tracking",
            autocommit=True
        )
    except mysql.connector.Error as e:
        print(f" Database connection failed: {e}")
        return None


# ==========================================
# EMPLOYEE REGISTRATION
# ==========================================
def register_employee(emp_id, name, designation):
    conn = get_db_connection()
    if not conn:
        return

    cur = conn.cursor()

    # Check if employee already exists
    cur.execute("SELECT id FROM employees WHERE id=%s", (emp_id,))
    if cur.fetchone():
        print(" Employee already exists in DB")
        cur.close()
        conn.close()
        return

    try:
        cur.execute("""
            INSERT INTO employees (id, name, designation)
            VALUES (%s, %s, %s)
        """, (emp_id, name, designation))
        print(f" Employee registered in DB: {name} ({emp_id})")
    except mysql.connector.Error as err:
        print(f" Failed to register employee: {err}")

    cur.close()
    conn.close()


# ==========================================
# MARK ATTENDANCE (IN ONLY)
# ==========================================
# ==========================================
# MARK ATTENDANCE
# ==========================================
def log_attendance(emp_id, camera_id=1, status='IN'):
    conn = get_db_connection()
    if not conn:
        return

    cur = conn.cursor()

    try:
        cur.execute("""
            INSERT INTO attendance_logs (employee_id, camera_id, status)
            VALUES (%s, %s, %s)
        """, (emp_id, camera_id, status))
        print(f" {status} marked (emp_id={emp_id}, cam={camera_id})")
    except mysql.connector.Error as err:
        print(f" Failed to log attendance: {err}")
    finally:
        cur.close()
        conn.close()


# ==========================================
# LOOKUP FUNCTIONS
# ==========================================
def get_employee_by_id(emp_id):
    conn = get_db_connection()
    if not conn:
        return None

    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT id, name, designation
        FROM employees
        WHERE id=%s
    """, (emp_id,))

    row = cur.fetchone()
    cur.close()
    conn.close()
    return row


def get_employee_by_name(name):
    conn = get_db_connection()
    if not conn:
        return None

    cur = conn.cursor(dictionary=True)

    cur.execute("""
        SELECT id, name, designation 
        FROM employees 
        WHERE name=%s
    """, (name,))
    row = cur.fetchone()

    cur.close()
    conn.close()
    return row