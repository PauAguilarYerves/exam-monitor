from flask import Flask, request, jsonify, render_template, session, redirect, make_response, send_file
import sqlite3
import os
import re
import csv
import io
from datetime import datetime
from pathlib import Path
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "exam-monitor-secret-key-2024")
DB_PATH = Path(__file__).parent / "monitor.db"
PASSWD_FILE = Path(__file__).parent / ".passwd"
AGENT_PATH = Path(__file__).parent.parent / "agent" / "agent.py"
DEFAULT_PASSWORD = "exammonitor"


def get_agent_version():
    try:
        match = re.search(r'^AGENT_VERSION\s*=\s*["\'](.+?)["\']', AGENT_PATH.read_text(), re.MULTILINE)
        return match.group(1) if match else "0.0.0"
    except Exception:
        return "0.0.0"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_password():
    if PASSWD_FILE.exists():
        return PASSWD_FILE.read_text().strip()
    return DEFAULT_PASSWORD


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get("logged_in"):
            if request.path.startswith("/api/"):
                return jsonify({"error": "unauthorized"}), 401
            return redirect("/login")
        return f(*args, **kwargs)
    return decorated


def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS visits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pc TEXT NOT NULL,
            ip TEXT,
            user TEXT,
            url TEXT NOT NULL,
            title TEXT,
            visited_at TEXT,
            received_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS heartbeats (
            pc TEXT PRIMARY KEY,
            ip TEXT,
            user TEXT,
            last_seen TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if request.form.get("password", "") == get_password():
            session["logged_in"] = True
            return redirect("/")
        error = "Contraseña incorrecta"
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


@app.route("/api/version")
def api_version():
    return jsonify({"version": get_agent_version()})


@app.route("/api/agent")
def api_agent():
    if not AGENT_PATH.exists():
        return jsonify({"error": "not found"}), 404
    return send_file(AGENT_PATH, mimetype="text/plain")


@app.route("/api/report", methods=["POST"])
def receive_report():
    data = request.get_json()
    if not data or "pc" not in data or "urls" not in data:
        return jsonify({"error": "invalid"}), 400

    pc = data["pc"]
    ip = data.get("ip", "")
    user = data.get("user", "")
    received_at = datetime.now().isoformat()
    conn = get_db()
    conn.execute(
        "INSERT OR REPLACE INTO heartbeats (pc, ip, user, last_seen) VALUES (?, ?, ?, ?)",
        (pc, ip, user, received_at)
    )
    for entry in data["urls"]:
        url = entry.get("url", "")
        visited_at = entry.get("visited_at")
        exists = conn.execute(
            "SELECT 1 FROM visits WHERE pc=? AND url=?",
            (pc, url)
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO visits (pc, ip, user, url, title, visited_at, received_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (pc, ip, user, url, entry.get("title", ""), visited_at, received_at)
            )
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/data")
@login_required
def get_data():
    conn = get_db()
    rows = conn.execute("""
        SELECT pc, ip, user, url, title, visited_at, received_at
        FROM visits
        ORDER BY received_at DESC
        LIMIT 500
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/export")
@login_required
def export_csv():
    conn = get_db()
    rows = conn.execute("""
        SELECT pc, ip, user, url, title, visited_at, received_at
        FROM visits
        ORDER BY received_at ASC
    """).fetchall()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["PC", "IP", "Usuario", "URL", "Titulo", "Visitado", "Recibido"])
    for row in rows:
        writer.writerow([
            row["pc"], row["ip"], row["user"], row["url"],
            row["title"], row["visited_at"], row["received_at"]
        ])

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    response = make_response(output.getvalue())
    response.headers["Content-Disposition"] = f'attachment; filename="examen_{ts}.csv"'
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    return response


@app.route("/api/clear", methods=["POST"])
@login_required
def clear_data():
    conn = get_db()
    conn.execute("DELETE FROM visits")
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/pcs")
@login_required
def get_pcs():
    conn = get_db()
    rows = conn.execute("""
        SELECT h.pc, h.ip, h.user, h.last_seen, COUNT(v.id) as total_visits
        FROM heartbeats h
        LEFT JOIN visits v ON v.pc = h.pc
        GROUP BY h.pc
        ORDER BY h.last_seen DESC
    """).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/")
@login_required
def dashboard():
    return render_template("dashboard.html")


if __name__ == "__main__":
    init_db()
    print("Servidor iniciado en http://0.0.0.0:5000")
    print(f"Contrasena del dashboard: {get_password()}")
    app.run(host="0.0.0.0", port=5000, debug=False)
