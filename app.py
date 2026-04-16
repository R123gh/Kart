"""
╔══════════════════════════════════════════════════════════╗
║       KART SAGE – Flask Backend  (app.py)               ║
║       All APIs for the Smart Autonomous Shopping System ║
╚══════════════════════════════════════════════════════════╝
"""

import atexit
import base64
import logging
import os
import random
import sqlite3
import time
from io import BytesIO

import qrcode
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

from serial_controller import (
    ArduinoResponse,
    ArduinoSerialController,
    InvalidControlCommand,
    SerialConnectionError,
    SerialSettings,
)


logger = logging.getLogger(__name__)


def _read_int(name, default):
    value = os.getenv(name)
    if not value:
        return default
    return int(value)


def _read_float(name, default):
    value = os.getenv(name)
    if not value:
        return default
    return float(value)


# ── APP SETUP ──────────────────────────────────────────────
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__, static_folder="static", static_url_path="/static")
CORS(app)  # Allow frontend (file:// or different port) to call APIs

DB_PATH = os.path.join(ROOT_DIR, "kartsage.db")
QR_DIR = os.path.join(ROOT_DIR, "static", "qr")
os.makedirs(QR_DIR, exist_ok=True)

SERIAL_SETTINGS = SerialSettings(
    port=(os.getenv("ARDUINO_SERIAL_PORT") or "AUTO"),
    baudrate=_read_int("ARDUINO_SERIAL_BAUDRATE", 9600),
    timeout=_read_float("ARDUINO_SERIAL_TIMEOUT", 1.0),
    write_timeout=_read_float("ARDUINO_SERIAL_WRITE_TIMEOUT", 1.0),
    connect_delay=_read_float("ARDUINO_SERIAL_CONNECT_DELAY", 2.0),
)
arduino_controller = ArduinoSerialController(SERIAL_SETTINGS)
atexit.register(arduino_controller.close)

# ── RUNTIME STATE (in-memory, simulates hardware) ──────────
cart_state = {
    "mode": "Follow Me",
    "stopped": False,
    "battery": 88.0,
    "distance": 1.8,
    "speed": "Medium",
    "speed_ms": 1.2,
    "obstacle": False,
    "uptime_start": time.time(),
    "motor_running": False,
    "manual_direction": "stop",
    "serial_port": SERIAL_SETTINGS.port or "AUTO",
    "hardware_connected": False,
    "hardware_message": "Manual drive ready. Motors are OFF.",
    "last_hardware_command": "S",
}

# Speed options for simulation
SPEEDS = [
    {"label": "Slow", "ms": 0.5},
    {"label": "Medium", "ms": 1.2},
    {"label": "Fast", "ms": 2.1},
]

MANUAL_DRIVE_PROFILES = {
    "forward": {"label": "Forward", "ms": 0.45, "distance": (0.6, 1.6)},
    "backward": {"label": "Backward", "ms": 0.35, "distance": (0.3, 1.1)},
    "left": {"label": "Turning Left", "ms": 0.2, "distance": (0.2, 0.7)},
    "right": {"label": "Turning Right", "ms": 0.2, "distance": (0.2, 0.7)},
}

