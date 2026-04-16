# Kart Sage – Backend Setup & Run Guide

## Project Structure

```
kartsage/
├── app.py            ← Flask backend (all APIs)
├── schema.sql        ← Database schema + seed data
├── requirements.txt  ← Python dependencies
├── script.js         ← Updated frontend JS (drop-in replacement)
├── kartsage.db       ← SQLite database (auto-created on first run)
├── index.html        ← Your existing HTML (unchanged)
├── style.css         ← Your existing CSS (unchanged)
└── static/
    └── qr/           ← Auto-created for QR images
```

---

## Step 1 – Install Python dependencies

```bash
pip install -r requirements.txt
```

> Requires Python 3.8+. Use a virtual environment if preferred:
> ```bash
> python -m venv venv
> source venv/bin/activate      # Mac/Linux
> venv\Scripts\activate.bat     # Windows
> pip install -r requirements.txt
> ```

---

## Step 2 – Place your files

Copy your existing files into the same folder as `app.py`:
```
kartsage/
├── index.html     ← Your original HTML (no changes needed)
├── style.css      ← Your original CSS (no changes needed)
├── script.js      ← REPLACE with the new script.js provided
```

---

## Step 3 – Run the app

Recommended on Windows:

```bash
run_kartsage.bat
```

This starts the Flask server and opens the frontend in your browser. The frontend assets are now served by the backend, so this single launcher runs the full app.

You can still start the server manually with:

```bash
python app.py
```

You should see:
```
╔══════════════════════════════════════════════════════════╗
║  Kart Sage Backend  →  http://127.0.0.1:5000           ║
╚══════════════════════════════════════════════════════════╝
 * Running on http://127.0.0.1:5000
```

The **SQLite database is auto-created** on first run with all seed data.

---

## Step 4 – Open the frontend

Open `http://127.0.0.1:5000` in your browser.

> The Flask app serves your `index.html` at the root URL.
> All API calls go to `http://127.0.0.1:5000/api/...`

---

## API Reference

| Method | Endpoint              | Description                          |
|--------|-----------------------|--------------------------------------|
| GET    | `/api/status`         | Live cart status (poll every 1s)     |
| POST   | `/api/control`        | Send command: follow/navigate/manual/forward/backward/left/right/stop |
| GET    | `/api/search?item=X`  | Search item location in store        |
| POST   | `/api/navigate`       | Switch mode to Navigate              |
| GET    | `/api/cart`           | Get current cart items + total       |
| POST   | `/api/cart/add`       | Add item to cart `{item_id, qty}`    |
| POST   | `/api/cart/remove`    | Remove item from cart `{cart_id}`    |
| GET    | `/api/checkout`       | Generate UPI QR code (base64)        |
| POST   | `/api/admin/add-item` | Add item to catalogue `{name, price, position}` |
| GET    | `/api/admin/items`    | List all catalogue items             |

---

## Notes

- The frontend **auto-falls back** to local simulation if the backend is offline
- The database resets to seed data only if tables are **empty** on startup
- To fully reset the database: `rm kartsage.db` then restart the server
- To re-seed from SQL directly: `sqlite3 kartsage.db < schema.sql`
- The UPI QR encodes: `upi://pay?pa=kartsage@upi&pn=Kart%20Sage%20Store&am=TOTAL&cu=INR`
