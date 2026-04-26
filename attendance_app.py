
from flask import Flask, render_template, request, jsonify, send_file
import mysql.connector
import openpyxl
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter
from datetime import datetime, timedelta, date
import io

app = Flask(__name__, template_folder="frontend")

# ─────────────────────────────────────────────
# DB
# ─────────────────────────────────────────────
DB_CONFIG = dict(
    host     = "localhost",
    user     = "root",
    password = "ranksol266@",
    database = "employee_tracking",
)

def get_conn():
    return mysql.connector.connect(**DB_CONFIG)


# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────
def daterange_from_period(period: str, custom_from: str = None, custom_to: str = None):
    today = date.today()
    if period == "today":
        return today, today
    elif period == "week":
        start = today - timedelta(days=today.weekday())
        return start, today
    elif period == "month":
        return today.replace(day=1), today
    elif period == "custom" and custom_from and custom_to:
        return (
            datetime.strptime(custom_from, "%Y-%m-%d").date(),
            datetime.strptime(custom_to,   "%Y-%m-%d").date(),
        )
    return today.replace(day=1), today


# ─────────────────────────────────────────────
# API ROUTES
# ─────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/employees")
def api_employees():
    conn = get_conn()
    cur  = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, name, designation FROM employees WHERE status='ACTIVE' ORDER BY name"
    )
    rows = cur.fetchall()
    cur.close(); conn.close()
    return jsonify(rows)


@app.route("/api/logs")
def api_logs():
    emp_id     = request.args.get("emp_id", "all")
    period     = request.args.get("period", "month")
    custom_from = request.args.get("from")
    custom_to   = request.args.get("to")

    date_from, date_to = daterange_from_period(period, custom_from, custom_to)

    conn = get_conn()
    cur  = conn.cursor(dictionary=True)

    base_sql = """
        SELECT
            al.id,
            e.name,
            e.designation,
            al.status,
            al.camera_id,
            DATE(al.timestamp)      AS log_date,
            TIME(al.timestamp)      AS log_time,
            al.timestamp
        FROM attendance_logs al
        JOIN employees e ON e.id = al.employee_id
        WHERE DATE(al.timestamp) BETWEEN %s AND %s
    """
    params = [date_from, date_to]

    if emp_id != "all":
        base_sql += " AND al.employee_id = %s"
        params.append(emp_id)

    base_sql += " ORDER BY al.timestamp DESC"

    cur.execute(base_sql, params)
    rows = cur.fetchall()
    cur.close(); conn.close()

    # Convert non-serialisable types
    for r in rows:
        r["log_date"]  = str(r["log_date"])
        r["log_time"]  = str(r["log_time"])
        r["timestamp"] = str(r["timestamp"])

    return jsonify({"rows": rows, "date_from": str(date_from), "date_to": str(date_to)})


@app.route("/api/summary")
def api_summary():
    """Daily attendance summary: who came IN (and OUT) each day."""
    emp_id     = request.args.get("emp_id", "all")
    period     = request.args.get("period", "month")
    custom_from = request.args.get("from")
    custom_to   = request.args.get("to")

    date_from, date_to = daterange_from_period(period, custom_from, custom_to)

    conn = get_conn()
    cur  = conn.cursor(dictionary=True)

    sql = """
        SELECT
            e.id   AS emp_id,
            e.name,
            e.designation,
            DATE(al.timestamp)                          AS log_date,
            MIN(IF(al.status='IN',  al.timestamp, NULL)) AS first_in,
            MAX(IF(al.status='OUT', al.timestamp, NULL)) AS last_out,
            COUNT(IF(al.status='IN', 1, NULL))           AS in_count,
            COUNT(IF(al.status='OUT',1, NULL))           AS out_count
        FROM attendance_logs al
        JOIN employees e ON e.id = al.employee_id
        WHERE DATE(al.timestamp) BETWEEN %s AND %s

    """
    params = [date_from, date_to]
    if emp_id != "all":
        sql += " AND al.employee_id = %s"
        params.append(emp_id)
    sql += " GROUP BY e.id, DATE(al.timestamp) ORDER BY log_date DESC, e.name"

    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close(); conn.close()

    for r in rows:
        r["log_date"]  = str(r["log_date"])
        r["first_in"]  = str(r["first_in"])  if r["first_in"]  else None
        r["last_out"]  = str(r["last_out"]) if r["last_out"] else None

    return jsonify({"rows": rows, "date_from": str(date_from), "date_to": str(date_to)})