# ── STORE CATALOGUE (item → location mapping) ───────────────
STORE_MAP = {
    "bread": {"name": "Whole Wheat Bread", "aisle": "A2", "distance": "32m", "eta": "1 min", "direction": 45},
    "milk": {"name": "Amul Full Cream Milk", "aisle": "B1", "distance": "18m", "eta": "1 min", "direction": 90},
    "rice": {"name": "Basmati Rice 5kg", "aisle": "C3", "distance": "60m", "eta": "3 min", "direction": 200},
    "biscuits": {"name": "Britannia Biscuits", "aisle": "A3", "distance": "45m", "eta": "2 min", "direction": 120},
    "noodles": {"name": "Maggi Noodles Pack", "aisle": "D2", "distance": "72m", "eta": "3 min", "direction": 270},
    "toothpaste": {"name": "Colgate Toothpaste", "aisle": "E1", "distance": "88m", "eta": "4 min", "direction": 315},
    "oil": {"name": "Sunflower Oil 1L", "aisle": "C2", "distance": "55m", "eta": "2 min", "direction": 160},
    "namkeen": {"name": "Haldiram Namkeen", "aisle": "A4", "distance": "40m", "eta": "2 min", "direction": 30},
    "atta": {"name": "Aashirvaad Atta 10kg", "aisle": "C1", "distance": "50m", "eta": "2 min", "direction": 180},
    "bournvita": {"name": "Bournvita 500g", "aisle": "B3", "distance": "38m", "eta": "2 min", "direction": 100},
    "soap": {"name": "Dove Soap Pack", "aisle": "E2", "distance": "95m", "eta": "4 min", "direction": 340},
    "salt": {"name": "Tata Salt 1kg", "aisle": "C4", "distance": "65m", "eta": "3 min", "direction": 220},
    "tea": {"name": "Lipton Green Tea", "aisle": "B2", "distance": "28m", "eta": "1 min", "direction": 70},
    "chocolate": {"name": "Cadbury Dairy Milk", "aisle": "A1", "distance": "15m", "eta": "1 min", "direction": 10},
    "chips": {"name": "Lays Classic Chips", "aisle": "A5", "distance": "52m", "eta": "2 min", "direction": 140},
    "juice": {"name": "Tropicana Juice 1L", "aisle": "F1", "distance": "110m", "eta": "5 min", "direction": 260},
    "sugar": {"name": "Sugar 1kg", "aisle": "C5", "distance": "70m", "eta": "3 min", "direction": 230},
    "coffee": {"name": "Nescafe Classic 50g", "aisle": "B4", "distance": "42m", "eta": "2 min", "direction": 110},
    "shampoo": {"name": "Head & Shoulders 200ml", "aisle": "E3", "distance": "100m", "eta": "4 min", "direction": 350},
    "jam": {"name": "Kissan Jam", "aisle": "D3", "distance": "80m", "eta": "3 min", "direction": 285},
}


