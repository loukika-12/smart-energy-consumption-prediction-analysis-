from datetime import datetime, timezone
import os
import sqlite3
import threading
import uuid

import joblib
import numpy as np
from flask import Flask, jsonify, request, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash

try:
    from flask_cors import CORS
except ImportError:
    CORS = None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(BASE_DIR, "model.pkl")
DB_PATH = os.path.join(BASE_DIR, "sea.database")

app = Flask(__name__, static_folder="..", static_url_path="")
if CORS:
    CORS(app)

model = joblib.load(MODEL_PATH)
db_lock = threading.Lock()


@app.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return response


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def _default_users():
    return [
        {
            "id": str(uuid.uuid4()),
            "name": "Demo User",
            "email": "user@example.com",
            "password_hash": generate_password_hash("user123"),
            "role": "user",
            "joined_at": "2026-02-19",
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Demo Admin",
            "email": "admin@example.com",
            "password_hash": generate_password_hash("admin123"),
            "role": "admin",
            "joined_at": "2026-02-19",
        },
    ]


def _create_schema(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            joined_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS predictions (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            hour INTEGER NOT NULL,
            day INTEGER NOT NULL,
            month INTEGER NOT NULL,
            weekday INTEGER NOT NULL,
            prediction REAL NOT NULL,
            actual_consumption REAL NULL,
            bookmarked INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        """
    )
    conn.commit()


def _seed_users_if_empty(conn):
    row = conn.execute("SELECT COUNT(*) AS total FROM users").fetchone()
    if row["total"] > 0:
        return

    for user in _default_users():
        conn.execute(
            """
            INSERT INTO users (id, name, email, password_hash, role, joined_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                user["name"],
                user["email"],
                user["password_hash"],
                user["role"],
                user["joined_at"],
            ),
        )
    conn.commit()


def _init_db():
    try:
        conn = _connect()
    except sqlite3.DatabaseError:
        if os.path.exists(DB_PATH):
            os.replace(DB_PATH, DB_PATH + ".broken")
        conn = _connect()

    with conn:
        _create_schema(conn)
        _seed_users_if_empty(conn)
    conn.close()


def _public_user(row):
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "joinedAt": row["joined_at"],
    }


def _predict_value(hour, day, month, weekday):
    features = np.array([[hour, day, month, weekday]])
    return float(model.predict(features)[0])


def _build_daily_pattern(day, month, weekday):
    return [round(_predict_value(hour, day, month, weekday), 3) for hour in range(24)]


def _build_weekly_pattern(hour, day, month):
    return [round(_predict_value(hour, day, month, wd), 3) for wd in range(7)]


def _require_auth():
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None, jsonify({"error": "Unauthorized"}), 401

    token = auth_header.replace("Bearer ", "", 1).strip()
    if not token:
        return None, jsonify({"error": "Unauthorized"}), 401

    with db_lock:
        conn = _connect()
        row = conn.execute(
            """
            SELECT s.token, u.*
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        conn.close()

    if not row:
        return None, jsonify({"error": "Unauthorized"}), 401

    user = {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
        "joined_at": row["joined_at"],
    }
    return {"token": token, "user": user}, None, None


@app.route("/")
def home():
    return send_from_directory("..", "index.html")


@app.route("/auth/register", methods=["POST"])
def register():
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip()
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))
    role = str(payload.get("role", "user")).strip().lower()
    if role not in {"user", "admin"}:
        role = "user"

    if not name or not email or len(password) < 6:
        return jsonify({"error": "Invalid registration data"}), 400

    user_id = str(uuid.uuid4())
    token = str(uuid.uuid4())
    joined_at = datetime.now().strftime("%Y-%m-%d")

    with db_lock:
        conn = _connect()
        existing = conn.execute(
            "SELECT id FROM users WHERE lower(email) = ?", (email,)
        ).fetchone()
        if existing:
            conn.close()
            return jsonify({"error": "Email already registered"}), 409

        conn.execute(
            """
            INSERT INTO users (id, name, email, password_hash, role, joined_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, name, email, generate_password_hash(password), role, joined_at),
        )
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user_id, utc_now_iso()),
        )
        conn.commit()

        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        conn.close()

    return jsonify({"token": token, "user": _public_user(user_row)}), 201


