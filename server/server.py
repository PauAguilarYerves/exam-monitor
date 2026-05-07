from flask import Flask, request, jsonify, render_template
import sqlite3
from datetime import datetime
from pathlib import Path

app = Flask(__name__)
DB_PATH = Path(__file__).parent / "monitor.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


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


@app.route("/api/clear", methods=["POST"])
def clear_data():
    conn = get_db()
    conn.execute("DELETE FROM visits")
    conn.commit()
    conn.close()
    return jsonify({"ok": True})


@app.route("/api/pcs")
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
def dashboard():
    return render_template("dashboard.html")


if __name__ == "__main__":
    init_db()
    print("Servidor iniciado en http://0.0.0.0:5000")
    app.run(host="0.0.0.0", port=5000, debug=False)