@app.route("/api/download")
def api_download():
    emp_id      = request.args.get("emp_id", "all")
    period      = request.args.get("period", "month")
    custom_from = request.args.get("from")
    custom_to   = request.args.get("to")
    report_type = request.args.get("type", "detailed")  # detailed | summary

    date_from, date_to = daterange_from_period(period, custom_from, custom_to)

    conn = get_conn()
    cur  = conn.cursor(dictionary=True)

    if report_type == "summary":
        sql = """
            SELECT
                e.name,
                e.designation,
                DATE(al.timestamp)                          AS log_date,
                MIN(IF(al.status='IN',  al.timestamp, NULL)) AS first_in,
                MAX(IF(al.status='OUT', al.timestamp, NULL)) AS last_out,
                COUNT(IF(al.status='IN', 1, NULL))           AS in_count,
                COUNT(IF(al.status='OUT',1, NULL))           AS out_count
            FROM attendance_logs al
            JOIN employees e ON e.id = al.employee_id
            WHERE DATE(al.timestamp) BETWEEN %s AND %s
        """
        params = [date_from, date_to]
        if emp_id != "all":
            sql += " AND al.employee_id = %s"
            params.append(emp_id)
        sql += " GROUP BY e.id, DATE(al.timestamp) ORDER BY log_date, e.name"
    else:
        sql = """
            SELECT
                e.name, e.designation,
                al.status,
                al.camera_id,
                al.timestamp
            FROM attendance_logs al
            JOIN employees e ON e.id = al.employee_id
            WHERE DATE(al.timestamp) BETWEEN %s AND %s
        """
        params = [date_from, date_to]
        if emp_id != "all":
            sql += " AND al.employee_id = %s"
            params.append(emp_id)
        sql += " ORDER BY al.timestamp"

    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close(); conn.close()

    # ── Build Excel ──────────────────────────────────────────────────
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Attendance"

    # Colour palette
    HEADER_BG  = "1A1A2E"
    HEADER_FG  = "FFFFFF"
    SUBHEAD_BG = "16213E"
    SUBHEAD_FG = "E94560"
    ALT_ROW    = "F0F4FF"
    IN_COLOR   = "D4EDDA"
    OUT_COLOR  = "F8D7DA"

    thin = Side(style="thin", color="DDDDDD")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Title row
    ws.merge_cells("A1:G1")
    title_cell = ws["A1"]
    emp_label  = "All Employees" if emp_id == "all" else f"Employee #{emp_id}"
    title_cell.value = (
        f"Attendance Report  |  {emp_label}  |  "
        f"{date_from.strftime('%d %b %Y')} – {date_to.strftime('%d %b %Y')}"
    )
    title_cell.font      = Font(name="Calibri", bold=True, size=14, color=HEADER_FG)
    title_cell.fill      = PatternFill("solid", fgColor=HEADER_BG)
    title_cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 30

    # Generated-at row
    ws.merge_cells("A2:G2")
    gen_cell = ws["A2"]
    gen_cell.value = f"Generated: {datetime.now().strftime('%d %b %Y %H:%M')}"
    gen_cell.font  = Font(name="Calibri", italic=True, size=10, color="888888")
    gen_cell.fill  = PatternFill("solid", fgColor="F8F9FA")
    gen_cell.alignment = Alignment(horizontal="right")
    ws.row_dimensions[2].height = 18

    # Column headers
    if report_type == "summary":
        headers = ["Employee", "Designation", "Date", "First IN", "Last OUT", "IN Count", "OUT Count"]
    else:
        headers = ["Employee", "Designation", "Status", "Camera", "Date", "Time", "Timestamp"]

    header_row = 3
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col, value=h)
        cell.font      = Font(name="Calibri", bold=True, size=11, color=SUBHEAD_FG)
        cell.fill      = PatternFill("solid", fgColor=SUBHEAD_BG)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border    = border
    ws.row_dimensions[header_row].height = 22

    # Data rows
    for i, row in enumerate(rows, 1):
        r = header_row + i
        is_alt = (i % 2 == 0)

        if report_type == "summary":
            first_in  = str(row["first_in"]) if row["first_in"] else "—"
            last_out  = str(row["last_out"]) if row["last_out"] else "—"
            values = [
                row["name"], row["designation"],
                str(row["log_date"]),
                first_in, last_out,
                row["in_count"], row["out_count"],
            ]
            row_color = ALT_ROW if is_alt else "FFFFFF"
        else:
            ts = row["timestamp"]
            values = [
                row["name"], row["designation"],
                row["status"],
                f"Camera {row['camera_id']}",
                str(ts.date()) if hasattr(ts, "date") else str(ts)[:10],
                str(ts.time())[:8] if hasattr(ts, "time") else str(ts)[11:19],
                str(ts),
            ]
            if row["status"] == "IN":
                row_color = IN_COLOR if not is_alt else "C8E6C9"
            else:
                row_color = OUT_COLOR if not is_alt else "FFCDD2"

        for col, val in enumerate(values, 1):
            cell = ws.cell(row=r, column=col, value=val)
            cell.font      = Font(name="Calibri", size=10)
            cell.fill      = PatternFill("solid", fgColor=row_color)
            cell.alignment = Alignment(horizontal="center" if col > 2 else "left",
                                       vertical="center")
            cell.border    = border
        ws.row_dimensions[r].height = 18

    # Auto-width columns
    col_widths = [22, 18, 14, 18, 18, 10, 10] if report_type == "summary" else \
                 [22, 18, 10, 12, 14, 12, 24]
    for i, w in enumerate(col_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # Summary stats at bottom
    if rows:
        last_data_row = header_row + len(rows)
        ws.cell(row=last_data_row + 2, column=1,
                value=f"Total Records: {len(rows)}").font = Font(bold=True, size=10)

    # ── Stream to response ───────────────────────────────────────────
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    filename = (
        f"attendance_{emp_id}_{period}_{date_from}_{date_to}_{report_type}.xlsx"
    )
    return send_file(
        buf,
        as_attachment     = True,
        download_name     = filename,
        mimetype          = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


if __name__ == "__main__":
    import os
    os.makedirs("templates", exist_ok=True)
    app.run(debug=True, port=5050)