@app.route("/auth/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email", "")).strip().lower()
    password = str(payload.get("password", ""))
    if not email or not password:
        return jsonify({"error": "Email and password required"}), 400

    with db_lock:
        conn = _connect()
        user_row = conn.execute(
            "SELECT * FROM users WHERE lower(email) = ?", (email,)
        ).fetchone()
        if not user_row or not check_password_hash(user_row["password_hash"], password):
            conn.close()
            return jsonify({"error": "Invalid email or password"}), 401

        token = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user_row["id"], utc_now_iso()),
        )
        conn.commit()
        conn.close()

    return jsonify({"token": token, "user": _public_user(user_row)})


@app.route("/auth/me", methods=["GET"])
def me():
    auth, error_response, status = _require_auth()
    if error_response:
        return error_response, status

    user = auth["user"]
    return jsonify(
        {
            "user": {
                "id": user["id"],
                "name": user["name"],
                "email": user["email"],
                "role": user["role"],
                "joinedAt": user["joined_at"],
            }
        }
    )


@app.route("/auth/logout", methods=["POST"])
def logout():
    auth, error_response, status = _require_auth()
    if error_response:
        return error_response, status

    with db_lock:
        conn = _connect()
        conn.execute("DELETE FROM sessions WHERE token = ?", (auth["token"],))
        conn.commit()
        conn.close()

    return jsonify({"ok": True})