# ── DATABASE HELPERS ────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                name     TEXT    NOT NULL,
                price    REAL    NOT NULL,
                position TEXT    NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cart (
                id       INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id  INTEGER NOT NULL,
                name     TEXT    NOT NULL,
                qty      INTEGER NOT NULL DEFAULT 1,
                price    REAL    NOT NULL,
                FOREIGN KEY (item_id) REFERENCES items(id)
            );
            """
        )

        count = conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        if count == 0:
            seed_items = [
                ("Amul Full Cream Milk", 55.00, "B1"),
                ("Britannia Biscuits", 45.00, "A3"),
                ("Basmati Rice 5kg", 480.00, "C3"),
                ("Maggi Noodles Pack", 55.00, "D2"),
                ("Colgate Toothpaste", 84.00, "E1"),
                ("Sunflower Oil 1L", 170.00, "C2"),
                ("Haldiram Namkeen", 95.00, "A4"),
                ("Parle-G Biscuits", 20.00, "A3"),
                ("Aashirvaad Atta 10kg", 550.00, "C1"),
                ("Bournvita 500g", 340.00, "B3"),
                ("Dove Soap Pack", 210.00, "E2"),
                ("Tata Salt 1kg", 21.00, "C4"),
                ("Lipton Green Tea", 195.00, "B2"),
                ("Cadbury Dairy Milk", 70.25, "A1"),
                ("Lays Classic Chips", 30.00, "A5"),
                ("Tropicana Juice 1L", 120.00, "F1"),
                ("Nescafe Classic 50g", 275.00, "B4"),
                ("Kissan Jam", 95.00, "D3"),
                ("Surf Excel 1kg", 210.00, "E4"),
                ("Head & Shoulders 200ml", 299.00, "E3"),
            ]
            conn.executemany("INSERT INTO items (name, price, position) VALUES (?,?,?)", seed_items)

        cart_count = conn.execute("SELECT COUNT(*) FROM cart").fetchone()[0]
        if cart_count == 0:
            seed_cart = [
                (1, "Amul Full Cream Milk", 2, 120.00),
                (2, "Britannia Biscuits", 3, 135.00),
                (3, "Basmati Rice 5kg", 1, 480.00),
                (4, "Maggi Noodles Pack", 4, 220.00),
                (5, "Colgate Toothpaste", 2, 168.00),
                (6, "Sunflower Oil 1L", 2, 340.00),
                (7, "Haldiram Namkeen", 2, 190.00),
                (8, "Parle-G Biscuits", 5, 100.00),
                (9, "Aashirvaad Atta 10kg", 1, 550.00),
                (10, "Bournvita 500g", 1, 340.00),
                (11, "Dove Soap Pack", 1, 210.00),
                (12, "Tata Salt 1kg", 2, 42.00),
                (13, "Lipton Green Tea", 1, 195.00),
                (14, "Cadbury Dairy Milk", 3, 210.75),
            ]
            conn.executemany(
                "INSERT INTO cart (item_id, name, qty, price) VALUES (?,?,?,?)",
                seed_cart,
            )
        conn.commit()


def serve_project_file(filename):
    return send_from_directory(ROOT_DIR, filename)


def status_payload():
    uptime_secs = int(time.time() - cart_state["uptime_start"])
    return {
        "distance": cart_state["distance"],
        "speed": cart_state["speed"],
        "speed_ms": cart_state["speed_ms"],
        "mode": cart_state["mode"],
        "battery": round(cart_state["battery"], 1),
        "obstacle": cart_state["obstacle"],
        "stopped": cart_state["stopped"],
        "uptime_seconds": uptime_secs,
        "motor_running": cart_state["motor_running"],
        "manual_direction": cart_state["manual_direction"],
        "serial_port": cart_state["serial_port"],
        "hardware_connected": cart_state["hardware_connected"],
        "hardware_message": cart_state["hardware_message"],
        "last_hardware_command": cart_state["last_hardware_command"],
    }


def send_motor_command(command):
    serial_command, response = arduino_controller.send_command_and_read(command)
    cart_state["serial_port"] = arduino_controller.port
    cart_state["hardware_connected"] = arduino_controller.is_connected
    cart_state["last_hardware_command"] = serial_command

    if command == "stop":
        cart_state["motor_running"] = False
        cart_state["manual_direction"] = "stop"
    else:
        cart_state["motor_running"] = True
        cart_state["manual_direction"] = command

    # ── Parse Arduino response for sensor data ──────────────
    if response is not None:
        # Update live distance from sensor
        if response.distance is not None:
            cart_state["distance"] = round(response.distance / 100.0, 2)  # cm→m

        # BLOCKED: Arduino refused the command (anti-collision / too far)
        if response.blocked:
            cart_state["motor_running"] = False
            cart_state["manual_direction"] = "stop"
            cart_state["obstacle"] = True
            if response.command == "B":
                cart_state["hardware_message"] = (
                    f"⚠ Backward BLOCKED – rear obstacle at "
                    f"{response.distance:.1f} cm. Motors stopped."
                )
            elif response.command == "F":
                cart_state["hardware_message"] = (
                    f"⚠ Forward BLOCKED – person too far "
                    f"({response.distance:.1f} cm). Motors stopped."
                )
            else:
                cart_state["hardware_message"] = (
                    f"⚠ Command blocked by Arduino. Distance: "
                    f"{response.distance:.1f} cm."
                )
            return serial_command

        # OK: command accepted
        cart_state["obstacle"] = False
        speed_info = f" SPD={response.speed}" if response.speed else ""
        dist_info = f" DIST={response.distance:.1f}cm" if response.distance is not None else ""
        cart_state["hardware_message"] = (
            f"{command.replace('_', ' ').title()} →{speed_info}{dist_info}"
            f" on {SERIAL_SETTINGS.port}."
        )
    else:
        cart_state["hardware_message"] = (
            f"{command.replace('_', ' ').title()} sent to Arduino on {SERIAL_SETTINGS.port}."
        )

    return serial_command


def stop_motor_if_needed(force=False):
    already_stopped = (
        not cart_state["motor_running"]
        and cart_state["manual_direction"] == "stop"
        and cart_state["last_hardware_command"] == "S"
    )
    if already_stopped and not force:
        cart_state["serial_port"] = arduino_controller.port
        cart_state["hardware_connected"] = arduino_controller.is_connected
        cart_state["manual_direction"] = "stop"
        cart_state["last_hardware_command"] = "S"
        cart_state["hardware_message"] = "Motors are already OFF."
        return None
    return send_motor_command("stop")


def _drain_autostop_messages():
    """Check for any AUTOSTOP messages the Arduino sent asynchronously.

    The Arduino may auto-stop the motors between status polls
    (e.g. person walked too far, or backward collision detected).
    We drain those messages here so the dashboard stays in sync.
    """
    responses = arduino_controller.drain_responses(max_lines=5)
    for resp in responses:
        if resp.autostop or resp.blocked:
            cart_state["motor_running"] = False
            cart_state["manual_direction"] = "stop"
            cart_state["obstacle"] = True
            if resp.distance is not None:
                cart_state["distance"] = round(resp.distance / 100.0, 2)
            direction = "Backward" if resp.command == "B" else "Forward"
            tag = "Auto-stopped" if resp.autostop else "Blocked"
            dist_str = f"{resp.distance:.1f} cm" if resp.distance is not None else "unknown"
            cart_state["hardware_message"] = (
                f"⚠ {tag}: {direction} – sensor distance {dist_str}. Motors stopped."
            )
            logger.info("Arduino %s: %s (dist=%s)", tag, direction, dist_str)


def hardware_error_response(exc):
    logger.exception("Arduino serial communication failed.")
    cart_state["serial_port"] = arduino_controller.port
    cart_state["hardware_connected"] = arduino_controller.is_connected
    cart_state["hardware_message"] = str(exc)
    return (
        jsonify(
            {
                "success": False,
                "message": str(exc),
                **status_payload(),
            }
        ),
        503,
    )


# ── SIMULATION / LIVE SENSOR HELPER ─────────────────────────
def tick_simulation():
    """Called on every /api/status to update sensor values.

    When the Arduino is connected the ultrasonic distance is
    queried live; otherwise we fall back to simulated data.
    """
    # ── Drain any async AUTOSTOP / BLOCKED from the Arduino ──
    if arduino_controller.is_connected:
        _drain_autostop_messages()

    if cart_state["stopped"]:
        cart_state["distance"] = 0.0
        cart_state["speed"] = "Stopped"
        cart_state["speed_ms"] = 0.0
        cart_state["obstacle"] = False
        return

    if cart_state["mode"] == "Manual":
        if cart_state["motor_running"]:
            # ── Live sensor distance when hardware is connected ──
            if arduino_controller.is_connected:
                live_dist = arduino_controller.query_distance()
                if live_dist is not None:
                    cart_state["distance"] = round(live_dist / 100.0, 2)  # cm→m
                    cart_state["obstacle"] = live_dist < 6.0
                else:
                    cart_state["obstacle"] = False
            else:
                # Simulation fallback
                profile = MANUAL_DRIVE_PROFILES.get(
                    cart_state["manual_direction"],
                    MANUAL_DRIVE_PROFILES["forward"],
                )
                cart_state["distance"] = round(random.uniform(*profile["distance"]), 1)
                cart_state["obstacle"] = False

            profile = MANUAL_DRIVE_PROFILES.get(
                cart_state["manual_direction"],
                MANUAL_DRIVE_PROFILES["forward"],
            )
            cart_state["speed"] = profile["label"]
            cart_state["speed_ms"] = profile["ms"]
            if cart_state["battery"] > 5:
                cart_state["battery"] = round(cart_state["battery"] - 0.03, 2)
        else:
            cart_state["distance"] = 0.0
            cart_state["speed"] = "Idle"
            cart_state["speed_ms"] = 0.0
            cart_state["obstacle"] = False
        return

    # ── Follow / Navigate modes (simulation) ─────────────────
    sp = random.choice(SPEEDS)
    cart_state["speed"] = sp["label"]
    cart_state["speed_ms"] = sp["ms"]
    cart_state["distance"] = round(random.uniform(0.5, 3.0), 1)
    cart_state["obstacle"] = random.random() < 0.08

    if cart_state["battery"] > 5:
        cart_state["battery"] = round(cart_state["battery"] - 0.05, 2)


# ═══════════════════════════════════════════════════════════
#  API ROUTES
# ═══════════════════════════════════════════════════════════

# ── 1. CART STATUS ──────────────────────────────────────────
@app.route("/api/status", methods=["GET"])
def get_status():
    tick_simulation()
    return jsonify(status_payload())


# ── 2. QUICK CONTROLS ───────────────────────────────────────
@app.route("/api/control", methods=["POST"])
def post_control():
    data = request.get_json(force=True)
    command = data.get("command", "").lower()
    manual_drive_commands = set(MANUAL_DRIVE_PROFILES)

    mode_map = {
        "follow": "Follow Me",
        "navigate": "Navigate",
        "manual": "Manual",
    }

    if command in manual_drive_commands:
        try:
            command_sent = send_motor_command(command)
        except (InvalidControlCommand, SerialConnectionError) as exc:
            return hardware_error_response(exc)

        cart_state["mode"] = "Manual"
        cart_state["stopped"] = False
        tick_simulation()
        return jsonify(
            {
                "success": True,
                "command_sent": command_sent,
                **status_payload(),
            }
        )

    if command == "stop":
        try:
            command_sent = stop_motor_if_needed(force=True)
        except (InvalidControlCommand, SerialConnectionError) as exc:
            return hardware_error_response(exc)

        cart_state["mode"] = "Stopped"
        cart_state["stopped"] = True
        tick_simulation()
        return jsonify(
            {
                "success": True,
                "command_sent": command_sent or "S",
                **status_payload(),
            }
        )

    if command not in mode_map:
        return jsonify({"error": "Unknown command"}), 400

    try:
        stop_motor_if_needed()
    except (InvalidControlCommand, SerialConnectionError) as exc:
        return hardware_error_response(exc)

    cart_state["stopped"] = False
    cart_state["motor_running"] = False
    cart_state["manual_direction"] = "stop"
    cart_state["mode"] = mode_map[command]

    if command == "manual":
        cart_state["distance"] = 0.0
        cart_state["speed"] = "Idle"
        cart_state["speed_ms"] = 0.0
        cart_state["obstacle"] = False
        cart_state["hardware_message"] = (
            f"Manual mode ready on {SERIAL_SETTINGS.port}. Use Forward, Backward, Left, Right, or Stop."
        )
    else:
        cart_state["hardware_message"] = f"{cart_state['mode']} mode active. Motors are OFF."
        tick_simulation()

    cart_state["hardware_connected"] = arduino_controller.is_connected
    return jsonify({"success": True, **status_payload()})


# ── 3. ITEM SEARCH (NAVIGATION) ────────────────────────────
@app.route("/api/search", methods=["GET"])
def search_item():
    query = request.args.get("item", "").lower().strip()
    if not query:
        return jsonify({"error": "No search query provided"}), 400

    result = None
    for key, val in STORE_MAP.items():
        if query == key or query in key or key in query:
            result = val.copy()
            break

    if not result:
        for _, val in STORE_MAP.items():
            if query in val["name"].lower():
                result = val.copy()
                break

    if not result:
        with get_db() as conn:
            row = conn.execute(
                "SELECT name, position FROM items WHERE LOWER(name) LIKE ? LIMIT 1",
                (f"%{query}%",),
            ).fetchone()
            if row:
                result = {
                    "name": row["name"],
                    "aisle": row["position"],
                    "distance": f"{random.randint(20, 120)}m",
                    "eta": f"{random.randint(1, 5)} min",
                    "direction": random.randint(0, 359),
                }

    if not result:
        result = {
            "name": query.title(),
            "aisle": f"{random.choice('ABCDEF')}{random.randint(1, 6)}",
            "distance": f"{random.randint(20, 120)}m",
            "eta": f"{random.randint(1, 5)} min",
            "direction": random.randint(0, 359),
        }

    return jsonify(result)


# ── 4. START NAVIGATION ─────────────────────────────────────
@app.route("/api/navigate", methods=["POST"])
def start_navigation():
    try:
        stop_motor_if_needed()
    except (InvalidControlCommand, SerialConnectionError) as exc:
        return hardware_error_response(exc)

    cart_state["mode"] = "Navigate"
    cart_state["stopped"] = False
    cart_state["motor_running"] = False
    cart_state["hardware_message"] = "Navigate mode active. Motors are OFF."
    tick_simulation()
    return jsonify({"success": True, **status_payload()})


# ── 5. BILLING – GET CART ──────────────────────────────────
@app.route("/api/cart", methods=["GET"])
def get_cart():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM cart").fetchall()
        items = [dict(r) for r in rows]
        total = sum(i["price"] for i in items)
    return jsonify({"items": items, "total": round(total, 2), "count": len(items)})


# ── 5b. BILLING – ADD ITEM ─────────────────────────────────
@app.route("/api/cart/add", methods=["POST"])
def add_to_cart():
    data = request.get_json(force=True)
    item_id = data.get("item_id")
    qty = int(data.get("qty", 1))

    with get_db() as conn:
        item = conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        if not item:
            return jsonify({"error": "Item not found"}), 404

        total_price = round(item["price"] * qty, 2)
        existing = conn.execute("SELECT * FROM cart WHERE item_id=?", (item_id,)).fetchone()

        if existing:
            new_qty = existing["qty"] + qty
            new_price = round(item["price"] * new_qty, 2)
            conn.execute(
                "UPDATE cart SET qty=?, price=? WHERE item_id=?",
                (new_qty, new_price, item_id),
            )
        else:
            conn.execute(
                "INSERT INTO cart (item_id, name, qty, price) VALUES (?,?,?,?)",
                (item_id, item["name"], qty, total_price),
            )
        conn.commit()

    return get_cart()


# ── 5c. BILLING – REMOVE ITEM ─────────────────────────────
@app.route("/api/cart/remove", methods=["POST"])
def remove_from_cart():
    data = request.get_json(force=True)
    cart_id = data.get("cart_id")

    with get_db() as conn:
        row = conn.execute("SELECT * FROM cart WHERE id=?", (cart_id,)).fetchone()
        if not row:
            return jsonify({"error": "Cart item not found"}), 404
        conn.execute("DELETE FROM cart WHERE id=?", (cart_id,))
        conn.commit()

    return get_cart()


# ── 6. CHECKOUT – QR CODE ──────────────────────────────────
@app.route("/api/checkout", methods=["GET"])
def checkout():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM cart").fetchall()
        total = sum(r["price"] for r in rows)

    upi_id = "kartsage@upi"
    payee = "Kart Sage Store"
    amount = round(total, 2)
    upi_link = (
        f"upi://pay?pa={upi_id}&pn={payee.replace(' ', '%20')}"
        f"&am={amount}&cu=INR&tn=KartSage%20Payment"
    )

    qr = qrcode.QRCode(version=1, box_size=8, border=3)
    qr.add_data(upi_link)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#00e5ff", back_color="#0a0e1a")
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    img_b64 = base64.b64encode(buffer.getvalue()).decode()

    return jsonify(
        {
            "total": amount,
            "upi_link": upi_link,
            "qr_base64": img_b64,
            "item_count": len(rows),
        }
    )


# ── 7. ADMIN – ADD ITEM TO CATALOGUE ──────────────────────
@app.route("/api/admin/add-item", methods=["POST"])
def admin_add_item():
    data = request.get_json(force=True)
    name = data.get("name", "").strip()
    price = data.get("price")
    position = data.get("position", "").strip()

    if not name or price is None or not position:
        return jsonify({"error": "name, price, and position are all required"}), 400

    try:
        price = float(price)
    except (ValueError, TypeError):
        return jsonify({"error": "price must be a number"}), 400

    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO items (name, price, position) VALUES (?,?,?)",
            (name, price, position),
        )
        conn.commit()
        new_id = cur.lastrowid
        row = conn.execute("SELECT * FROM items WHERE id=?", (new_id,)).fetchone()

    return jsonify({"success": True, "item": dict(row)}), 201


# ── 8. ADMIN – LIST ALL CATALOGUE ITEMS ───────────────────
@app.route("/api/admin/items", methods=["GET"])
def admin_list_items():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM items ORDER BY id").fetchall()
    return jsonify({"items": [dict(r) for r in rows]})


# ── SERVE FRONTEND ───────────────────────────────────────────
@app.route("/")
def index():
    return serve_project_file("index.html")


@app.route("/index.html")
def index_html():
    return serve_project_file("index.html")


@app.route("/style.css")
def style_css():
    return serve_project_file("style.css")


@app.route("/script.js")
def script_js():
    return serve_project_file("script.js")


init_db()


def print_startup_banner():
    print("===============================================")
    print(" Kart Sage Backend -> http://127.0.0.1:5000")
    print(f" Arduino Serial Port -> {SERIAL_SETTINGS.port}")
    print("===============================================")


if __name__ == "__main__":
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    print_startup_banner()
    app.run(debug=True, port=5000)