@app.route("/predict", methods=["POST"])
def predict():
    auth, error_response, status = _require_auth()
    if error_response:
        return error_response, status

    payload = request.get_json(silent=True) or {}
    try:
        hour = int(payload["hour"])
        day = int(payload["day"])
        month = int(payload["month"])
        weekday = int(payload["weekday"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Invalid input data"}), 400

    if not (0 <= hour <= 23 and 1 <= day <= 31 and 1 <= month <= 12 and 0 <= weekday <= 6):
        return jsonify({"error": "Input out of range"}), 400

    prediction = round(_predict_value(hour, day, month, weekday), 3)
    prediction_id = str(uuid.uuid4())
    created_at = utc_now_iso()

    daily_pattern = _build_daily_pattern(day, month, weekday)
    weekly_pattern = _build_weekly_pattern(hour, day, month)

    with db_lock:
        conn = _connect()
        conn.execute(
            """
            INSERT INTO predictions
            (id, user_id, hour, day, month, weekday, prediction, actual_consumption, bookmarked, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                prediction_id,
                auth["user"]["id"],
                hour,
                day,
                month,
                weekday,
                prediction,
                None,
                0,
                created_at,
            ),
        )
        conn.commit()

        rows = conn.execute(
            """
            SELECT prediction, actual_consumption, created_at
            FROM predictions
            WHERE user_id = ?
            ORDER BY created_at ASC
            LIMIT 30
            """,
            (auth["user"]["id"],),
        ).fetchall()
        conn.close()

    comparison_labels = [
        datetime.fromisoformat(r["created_at"]).strftime("%m-%d %H:%M") for r in rows
    ]
    comparison_predicted = [round(float(r["prediction"]), 3) for r in rows]
    comparison_actual = [
        round(float(r["actual_consumption"] if r["actual_consumption"] is not None else r["prediction"]), 3)
        for r in rows
    ]

    return jsonify(
        {
            "predictionId": prediction_id,
            "prediction": prediction,
            "inputs": {"hour": hour, "day": day, "month": month, "weekday": weekday},
            "dailyPattern": daily_pattern,
            "weeklyPattern": weekly_pattern,
            "comparison": {
                "labels": comparison_labels,
                "predicted": comparison_predicted,
                "actual": comparison_actual,
            },
        }
    )


@app.route("/predictions/bookmark", methods=["POST"])
def bookmark_prediction():
    auth, error_response, status = _require_auth()
    if error_response:
        return error_response, status

    payload = request.get_json(silent=True) or {}
    prediction_id = str(payload.get("predictionId", "")).strip()
    if not prediction_id:
        return jsonify({"error": "predictionId is required"}), 400

    with db_lock:
        conn = _connect()
        row = conn.execute(
            "SELECT id FROM predictions WHERE id = ? AND user_id = ?",
            (prediction_id, auth["user"]["id"]),
        ).fetchone()
        if not row:
            conn.close()
            return jsonify({"error": "Prediction not found"}), 404

        conn.execute("UPDATE predictions SET bookmarked = 1 WHERE id = ?", (prediction_id,))
        conn.commit()
        conn.close()

    return jsonify({"ok": True})


@app.route("/predictions/my", methods=["GET"])
def my_predictions():
    auth, error_response, status = _require_auth()
    if error_response:
        return error_response, status

    with db_lock:
        conn = _connect()
        rows = conn.execute(
            """
            SELECT id, hour, day, month, weekday, prediction, actual_consumption, bookmarked, created_at
            FROM predictions
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT 50
            """,
            (auth["user"]["id"],),
        ).fetchall()
        conn.close()

    return jsonify(
        {
            "predictions": [
                {
                    "id": r["id"],
                    "hour": r["hour"],
                    "day": r["day"],
                    "month": r["month"],
                    "weekday": r["weekday"],
                    "prediction": round(float(r["prediction"]), 3),
                    "actualConsumption": r["actual_consumption"],
                    "bookmarked": bool(r["bookmarked"]),
                    "timestamp": r["created_at"],
                }
                for r in rows
            ]
        }
    )


@app.route("/admin/stats", methods=["GET"])
def admin_stats():
    auth, error_response, status = _require_auth()
    if error_response:
        return error_response, status
    if auth["user"]["role"] != "admin":
        return jsonify({"error": "Forbidden"}), 403

    with db_lock:
        conn = _connect()
        total_users = conn.execute("SELECT COUNT(*) AS total FROM users").fetchone()["total"]
        total_predictions = conn.execute(
            "SELECT COUNT(*) AS total FROM predictions"
        ).fetchone()["total"]
        avg_row = conn.execute("SELECT AVG(prediction) AS avg_val FROM predictions").fetchone()
        conn.close()

    avg_consumption = round(float(avg_row["avg_val"]), 3) if avg_row["avg_val"] is not None else 0.0
    return jsonify(
        {
            "totalUsers": total_users,
            "totalPredictions": total_predictions,
            "avgConsumption": avg_consumption,
        }
    )


@app.route("/admin/users", methods=["GET"])
def admin_users():
    auth, error_response, status = _require_auth()
    if error_response:
        return error_response, status
    if auth["user"]["role"] != "admin":
        return jsonify({"error": "Forbidden"}), 403

    with db_lock:
        conn = _connect()
        rows = conn.execute(
            """
            SELECT
                u.name,
                u.email,
                u.role,
                u.joined_at,
                COUNT(p.id) AS prediction_count
            FROM users u
            LEFT JOIN predictions p ON p.user_id = u.id
            GROUP BY u.id, u.name, u.email, u.role, u.joined_at
            ORDER BY u.joined_at ASC
            """
        ).fetchall()
        conn.close()

    return jsonify(
        {
            "users": [
                {
                    "name": r["name"],
                    "email": r["email"],
                    "role": r["role"],
                    "joinedAt": r["joined_at"],
                    "predictionCount": r["prediction_count"],
                }
                for r in rows
            ]
        }
    )


@app.route("/<path:path>")
def serve_static(path):
    return send_from_directory("..", path)


_init_db()

if __name__ == "__main__":
    app.run(debug=True)
